"""Extraction coordinator dispatching validated files to format-specific loaders."""

from dataclasses import dataclass
from pathlib import Path
from typing import List

from app.core.exceptions import UnsupportedMediaError
from app.ingestion.loaders import ExtractedSegment
from app.ingestion.loaders.docx_loader import load_docx
from app.ingestion.loaders.html_loader import load_html
from app.ingestion.loaders.pdf_loader import load_pdf
from app.ingestion.loaders.tabular_loader import load_csv, load_xlsx
from app.ingestion.loaders.text_loader import load_text


@dataclass
class ExtractionResult:
    """Extracted document segments and document-level statistics."""

    segments: List[ExtractedSegment]
    page_count: int
    needs_ocr_review: bool = False


def extract_document(file_path: Path) -> ExtractionResult:
    """Dispatch a file by extension to the appropriate loader."""
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        segments, page_count = load_pdf(file_path)
    elif ext == ".docx":
        segments, page_count = load_docx(file_path)
    elif ext in (".txt", ".md"):
        segments, page_count = load_text(file_path)
    elif ext in (".html", ".htm"):
        segments, page_count = load_html(file_path)
    elif ext == ".csv":
        segments, page_count = load_csv(file_path)
    elif ext == ".xlsx":
        segments, page_count = load_xlsx(file_path)
    else:
        raise UnsupportedMediaError(f"No loader registered for extension '{ext}'")

    needs_review = any(seg.needs_ocr_review for seg in segments)
    return ExtractionResult(
        segments=segments,
        page_count=page_count,
        needs_ocr_review=needs_review,
    )
