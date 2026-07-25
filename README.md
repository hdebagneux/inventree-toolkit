# InvenTree toolkit

> A small command-line toolkit around the InvenTree REST API: search the catalogue, look up parts, and create or update them in bulk from a CSV file.

Built during an internship deploying an [InvenTree](https://inventree.org/) inventory system for a laboratory stockroom. Entering parts one at a time through the web interface did not scale past the first few dozen, so this tool lets a technician fill a spreadsheet and push the whole thing to the server in one pass — with a dry run first, and malformed rows reported rather than silently dropped.

The repository ships with an **offline demo backend**, so every command below runs with no server and no credentials. The same commands work against a real InvenTree instance by dropping `--demo` and providing a URL and token.

## Install

```bash
git clone https://github.com/hdebagneux/inventree-toolkit.git
cd inventree-toolkit
python -m pip install -e .
```

No third-party dependencies for the toolkit itself — it uses only the standard library. `pytest` is needed only to run the tests.

## Use

Everything works offline against the built-in demo catalogue:

```bash
# search parts by text
python -m inventree_toolkit --demo search cable

# look up one part by its internal number (IPN)
python -m inventree_toolkit --demo show CBL-RES-FIBRE

# preview a bulk import — writes nothing
python -m inventree_toolkit --demo import examples/parts.csv --dry-run

# apply it
python -m inventree_toolkit --demo import examples/parts.csv
```

A bulk import reports each row as it goes, then a summary line:

```
  ~ line   2  CBL-RES-FIBRE    updated
  + line   3  CON-SMA-50       created
  + line   4  RES-10K-0603     created
  + line   5  CAP-100N-X7R     created
  ! line   7                   error  (missing ipn or name)

6 rows processed: 3 created, 2 updated, 1 error(s)
```

`+` created, `~` updated, `!` skipped with a reason. A single bad line does not abort the run.

## Against a real server

```bash
export INVENTREE_URL=https://inventree.example.com
export INVENTREE_TOKEN=your-token-here

python -m inventree_toolkit search cable
python -m inventree_toolkit import examples/parts.csv --dry-run
```

Credentials can also be passed with `--url` and `--token`.

## CSV format

One part per row. `ipn` and `name` are required; `description` and `category` are optional. Extra columns are ignored, and a row whose IPN already exists updates the existing part instead of creating a duplicate.

```csv
ipn,name,description,category
CBL-RES-FIBRE,Fibre-reinforced resin cable,Shielded signal cable,Cables
CON-SMA-50,SMA connector 50 ohm,Straight jack panel mount,Connectors
```

## How it's put together

```
inventree_toolkit/
├── client.py    HTTP backend + demo backend behind one InvenTreeClient
├── bulk.py      CSV import with per-row reporting and dry-run
├── cli.py       argparse command-line interface
└── __main__.py  entry point for `python -m inventree_toolkit`
tests/
└── test_toolkit.py   runs entirely on the demo backend, no network
examples/
└── parts.csv    sample file, including one deliberately broken row
```

The key design choice is that `InvenTreeClient` sits in front of two interchangeable backends — a real HTTP one and an in-memory demo one. The CLI and the bulk importer never know which is behind them, which is what let the whole tool be developed and tested without a permanent connection to the lab server, and what makes this public demo runnable by anyone.

## Tests

```bash
python -m pytest
```

Eight tests covering search, IPN lookup, create-then-update, the CSV importer's created/updated/error counting, dry-run leaving the catalogue untouched, and the two failure cases (missing column, missing file).

## Notes

The demo catalogue and the sample CSV are illustrative — the real deployment's data, server address and part-numbering scheme are not included here.
