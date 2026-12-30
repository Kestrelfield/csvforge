"""csvforge Pro — exportable HTML data-quality reports.

Renders a QualityReport (plus optional fuzzy-duplicate matches) as a
single self-contained HTML file: inline CSS, no external assets, no
JavaScript — safe to email to a client or archive with a project.

PDF note: there is no PDF output. The free/local tool chains that do
this well (weasyprint, wkhtmltopdf, headless Chromium, pandoc+LaTeX)
are not part of csvforge's dependency footprint, and adding one would
break the "installs anywhere pip does" property the free tier relies
on. The HTML report is print-styled (``@media print`` rules below), so
"Print → Save as PDF" in any browser produces a clean PDF with zero
extra tooling. That is the documented, honest path.
"""

from __future__ import annotations

import datetime as _dt
import html
from pathlib import Path

from .license import require_pro

FEATURE = "HTML quality reports"

_CSS = """
body { font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
       margin: 2rem auto; max-width: 880px; padding: 0 1rem; color: #1a1a1a; }
h1 { font-size: 1.4rem; margin-bottom: 0.2rem; }
.meta { color: #666; font-size: 0.85rem; margin-bottom: 1.5rem; }
.cards { display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.5rem; }
.card { border: 1px solid #ddd; border-radius: 8px; padding: 0.8rem 1.2rem; min-width: 120px; }
.card .num { font-size: 1.5rem; font-weight: 700; }
.card .lbl { color: #666; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em; }
table { border-collapse: collapse; width: 100%; margin-bottom: 1.5rem; }
th, td { border-bottom: 1px solid #e3e3e3; padding: 0.4rem 0.6rem; text-align: left; font-size: 0.9rem; }
th { background: #f6f6f6; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.warn { color: #b45309; font-weight: 600; }
section { margin-bottom: 2rem; }
footer { color: #888; font-size: 0.8rem; border-top: 1px solid #eee; padding-top: 0.8rem; }
@media print { body { margin: 0; max-width: none; } .card { border-color: #999; } }
"""


def render_html(report, fuzzy_matches=None, source_name: str | None = None) -> str:
    """Render *report* as a standalone HTML document. Pro-gated."""
    require_pro(FEATURE)
    esc = html.escape
    total = report.inserted_rows if report.inserted_rows else 1
    generated = _dt.datetime.now().isoformat(timespec="seconds")

    cards = "".join(
        f'<div class="card"><div class="num">{value}</div>'
        f'<div class="lbl">{label}</div></div>'
        for value, label in (
            (report.source_rows, "rows read"),
            (report.inserted_rows, "rows inserted"),
            (report.duplicate_rows, "exact duplicates"),
            (report.ragged_rows, "ragged rows"),
        )
    )

    col_rows = []
    for col in report.columns:
        null_pct = 100.0 * col.nulls / total
        distinct = f"{col.distinct}+" if col.distinct_capped else str(col.distinct)
        anomaly = (
            f'<span class="warn">{col.anomalies}</span>' if col.anomalies else "0"
        )
        col_rows.append(
            f"<tr><td>{esc(col.name)}</td><td>{esc(col.column_type)}</td>"
            f'<td class="num">{col.nulls}</td>'
            f'<td class="num">{null_pct:.1f}%</td>'
            f'<td class="num">{distinct}</td>'
            f'<td class="num">{anomaly}</td></tr>'
        )

    parts = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        f"<title>csvforge data-quality report — {esc(report.table)}</title>",
        f"<style>{_CSS}</style></head><body>",
        f"<h1>Data-quality report — table &lsquo;{esc(report.table)}&rsquo;</h1>",
        f'<div class="meta">Generated {esc(generated)}'
        + (f" · Source: {esc(source_name)}" if source_name else "")
        + " · Produced by csvforge Pro</div>",
        f'<div class="cards">{cards}</div>',
        "<section><h2>Columns</h2><table>",
        "<tr><th>column</th><th>type</th><th class=\"num\">nulls</th>"
        "<th class=\"num\">null %</th><th class=\"num\">distinct</th>"
        "<th class=\"num\">anomalies</th></tr>",
        *col_rows,
        "</table></section>",
    ]

    flagged = [c for c in report.columns if c.anomalies > 0]
    if flagged:
        items = "".join(
            f"<li><strong>{esc(c.name)}</strong>: {c.anomalies} value(s) did not "
            "match the inferred type and were stored as NULL</li>"
            for c in flagged
        )
        parts += ["<section><h2>Type anomalies</h2><ul>", items, "</ul></section>"]

    if fuzzy_matches is not None:
        rows = []
        for m in fuzzy_matches[:100]:
            kind = "exact" if m.exact else "near"
            rows.append(
                f"<tr><td>{m.rowid_a}</td><td>{m.rowid_b}</td>"
                f'<td class="num">{m.score:.2f}</td><td>{kind}</td>'
                f"<td>{esc(str(m.values_a))}</td><td>{esc(str(m.values_b))}</td></tr>"
            )
        parts += [
            "<section><h2>Fuzzy duplicates</h2>",
            f"<p>{len(fuzzy_matches)} candidate pair(s) found"
            + (" (first 100 shown)" if len(fuzzy_matches) > 100 else "")
            + ".</p><table>",
            "<tr><th>row A</th><th>row B</th><th class=\"num\">score</th>"
            "<th>kind</th><th>values A</th><th>values B</th></tr>",
            *rows,
            "</table></section>",
        ]

    parts += [
        "<footer>csvforge — messy CSVs in, clean typed SQLite out. "
        "Report generated locally; no data leaves your machine.</footer>",
        "</body></html>",
    ]
    return "\n".join(parts)


def write_html_report(report, out_path, fuzzy_matches=None,
                      source_name: str | None = None) -> Path:
    """Render and write the HTML report; returns the output path."""
    out = Path(out_path)
    out.write_text(
        render_html(report, fuzzy_matches=fuzzy_matches, source_name=source_name),
        encoding="utf-8",
    )
    return out
