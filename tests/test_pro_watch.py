"""Pro: watch-folder auto-import."""

import sqlite3

import pytest

from csvforge.license import ProRequiredError
from csvforge.watch import scan_once, watch_folder


def _write_csv(folder, name, rows):
    path = folder / name
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def _count(db, table):
    conn = sqlite3.connect(str(db))
    try:
        return conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    finally:
        conn.close()


def test_scan_once_imports_new_csv(pro_license, tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    _write_csv(folder, "sales.csv", ["id,amount", "1,10", "2,20"])
    db = tmp_path / "watch.db"
    events = scan_once(folder, db)
    assert len(events) == 1
    assert events[0].action == "imported"
    assert events[0].tables == ["sales"]
    assert _count(db, "sales") == 2


def test_second_scan_skips_unchanged(pro_license, tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    _write_csv(folder, "sales.csv", ["id,amount", "1,10"])
    db = tmp_path / "watch.db"
    scan_once(folder, db)
    events = scan_once(folder, db)
    assert events[0].action == "skipped"
    assert events[0].note == "unchanged"


def test_changed_file_is_reimported(pro_license, tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    path = _write_csv(folder, "sales.csv", ["id,amount", "1,10"])
    db = tmp_path / "watch.db"
    scan_once(folder, db)
    _write_csv(folder, "sales.csv", ["id,amount", "1,10", "2,20", "3,30"])
    events = scan_once(folder, db)
    assert events[0].action == "reimported"
    assert _count(db, "sales") == 3  # rebuilt, not appended


def test_ignores_non_spreadsheet_files(pro_license, tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    (folder / "notes.txt").write_text("hello", encoding="utf-8")
    _write_csv(folder, "sales.csv", ["id,amount", "1,10"])
    events = scan_once(folder, tmp_path / "watch.db")
    assert [e.file for e in events] == ["sales.csv"]


def test_watch_requires_license(no_license, tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    with pytest.raises(ProRequiredError):
        scan_once(folder, tmp_path / "watch.db")


def test_watch_missing_folder(pro_license, tmp_path):
    with pytest.raises(FileNotFoundError):
        scan_once(tmp_path / "nope", tmp_path / "watch.db")


def test_watch_folder_once_flag_matches_scan(pro_license, tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    _write_csv(folder, "sales.csv", ["id,amount", "1,10"])
    db = tmp_path / "watch.db"
    events = watch_folder(folder, db, once=True)
    assert events[0].action == "imported"


def test_watch_folder_stability_two_polls(pro_license, tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    _write_csv(folder, "sales.csv", ["id,amount", "1,10", "2,20"])
    db = tmp_path / "watch.db"
    # Poll 1: first sighting (pending). Poll 2: stable -> import. Poll 3: done.
    events = watch_folder(folder, db, interval=0.01, max_polls=3)
    assert [e.action for e in events] == ["imported"]
    assert _count(db, "sales") == 2
