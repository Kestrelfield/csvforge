"""Messy-file detection: encoding and delimiter sniffing from a byte sample."""

from __future__ import annotations

import csv
import io

_SAMPLE_BYTES = 65536
_CANDIDATE_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
_DELIMITERS = ",;\t|"


def detect_encoding(path, sample_bytes: int = _SAMPLE_BYTES) -> str:
    """Return the first candidate encoding that decodes a sample cleanly.

    utf-8-sig also strips a UTF-8 BOM when present. latin-1 decodes any byte
    sequence, so it is the guaranteed fallback.
    """
    with open(path, "rb") as fh:
        raw = fh.read(sample_bytes)
    if not raw:
        return "utf-8-sig"
    for encoding in _CANDIDATE_ENCODINGS:
        try:
            raw.decode(encoding)
            return encoding
        except (UnicodeDecodeError, LookupError):
            continue
    return "latin-1"


def detect_delimiter(sample_text: str) -> str:
    """Sniff the delimiter; fall back to comma when sniffing fails."""
    try:
        dialect = csv.Sniffer().sniff(sample_text, delimiters=_DELIMITERS)
        return dialect.delimiter
    except csv.Error:
        pass
    # Fallback heuristic: whichever candidate appears most on the first line.
    first_line = sample_text.splitlines()[0] if sample_text.splitlines() else ""
    counts = {d: first_line.count(d) for d in _DELIMITERS}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def read_sample_text(path, encoding: str, sample_bytes: int = _SAMPLE_BYTES) -> str:
    with open(path, "rb") as fh:
        raw = fh.read(sample_bytes)
    return raw.decode(encoding, errors="replace")


def make_reader(path, encoding: str, delimiter: str):
    """Open *path* as a text stream and return (file_handle, csv.reader)."""
    fh = io.open(path, "r", encoding=encoding, newline="")
    return fh, csv.reader(fh, delimiter=delimiter)
