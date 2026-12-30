"""csvforge command-line interface.

Free:  CSV -> SQLite conversion with the terminal data-quality report.
Pro:   .xlsx import, --fuzzy, --report-html, --watch folder auto-import.
       Pro features need a license (``csvforge --activate <KEY>`` or the
       CSVFORGE_LICENSE_KEY environment variable) and exit with code 3
       when no valid license is present.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .convert import DEFAULT_CHUNK_SIZE, DEFAULT_SAMPLE_ROWS, convert
from .license import ProRequiredError, activate, find_license

EXIT_PRO_REQUIRED = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="csvforge",
        description="Convert a messy CSV into a clean, typed SQLite database "
                    "and print a data-quality report.",
    )
    parser.add_argument("input", nargs="?",
                        help="input CSV file (Pro: .xlsx also accepted)")
    parser.add_argument("output", nargs="?",
                        help="output SQLite database file (.db)")
    parser.add_argument("--table", default=None,
                        help="table name (default: derived from the CSV filename)")
    parser.add_argument("--sample", type=int, default=DEFAULT_SAMPLE_ROWS,
                        help=f"rows sampled for type inference (default: {DEFAULT_SAMPLE_ROWS})")
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE,
                        help=f"insert batch size (default: {DEFAULT_CHUNK_SIZE})")
    parser.add_argument("--encoding", default=None,
                        help="input encoding (default: auto-detect utf-8/cp1252/latin-1)")
    parser.add_argument("--delimiter", default=None,
                        help="field delimiter, e.g. ';' or '\\t' (default: auto-detect)")
    parser.add_argument("--no-report", action="store_true",
                        help="suppress the data-quality report")
    # ---- Pro -------------------------------------------------------------
    parser.add_argument("--sheet", action="append", default=None, metavar="NAME",
                        help="Pro: import only this .xlsx sheet (repeatable)")
    parser.add_argument("--fuzzy", action="store_true",
                        help="Pro: also run fuzzy-duplicate detection on the result")
    parser.add_argument("--fuzzy-threshold", type=float, default=0.85,
                        help="Pro: fuzzy match threshold 0-1 (default: 0.85)")
    parser.add_argument("--report-html", default=None, metavar="PATH",
                        help="Pro: also write an HTML data-quality report to PATH")
    parser.add_argument("--watch", default=None, metavar="FOLDER",
                        help="Pro: watch a folder and auto-import new/changed files")
    parser.add_argument("--watch-db", default=None, metavar="DB",
                        help="Pro: database for --watch mode (default: <folder>/watch.db)")
    parser.add_argument("--watch-interval", type=float, default=2.0,
                        help="Pro: watch poll interval in seconds (default: 2.0)")
    parser.add_argument("--watch-once", action="store_true",
                        help="Pro: single watch scan (import immediately) and exit")
    parser.add_argument("--activate", default=None, metavar="KEY",
                        help="activate a csvforge Pro license key and exit")
    parser.add_argument("--license-status", action="store_true",
                        help="show the active Pro license, if any, and exit")
    parser.add_argument("--version", action="version", version=f"csvforge {__version__}")
    return parser


def _decode_delimiter(raw):
    if raw is None:
        return None
    return raw.replace("\\t", "\t")


def _run_watch(args) -> int:
    from .watch import scan_once, watch_folder

    folder = Path(args.watch)
    db_path = args.watch_db or str(folder / "watch.db")
    if args.watch_once:
        events = scan_once(folder, db_path)
        for event in events:
            print(f"{event.action:>10}  {event.file}"
                  + (f" -> {', '.join(event.tables)} ({event.rows} rows)"
                     if event.tables else "")
                  + (f"  [{event.note}]" if event.note else ""))
        return 0
    print(f"Watching {folder} -> {db_path} (Ctrl+C to stop)")
    try:
        events = watch_folder(folder, db_path, interval=args.watch_interval)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    for event in events:
        print(f"{event.action:>10}  {event.file}")
    return 0


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.activate is not None:
        try:
            info = activate(args.activate)
        except ValueError:
            print("csvforge: invalid license key", file=sys.stderr)
            return 2
        print(f"Pro license activated for {info.email} (id {info.license_id}).")
        return 0

    if args.license_status:
        info = find_license()
        if info:
            print(f"Pro license active: {info.email} "
                  f"(id {info.license_id}, issued {info.issued})")
        else:
            print("No Pro license found (free tier).")
        return 0

    try:
        if args.watch is not None:
            return _run_watch(args)

        if not args.input or not args.output:
            print("csvforge: input and output are required "
                  "(or use --watch FOLDER)", file=sys.stderr)
            return 2

        input_path = Path(args.input)
        is_xlsx = input_path.suffix.lower() == ".xlsx"
        fuzzy_matches = None

        if is_xlsx:
            from .xlsx_import import convert_xlsx

            reports = convert_xlsx(
                input_path, args.output, sheets=args.sheet,
                sample_rows=args.sample, chunk_size=args.chunk_size,
            )
        else:
            reports = [convert(
                args.input, args.output, table=args.table,
                sample_rows=args.sample, chunk_size=args.chunk_size,
                encoding=args.encoding,
                delimiter=_decode_delimiter(args.delimiter),
            )]

        for report in reports:
            if args.fuzzy:
                from .fuzzy import find_fuzzy_duplicates, format_matches

                fuzzy_matches = find_fuzzy_duplicates(
                    args.output, report.table, threshold=args.fuzzy_threshold)
            if not args.no_report:
                print(report.format())
                if fuzzy_matches is not None:
                    print()
                    print(format_matches(fuzzy_matches, report.table))
            print(f"\nDone: {report.inserted_rows} rows -> "
                  f"'{report.table}' in {args.output}")

        if args.report_html:
            from .htmlreport import write_html_report

            for report in reports:
                out = write_html_report(
                    report, args.report_html, fuzzy_matches=fuzzy_matches,
                    source_name=input_path.name)
                print(f"HTML report written to {out}")
                break  # one report file per run (first table)
        return 0

    except ProRequiredError as exc:
        print(f"csvforge: {exc}", file=sys.stderr)
        return EXIT_PRO_REQUIRED
    except FileNotFoundError as exc:
        message = str(exc) or f"input file not found: {args.input}"
        if "not found" not in message:
            message = f"input file not found: {args.input}"
        print(f"csvforge: {message}", file=sys.stderr)
        return 2
    except (ValueError, UnicodeDecodeError, RuntimeError) as exc:
        print(f"csvforge: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
