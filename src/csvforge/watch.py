"""csvforge Pro — watch-folder auto-import.

Point csvforge at a folder; every new or changed spreadsheet in it is
converted into one SQLite database automatically — one table per file,
named after the file. .csv files use the free conversion pipeline;
.xlsx files use the Pro Excel import (the whole watch feature is
Pro-gated, since unattended import is the paid workflow).

State is kept in a small JSON file next to the database
(``<db>.watchstate.json``) recording each imported file's size and
mtime. A file whose size or mtime changes is re-imported (its table is
dropped and rebuilt, so the DB always mirrors the folder's current
files). Deleted files' tables are left in place — removing data is a
human decision, not a watcher's.

In continuous mode a file is only imported after its signature
(size + mtime) has been seen unchanged on two consecutive polls, so a
file still being copied into the folder is never imported half-written.
``scan_once`` (used by ``--watch-once`` and the tests) imports
immediately.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from .convert import _quote_ident, convert
from .license import require_pro

FEATURE = "Watch-folder auto-import"
_WATCHED_SUFFIXES = (".csv", ".xlsx")


@dataclass
class WatchEvent:
    file: str
    action: str  # "imported" | "reimported" | "skipped"
    tables: list = field(default_factory=list)
    rows: int = 0
    note: str = ""


def _state_path(db_path) -> Path:
    return Path(str(db_path) + ".watchstate.json")


def _load_state(db_path) -> dict:
    path = _state_path(db_path)
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}
    return {}


def _save_state(db_path, state: dict) -> None:
    _state_path(db_path).write_text(json.dumps(state, indent=1), encoding="utf-8")


def _signature(path: Path) -> list:
    stat = path.stat()
    return [stat.st_size, int(stat.st_mtime)]


def _drop_tables_for(db_path, tables) -> None:
    if not tables:
        return
    conn = sqlite3.connect(str(db_path))
    try:
        for table in tables:
            conn.execute(f"DROP TABLE IF EXISTS {_quote_ident(table)}")
        conn.commit()
    finally:
        conn.close()


def _import_file(path: Path, db_path, previous_tables) -> WatchEvent:
    _drop_tables_for(db_path, previous_tables)
    if path.suffix.lower() == ".xlsx":
        from .xlsx_import import convert_xlsx

        reports = convert_xlsx(path, db_path)
    else:
        reports = [convert(path, db_path)]
    return WatchEvent(
        file=path.name,
        action="reimported" if previous_tables else "imported",
        tables=[r.table for r in reports],
        rows=sum(r.inserted_rows for r in reports),
    )


def scan_once(folder, db_path) -> list[WatchEvent]:
    """Import every new/changed spreadsheet in *folder* once.

    Returns one WatchEvent per file seen. Pro-gated.
    """
    require_pro(FEATURE)
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"watch folder not found: {folder}")
    state = _load_state(db_path)
    events: list[WatchEvent] = []
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.suffix.lower() not in _WATCHED_SUFFIXES:
            continue
        sig = _signature(path)
        previous = state.get(path.name)
        if previous and previous.get("sig") == sig:
            events.append(WatchEvent(file=path.name, action="skipped",
                                     tables=previous.get("tables", []),
                                     note="unchanged"))
            continue
        try:
            event = _import_file(path, db_path,
                                 previous.get("tables", []) if previous else [])
        except (ValueError, RuntimeError) as exc:
            event = WatchEvent(file=path.name, action="skipped", note=str(exc))
        else:
            state[path.name] = {"sig": sig, "tables": event.tables}
        events.append(event)
    _save_state(db_path, state)
    return events


def watch_folder(folder, db_path, interval: float = 2.0, once: bool = False,
                 max_polls: int | None = None) -> list[WatchEvent]:
    """Poll *folder* and auto-import stable new/changed files.

    With ``once=True`` this is exactly :func:`scan_once`. Otherwise it
    loops until KeyboardInterrupt (or *max_polls* polls), importing a
    file only after its signature is unchanged across two polls.
    Pro-gated.
    """
    require_pro(FEATURE)
    if once:
        return scan_once(folder, db_path)

    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"watch folder not found: {folder}")
    state = _load_state(db_path)
    pending: dict[str, list] = {}
    all_events: list[WatchEvent] = []
    polls = 0
    while max_polls is None or polls < max_polls:
        polls += 1
        changed = False
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix.lower() not in _WATCHED_SUFFIXES:
                continue
            sig = _signature(path)
            previous = state.get(path.name)
            if previous and previous.get("sig") == sig:
                pending.pop(path.name, None)
                continue
            if pending.get(path.name) != sig:
                pending[path.name] = sig  # first sighting — wait for stability
                continue
            try:
                event = _import_file(path, db_path,
                                     previous.get("tables", []) if previous else [])
            except (ValueError, RuntimeError) as exc:
                event = WatchEvent(file=path.name, action="skipped", note=str(exc))
                pending.pop(path.name, None)
            else:
                state[path.name] = {"sig": sig, "tables": event.tables}
                pending.pop(path.name, None)
                changed = True
            all_events.append(event)
        if changed:
            _save_state(db_path, state)
        if max_polls is not None and polls >= max_polls:
            break
        time.sleep(interval)
    return all_events
