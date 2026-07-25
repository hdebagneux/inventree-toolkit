"""
Tests run entirely against the demo backend, so they need no server and no
network. Run them with:  python -m pytest
"""

import csv
from pathlib import Path

import pytest

from inventree_toolkit import InvenTreeClient, import_csv
from inventree_toolkit.client import InvenTreeError


@pytest.fixture
def client():
    return InvenTreeClient.demo()


def test_search_finds_seeded_part(client):
    results = client.search("cable")
    assert any(p.ipn == "CBL-RES-FIBRE" for p in results)


def test_search_is_case_insensitive(client):
    assert client.search("CABLE") == client.search("cable")


def test_get_by_ipn_hit_and_miss(client):
    assert client.get_by_ipn("CON-BNC-50") is not None
    assert client.get_by_ipn("DOES-NOT-EXIST") is None


def test_upsert_creates_then_updates(client):
    part, created = client.upsert("NEW-001", "Brand new part")
    assert created is True
    assert part.ipn == "NEW-001"

    part, created = client.upsert("NEW-001", "Renamed part")
    assert created is False
    assert part.name == "Renamed part"


def _write_csv(tmp_path: Path, rows: list[dict]) -> Path:
    path = tmp_path / "parts.csv"
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["ipn", "name", "description", "category"])
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_import_counts_created_updated_and_errors(client, tmp_path):
    path = _write_csv(tmp_path, [
        {"ipn": "IMP-1", "name": "First", "description": "", "category": "Misc"},
        {"ipn": "CBL-RES-FIBRE", "name": "Existing", "description": "", "category": "Cables"},
        {"ipn": "", "name": "Bad row", "description": "", "category": ""},
    ])
    report = import_csv(client, path)
    assert report.created == 1      # IMP-1 is new
    assert report.updated == 1      # CBL-RES-FIBRE already seeded
    assert report.errors == 1       # empty IPN
    assert report.total == 3


def test_dry_run_writes_nothing(client, tmp_path):
    path = _write_csv(tmp_path, [
        {"ipn": "DRY-1", "name": "Preview only", "description": "", "category": ""},
    ])
    report = import_csv(client, path, dry_run=True)
    assert report.created == 1
    assert client.get_by_ipn("DRY-1") is None   # nothing was actually written


def test_missing_required_column_is_rejected(client, tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("name,category\nWidget,Misc\n")
    with pytest.raises(InvenTreeError, match="missing required column"):
        import_csv(client, path)


def test_missing_file_raises(client):
    with pytest.raises(InvenTreeError, match="file not found"):
        import_csv(client, "/no/such/file.csv")
