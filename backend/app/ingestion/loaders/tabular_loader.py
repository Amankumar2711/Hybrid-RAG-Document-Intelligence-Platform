"""Tabular CSV and XLSX loaders converting rows into searchable text."""

import csv
from pathlib import Path
from typing import List, Tuple

import openpyxl

from app.ingestion.loaders import ExtractedSegment

ROWS_PER_SEGMENT = 25


def _rows_to_segments(
    headers: List[str],
    rows: List[List[str]],
    sheet_name: str,
) -> List[ExtractedSegment]:
    segments: List[ExtractedSegment] = []
    if not rows:
        return segments

    clean_headers = [h or f"col_{i+1}" for i, h in enumerate(headers)]
    for start in range(0, len(rows), ROWS_PER_SEGMENT):
        batch = rows[start : start + ROWS_PER_SEGMENT]
        lines: List[str] = []
        for row_idx, row in enumerate(batch, start=start + 1):
            pairs = [
                f"{clean_headers[i] if i < len(clean_headers) else f'col_{i+1}'}: {val}"
                for i, val in enumerate(row)
                if val
            ]
            if pairs:
                lines.append(f"Row {row_idx} | " + " | ".join(pairs))
        if lines:
            segments.append(
                ExtractedSegment(
                    text="\n".join(lines),
                    page=None,
                    section=f"{sheet_name} (rows {start+1}-{start+len(batch)})",
                )
            )
    return segments


def load_csv(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    """Load CSV rows into grouped searchable segments."""
    raw = file_path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")

    reader = csv.reader(text.splitlines())
    all_rows = [[cell.strip() for cell in row] for row in reader if any(c.strip() for c in row)]
    if not all_rows:
        return [], 0

    headers = all_rows[0]
    data_rows = all_rows[1:] if len(all_rows) > 1 else [all_rows[0]]
    segments = _rows_to_segments(headers, data_rows, sheet_name="CSV")
    return segments, max(len(segments), 1) if segments else 0


def load_xlsx(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    """Load XLSX sheets into grouped searchable segments."""
    wb = openpyxl.load_workbook(str(file_path), read_only=True, data_only=True)
    segments: List[ExtractedSegment] = []
    try:
        for sheet in wb.worksheets:
            raw_rows = []
            for row in sheet.iter_rows(values_only=True):
                cells = [str(v).strip() if v is not None else "" for v in row]
                if any(cells):
                    raw_rows.append(cells)
            if not raw_rows:
                continue
            headers = raw_rows[0]
            data_rows = raw_rows[1:] if len(raw_rows) > 1 else [raw_rows[0]]
            segments.extend(_rows_to_segments(headers, data_rows, sheet_name=sheet.title))
    finally:
        wb.close()

    return segments, max(len(segments), 1) if segments else 0
