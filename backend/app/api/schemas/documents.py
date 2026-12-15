"""Document management request and response schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    document_id: str
    file_name: str
    mime_type: str
    size_bytes: int
    page_count: int
    chunk_count: int
    status: str
    checksum: str
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(BaseModel):
    document_id: str
    job_id: str
    file_name: str
    status: str
    deduplicated: bool = False


class DocumentListResponse(BaseModel):
    documents: List[DocumentResponse]
    total: int
