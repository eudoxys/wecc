# CLAUDE.md

Guidance for Claude when working in the `eudoxys/wecc` repository.
General Eudoxys package conventions are in the `eudoxys-package` skill; this
file records only what is specific to this package.

## What this is

Hourly county weather and loads of the western states, checked in as data files,
and a substation-level transmission model of the US part of WECC for a month from
2019, by default August 2025 (Python 3.12, alpha). The model uses the methods of `eudoxys/east` and imports it.

- Docs site: https://www.eudoxys.com/wecc (pdoc from docstrings)
- Maintainer: David P. Chassin
- CLI entry point: `wecc` -> `wecc.cli:main`

## Where things are

- `MANIFEST.md`: map of every file, a task index, and what not to read.
  Read it first instead of listing folders.
- `DESIGN.md`: agreed design, numbered decisions, and planned modules. Follow
  its decisions; ask before departing from one.

Sibling Eudoxys dependencies: `east` (network reduction, dispatch, power flow,
Arras projects), `cache` (catalog downloads), `fips` (county index and `SYSTEM`),
`loads` (county load profiles), `weather` (NSRDB weather), `eia` (demand, plants,
and generation).

## Core conventions

- Change a method that both models use in `east`, not here. `wecc` has only what
  differs (see the table in `wecc/README.md`).
- Bus and node numbers start at 1 and are positions in their table.
- Power is in MW and MVAr; impedance is per unit on 100 MVA. Times are UTC,
  hour-beginning.
- `DC_TRANSFERS` holds results of `wecc opf`. Run it again when the network, plants,
  loads, or costs change.
- Values that are not in a catalog are module constants marked ASSUMPTION and
  listed in `DESIGN.md`. Never present one as data.

## Style

No spaces after commas or around `=` and operators in code, as in the existing modules.

## Build, test, docs

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install --upgrade pip && pip install -e . pytest
pytest
make docs
```

The tests are synthetic and need no network. `wecc build` needs the network, takes
about five minutes the first time, and needs an EIA API key, and NSRDB credentials
if the data center loads are not in the cache.

## Known rough edges (don't "fix" silently; mention or ask)

- `wecc.demand` and `from wecc import demand` are the function. Use
  `importlib.import_module("wecc.demand")` for the module.
- `wecc.arras.Study` replaces `east.arras.YEAR` and a cost in `east.attach.COST` while
  it runs, because `east` has a fixed year. It is not safe in threads.
- `wecc.arras` changes names in the text that `east.arras` writes. A test checks
  that no name of `east` is left.
- The AC power flow needs the angles stored in the case as its starting point.

## Working rules

- Use a sparse checkout without `wecc/loads/` and `wecc/weather/` (18 GB). Don't
  commit model output.
- When a column, constant, or decision changes, update the docstrings,
  `README.md`, `wecc/README.md`, and `DESIGN.md`.
- Update `MANIFEST.md` when adding, moving, or deleting files.
- Avoid full rebuilds of the county data unprompted.
