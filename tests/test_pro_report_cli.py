"""Pro: HTML report export + CLI gating of Pro features."""

from pathlib import Path

import pytest

from csvforge.cli import EXIT_PRO_REQUIRED, main
from csvforge.convert import convert
from csvforge.htmlreport import render_html, write_html_report
from csvforge.license import ProRequiredError

FIXTURES = Path(__file__).parent / "fixtures"


def test_render_html_contains_summary_and_columns(pro_license, tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "duplicates.csv", db)
    html = render_html(report, source_name="duplicates.csv")
    assert "<!DOCTYPE html>" in html
    assert "duplicates" in html
    assert "rows inserted" in html
    for col in report.columns:
        assert col.name in html


def test_render_html_escapes_values(pro_license, tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "clean.csv", db)
    html = render_html(report, source_name="evil<script>.csv")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_write_html_report_roundtrip(pro_license, tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "clean.csv", db)
    out = write_html_report(report, tmp_path / "report.html")
    assert out.is_file()
    assert "Data-quality report" in out.read_text(encoding="utf-8")


def test_html_report_requires_license(no_license, tmp_path):
    db = tmp_path / "out.db"
    report = convert(FIXTURES / "clean.csv", db)
    with pytest.raises(ProRequiredError):
        render_html(report)


def test_cli_fuzzy_blocked_without_license(no_license, tmp_path):
    db = tmp_path / "out.db"
    rc = main([str(FIXTURES / "duplicates.csv"), str(db), "--fuzzy"])
    assert rc == EXIT_PRO_REQUIRED


def test_cli_fuzzy_with_license(pro_license, tmp_path, capsys):
    db = tmp_path / "out.db"
    rc = main([str(FIXTURES / "duplicates.csv"), str(db), "--fuzzy"])
    assert rc == 0
    assert "Fuzzy duplicates" in capsys.readouterr().out


def test_cli_report_html_with_license(pro_license, tmp_path):
    db = tmp_path / "out.db"
    html_path = tmp_path / "r.html"
    rc = main([str(FIXTURES / "clean.csv"), str(db),
               "--report-html", str(html_path)])
    assert rc == 0
    assert html_path.is_file()


def test_cli_xlsx_blocked_without_license(no_license, tmp_path):
    pytest.importorskip("openpyxl")
    from openpyxl import Workbook

    xlsx = tmp_path / "book.xlsx"
    wb = Workbook()
    wb.active.append(["a"])
    wb.active.append([1])
    wb.save(xlsx)
    rc = main([str(xlsx), str(tmp_path / "out.db")])
    assert rc == EXIT_PRO_REQUIRED


def test_cli_activate_and_status(no_license, capsys):
    from csvforge.license import generate_key

    key = generate_key("buyer@example.com")
    # --activate writes via the (patched) license_file_path in the fixture
    rc = main(["--activate", key])
    assert rc == 0
    rc = main(["--license-status"])
    assert rc == 0
    assert "buyer@example.com" in capsys.readouterr().out


def test_cli_activate_rejects_bad_key(no_license):
    assert main(["--activate", "CFPRO-AAAA-BBBB"]) == 2
