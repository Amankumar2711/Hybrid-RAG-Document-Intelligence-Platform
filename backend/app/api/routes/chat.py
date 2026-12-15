"""Chat, SSE streaming, and conversation history routes with strict ACL checks."""

import json
import time
from typing import AsyncIterator, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationHistoryResponse,
    ConversationSummary,
    MessageRecord,
    SourceReference,
)
from app.core.exceptions import ResourceNotFoundError
from app.database.models import Document, User
from app.database.repositories import AuditRepository, ConversationRepository, DocumentRepository
from app.dependencies import (
    enforce_rate_limit,
    get_current_user,
    get_db,
    get_rag_pipeline,
)
from app.rag.pipeline import RagPipeline, resolve_citations
from app.rag.prompt_builder import build_grounded_prompt
from app.rag.query_rewriter import rewrite_query

router = APIRouter(prefix="/chat", tags=["chat"])


def _resolve_authorized_docs(
    requested_ids: List[str],
    user: User,
    doc_repo: DocumentRepository,
) -> List[Document]:
    if requested_ids:
        owned_docs = list(
            doc_repo.list_owned_by_ids(requested_ids, user.user_id, user.tenant_id)
        )
        if len(owned_docs) != len(set(requested_ids)):
            raise ResourceNotFoundError("One or more requested documents were not found")
        not_ready = [d.file_name for d in owned_docs if d.status != "completed"]
        if not_ready:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Documents are not ready for chat (must complete indexing): {', '.join(not_ready)}",
            )
        return owned_docs

    all_owned = list(doc_repo.list_owned(user.user_id, user.tenant_id))
    completed = [d for d in all_owned if d.status == "completed"]
    if not completed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No indexed documents available. Upload a document and wait for indexing to complete.",
        )
    return completed


def _sources_to_schema(sources) -> List[SourceReference]:
    return [
        SourceReference(
            source_id=s.source_id,
            document_id=s.document_id,
            file_name=s.file_name,
            page=s.page,
            chunk_id=s.chunk_id,
            section=s.section,
            excerpt=s.excerpt,
        )
        for s in sources
    ]


@router.post("", response_model=ChatResponse, dependencies=[Depends(enforce_rate_limit)])
async def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    pipeline: RagPipeline = Depends(get_rag_pipeline),
):
    """Answer a question grounded in authorized documents (JSON or SSE stream)."""
    doc_repo = DocumentRepository(db)
    conv_repo = ConversationRepository(db)
    audit_repo = AuditRepository(db)

    authorized_docs = _resolve_authorized_docs(payload.document_ids, current_user, doc_repo)
    authorized_doc_ids = [d.document_id for d in authorized_docs]
    doc_name_map: Dict[str, str] = {d.document_id: d.file_name for d in authorized_docs}
    authorized_chunks = doc_repo.get_chunks_for_documents(
        authorized_doc_ids, current_user.user_id, current_user.tenant_id
    )

    if payload.conversation_id:
        conv = conv_repo.get_owned(payload.conversation_id, current_user.user_id)
        if not conv:
            raise ResourceNotFoundError("Conversation not found")
    else:
        conv = conv_repo.create(current_user.user_id, title=payload.question[:80])

    past_messages = conv_repo.get_recent_messages(conv.conversation_id, limit=6)
    history = [{"role": m.role, "content": m.content} for m in past_messages]

    conv_repo.add_message(conv.conversation_id, role="user", content=payload.question)

    if not payload.stream:
        result = await pipeline.run(
            question=payload.question,
            owner_id=current_user.user_id,
            tenant_id=current_user.tenant_id,
            authorized_doc_ids=authorized_doc_ids,
            authorized_chunks=authorized_chunks,
            doc_name_map=doc_name_map,
            history=history,
            use_hybrid=payload.use_hybrid,
            use_reranker=payload.use_reranker,
        )

        sources_schema = _sources_to_schema(result.sources)
        sources_dicts = [s.model_dump() for s in sources_schema]
        cited_ids = [s.chunk_id for s in sources_schema]

        conv_repo.add_message(
            conv.conversation_id,
            role="assistant",
            content=result.answer,
            status=result.status,
            cited_chunk_ids=cited_ids,
            sources=sources_dicts,
        )
        audit_repo.log(
            actor_id=current_user.user_id,
            action="chat_query",
            outcome="success",
            resource_id=conv.conversation_id,
            details=f"status={result.status}, retrieval_count={result.retrieval_count}",
        )
        return ChatResponse(
            status=result.status,
            answer=result.answer,
            sources=sources_schema,
            conversation_id=conv.conversation_id,
            retrieval_count=result.retrieval_count,
            latency_ms=result.latency_ms,
        )

    # SSE Streaming path (Section 5.7)
    t0 = time.perf_counter()
    search_query = await rewrite_query(
        question=payload.question,
        history=history,
        llm=pipeline.llm,
        enabled=pipeline.settings.query_rewrite_enabled,
    )
    selected, _ = pipeline.prepare_context(
        search_query=search_query,
        owner_id=current_user.user_id,
        tenant_id=current_user.tenant_id,
        authorized_doc_ids=authorized_doc_ids,
        authorized_chunks=authorized_chunks,
        doc_name_map=doc_name_map,
        use_hybrid=payload.use_hybrid,
        use_reranker=payload.use_reranker,
    )
    prompt_pkg = build_grounded_prompt(
        question=payload.question,
        chunks=selected,
        max_context_tokens=pipeline.settings.max_context_tokens,
    )

    async def event_stream() -> AsyncIterator[str]:
        if not prompt_pkg.source_map:
            msg = "No relevant passages were found in your selected documents to answer this question."
            conv_repo.add_message(
                conv.conversation_id,
                role="assistant",
                content=msg,
                status="insufficient_evidence",
                cited_chunk_ids=[],
                sources=[],
            )
            yield f"event: delta\ndata: {json.dumps({'delta': msg})}\n\n"
            final_payload = {
                "status": "insufficient_evidence",
                "answer": msg,
                "sources": [],
                "conversation_id": conv.conversation_id,
                "retrieval_count": 0,
            }
            yield f"event: done\ndata: {json.dumps(final_payload)}\n\n"
            return

        collected_parts: List[str] = []
        async for delta in pipeline.llm.stream(
            system_prompt=prompt_pkg.system_prompt,
            user_prompt=prompt_pkg.user_prompt,
            history=history[-6:],
        ):
            collected_parts.append(delta)
            yield f"event: delta\ndata: {json.dumps({'delta': delta})}\n\n"

        full_raw = "".join(collected_parts)
        status_str, clean_answer, sources = resolve_citations(full_raw, prompt_pkg.source_map)
        sources_dicts = [s.model_dump() for s in _sources_to_schema(sources)]
        conv_repo.add_message(
            conv.conversation_id,
            role="assistant",
            content=clean_answer,
            status=status_str,
            cited_chunk_ids=[s["chunk_id"] for s in sources_dicts],
            sources=sources_dicts,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        final_payload = {
            "status": status_str,
            "answer": clean_answer,
            "sources": sources_dicts,
            "conversation_id": conv.conversation_id,
            "retrieval_count": len(selected),
            "latency_ms": elapsed_ms,
        }
        yield f"event: done\ndata: {json.dumps(final_payload)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/conversations", response_model=List[ConversationSummary])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ConversationSummary]:
    """List conversations belonging to the authenticated user."""
    convs = ConversationRepository(db).list_by_user(current_user.user_id)
    return [
        ConversationSummary(
            conversation_id=c.conversation_id,
            title=c.title,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in convs
    ]


@router.get("/history/{conversation_id}", response_model=ConversationHistoryResponse)
def get_conversation_history(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationHistoryResponse:
    """Fetch authorized conversation history and persisted sources."""
    conv = ConversationRepository(db).get_owned(conversation_id, current_user.user_id)
    if not conv:
        raise ResourceNotFoundError("Conversation not found")

    messages = [
        MessageRecord(
            message_id=m.message_id,
            role=m.role,
            content=m.content,
            status=m.status,
            sources=[SourceReference(**src) for src in json.loads(m.sources_json or "[]")],
            created_at=m.created_at,
        )
        for m in conv.messages
    ]
    return ConversationHistoryResponse(
        conversation_id=conv.conversation_id,
        title=conv.title,
        messages=messages,
    )
