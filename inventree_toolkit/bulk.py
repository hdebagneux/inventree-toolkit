"""
Bulk import of parts from a CSV file.

This is the piece that actually saved time on the bench: instead of typing
each part into the web UI, a technician fills a spreadsheet, exports it to
CSV, and the toolkit creates or updates every row in one pass. Rows that are
malformed are reported and skipped rather than aborting the whole run, so a
single bad line in a hundred does not cost the other ninety-nine.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .client import InvenTreeClient, InvenTreeError

REQUIRED_COLUMNS = {"ipn", "name"}
OPTIONAL_COLUMNS = {"description", "category"}


@dataclass
class RowResult:
    line: int
    ipn: str
    status: str          # "created", "updated", or "error"
    detail: str = ""


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    errors: int = 0
    rows: list[RowResult] = None

    def __post_init__(self):
        if self.rows is None:
            self.rows = []

    @property
    def total(self) -> int:
        return self.created + self.updated + self.errors

    def summary(self) -> str:
        return (f"{self.total} rows processed: "
                f"{self.created} created, {self.updated} updated, "
                f"{self.errors} error(s)")


def _validate_header(fieldnames: list[str] | None) -> None:
    if not fieldnames:
        raise InvenTreeError("CSV file has no header row")
    present = {c.strip().lower() for c in fieldnames}
    missing = REQUIRED_COLUMNS - present
    if missing:
        raise InvenTreeError(
            f"CSV is missing required column(s): {', '.join(sorted(missing))}. "
            f"Expected at least: {', '.join(sorted(REQUIRED_COLUMNS))}."
        )


def import_csv(client: InvenTreeClient, path: str | Path,
               dry_run: bool = False) -> ImportReport:
    """Create or update one part per CSV row.

    Expected columns (case-insensitive): ipn, name, and optionally
    description, category. Extra columns are ignored.

    With ``dry_run=True`` nothing is written; every valid row is reported as
    it *would* be applied, which is useful for checking a file before
    committing it to the live server.
    """
    path = Path(path)
    if not path.exists():
        raise InvenTreeError(f"file not found: {path}")

    report = ImportReport()

    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        _validate_header(reader.fieldnames)
        norm = {c: c.strip().lower() for c in reader.fieldnames}

        for line, raw in enumerate(reader, start=2):  # header is line 1
            row = {norm[k]: (v or "").strip() for k, v in raw.items()}
            ipn, name = row.get("ipn", ""), row.get("name", "")

            if not ipn or not name:
                report.errors += 1
                report.rows.append(RowResult(line, ipn, "error",
                                             "missing ipn or name"))
                continue

            if dry_run:
                exists = client.get_by_ipn(ipn) is not None
                status = "updated" if exists else "created"
                setattr(report, status, getattr(report, status) + 1)
                report.rows.append(RowResult(line, ipn, status, "(dry run)"))
                continue

            try:
                _, created = client.upsert(
                    ipn=ipn, name=name,
                    description=row.get("description", ""),
                    category=row.get("category", ""),
                )
            except InvenTreeError as exc:
                report.errors += 1
                report.rows.append(RowResult(line, ipn, "error", str(exc)))
                continue

            if created:
                report.created += 1
                report.rows.append(RowResult(line, ipn, "created"))
            else:
                report.updated += 1
                report.rows.append(RowResult(line, ipn, "updated"))

    return report
