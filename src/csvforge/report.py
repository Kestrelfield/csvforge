"""Data-quality statistics collected during conversion, and the terminal report."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

_DISTINCT_CAP = 50_000


@dataclass
class ColumnStats:
    name: str
    column_type: str
    nulls: int = 0
    anomalies: int = 0
    _distinct: set = field(default_factory=set, repr=False)
    distinct_capped: bool = False

    def observe(self, raw, parsed, matches_type: bool) -> None:
        if parsed is None:
            self.nulls += 1
            if raw is not None and raw.strip() != "" and not matches_type:
                self.anomalies += 1
        if not self.distinct_capped:
            key = raw.strip() if isinstance(raw, str) else raw
            if key not in self._distinct:
                if len(self._distinct) >= _DISTINCT_CAP:
                    self.distinct_capped = True
                else:
                    self._distinct.add(key)

    @property
    def distinct(self) -> int:
        return len(self._distinct)


@dataclass
class QualityReport:
    table: str
    source_rows: int = 0
    inserted_rows: int = 0
    duplicate_rows: int = 0
    ragged_rows: int = 0
    columns: list = field(default_factory=list)
    _seen_hashes: set = field(default_factory=set, repr=False)

    def observe_row(self, raw_row) -> bool:
        """Track duplicate raw rows. Returns True if this row is a duplicate."""
        digest = hashlib.blake2b(
            "\x1f".join("" if v is None else v for v in raw_row).encode("utf-8", "replace"),
            digest_size=8,
        ).digest()
        if digest in self._seen_hashes:
            self.duplicate_rows += 1
            return True
        self._seen_hashes.add(digest)
        return False

    def format(self) -> str:
        lines = []
        lines.append(f"csvforge data-quality report — table '{self.table}'")
        lines.append("=" * 60)
        lines.append(f"Rows read:        {self.source_rows}")
        lines.append(f"Rows inserted:    {self.inserted_rows}")
        lines.append(f"Duplicate rows:   {self.duplicate_rows} (kept; counted on raw values)")
        lines.append(f"Ragged rows:      {self.ragged_rows} (padded with NULL / extras merged)")
        lines.append("")
        header = f"{'column':<24} {'type':<9} {'nulls':>7} {'null%':>6} {'distinct':>9} {'anomalies':>10}"
        lines.append(header)
        lines.append("-" * len(header))
        for col in self.columns:
            total = self.inserted_rows if self.inserted_rows else 1
            null_pct = 100.0 * col.nulls / total
            distinct = f"{col.distinct}+" if col.distinct_capped else str(col.distinct)
            lines.append(
                f"{col.name:<24} {col.column_type:<9} {col.nulls:>7} "
                f"{null_pct:>5.1f}% {distinct:>9} {col.anomalies:>10}"
            )
        flagged = [c for c in self.columns if c.anomalies > 0]
        if flagged:
            lines.append("")
            lines.append("Type anomalies (values that did not match the inferred type, stored as NULL):")
            for col in flagged:
                lines.append(f"  - {col.name}: {col.anomalies}")
        return "\n".join(lines)
