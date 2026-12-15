"""Text cleaning and normalization for extracted document segments."""

import re
import unicodedata
from collections import Counter
from typing import List

from app.ingestion.loaders import ExtractedSegment

MULTI_SPACE_RE = re.compile(r"[ \t]+")
MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
PAGE_NUMBER_ONLY_RE = re.compile(r"^(page\s*\d+(\s*of\s*\d+)?|\d+)$", re.IGNORECASE)


def normalize_text(text: str) -> str:
    """Normalize unicode, control chars, and redundant whitespace without destroying structure."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    # Strip soft hyphens and zero-width characters
    normalized = normalized.replace("\u00ad", "").replace("\u200b", "")
    lines = [MULTI_SPACE_RE.sub(" ", line).strip() for line in normalized.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = MULTI_NEWLINE_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def clean_segments(segments: List[ExtractedSegment]) -> List[ExtractedSegment]:
    """Clean segments and remove repeated running headers/footers across multi-page documents."""
    if not segments:
        return []

    # Detect repeated top/bottom lines across >= 3 pages (e.g., running headers/footers)
    first_lines: Counter[str] = Counter()
    last_lines: Counter[str] = Counter()
    normalized_pages: list[tuple[ExtractedSegment, list[str]]] = []

    for seg in segments:
        norm = normalize_text(seg.text)
        if not norm:
            continue
        lines = [ln for ln in norm.split("\n") if ln.strip()]
        if len(segments) >= 3 and len(lines) >= 3:
            first_lines[lines[0]] += 1
            last_lines[lines[-1]] += 1
        normalized_pages.append((seg, lines))

    threshold = max(3, len(normalized_pages) // 2)
    repeated_headers = {
        line for line, count in first_lines.items() if count >= threshold and len(line) <= 120
    }
    repeated_footers = {
        line for line, count in last_lines.items() if count >= threshold and len(line) <= 120
    }

    cleaned_segments: List[ExtractedSegment] = []
    for seg, lines in normalized_pages:
        if lines and (lines[0] in repeated_headers or PAGE_NUMBER_ONLY_RE.match(lines[0])):
            lines = lines[1:]
        if lines and (lines[-1] in repeated_footers or PAGE_NUMBER_ONLY_RE.match(lines[-1])):
            lines = lines[:-1]

        text = "\n".join(lines).strip()
        if text:
            cleaned_segments.append(
                ExtractedSegment(
                    text=text,
                    page=seg.page,
                    section=seg.section,
                    is_ocr=seg.is_ocr,
                    needs_ocr_review=seg.needs_ocr_review,
                )
            )
    return cleaned_segments
