"""
Command-line interface for the InvenTree toolkit.

Usage examples
--------------
    # search the demo catalogue
    python -m inventree_toolkit --demo search cable

    # look up one part by its internal number
    python -m inventree_toolkit --demo show CBL-RES-FIBRE

    # preview a bulk import without writing anything
    python -m inventree_toolkit --demo import examples/parts.csv --dry-run

    # apply it
    python -m inventree_toolkit --demo import examples/parts.csv

Against a real server, drop ``--demo`` and provide credentials, either as
flags or through the INVENTREE_URL / INVENTREE_TOKEN environment variables:

    export INVENTREE_URL=https://inventree.example.com
    export INVENTREE_TOKEN=xxxxxxxx
    python -m inventree_toolkit search cable
"""

from __future__ import annotations

import argparse
import os
import sys

from .client import InvenTreeClient, InvenTreeError
from .bulk import import_csv


def _build_client(args) -> InvenTreeClient:
    if args.demo:
        return InvenTreeClient.demo()
    url = args.url or os.environ.get("INVENTREE_URL")
    token = args.token or os.environ.get("INVENTREE_TOKEN")
    if not url or not token:
        raise InvenTreeError(
            "no server configured. Pass --demo for the offline catalogue, or "
            "set --url/--token (or INVENTREE_URL/INVENTREE_TOKEN)."
        )
    return InvenTreeClient.connect(url, token)


def _print_parts(parts) -> None:
    if not parts:
        print("no matching parts.")
        return
    width = max(len(p.ipn) for p in parts)
    for p in parts:
        stock = f"{p.in_stock:g} {p.units}"
        print(f"  {p.ipn:<{width}}  {p.name}  —  {stock} in stock")


def cmd_search(client, args) -> int:
    parts = client.search(args.query)
    _print_parts(parts)
    return 0


def cmd_show(client, args) -> int:
    part = client.get_by_ipn(args.ipn)
    if part is None:
        print(f"no part with IPN {args.ipn!r}.")
        return 1
    print(f"IPN         {part.ipn}")
    print(f"Name        {part.name}")
    print(f"Category    {part.category}")
    print(f"Description {part.description}")
    print(f"In stock    {part.in_stock:g} {part.units}")
    return 0


def cmd_import(client, args) -> int:
    report = import_csv(client, args.file, dry_run=args.dry_run)
    for r in report.rows:
        mark = {"created": "+", "updated": "~", "error": "!"}[r.status]
        line = f"  {mark} line {r.line:>3}  {r.ipn:<16} {r.status}"
        if r.detail:
            line += f"  ({r.detail})"
        print(line)
    print("\n" + report.summary())
    return 1 if report.errors else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="inventree_toolkit",
        description="Small toolkit around the InvenTree REST API.",
    )
    p.add_argument("--demo", action="store_true",
                   help="use the offline in-memory catalogue")
    p.add_argument("--url", help="InvenTree base URL")
    p.add_argument("--token", help="API token")

    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("search", help="search parts by text")
    sp.add_argument("query")
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("show", help="show one part by IPN")
    sp.add_argument("ipn")
    sp.set_defaults(func=cmd_show)

    sp = sub.add_parser("import", help="bulk create/update parts from CSV")
    sp.add_argument("file")
    sp.add_argument("--dry-run", action="store_true",
                    help="report what would happen without writing")
    sp.set_defaults(func=cmd_import)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        client = _build_client(args)
        return args.func(client, args)
    except InvenTreeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
