"""File upload validation, magic-byte inspection, checksums, and controlled storage."""

import hashlib
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.core.exceptions import PayloadTooLargeError, UnsupportedMediaError

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

EXTENSION_MIME_MAP = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".html": "text/html",
    ".htm": "text/html",
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@dataclass(frozen=True)
class ValidatedUpload:
    """Result of validating an uploaded file's bytes, type, and size."""

    safe_file_name: str
    extension: str
    mime_type: str
    size_bytes: int
    checksum: str


def sanitize_filename(raw_name: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    base = Path(raw_name or "document").name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or "document"


def _looks_like_text(sample: bytes) -> bool:
    """Verify bytes are valid text (not binary executable/archive) by checking null bytes and UTF-8."""
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        try:
            sample.decode("latin-1")
            # Reject high control-character ratio
            control_chars = sum(1 for b in sample if b < 32 and b not in (9, 10, 13))
            return (control_chars / max(len(sample), 1)) < 0.05
        except UnicodeDecodeError:
            return False


def verify_magic_bytes(extension: str, content: bytes) -> None:
    """Inspect file header bytes rather than trusting client filename or Content-Type."""
    if not content:
        raise UnsupportedMediaError("Uploaded file is empty")

    head = content[:4096]
    if extension == ".pdf":
        if not content[:1024].lstrip().startswith(b"%PDF-"):
            raise UnsupportedMediaError("File content does not match PDF signature")
    elif extension in (".docx", ".xlsx"):
        # OOXML files are ZIP containers starting with PK\x03\x04
        if not content.startswith(b"PK\x03\x04"):
            raise UnsupportedMediaError(f"File content does not match {extension} archive signature")
    elif extension in (".txt", ".md", ".csv", ".html", ".htm"):
        if not _looks_like_text(head):
            raise UnsupportedMediaError(f"File content does not appear to be valid {extension} text")


def validate_upload(
    file_name: str,
    content: bytes,
    settings: Settings,
) -> ValidatedUpload:
    """Validate extension, size limit, and magic bytes; compute SHA-256 checksum."""
    safe_name = sanitize_filename(file_name)
    ext = Path(safe_name).suffix.lower()

    if ext not in settings.allowed_extensions:
        raise UnsupportedMediaError(
            f"Unsupported file extension '{ext or 'none'}'. Allowed: {', '.join(settings.allowed_extensions)}"
        )

    size_bytes = len(content)
    if size_bytes > settings.max_upload_size_bytes:
        raise PayloadTooLargeError(
            f"File size ({size_bytes} bytes) exceeds limit of {settings.max_upload_size_mb} MB"
        )

    verify_magic_bytes(ext, content)

    checksum = hashlib.sha256(content).hexdigest()
    guessed_mime, _ = mimetypes.guess_type(safe_name)
    mime_type = EXTENSION_MIME_MAP.get(ext) or guessed_mime or "application/octet-stream"

    return ValidatedUpload(
        safe_file_name=safe_name,
        extension=ext,
        mime_type=mime_type,
        size_bytes=size_bytes,
        checksum=checksum,
    )


def save_upload_bytes(
    storage_dir: Path,
    owner_id: str,
    document_id: str,
    extension: str,
    content: bytes,
) -> Path:
    """Persist uploaded file to controlled owner-scoped local directory."""
    owner_dir = storage_dir / owner_id
    owner_dir.mkdir(parents=True, exist_ok=True)
    target = owner_dir / f"{document_id}{extension}"
    target.write_bytes(content)
    return target
