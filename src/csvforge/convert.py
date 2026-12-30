"""Streaming CSV -> SQLite conversion.

Two passes over the file, both streamed row by row:
1. a bounded sample (``sample_rows``) drives header cleanup + type inference;
2. the full file is converted in ``chunk_size`` batches with executemany,
   so memory stays flat regardless of input size.
"""

from __future__ import annotations

import re
import sqlite3

from . import detect, infer
from .report import ColumnStats, QualityReport

DEFAULT_SAMPLE_ROWS = 5000
DEFAULT_CHUNK_SIZE = 1000


def sanitize_table_name(name: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z_]", "_", name).strip("_")
    if not cleaned:
        cleaned = "data"
    if cleaned[0].isdigit():
        cleaned = "t_" + cleaned
    return cleaned


def default_table_name(csv_path) -> str:
    from pathlib import Path

    return sanitize_table_name(Path(csv_path).stem)


def clean_headers(raw_headers) -> list[str]:
    """Normalise header names: strip, fill blanks, de-duplicate with _2, _3…"""
    seen: dict[str, int] = {}
    headers: list[str] = []
    for idx, raw in enumerate(raw_headers):
        name = (raw or "").strip() or f"column_{idx + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        headers.append(name)
    return headers


def _normalise_row(row, width: int):
    """Return (row padded/merged to *width*, was_ragged)."""
    if len(row) == width:
        return row, False
    if len(row) < width:
        return list(row) + [None] * (width - len(row)), True
    # Too many fields: merge extras into the last column so nothing is lost.
    merged = list(row[: width - 1]) + [",".join(row[width - 1 :])]
    return merged, True


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _csv_rows_factory(csv_path, encoding, delimiter):
    """Return a factory producing a fresh CSV row iterator on each call."""

    def factory():
        fh, reader = detect.make_reader(csv_path, encoding, delimiter)
        try:
            yield from reader
        finally:
            fh.close()

    return factory


def convert(csv_path, db_path, table=None, sample_rows=DEFAULT_SAMPLE_ROWS,
            chunk_size=DEFAULT_CHUNK_SIZE, encoding=None, delimiter=None):
    """Convert *csv_path* into a table in the SQLite DB at *db_path*.

    Returns a QualityReport. Raises FileNotFoundError / ValueError on bad input.
    """
    encoding = encoding or detect.detect_encoding(csv_path)
    if delimiter is None:
        sample_text = detect.read_sample_text(csv_path, encoding)
        delimiter = detect.detect_delimiter(sample_text)
    factory = _csv_rows_factory(csv_path, encoding, delimiter)
    return _convert_core(
        factory, db_path,
        table if table else default_table_name(csv_path),
        sample_rows=sample_rows, chunk_size=chunk_size,
    )


def _convert_core(rows_factory, db_path, table, sample_rows=DEFAULT_SAMPLE_ROWS,
                  chunk_size=DEFAULT_CHUNK_SIZE):
    """Convert rows from *rows_factory* into a table in the DB at *db_path*.

    ``rows_factory()`` must return a fresh iterator of rows (lists of raw
    strings / None) whose first row is the header. It is called twice:
    once for the sampling pass, once for the streamed insert pass, so the
    source is never held in memory. Returns a QualityReport.
    """
    # ---- Pass 1: sample for headers + type inference -----------------------
    reader = rows_factory()
    try:
        raw_header = next(reader)
    except StopIteration:
        raise ValueError("input is empty (no header row)")
    headers = clean_headers(raw_header)
    width = len(headers)
    sample_values: list[list[str]] = [[] for _ in headers]
    sampled = 0
    for row in reader:
        if not row or all((v or "").strip() == "" for v in row):
            continue
        norm, _ = _normalise_row(row, width)
        for i, value in enumerate(norm):
            sample_values[i].append(value if value is not None else "")
        sampled += 1
        if sampled >= sample_rows:
            break
    _close = getattr(reader, "close", None)
    if _close is not None:
        _close()  # release the underlying file handle if we stopped early

    column_types = [infer.infer_column_type(vals) for vals in sample_values]
    table = sanitize_table_name(table)

    report = QualityReport(table=table)
    report.columns = [
        ColumnStats(name=h, column_type=t) for h, t in zip(headers, column_types)
    ]

    # ---- Pass 2: streamed conversion in chunks ------------------------------
    conn = sqlite3.connect(str(db_path))
    try:
        cols_sql = ", ".join(
            f"{_quote_ident(h)} {t}" for h, t in zip(headers, column_types)
        )
        conn.execute(f"CREATE TABLE IF NOT EXISTS {_quote_ident(table)} ({cols_sql})")
        placeholders = ", ".join("?" * width)
        insert_sql = f"INSERT INTO {_quote_ident(table)} VALUES ({placeholders})"

        reader = rows_factory()
        next(reader, None)  # skip header
        batch: list[tuple] = []
        for row in reader:
            if not row or all((v or "").strip() == "" for v in row):
                continue
            report.source_rows += 1
            norm, ragged = _normalise_row(row, width)
            if ragged:
                report.ragged_rows += 1
            report.observe_row(norm)
            parsed_row = []
            for i, raw in enumerate(norm):
                matches = infer.value_matches(raw, column_types[i])
                parsed = infer.convert_value(raw, column_types[i])
                report.columns[i].observe(raw, parsed, matches)
                parsed_row.append(parsed)
            batch.append(tuple(parsed_row))
            if len(batch) >= chunk_size:
                conn.executemany(insert_sql, batch)
                report.inserted_rows += len(batch)
                batch.clear()
        if batch:
            conn.executemany(insert_sql, batch)
            report.inserted_rows += len(batch)
        conn.commit()
    finally:
        conn.close()
    return report
