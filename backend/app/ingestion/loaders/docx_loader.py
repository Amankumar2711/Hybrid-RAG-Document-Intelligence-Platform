"""Word (.docx) document loader using python-docx."""

from pathlib import Path
from typing import List, Optional, Tuple

from docx import Document as DocxDocument

from app.ingestion.loaders import ExtractedSegment


def load_docx(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    """Extract paragraphs (grouped by headings) and tables from a DOCX file."""
    doc = DocxDocument(str(file_path))
    segments: List[ExtractedSegment] = []
    current_section: Optional[str] = None
    buffer: List[str] = []

    def flush_buffer() -> None:
        if buffer:
            segments.append(
                ExtractedSegment(
                    text="\n".join(buffer),
                    page=None,
                    section=current_section,
                )
            )
            buffer.clear()

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if style_name.startswith("heading"):
            flush_buffer()
            current_section = text[:200]
            buffer.append(text)
        else:
            buffer.append(text)

    flush_buffer()

    for table_idx, table in enumerate(doc.tables, start=1):
        rows_text: List[str] = []
        for row in table.rows:
            cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
            if any(cells):
                rows_text.append(" | ".join(cells))
        if rows_text:
            segments.append(
                ExtractedSegment(
                    text="\n".join(rows_text),
                    page=None,
                    section=current_section or f"Table {table_idx}",
                )
            )

    return segments, max(len(segments), 1) if segments else 0
