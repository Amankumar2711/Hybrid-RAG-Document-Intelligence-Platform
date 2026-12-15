"""Format-specific document loaders."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class ExtractedSegment:
    """Normalized extracted text unit with source coordinates."""

    text: str
    page: Optional[int] = None
    section: Optional[str] = None
    is_ocr: bool = False
    needs_ocr_review: bool = False
