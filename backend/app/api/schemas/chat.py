"""Chat request, citation source, and conversation history schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    document_ids: List[str] = Field(default_factory=list)
    conversation_id: Optional[str] = None
    stream: bool = False
    use_hybrid: Optional[bool] = None
    use_reranker: Optional[bool] = None


class SourceReference(BaseModel):
    source_id: str
    document_id: str
    file_name: str
    page: Optional[int] = None
    chunk_id: str
    section: Optional[str] = None
    excerpt: str = ""


class ChatResponse(BaseModel):
    status: str  # "answered" | "insufficient_evidence"
    answer: str
    sources: List[SourceReference]
    conversation_id: str
    retrieval_count: int
    latency_ms: Optional[float] = None


class MessageRecord(BaseModel):
    message_id: str
    role: str
    content: str
    status: Optional[str] = None
    sources: List[SourceReference] = Field(default_factory=list)
    created_at: datetime


class ConversationSummary(BaseModel):
    conversation_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationHistoryResponse(BaseModel):
    conversation_id: str
    title: str
    messages: List[MessageRecord]
