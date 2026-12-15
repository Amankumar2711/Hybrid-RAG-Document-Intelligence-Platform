"""Permissively licensed PDF loader using pdfplumber and pypdf with OCR fallback."""

from pathlib import Path
from typing import List, Tuple

import pdfplumber
from pypdf import PdfReader

from app.core.logging import get_logger
from app.ingestion.loaders import ExtractedSegment
from app.ingestion.loaders.ocr_loader import is_tesseract_available, ocr_image

logger = get_logger(__name__)

MIN_PAGE_TEXT_CHARS = 25


def _format_table(table: list[list[str | None]]) -> str:
    """Convert extracted PDF table rows into readable Markdown-like text."""
    lines: list[str] = []
    for row in table:
        cells = [(cell or "").replace("\n", " ").strip() for cell in row]
        if any(cells):
            lines.append(" | ".join(cells))
    return "\n".join(lines)


def load_pdf(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    """Extract page-aware text and tables from PDF using pdfplumber, pypdf, and optional OCR."""
    segments: List[ExtractedSegment] = []
    page_count = 0

    try:
        with pdfplumber.open(str(file_path)) as pdf:
            page_count = len(pdf.pages)
            for idx, page in enumerate(pdf.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                tables_text_parts: list[str] = []
                try:
                    for tbl in page.extract_tables() or []:
                        formatted = _format_table(tbl)
                        if formatted:
                            tables_text_parts.append(formatted)
                except Exception as exc:
                    logger.debug("pdfplumber table extraction skipped on page %s: %s", idx, exc)

                combined = page_text
                if tables_text_parts:
                    normalized_page = " ".join(page_text.split()).lower()
                    novel_tables = [
                        tbl
                        for tbl in tables_text_parts
                        if " ".join(tbl.replace("|", " ").split()).lower()[:80] not in normalized_page
                    ]
                    if novel_tables:
                        table_block = "\n\n[Table]\n" + "\n\n".join(novel_tables)
                        combined = f"{combined}{table_block}".strip()

                if len(combined) >= MIN_PAGE_TEXT_CHARS:
                    segments.append(ExtractedSegment(text=combined, page=idx))
                else:
                    # Low/empty text page: try OCR if available
                    ocr_text = None
                    if is_tesseract_available():
                        try:
                            page_img = page.to_image(resolution=200).original
                            ocr_text = ocr_image(page_img)
                        except Exception as exc:
                            logger.warning("PDF page %s rasterization failed: %s", idx, exc)

                    if ocr_text and len(ocr_text) >= MIN_PAGE_TEXT_CHARS:
                        segments.append(
                            ExtractedSegment(text=ocr_text, page=idx, is_ocr=True)
                        )
                    elif combined:
                        segments.append(
                            ExtractedSegment(
                                text=combined,
                                page=idx,
                                needs_ocr_review=True,
                            )
                        )
                    else:
                        logger.info("PDF page %s appears image-only/empty and OCR unavailable", idx)
        return segments, page_count
    except Exception as plumber_exc:
        logger.warning("pdfplumber failed (%s); falling back to pypdf", plumber_exc)

    reader = PdfReader(str(file_path))
    page_count = len(reader.pages)
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            segments.append(ExtractedSegment(text=text, page=idx))
    return segments, page_count
