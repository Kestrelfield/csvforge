"""csvforge Pro — fuzzy (near-)duplicate detection.

The free tier counts *exact* duplicate rows. Pro finds the ones that
differ by a typo, a trailing space, a case change, a swapped word, or a
small numeric drift — the duplicates that actually survive in client
spreadsheets.

Method (stdlib only): each row is normalised (lowercase, punctuation
stripped, whitespace collapsed, numbers canonicalised), then pairs are
scored with a blend of ``difflib.SequenceMatcher`` ratio on the joined
row string and Jaccard similarity on the token set. Pairs scoring at or
above the threshold are reported.

Scaling: below ``_ALL_PAIRS_LIMIT`` rows every pair is compared. Above
it, rows are *blocked* by their first normalised token (plus a catch-all
block for empty rows) and only compared within a block — this can miss
pairs whose first token is itself the typo, which is documented in the
README rather than hidden.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from difflib import SequenceMatcher

from .convert import _quote_ident
from .license import require_pro

FEATURE = "Fuzzy-duplicate detection"
_ALL_PAIRS_LIMIT = 800
_TOKEN_RE = re.compile(r"[^\w]+", re.UNICODE)


@dataclass
class FuzzyMatch:
    rowid_a: int
    rowid_b: int
    score: float
    exact: bool
    values_a: tuple
    values_b: tuple


def _normalise_value(value) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = _TOKEN_RE.sub(" ", text)
    return " ".join(text.split())


def _canonical_number(token: str) -> str:
    try:
        num = float(token)
    except ValueError:
        return token
    return str(int(num)) if num.is_integer() else repr(num)


def _signature(values) -> tuple[str, frozenset]:
    tokens: list[str] = []
    for value in values:
        for tok in _normalise_value(value).split():
            tokens.append(_canonical_number(tok))
    return " ".join(tokens), frozenset(tokens)


def _similarity(sig_a, sig_b) -> float:
    text_a, tokens_a = sig_a
    text_b, tokens_b = sig_b
    if text_a == text_b:
        return 1.0
    ratio = SequenceMatcher(None, text_a, text_b).ratio()
    union = tokens_a | tokens_b
    jaccard = (len(tokens_a & tokens_b) / len(union)) if union else 1.0
    return 0.5 * ratio + 0.5 * jaccard


def find_fuzzy_duplicates(db_path, table, threshold: float = 0.85,
                            max_rows: int = 20000) -> list[FuzzyMatch]:
    """Find near-duplicate rows in *table* of the SQLite DB at *db_path*.

    Returns matches sorted by score descending. Raises ValueError if the
    table holds more than *max_rows* rows (guard against accidental
    quadratic scans of huge tables — dedupe a sample or a filtered
    extract instead). Pro-gated.
    """
    require_pro(FEATURE)
    if not 0.0 < threshold <= 1.0:
        raise ValueError("threshold must be in (0, 1]")

    conn = sqlite3.connect(str(db_path))
    try:
        cursor = conn.execute(f"SELECT rowid, * FROM {_quote_ident(table)} ORDER BY rowid")
        rows = cursor.fetchall()
    finally:
        conn.close()
    if len(rows) > max_rows:
        raise ValueError(
            f"table '{table}' has {len(rows)} rows; fuzzy detection is capped "
            f"at {max_rows}. Extract a subset first."
        )

    entries = [
        (row[0], tuple(row[1:]), _signature(row[1:])) for row in rows
    ]

    if len(entries) <= _ALL_PAIRS_LIMIT:
        blocks: dict[str, list] = {"": entries}
    else:
        blocks = {}
        for entry in entries:
            tokens = entry[2][0].split()
            key = tokens[0] if tokens else ""
            blocks.setdefault(key, []).append(entry)

    matches: list[FuzzyMatch] = []
    for block in blocks.values():
        for i in range(len(block)):
            for j in range(i + 1, len(block)):
                a, b = block[i], block[j]
                score = _similarity(a[2], b[2])
                if score >= threshold:
                    matches.append(
                        FuzzyMatch(
                            rowid_a=a[0], rowid_b=b[0],
                            score=round(score, 4), exact=score >= 0.999,
                            values_a=a[1], values_b=b[1],
                        )
                    )
    matches.sort(key=lambda m: (-m.score, m.rowid_a, m.rowid_b))
    return matches


def format_matches(matches, table: str, limit: int = 50) -> str:
    lines = [f"Fuzzy duplicates in '{table}': {len(matches)} pair(s)"]
    for m in matches[:limit]:
        kind = "exact" if m.exact else "near "
        lines.append(
            f"  [{kind} {m.score:.2f}] rows {m.rowid_a} <-> {m.rowid_b}"
        )
        lines.append(f"      A: {m.values_a}")
        lines.append(f"      B: {m.values_b}")
    if len(matches) > limit:
        lines.append(f"  … and {len(matches) - limit} more (raise the threshold to narrow)")
    return "\n".join(lines)
