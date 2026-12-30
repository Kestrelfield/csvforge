# csvforge

**Messy CSVs in, clean typed SQLite out** — with a data-quality report that
tells you exactly what was wrong with the file.

csvforge converts a CSV into a SQLite database with *automatic type
inference* (integers, decimals, booleans, dates and datetimes become real
typed columns, not text), and prints a report covering null rates,
duplicate rows, ragged rows and type anomalies — the values that didn't
match the inferred type and were stored as NULL instead of silently
corrupting your data.

It is built for the files people actually receive: semicolon-delimited
exports, Latin-1 encodings, ragged rows, duplicate headers, currency
amounts, and files too large to load into memory. Conversion streams in
chunks, so memory stays flat no matter the input size.

## Install

```bash
pip install csvforge
```

## Usage

```bash
csvforge customers.csv customers.db
```

```
csvforge data-quality report — table 'customers'
============================================================
Rows read:        1204
Rows inserted:    1204
Duplicate rows:   3 (kept; counted on raw values)
Ragged rows:      17 (padded with NULL / extras merged)

column                   type      nulls  null%  distinct  anomalies
--------------------------------------------------------------------
id                       INTEGER       0   0.0%      1204          0
email                    TEXT         12   1.0%      1189          0
total_spent              REAL         28   2.3%       940          5
signup_date              DATE          0   0.0%       812          0

Type anomalies (values that did not match the inferred type, stored as NULL):
  - total_spent: 5
```

Then query the result with any SQLite tool:

```bash
sqlite3 customers.db "SELECT * FROM customers WHERE total_spent > 100;"
```

### Options

| Flag | What it does |
| --- | --- |
| `--table NAME` | Table name (default: derived from the CSV filename) |
| `--sample N` | Rows sampled for type inference (default: 5000) |
| `--chunk-size N` | Insert batch size (default: 1000) |
| `--encoding ENC` | Force an input encoding (default: auto-detect UTF-8 / cp1252 / Latin-1) |
| `--delimiter D` | Force a delimiter, e.g. `;` or `\t` (default: auto-detect) |
| `--no-report` | Suppress the data-quality report |

### How it handles messy files

- **Delimiters** — comma, semicolon, tab and pipe are auto-detected.
- **Encodings** — UTF-8 (with or without BOM), cp1252 and Latin-1 are
  auto-detected from a byte sample.
- **Ragged rows** — short rows are padded with NULL; extra fields are
  merged into the last column so nothing is dropped. Both are counted.
- **Headers** — blank names become `column_N`; duplicates get `_2`, `_3`…
- **Numbers** — `1,234`, `$19.99` and `(500)` parse as numbers.
- **Mixed-type columns** — the column takes the type that ≥90% of sampled
  values agree on; dissenters are stored as NULL and counted as anomalies.
- **Duplicates** — exact duplicate rows are counted in the report (and
  kept — deduplication is a decision, not a default).

## csvforge Pro

The free CLI above is complete and MIT-licensed. **csvforge Pro** ($15,
one-time, license key) adds the features built for handing data to
clients:

**Get Pro: https://payhip.com/b/S21yr** — license key delivered to your
purchase email after checkout.

- **Multi-sheet Excel (.xlsx) import** — every sheet becomes a typed
  table (`<file>_<sheet>`), same inference and quality report as CSV.
- **Fuzzy-duplicate detection** — near-matches (typos, case changes,
  swapped words), not just exact rows: `csvforge in.csv out.db --fuzzy`
- **Watch-folder auto-import** — drop files in a folder, they land in
  one SQLite DB, re-imported when they change:
  `csvforge --watch ./inbox --watch-db clients.db`
- **Exportable HTML data-quality reports** — a self-contained,
  print-styled HTML file for client handoffs:
  `csvforge in.csv out.db --report-html report.html`
  (For PDF: open the HTML in any browser and Print → Save as PDF. There
  is deliberately no PDF dependency — see `src/csvforge/htmlreport.py`.)

Install Pro's one extra dependency and activate your key:

```bash
pip install 'csvforge[pro]'        # adds openpyxl, used only for .xlsx
csvforge --activate CFPRO-...      # or: export CSVFORGE_LICENSE_KEY=CFPRO-...
csvforge --license-status
```

Notes, honestly stated:

- The free tier stays dependency-free (pure stdlib). Pro's only added
  runtime dependency is **openpyxl**, and only for .xlsx import.
- License keys are verified **offline** with an HMAC signature
  (stdlib only). That is a casual-piracy deterrent, not DRM — see
  `src/csvforge/license.py` for the full, honest explanation.
- Fuzzy detection compares all pairs up to 800 rows; above that it
  blocks by first token, which can miss a pair whose *first* token is
  the typo. It refuses tables over 20,000 rows rather than scanning
  forever — dedupe an extract instead.

## Development

```bash
pip install -e '.[pro]'
pytest   # 79 tests: free tier + Pro (license, xlsx, fuzzy, watch, HTML)
```

## License

MIT. csvforge was developed with AI assistance; the code is reviewed and
covered by the test suite in `tests/`.
