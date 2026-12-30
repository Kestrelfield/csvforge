import sqlite3
from pathlib import Path

from csvforge.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_cli_end_to_end(tmp_path, capsys):
    db = tmp_path / "cli.db"
    rc = main([str(FIXTURES / "clean.csv"), str(db)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "data-quality report" in out
    assert "Done: 4 rows" in out
    conn = sqlite3.connect(str(db))
    try:
        assert conn.execute("SELECT COUNT(*) FROM clean").fetchone() == (4,)
    finally:
        conn.close()


def test_cli_no_report_flag(tmp_path, capsys):
    db = tmp_path / "cli.db"
    rc = main([str(FIXTURES / "clean.csv"), str(db), "--no-report"])
    assert rc == 0
    assert "data-quality report" not in capsys.readouterr().out


def test_cli_missing_file(capsys):
    rc = main(["/nonexistent/nope.csv", "/tmp/should_not_exist.db"])
    assert rc == 2
    assert "not found" in capsys.readouterr().err


def test_cli_delimiter_override(tmp_path):
    db = tmp_path / "cli.db"
    rc = main([str(FIXTURES / "messy_semicolon_latin1.csv"), str(db),
               "--delimiter", ";", "--encoding", "latin-1"])
    assert rc == 0
