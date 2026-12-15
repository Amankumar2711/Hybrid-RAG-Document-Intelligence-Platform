"""End-to-end RAG orchestration: rewrite, ACL retrieve, rerank, prompt, generate, verify citations."""

import re
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from app.config import Settings
from app.core.logging import get_logger
from app.database.models import DocumentChunk
from app.rag.llm_provider import BaseLLMProvider
from app.rag.prompt_builder import PromptPackage, build_grounded_prompt
from app.rag.query_rewriter import rewrite_query
from app.rag.reranker import get_reranker
from app.vectorstore.retrieval import HybridRetriever, RetrievedChunk

logger = get_logger(__name__)

CITATION_RE = re.compile(r"\[(S\d+)\]")
INSUFFICIENT_PREFIX = "INSUFFICIENT_EVIDENCE:"


@dataclass
class CitationSource:
    """Validated source citation returned to the client."""

    source_id: str
    document_id: str
    file_name: str
    page: Optional[int]
    chunk_id: str
    section: Optional[str]
    excerpt: str


@dataclass
class RagResult:
    """Complete RAG pipeline output with status, verified sources, and metrics."""

    status: str  # "answered" | "insufficient_evidence"
    answer: str
    sources: List[CitationSource]
    retrieval_count: int
    rewritten_query: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int


def resolve_citations(
    raw_answer: str,
    source_map: Dict[str, RetrievedChunk],
) -> tuple[str, str, List[CitationSource]]:
    """Map short IDs [S1] to real sources, strip fabricated IDs, and detect abstention."""
    text = raw_answer.strip()
    starts_insufficient = text.upper().startswith(INSUFFICIENT_PREFIX)
    if starts_insufficient:
        cleaned = text[len(INSUFFICIENT_PREFIX) :].strip()
        text = cleaned or "I do not have enough evidence in the selected documents to answer this question."

    # Discard any [S#] IDs the backend did not supply
    def _filter_citation(match: re.Match[str]) -> str:
        sid = match.group(1)
        return match.group(0) if sid in source_map else ""

    text = CITATION_RE.sub(_filter_citation, text)
    text = re.sub(r" {2,}", " ", text).strip()

    cited_ids: list[str] = []
    for match in CITATION_RE.finditer(text):
        sid = match.group(1)
        if sid in source_map and sid not in cited_ids:
            cited_ids.append(sid)

    # Only mark as insufficient_evidence when no evidence exists OR the model abstained with zero valid citations
    if not source_map or (starts_insufficient and not cited_ids):
        return "insufficient_evidence", text, []

    # If the model answered without inline [S#] markers despite evidence, keep top used sources
    target_ids = cited_ids if cited_ids else list(source_map.keys())[:2]
    sources: List[CitationSource] = []
    for sid in target_ids:
        chunk = source_map[sid]
        excerpt = chunk.content[:240] + ("..." if len(chunk.content) > 240 else "")
        sources.append(
            CitationSource(
                source_id=sid,
                document_id=chunk.document_id,
                file_name=chunk.file_name,
                page=chunk.page,
                chunk_id=chunk.chunk_id,
                section=chunk.section,
                excerpt=excerpt,
            )
        )
    return "answered", text, sources


class RagPipeline:
    """Coordinates query preparation, authorized retrieval, optional rerank, and grounded generation."""

    def __init__(
        self,
        settings: Settings,
        retriever: HybridRetriever,
        llm: BaseLLMProvider,
    ) -> None:
        self.settings = settings
        self.retriever = retriever
        self.llm = llm

    def prepare_context(
        self,
        search_query: str,
        owner_id: str,
        tenant_id: str,
        authorized_doc_ids: Sequence[str],
        authorized_chunks: Sequence[DocumentChunk],
        doc_name_map: Dict[str, str],
        use_hybrid: Optional[bool] = None,
        use_reranker: Optional[bool] = None,
    ) -> tuple[List[RetrievedChunk], PromptPackage]:
        hybrid = self.settings.hybrid_search_enabled if use_hybrid is None else use_hybrid
        rerank = self.settings.reranker_enabled if use_reranker is None else use_reranker

        candidates = self.retriever.retrieve(
            query=search_query,
            owner_id=owner_id,
            tenant_id=tenant_id,
            authorized_doc_ids=authorized_doc_ids,
            authorized_chunks=authorized_chunks,
            doc_name_map=doc_name_map,
            top_k=self.settings.retrieval_top_k,
            use_hybrid=hybrid,
            candidate_pool=self.settings.hybrid_candidates,
        )

        if rerank and candidates:
            reranker = get_reranker(self.settings)
            selected = reranker.rerank(search_query, candidates, top_k=self.settings.retrieval_top_k)
        else:
            selected = candidates[: self.settings.retrieval_top_k]

        package = build_grounded_prompt(
            question=search_query,
            chunks=selected,
            max_context_tokens=self.settings.max_context_tokens,
        )
        return selected, package

    async def run(
        self,
        question: str,
        owner_id: str,
        tenant_id: str,
        authorized_doc_ids: Sequence[str],
        authorized_chunks: Sequence[DocumentChunk],
        doc_name_map: Dict[str, str],
        history: Optional[List[Dict[str, str]]] = None,
        use_hybrid: Optional[bool] = None,
        use_reranker: Optional[bool] = None,
    ) -> RagResult:
        t0 = time.perf_counter()
        history_list = history or []

        search_query = await rewrite_query(
            question=question,
            history=history_list,
            llm=self.llm,
            enabled=self.settings.query_rewrite_enabled,
        )

        selected, _ = self.prepare_context(
            search_query=search_query,
            owner_id=owner_id,
            tenant_id=tenant_id,
            authorized_doc_ids=authorized_doc_ids,
            authorized_chunks=authorized_chunks,
            doc_name_map=doc_name_map,
            use_hybrid=use_hybrid,
            use_reranker=use_reranker,
        )

        # Use original user question in final answer prompt so nuances aren't lost
        final_package = build_grounded_prompt(
            question=question,
            chunks=selected,
            max_context_tokens=self.settings.max_context_tokens,
        )

        if not final_package.source_map:
            elapsed = (time.perf_counter() - t0) * 1000
            return RagResult(
                status="insufficient_evidence",
                answer="No relevant passages were found in your selected documents to answer this question.",
                sources=[],
                retrieval_count=0,
                rewritten_query=search_query,
                latency_ms=round(elapsed, 2),
                prompt_tokens=0,
                completion_tokens=0,
            )

        llm_res = await self.llm.generate(
            system_prompt=final_package.system_prompt,
            user_prompt=final_package.user_prompt,
            history=history_list[-6:],
        )
        status_str, answer_text, sources = resolve_citations(
            llm_res.text,
            final_package.source_map,
        )

        elapsed = (time.perf_counter() - t0) * 1000
        logger.info(
            "RAG query completed",
            extra={
                "extra_fields": {
                    "owner_id": owner_id,
                    "status": status_str,
                    "retrieval_count": len(selected),
                    "cited_count": len(sources),
                    "latency_ms": round(elapsed, 2),
                }
            },
        )
        return RagResult(
            status=status_str,
            answer=answer_text,
            sources=sources,
            retrieval_count=len(selected),
            rewritten_query=search_query,
            latency_ms=round(elapsed, 2),
            prompt_tokens=llm_res.prompt_tokens,
            completion_tokens=llm_res.completion_tokens,
        )
