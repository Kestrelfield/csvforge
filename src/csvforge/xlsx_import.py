"""csvforge Pro — multi-sheet Excel (.xlsx) import.

Every worksheet becomes one SQLite table named ``<file_stem>_<sheet>``
(both sanitised), converted with the same type inference and quality
report as CSV input. Cell values are normalised to raw strings first, so
the whole messy-CSV pipeline (inference, anomalies, duplicate counting)
applies unchanged.

Dependency note: this module is the one place csvforge Pro needs a
third-party package — ``openpyxl`` (declared as the ``pro`` extra in
pyproject.toml). The .xlsx format is a zipped XML bundle; parsing it
correctly with the stdlib alone is not realistic. openpyxl is pure
Python, actively maintained, and used in read-only streaming mode here,
so memory stays flat on large workbooks.
"""

from __future__ import annotations

import datetime as _dt
from pathlib import Path

from .convert import _convert_core, sanitize_table_name
from .license import require_pro

FEATURE = "Excel (.xlsx) import"


def _cell_to_str(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):  # before int: bool is an int subclass
        return "true" if value else "false"
    if isinstance(value, _dt.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (_dt.date, _dt.time)):
        return value.isoformat()
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return str(value)


def _sheet_rows_factory(xlsx_path, sheet_name):
    from openpyxl import load_workbook

    def factory():
        wb = load_workbook(str(xlsx_path), read_only=True, data_only=True)
        try:
            ws = wb[sheet_name]
            for row in ws.iter_rows(values_only=True):
                yield [_cell_to_str(v) for v in row]
        finally:
            wb.close()

    return factory


def list_sheets(xlsx_path) -> list[str]:
    """Return worksheet names without converting anything."""
    from openpyxl import load_workbook

    wb = load_workbook(str(xlsx_path), read_only=True, data_only=True)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def convert_xlsx(xlsx_path, db_path, sheets=None, sample_rows=5000,
                 chunk_size=1000):
    """Convert an .xlsx workbook into tables in the DB at *db_path*.

    *sheets*: iterable of worksheet names to import (default: all).
    Returns a list of QualityReport, one per imported sheet. Empty sheets
    are skipped. Raises ValueError if no importable sheet is found.
    Pro-gated: raises ProRequiredError without a valid license.
    """
    require_pro(FEATURE)
    try:
        from openpyxl import load_workbook  # noqa: F401  (presence check)
    except ImportError as exc:
        raise RuntimeError(
            "openpyxl is required for Excel import: pip install 'csvforge[pro]'"
        ) from exc

    if not Path(xlsx_path).is_file():
        raise FileNotFoundError(f"input file not found: {xlsx_path}")

    available = list_sheets(xlsx_path)
    wanted = list(sheets) if sheets else available
    unknown = [s for s in wanted if s not in available]
    if unknown:
        raise ValueError(
            f"sheet(s) not in workbook: {', '.join(unknown)} "
            f"(available: {', '.join(available)})"
        )

    stem = sanitize_table_name(Path(xlsx_path).stem)
    reports = []
    for sheet in wanted:
        factory = _sheet_rows_factory(xlsx_path, sheet)
        probe = factory()
        try:
            first = next(probe, None)
        finally:
            close = getattr(probe, "close", None)
            if close is not None:
                close()
        if first is None or all((v or "").strip() == "" for v in first):
            continue  # empty sheet — nothing to import
        table = sanitize_table_name(f"{stem}_{sheet}")
        reports.append(
            _convert_core(factory, db_path, table,
                          sample_rows=sample_rows, chunk_size=chunk_size)
        )
    if not reports:
        raise ValueError("workbook contains no importable (non-empty) sheets")
    return reports
