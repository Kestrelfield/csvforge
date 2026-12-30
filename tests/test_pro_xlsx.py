"""Pro: multi-sheet Excel (.xlsx) import."""

import sqlite3

import pytest

pytest.importorskip("openpyxl")
from openpyxl import Workbook  # noqa: E402

from csvforge.license import ProRequiredError  # noqa: E402
from csvforge.xlsx_import import convert_xlsx, list_sheets  # noqa: E402


def _make_workbook(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Customers"
    ws.append(["id", "name", "total_spent", "signup"])
    ws.append([1, "Alice", 19.99, "2024-01-15"])
    ws.append([2, "Bob", 250, "2024-02-20"])
    ws.append([3, "Carol", 7.5, "2024-03-05"])
    ws2 = wb.create_sheet("Inventory")
    ws2.append(["sku", "qty"])
    ws2.append(["A-1", 10])
    ws2.append(["B-2", 0])
    wb.create_sheet("Empty")
    wb.save(path)
    return path


def _tables(db):
    conn = sqlite3.connect(str(db))
    try:
        return {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


def test_list_sheets(tmp_path):
    xlsx = _make_workbook(tmp_path / "book.xlsx")
    assert list_sheets(xlsx) == ["Customers", "Inventory", "Empty"]


def test_multi_sheet_import_creates_typed_tables(pro_license, tmp_path):
    xlsx = _make_workbook(tmp_path / "book.xlsx")
    db = tmp_path / "out.db"
    reports = convert_xlsx(xlsx, db)
    assert {r.table for r in reports} == {"book_Customers", "book_Inventory"}
    assert _tables(db) == {"book_Customers", "book_Inventory"}
    conn = sqlite3.connect(str(db))
    try:
        rows = conn.execute(
            "SELECT id, name, total_spent FROM book_Customers ORDER BY id"
        ).fetchall()
        assert rows[0] == (1, "Alice", 19.99)
        assert rows[1] == (2, "Bob", 250.0)
        types = {r[1]: r[2] for r in conn.execute("PRAGMA table_info(book_Customers)")}
        assert types["id"] == "INTEGER"
        assert types["total_spent"] == "REAL"
    finally:
        conn.close()


def test_sheet_selection(pro_license, tmp_path):
    xlsx = _make_workbook(tmp_path / "book.xlsx")
    db = tmp_path / "out.db"
    reports = convert_xlsx(xlsx, db, sheets=["Inventory"])
    assert [r.table for r in reports] == ["book_Inventory"]


def test_unknown_sheet_raises(pro_license, tmp_path):
    xlsx = _make_workbook(tmp_path / "book.xlsx")
    with pytest.raises(ValueError, match="not in workbook"):
        convert_xlsx(xlsx, tmp_path / "out.db", sheets=["Nope"])


def test_xlsx_requires_license(no_license, tmp_path):
    xlsx = _make_workbook(tmp_path / "book.xlsx")
    with pytest.raises(ProRequiredError):
        convert_xlsx(xlsx, tmp_path / "out.db")


def test_xlsx_missing_file(pro_license, tmp_path):
    with pytest.raises(FileNotFoundError):
        convert_xlsx(tmp_path / "nope.xlsx", tmp_path / "out.db")
