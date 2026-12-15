"""Data access helpers for users, documents, jobs, chunks, conversations, and audit logs."""

import json
from datetime import datetime, timezone
from typing import Iterable, Optional, Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database.models import (
    AuditEvent,
    Conversation,
    Document,
    DocumentChunk,
    IngestionJob,
    Message,
    User,
)


class UserRepository:
    """CRUD operations for users."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: str) -> Optional[User]:
        return self.db.get(User, user_id)

    def get_by_username(self, username: str) -> Optional[User]:
        return self.db.scalar(select(User).where(User.username == username))

    def create(
        self,
        username: str,
        hashed_password: str,
        email: Optional[str] = None,
        tenant_id: str = "default",
    ) -> User:
        user = User(
            username=username,
            email=email,
            hashed_password=hashed_password,
            tenant_id=tenant_id,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user


class DocumentRepository:
    """Authorized CRUD operations for documents, chunks, and ingestion jobs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def count_by_owner(self, owner_id: str) -> int:
        stmt = select(func.count(Document.document_id)).where(Document.owner_id == owner_id)
        return int(self.db.scalar(stmt) or 0)

    def get_by_checksum(self, owner_id: str, checksum: str) -> Optional[Document]:
        stmt = select(Document).where(
            Document.owner_id == owner_id,
            Document.checksum == checksum,
        )
        return self.db.scalar(stmt)

    def get_owned(self, document_id: str, owner_id: str, tenant_id: str) -> Optional[Document]:
        stmt = select(Document).where(
            Document.document_id == document_id,
            Document.owner_id == owner_id,
            Document.tenant_id == tenant_id,
        )
        return self.db.scalar(stmt)

    def get_by_id(self, document_id: str) -> Optional[Document]:
        return self.db.get(Document, document_id)

    def list_owned(self, owner_id: str, tenant_id: str) -> Sequence[Document]:
        stmt = (
            select(Document)
            .where(Document.owner_id == owner_id, Document.tenant_id == tenant_id)
            .order_by(Document.created_at.desc())
        )
        return self.db.scalars(stmt).all()

    def list_owned_by_ids(
        self,
        document_ids: Iterable[str],
        owner_id: str,
        tenant_id: str,
    ) -> Sequence[Document]:
        ids = list(document_ids)
        if not ids:
            return []
        stmt = select(Document).where(
            Document.document_id.in_(ids),
            Document.owner_id == owner_id,
            Document.tenant_id == tenant_id,
        )
        return self.db.scalars(stmt).all()

    def create(
        self,
        owner_id: str,
        tenant_id: str,
        file_name: str,
        mime_type: str,
        size_bytes: int,
        object_key: str,
        checksum: str,
        document_id: Optional[str] = None,
    ) -> Document:
        doc = Document(
            owner_id=owner_id,
            tenant_id=tenant_id,
            file_name=file_name,
            mime_type=mime_type,
            size_bytes=size_bytes,
            object_key=object_key,
            checksum=checksum,
            status="queued",
        )
        if document_id:
            doc.document_id = document_id
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def create_job(self, document_id: str) -> IngestionJob:
        job = IngestionJob(document_id=document_id, status="queued", attempts=0)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def get_job(self, job_id: str) -> Optional[IngestionJob]:
        return self.db.get(IngestionJob, job_id)

    def update_document_status(
        self,
        document_id: str,
        status: str,
        page_count: Optional[int] = None,
        chunk_count: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> Optional[Document]:
        doc = self.db.get(Document, document_id)
        if not doc:
            return None
        doc.status = status
        doc.error_message = error_message
        if page_count is not None:
            doc.page_count = page_count
        if chunk_count is not None:
            doc.chunk_count = chunk_count
        doc.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def replace_chunks(self, document_id: str, chunks: list[DocumentChunk]) -> None:
        self.db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        if chunks:
            self.db.add_all(chunks)
        self.db.commit()

    def get_chunks_for_documents(
        self,
        document_ids: Sequence[str],
        owner_id: str,
        tenant_id: str,
    ) -> Sequence[DocumentChunk]:
        if not document_ids:
            return []
        stmt = select(DocumentChunk).where(
            DocumentChunk.document_id.in_(list(document_ids)),
            DocumentChunk.owner_id == owner_id,
            DocumentChunk.tenant_id == tenant_id,
        )
        return self.db.scalars(stmt).all()

    def delete_document(self, doc: Document) -> None:
        self.db.delete(doc)
        self.db.commit()


class ConversationRepository:
    """CRUD operations for chat conversations and messages."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_owned(self, conversation_id: str, user_id: str) -> Optional[Conversation]:
        stmt = select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == user_id,
        )
        return self.db.scalar(stmt)

    def list_by_user(self, user_id: str) -> Sequence[Conversation]:
        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
        )
        return self.db.scalars(stmt).all()

    def create(self, user_id: str, title: str, conversation_id: Optional[str] = None) -> Conversation:
        conv = Conversation(user_id=user_id, title=title[:120] or "New Conversation")
        if conversation_id:
            conv.conversation_id = conversation_id
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        status: Optional[str] = None,
        cited_chunk_ids: Optional[list[str]] = None,
        sources: Optional[list[dict]] = None,
    ) -> Message:
        msg = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            status=status,
            cited_chunk_ids_json=json.dumps(cited_chunk_ids or []),
            sources_json=json.dumps(sources or []),
        )
        self.db.add(msg)
        conv = self.db.get(Conversation, conversation_id)
        if conv:
            conv.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(msg)
        return msg

    def get_recent_messages(self, conversation_id: str, limit: int = 8) -> Sequence[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        rows = list(self.db.scalars(stmt).all())
        rows.reverse()
        return rows


class AuditRepository:
    """Append-only audit trail for security-relevant actions."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def log(
        self,
        actor_id: str,
        action: str,
        outcome: str,
        resource_id: Optional[str] = None,
        details: Optional[str] = None,
    ) -> AuditEvent:
        event = AuditEvent(
            actor_id=actor_id,
            action=action,
            resource_id=resource_id,
            outcome=outcome,
            details=details,
        )
        self.db.add(event)
        self.db.commit()
        return event
