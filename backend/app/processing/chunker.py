"""Structure-preserving recursive chunking with rich citation metadata."""

from dataclasses import dataclass
from typing import List, Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.ingestion.loaders import ExtractedSegment


@dataclass
class ChunkRecord:
    """A single searchable chunk with full provenance metadata."""

    chunk_id: str
    document_id: str
    owner_id: str
    tenant_id: str
    file_name: str
    page: Optional[int]
    section: Optional[str]
    chunk_index: int
    content: str


def build_chunks(
    segments: List[ExtractedSegment],
    document_id: str,
    owner_id: str,
    tenant_id: str,
    file_name: str,
    chunk_size: int = 900,
    chunk_overlap: int = 150,
) -> List[ChunkRecord]:
    """Split cleaned segments into overlapping chunks with deterministic chunk IDs."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=min(chunk_overlap, max(chunk_size // 3, 0)),
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: List[ChunkRecord] = []
    chunk_idx = 0

    for seg in segments:
        if not seg.text.strip():
            continue
        pieces = splitter.split_text(seg.text)
        for piece in pieces:
            cleaned_piece = piece.strip()
            if not cleaned_piece:
                continue
            chunk_idx += 1
            chunks.append(
                ChunkRecord(
                    chunk_id=f"{document_id}_chunk_{chunk_idx:04d}",
                    document_id=document_id,
                    owner_id=owner_id,
                    tenant_id=tenant_id,
                    file_name=file_name,
                    page=seg.page,
                    section=seg.section,
                    chunk_index=chunk_idx,
                    content=cleaned_piece,
                )
            )

    return chunks
