"""HTML document loader using BeautifulSoup."""

from pathlib import Path
from typing import List, Optional, Tuple

from bs4 import BeautifulSoup

from app.ingestion.loaders import ExtractedSegment

BOILERPLATE_TAGS = ("script", "style", "noscript", "nav", "footer", "aside")


def load_html(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    """Extract clean readable sections from an HTML document."""
    raw = file_path.read_bytes()
    try:
        html = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        html = raw.decode("latin-1")

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(BOILERPLATE_TAGS):
        tag.decompose()

    title = soup.title.string.strip() if soup.title and soup.title.string else "HTML Document"
    segments: List[ExtractedSegment] = []
    current_section: Optional[str] = title[:200]
    buffer: List[str] = []

    body = soup.body or soup
    for el in body.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre", "blockquote", "tr"]):
        text = el.get_text(" ", strip=True)
        if not text:
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            if buffer:
                segments.append(ExtractedSegment(text="\n".join(buffer), page=None, section=current_section))
                buffer.clear()
            current_section = text[:200]
            buffer.append(text)
        else:
            buffer.append(text)

    if buffer:
        segments.append(ExtractedSegment(text="\n".join(buffer), page=None, section=current_section))
    elif not segments:
        fallback = body.get_text("\n", strip=True)
        if fallback:
            segments.append(ExtractedSegment(text=fallback, page=None, section=current_section))

    return segments, max(len(segments), 1) if segments else 0
