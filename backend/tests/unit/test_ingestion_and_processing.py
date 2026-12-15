"""Unit tests for file validation, loaders, text cleaning, and chunking."""

from pathlib import Path

import openpyxl
import pytest
from docx import Document as DocxDocument

from app.config import Settings
from app.core.exceptions import PayloadTooLargeError, UnsupportedMediaError
from app.ingestion.extraction import extract_document
from app.ingestion.loaders import ExtractedSegment
from app.ingestion.validation import validate_upload
from app.processing.chunker import build_chunks
from app.processing.cleaner import clean_segments


def test_validate_upload_rejects_unsupported_extension(tmp_path: Path):
    settings = Settings(storage_dir=tmp_path)
    with pytest.raises(UnsupportedMediaError):
        validate_upload("malware.exe", b"MZ\x90\x00", settings)


def test_validate_upload_rejects_spoofed_pdf_magic_bytes(tmp_path: Path):
    settings = Settings(storage_dir=tmp_path)
    with pytest.raises(UnsupportedMediaError):
        validate_upload("fake.pdf", b"This is not really a PDF", settings)


def test_validate_upload_rejects_oversized_file(tmp_path: Path):
    settings = Settings(storage_dir=tmp_path, max_upload_size_mb=1)
    oversized = b"A" * (1024 * 1024 + 10)
    with pytest.raises(PayloadTooLargeError):
        validate_upload("big.txt", oversized, settings)


def test_extract_markdown_docx_html_csv_xlsx(tmp_path: Path):
    # Markdown
    md_path = tmp_path / "notes.md"
    md_path.write_text("# Section One\nHello world content.\n# Section Two\nMore text.", encoding="utf-8")
    md_res = extract_document(md_path)
    assert len(md_res.segments) == 2
    assert md_res.segments[0].section == "Section One"

    # HTML
    html_path = tmp_path / "page.html"
    html_path.write_text(
        "<html><body><nav>Menu</nav><h1>Title</h1><p>Useful body text.</p><script>alert(1)</script></body></html>",
        encoding="utf-8",
    )
    html_res = extract_document(html_path)
    joined_html = " ".join(s.text for s in html_res.segments)
    assert "Useful body text." in joined_html
    assert "alert(1)" not in joined_html
    assert "Menu" not in joined_html

    # CSV
    csv_path = tmp_path / "data.csv"
    csv_path.write_text("name,role\nAlice,Engineer\nBob,Designer\n", encoding="utf-8")
    csv_res = extract_document(csv_path)
    assert "name: Alice" in csv_res.segments[0].text

    # XLSX
    xlsx_path = tmp_path / "sheet.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Budget"
    ws.append(["Department", "Limit"])
    ws.append(["Engineering", "50000"])
    wb.save(xlsx_path)
    xlsx_res = extract_document(xlsx_path)
    assert "Department: Engineering" in xlsx_res.segments[0].text

    # DOCX
    docx_path = tmp_path / "policy.docx"
    doc = DocxDocument()
    doc.add_heading("Leave Policy", level=1)
    doc.add_paragraph("Employees get 24 days of annual leave.")
    doc.save(docx_path)
    docx_res = extract_document(docx_path)
    assert "24 days" in docx_res.segments[0].text
    assert docx_res.segments[0].section == "Leave Policy"


def test_cleaner_strips_repeated_headers_and_footers():
    segments = [
        ExtractedSegment(text="ACME CONFIDENTIAL\nPage content one.\nFooter v1", page=1),
        ExtractedSegment(text="ACME CONFIDENTIAL\nPage content two.\nFooter v1", page=2),
        ExtractedSegment(text="ACME CONFIDENTIAL\nPage content three.\nFooter v1", page=3),
    ]
    cleaned = clean_segments(segments)
    assert len(cleaned) == 3
    for seg in cleaned:
        assert "ACME CONFIDENTIAL" not in seg.text
        assert "Footer v1" not in seg.text
        assert "Page content" in seg.text


def test_chunker_preserves_metadata_and_overlap():
    text = " ".join(f"sentence{i} has enough words to test splitting." for i in range(60))
    segments = [ExtractedSegment(text=text, page=4, section="Architecture")]
    chunks = build_chunks(
        segments=segments,
        document_id="doc_123",
        owner_id="usr_1",
        tenant_id="default",
        file_name="arch.pdf",
        chunk_size=300,
        chunk_overlap=60,
    )
    assert len(chunks) >= 3
    assert chunks[0].chunk_id == "doc_123_chunk_0001"
    assert chunks[0].page == 4
    assert chunks[0].section == "Architecture"
    assert chunks[0].owner_id == "usr_1"
