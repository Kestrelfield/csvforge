"""Type inference and value conversion for csvforge.

Inference is majority-based: a column gets the most specific type that at
least ``TYPE_THRESHOLD`` of its non-empty sampled values parse as. Anything
that does not reach the threshold becomes TEXT, and the values that disagreed
with the winning type are counted as *type anomalies* in the quality report.
"""

from __future__ import annotations

import re
from datetime import datetime

TYPE_THRESHOLD = 0.9

_INT_RE = re.compile(r"^[+-]?\d+$")
_INT_GROUPED_RE = re.compile(r"^[+-]?\d{1,3}(,\d{3})+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")
_FLOAT_GROUPED_RE = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")

_BOOL_VALUES = {"true": 1, "false": 0, "t": 1, "f": 0}

_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%b-%Y", "%b %d, %Y")
_DATETIME_FORMATS = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%m/%d/%Y %H:%M",
    "%Y-%m-%d %H:%M",
)

# Specificity order: the first type (in this order) reaching the threshold wins.
_CANDIDATES = ("BOOLEAN", "INTEGER", "REAL", "DATE", "DATETIME")


def _strip_currency(value: str) -> str:
    v = value.strip()
    if v.startswith("$") or v.startswith("€") or v.startswith("£"):
        v = v[1:].strip()
    if v.startswith("(") and v.endswith(")"):  # accounting-style negative
        v = "-" + v[1:-1].strip()
    return v


def is_integer(value: str) -> bool:
    v = _strip_currency(value)
    return bool(_INT_RE.match(v) or _INT_GROUPED_RE.match(v))


def is_real(value: str) -> bool:
    v = _strip_currency(value)
    if _INT_RE.match(v) or _INT_GROUPED_RE.match(v):
        return True
    return bool(_FLOAT_RE.match(v) or _FLOAT_GROUPED_RE.match(v))


def is_boolean(value: str) -> bool:
    return value.strip().lower() in _BOOL_VALUES


def _parses_with(value: str, formats) -> bool:
    v = value.strip()
    for fmt in formats:
        try:
            datetime.strptime(v, fmt)
            return True
        except ValueError:
            continue
    return False


def is_date(value: str) -> bool:
    return _parses_with(value, _DATE_FORMATS)


def is_datetime(value: str) -> bool:
    return _parses_with(value, _DATETIME_FORMATS)


_CHECKERS = {
    "BOOLEAN": is_boolean,
    "INTEGER": is_integer,
    "REAL": is_real,
    "DATE": is_date,
    "DATETIME": is_datetime,
}


def classify_value(value: str) -> str | None:
    """Return the most specific type a single non-empty value parses as."""
    for name in _CANDIDATES:
        if _CHECKERS[name](value):
            return name
    return "TEXT"


def infer_column_type(values) -> str:
    """Infer a SQLite column type from an iterable of raw string values.

    Each candidate type is scored independently (a value like ``100`` parses
    as both INTEGER and REAL), so integer-looking values inside a decimal
    column do not split the vote.
    """
    cleaned = []
    for raw in values:
        if raw is None:
            continue
        v = raw.strip()
        if v:
            cleaned.append(v)
    total = len(cleaned)
    if total == 0:
        return "TEXT"
    fractions = {
        name: sum(1 for v in cleaned if _CHECKERS[name](v)) / total
        for name in _CANDIDATES
    }
    for name in _CANDIDATES:
        if fractions[name] >= TYPE_THRESHOLD:
            # INTEGER values also parse as REAL; prefer INTEGER when both qualify.
            if name == "REAL" and fractions["INTEGER"] >= TYPE_THRESHOLD:
                return "INTEGER"
            return name
    return "TEXT"


def convert_value(raw, column_type: str):
    """Convert one raw CSV string to the Python value stored in SQLite.

    Returns None for empty values and for values that do not parse as the
    column type (callers count those as anomalies before calling this).
    Dates/datetimes are normalised to ISO strings; booleans to 0/1.
    """
    if raw is None:
        return None
    v = raw.strip()
    if v == "":
        return None
    try:
        if column_type == "INTEGER":
            return int(_strip_currency(v).replace(",", ""))
        if column_type == "REAL":
            return float(_strip_currency(v).replace(",", ""))
        if column_type == "BOOLEAN":
            return _BOOL_VALUES[v.lower()]
        if column_type == "DATE":
            for fmt in _DATE_FORMATS:
                try:
                    return datetime.strptime(v, fmt).date().isoformat()
                except ValueError:
                    continue
            return None
        if column_type == "DATETIME":
            for fmt in _DATETIME_FORMATS:
                try:
                    return datetime.strptime(v, fmt).isoformat(sep=" ")
                except ValueError:
                    continue
            return None
    except (ValueError, KeyError):
        return None
    return v


def value_matches(raw, column_type: str) -> bool:
    """True if a non-empty raw value parses as the given column type."""
    if raw is None or raw.strip() == "":
        return True
    if column_type == "TEXT":
        return True
    return convert_value(raw, column_type) is not None
