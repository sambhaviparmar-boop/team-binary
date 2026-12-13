"""Sprint 3 validation and demonstration commands."""

from collections.abc import Iterable, Mapping, Sequence
import csv
from pathlib import Path


def write_csv_report(
    path: Path, rows: Iterable[Mapping[str, object]], fieldnames: Sequence[str]
) -> None:
    """Write a legacy CSV export with its established column order."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
