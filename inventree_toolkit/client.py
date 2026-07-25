"""
Thin wrapper around the InvenTree REST API.

The real InvenTree instance is reached over HTTP with a token. Because a
public demo cannot ship credentials or a live server, the same interface is
also backed by an in-memory fake (``DemoBackend``) selected with
``--demo`` on the command line. Every command in the CLI works identically
against either backend, which is what let me develop and test the tool
without a permanent connection to the lab server.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any


class InvenTreeError(RuntimeError):
    """Raised when the API returns an error or a part cannot be found."""


@dataclass
class Part:
    """A single stocked item, trimmed to the fields the toolkit cares about."""

    pk: int
    ipn: str          # internal part number, e.g. CBL-RES-FIBRE
    name: str
    description: str = ""
    category: str = ""
    in_stock: float = 0.0
    units: str = "each"

    @classmethod
    def from_api(cls, row: dict[str, Any]) -> "Part":
        return cls(
            pk=row["pk"],
            ipn=row.get("IPN") or row.get("ipn") or "",
            name=row["name"],
            description=row.get("description", ""),
            category=row.get("category_name") or str(row.get("category", "")),
            in_stock=float(row.get("in_stock", 0) or 0),
            units=row.get("units", "each"),
        )


# --------------------------------------------------------------------------- #
#  HTTP backend — talks to a real InvenTree server
# --------------------------------------------------------------------------- #

class HttpBackend:
    def __init__(self, base_url: str, token: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _request(self, method: str, path: str, payload: dict | None = None) -> Any:
        url = f"{self.base_url}/api/{path.lstrip('/')}"
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Token {self.token}")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode()
                return json.loads(body) if body else None
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise InvenTreeError(f"{exc.code} {exc.reason} — {detail}") from exc
        except urllib.error.URLError as exc:
            raise InvenTreeError(f"cannot reach {self.base_url}: {exc.reason}") from exc

    def search_parts(self, query: str) -> list[dict]:
        q = urllib.parse.urlencode({"search": query})
        return self._request("GET", f"part/?{q}") or []

    def get_part_by_ipn(self, ipn: str) -> dict | None:
        q = urllib.parse.urlencode({"IPN": ipn})
        rows = self._request("GET", f"part/?{q}") or []
        return rows[0] if rows else None

    def create_part(self, payload: dict) -> dict:
        return self._request("POST", "part/", payload)

    def update_part(self, pk: int, payload: dict) -> dict:
        return self._request("PATCH", f"part/{pk}/", payload)


# --------------------------------------------------------------------------- #
#  Demo backend — an in-memory InvenTree good enough to exercise the CLI
# --------------------------------------------------------------------------- #

_DEMO_SEED = [
    {"pk": 1, "IPN": "CBL-RES-FIBRE", "name": "Fibre-reinforced resin cable",
     "description": "Shielded signal cable, lab reel", "category_name": "Cables",
     "in_stock": 42, "units": "m"},
    {"pk": 2, "IPN": "CON-BNC-50", "name": "BNC connector 50 ohm",
     "description": "Crimp, straight", "category_name": "Connectors",
     "in_stock": 130, "units": "each"},
    {"pk": 3, "IPN": "RES-1K-0603", "name": "Resistor 1k 0603",
     "description": "1% metal film", "category_name": "Passives",
     "in_stock": 5, "units": "each"},
]


@dataclass
class DemoBackend:
    _rows: list[dict] = field(default_factory=lambda: [dict(r) for r in _DEMO_SEED])
    _next_pk: int = 100

    def search_parts(self, query: str) -> list[dict]:
        q = query.lower()
        return [r for r in self._rows
                if q in r["name"].lower()
                or q in r.get("IPN", "").lower()
                or q in r.get("description", "").lower()]

    def get_part_by_ipn(self, ipn: str) -> dict | None:
        return next((r for r in self._rows if r.get("IPN") == ipn), None)

    def create_part(self, payload: dict) -> dict:
        row = {"pk": self._next_pk, "in_stock": 0, "units": "each", **payload}
        self._next_pk += 1
        self._rows.append(row)
        return row

    def update_part(self, pk: int, payload: dict) -> dict:
        for row in self._rows:
            if row["pk"] == pk:
                row.update(payload)
                return row
        raise InvenTreeError(f"part pk={pk} not found")


# --------------------------------------------------------------------------- #
#  Public client — one interface, either backend behind it
# --------------------------------------------------------------------------- #

class InvenTreeClient:
    def __init__(self, backend):
        self._backend = backend

    @classmethod
    def connect(cls, base_url: str, token: str) -> "InvenTreeClient":
        return cls(HttpBackend(base_url, token))

    @classmethod
    def demo(cls) -> "InvenTreeClient":
        return cls(DemoBackend())

    def search(self, query: str) -> list[Part]:
        return [Part.from_api(r) for r in self._backend.search_parts(query)]

    def get_by_ipn(self, ipn: str) -> Part | None:
        row = self._backend.get_part_by_ipn(ipn)
        return Part.from_api(row) if row else None

    def upsert(self, ipn: str, name: str, description: str = "",
               category: str = "") -> tuple[Part, bool]:
        """Create the part if its IPN is new, otherwise update it in place.

        Returns the resulting part and a flag: True if created, False if updated.
        """
        existing = self._backend.get_part_by_ipn(ipn)
        payload = {"IPN": ipn, "name": name,
                   "description": description, "category_name": category}
        if existing:
            row = self._backend.update_part(existing["pk"], payload)
            return Part.from_api(row), False
        row = self._backend.create_part(payload)
        return Part.from_api(row), True
