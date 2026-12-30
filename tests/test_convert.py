import sqlite3
from pathlib import Path

import pytest

from csvforge.convert import clean_headers, convert

FIXTURES = Path(__file__).parent / "fixtures"


def _query(db, sql):
    conn = sqlite3.connect(str(db))
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def test_clean_csv_types_and_values(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "clean.csv", db)
    assert report.inserted_rows == 4
    assert report.duplicate_rows == 0
    types = {c.name: c.column_type for c in report.columns}
    assert types["id"] == "INTEGER"
    assert types["price"] == "REAL"
    assert types["active"] == "BOOLEAN"
    assert types["signup_date"] == "DATE"
    rows = _query(db, "SELECT id, price, active, typeof(price) FROM clean ORDER BY id")
    assert rows[0] == (1, 19.99, 1, "real")
    assert rows[2][1] == 100.0
    # empty last_login for Dan -> NULL, counted in report
    ll = {c.name: c for c in report.columns}["last_login"]
    assert ll.nulls == 1


def test_semicolon_latin1(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "messy_semicolon_latin1.csv", db)
    assert report.inserted_rows == 3
    rows = _query(db, "SELECT name, city, score FROM messy_semicolon_latin1 ORDER BY id")
    assert rows[0] == ("José", "Malmö", 88)
    assert rows[1][0] == "Renée"


def test_ragged_rows(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "ragged.csv", db)
    assert report.inserted_rows == 4
    assert report.ragged_rows == 2
    rows = _query(db, "SELECT id, note FROM ragged ORDER BY id")
    assert rows[1] == (2, None)                 # short row padded with NULL
    assert rows[2] == (3, "has,extra,fields")    # extras merged into last column


def test_duplicate_rows_counted_but_kept(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "duplicates.csv", db)
    assert report.inserted_rows == 5
    assert report.duplicate_rows == 2


def test_mixed_type_anomalies(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "mixed_types.csv", db)
    amount = {c.name: c for c in report.columns}["amount"]
    assert amount.column_type == "REAL"
    assert amount.anomalies == 2
    assert amount.nulls == 2
    rows = _query(db, "SELECT amount FROM mixed_types WHERE id IN (21, 22)")
    assert rows == [(None,), (None,)]


def test_duplicate_and_blank_headers(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "tabs_dup_headers.csv", db)
    names = [c.name for c in report.columns]
    assert names == ["id", "name", "name_2", "column_4"]
    assert report.inserted_rows == 2


def test_bom_file(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "bom.csv", db)
    assert [c.name for c in report.columns] == ["id", "value"]
    assert report.inserted_rows == 2


def test_clean_headers_unit():
    assert clean_headers([" a ", "", "a", "b"]) == ["a", "column_2", "a_2", "b"]


def test_empty_file_raises(tmp_path):
    empty = tmp_path / "empty.csv"
    empty.write_text("")
    with pytest.raises(ValueError):
        convert(empty, tmp_path / "out.db")


def test_custom_table_name(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "clean.csv", db, table="my table!")
    assert report.table == "my_table"
    assert _query(db, "SELECT COUNT(*) FROM my_table") == [(4,)]


def test_large_file_streaming(tmp_path):
    big = tmp_path / "big.csv"
    n = 20000
    with big.open("w") as fh:
        fh.write("id,val,grp\n")
        for i in range(n):
            fh.write(f"{i},{i * 1.5},g{i % 7}\n")
    db = tmp_path / "big.db"
    report = convert(big, db, chunk_size=500)
    assert report.inserted_rows == n
    assert _query(db, "SELECT COUNT(*), SUM(id) FROM big") == [(n, n * (n - 1) // 2)]


def test_report_format_smoke(tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "mixed_types.csv", db)
    text = report.format()
    assert "data-quality report" in text
    assert "amount" in text and "anomalies" in text
