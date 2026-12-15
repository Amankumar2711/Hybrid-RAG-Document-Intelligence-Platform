"""OCR helper using pytesseract when Tesseract binary is available."""

import shutil
from typing import Optional

from PIL import Image

from app.core.logging import get_logger

logger = get_logger(__name__)


def is_tesseract_available() -> bool:
    """Check whether the Tesseract OCR executable is installed on PATH."""
    return shutil.which("tesseract") is not None


def ocr_image(image: Image.Image) -> Optional[str]:
    """Run OCR on a PIL image if Tesseract is available; return None otherwise."""
    if not is_tesseract_available():
        logger.warning("Tesseract binary not found on PATH; skipping OCR for scanned page")
        return None
    try:
        import pytesseract

        text = pytesseract.image_to_string(image)
        return text.strip() or None
    except Exception as exc:  # pragma: no cover - defensive runtime fallback
        logger.warning("OCR extraction failed: %s", exc)
        return None
