"""Plain text and Markdown loader."""

import re
from pathlib import Path
from typing import List, Optional, Tuple

from app.ingestion.loaders import ExtractedSegment

MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")


def _read_text_with_fallback(file_path: Path) -> str:
    raw = file_path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def load_text(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    """Load TXT or Markdown files, preserving Markdown headings as sections."""
    content = _read_text_with_fallback(file_path)
    if not content.strip():
        return [], 0

    is_markdown = file_path.suffix.lower() == ".md"
    if not is_markdown:
        return [ExtractedSegment(text=content.strip(), page=None, section="Document")], 1

    segments: List[ExtractedSegment] = []
    current_section: Optional[str] = "Document"
    buffer: List[str] = []

    for line in content.splitlines():
        match = MD_HEADING_RE.match(line.strip())
        if match:
            if buffer:
                text_block = "\n".join(buffer).strip()
                if text_block:
                    segments.append(ExtractedSegment(text=text_block, page=None, section=current_section))
                buffer.clear()
            current_section = match.group(2).strip()[:200]
            buffer.append(line)
        else:
            buffer.append(line)

    if buffer:
        text_block = "\n".join(buffer).strip()
        if text_block:
            segments.append(ExtractedSegment(text=text_block, page=None, section=current_section))

    return segments, max(len(segments), 1) if segments else 0
