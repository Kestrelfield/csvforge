"""Pro: fuzzy-duplicate detection."""

import sqlite3

import pytest

from csvforge.convert import convert
from csvforge.fuzzy import find_fuzzy_duplicates
from csvforge.license import ProRequiredError


def _db_with_rows(tmp_path, rows, header="name,email,amount"):
    csv_path = tmp_path / "data.csv"
    lines = [header] + [",".join(str(v) for v in row) for row in rows]
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    db = tmp_path / "out.db"
    convert(csv_path, db, table="data")
    return db


def test_finds_typo_near_duplicate(pro_license, tmp_path):
    db = _db_with_rows(tmp_path, [
        ("Alice Smith", "alice@example.com", 100),
        ("Alice Smyth", "alice@example.com", 100),   # typo in name
        ("Bob Jones", "bob@example.com", 250),
        ("Carol White", "carol@example.com", 75),
    ])
    matches = find_fuzzy_duplicates(db, "data", threshold=0.8)
    pairs = {(m.values_a[0], m.values_b[0]) for m in matches}
    assert ("Alice Smith", "Alice Smyth") in pairs
    assert all(m.score >= 0.8 for m in matches)


def test_dissimilar_rows_not_matched(pro_license, tmp_path):
    db = _db_with_rows(tmp_path, [
        ("Alice Smith", "alice@example.com", 100),
        ("Zebediah Brown", "zeb@sample.org", 9999),
        ("Maria Garcia", "maria@test.net", 12),
    ])
    assert find_fuzzy_duplicates(db, "data", threshold=0.85) == []


def test_exact_duplicates_flagged_exact(pro_license, tmp_path):
    db = _db_with_rows(tmp_path, [
        ("Alice Smith", "alice@example.com", 100),
        ("Alice Smith", "alice@example.com", 100),
        ("Bob Jones", "bob@example.com", 250),
    ])
    matches = find_fuzzy_duplicates(db, "data", threshold=0.85)
    assert len(matches) == 1
    assert matches[0].exact is True
    assert matches[0].score == 1.0


def test_case_and_whitespace_variants_match(pro_license, tmp_path):
    db = _db_with_rows(tmp_path, [
        ("ALICE SMITH", "Alice@Example.com", 100),
        ("alice smith", "alice@example.com", 100),
    ])
    matches = find_fuzzy_duplicates(db, "data", threshold=0.9)
    assert len(matches) == 1
    assert matches[0].exact is True  # identical after normalisation


def test_threshold_validation(pro_license, tmp_path):
    db = _db_with_rows(tmp_path, [("A B", "a@x.io", 1)])
    with pytest.raises(ValueError):
        find_fuzzy_duplicates(db, "data", threshold=1.5)


def test_fuzzy_requires_license(no_license, tmp_path):
    db = _db_with_rows(tmp_path, [("A B", "a@x.io", 1)])
    with pytest.raises(ProRequiredError):
        find_fuzzy_duplicates(db, "data")


def test_row_cap_enforced(pro_license, tmp_path):
    db = _db_with_rows(tmp_path, [("A B", "a@x.io", 1), ("C D", "c@x.io", 2)])
    with pytest.raises(ValueError, match="capped"):
        find_fuzzy_duplicates(db, "data", max_rows=1)


def test_matches_sorted_by_score(pro_license, tmp_path):
    db = _db_with_rows(tmp_path, [
        ("Alice Smith", "alice@example.com", 100),
        ("Alice Smith", "alice@example.com", 100),
        ("Alice Smyth", "alice@example.com", 100),
        ("Bob Jones", "bob@example.com", 250),
    ])
    matches = find_fuzzy_duplicates(db, "data", threshold=0.8)
    scores = [m.score for m in matches]
    assert scores == sorted(scores, reverse=True)
    assert matches[0].exact is True
    conn = sqlite3.connect(str(db))
    conn.close()
