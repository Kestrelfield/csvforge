# Changelog

## v0.2.0 — 2026-12-29

Free tier (MIT, this repo and PyPI):

- CSV → typed SQLite conversion with automatic type inference
  (INTEGER / REAL / BOOLEAN / DATE / DATETIME / TEXT)
- Auto-detection of delimiter (`,` `;` tab `|`) and encoding
  (UTF-8 / BOM / cp1252 / Latin-1)
- Streamed conversion: flat memory on multi-GB files
- Terminal data-quality report: null rates, distinct counts,
  exact-duplicate rows, ragged rows, type anomalies

Pro tier (license key, $15 one-time via Payhip — code ships in the
package, features unlock with a key):

- Multi-sheet Excel (.xlsx) import (adds the `pro` extra: openpyxl)
- Fuzzy-duplicate detection
- Watch-folder auto-import
- Self-contained HTML data-quality reports for client handoffs
- Offline HMAC license keys — no activation server, no telemetry

## v0.1.0 — 2026-12-29

- Initial free-tier release: conversion, inference, terminal report.
  29 tests.
