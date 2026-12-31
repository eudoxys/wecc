# MANIFEST

Map of the `eudoxys/wecc` repository. Every tracked file is covered by
one row or glob below; check with `python .github/check_manifest.py`.
Update this file in the same PR that adds, moves, or deletes a file.

## Start here

1. `CLAUDE.md` — conventions and working rules
2. `DESIGN.md` — agreed design, decisions, planned modules
3. `wecc/__init__.py` — package docs and public API
4. `wecc/model.py` — the network model; `wecc/README.md` — how it differs from `east`

## Task index

- Add a data source/class: copy `wecc/<similar>.py`; export in `wecc/__init__.py`; test in `wecc/_test/test_<name>.py`; add rows here
- Change an output column: module docstring example, `wecc/__init__.py` Data section, `README.md`, `DESIGN.md` columns table
- Add or refresh weather data: `wecc weather STATE YEAR [--refresh]` (`wecc/weather.py`)
- Add or refresh county load data: `wecc loads STATE YEAR [--refresh]` (`wecc/loads.py`); estimate harmonics in `wecc/clusters.csv`, `wecc/clusters_harmonics.csv`
- Change the network model: `wecc/model.py`, `wecc/network.py`; `eudoxys/east` for methods that both use; `wecc/_test/test_model.py`; `DESIGN.md` decisions
- Change a DC line: `wecc/network.py` (`DC_LINES`, `DC_TRANSFERS`), `wecc/model.py` (`add_dc_lines`, `optimize`), `wecc/opf.py`
- Change the plants or loads of a month: `wecc/plants.py`, `wecc/demand.py`
- Add a CLI option: `wecc/cli.py`, `wecc/__init__.py` Syntax section
- Regenerate curated data: script named in the data table below; update that folder's `README.md`
- Release: `pyproject.toml` version; see the eudoxys-package skill checklist

## Package

| Path | Purpose | Notes |
|---|---|---|
| `wecc/__init__.py` | package docs, re-exports | pdoc landing page |
| `wecc/cli.py` | CLI `main()` | entry point `wecc`; tested by `_test/test_cli.py`, `_test/test_weather.py`, `_test/test_loads.py`, `_test/test_model.py`, `_test/test_arras.py` |
| `wecc/model.py` | `Model`: build, solve, summarize, write; plants, DC lines | tested by `_test/test_model.py` |
| `wecc/network.py` | WECC part of the line catalog, unnamed substations, `DC_LINES` | uses `east.network`; tested by `_test/test_model.py` |
| `wecc/demand.py` | hourly county loads of a month, from 2018 profiles and Form 930 | slow on an empty cache; tested by `_test/test_model.py` |
| `wecc/plants.py` | plants in service in a month, from EIA Form 860M | tested by `_test/test_model.py` |
| `wecc/opf.py` | AC optimal power flow (IPOPT through CasADi) | tested by `_test/test_model.py` |
| `wecc/arras.py` | Arras project of a month | uses `east.arras`; tested by `_test/test_arras.py` |
| `wecc/README.md` | how the network model was made, and how it differs from `east` | copied into each project; packaged |
| `wecc/weather.py` | add/refresh county weather files (`wecc weather STATE YEAR`) | tested by `_test/test_weather.py`; needs NSRDB credentials to download |
| `wecc/loads.py` | add/refresh county load files (`wecc loads STATE YEAR`) via the `loads` package | tested by `_test/test_loads.py`; needs NSRDB credentials to build; reads `clusters.csv`, `clusters_harmonics.csv` |
| `wecc/clusters_harmonics.csv` | TSGAM `[yearly,weekly,daily]` harmonics of each cluster medoid | curated; MAPE rows of `loads/_explore/explore_estimator_clusters.csv` (eudoxys/loads `4d31711`) |

Add a row for each new module, naming the test that covers it.

## Tests and validation

| Path | Purpose | Notes |
|---|---|---|
| `wecc/_test/README.md` | how to run tests | |
| `wecc/_test/conftest.py` | cache location from env, small made-up network | |
| `wecc/_test/test_*.py` | tests | fast unless marked `network` |
| `wecc/_validate/README.md` | checks made on the full network model, results | run by hand |

## WECC estimate scripts

Copies of the `eudoxys/loads` maintenance scripts in `loads/wecc/` that
produced the WECC data below. Run from the folder
(`python3 wecc/<script>.py`); they are not importable modules and have no
tests.

| Path | Purpose | Notes |
|---|---|---|
| `wecc/wecc_estimate.py` | hourly 2018–2022 calibrated load of every WECC county | hours on an empty cache; writes `wecc_estimate.csv.gz` |
| `wecc/node_estimate.py` | WECC240 node loads from the county estimates | writes `node_estimate.csv.gz`, `node_estimate_cf.csv` |
| `wecc/county_dg_scale.py` | scales county PV to EIA small-scale solar | writes `county_dg_scaled.csv.gz`, `county_dg_scaling.csv` |

## Data

All data is checked in under `wecc/` (about 18.4 GB in 14,170 files, almost
all of it in `wecc/loads/`). Sizes are as checked in. None of it is listed in
`pyproject.toml` package-data, so it ships with a clone but not with
`pip install`. Don't read files over ~1 MB; use `head` or
`pandas.read_csv(..., nrows=5)`.

### WECC tables (`wecc/`)

Hourly data are indexed by a UTC `timestamp`; county columns are named
`County ST`.

| Path | Purpose | Notes |
|---|---|---|
| `wecc/clusters.csv` | county → cluster medoid (`county_st,medoid`) | curated; copy of `loads/clusters.csv`; read by `wecc/loads.py`, `wecc_estimate.py` |
| `wecc/county_mwh.csv` | monthly EIA 861M retail MWh allocated to each county | generated by `python3 -m loads.energy`; 0.4 MB |
| `wecc/county_cf.csv` | county share of state monthly energy | generated by `python3 -m loads.energy`; 0.4 MB |
| `wecc/county_dg.csv` | hourly county rooftop PV (MW, positive) 2018–2022 | generated from `dgen.csv.gz`; 82 MB, don't read |
| `wecc/county_dg.csv.gz` | compressed copy of `county_dg.csv` | read by `wecc_estimate.py`; 18 MB, don't read |
| `wecc/county_dg_scaled.csv.gz` | county PV scaled to EIA small-scale PV by state and year (MW, positive) | generated by `county_dg_scale.py`; 22 MB, don't read |
| `wecc/county_dg_scaling.csv` | state × year PV scale factors | generated by `county_dg_scale.py` |
| `wecc/dgen.csv.gz` | NREL dGen nodal DG | source of `county_dg.csv`; 13 MB, don't read |
| `wecc/eia_smallscale_pv.csv` | EIA small-scale PV GWh by state, 2018–2022 | curated; input to `county_dg_scale.py` |
| `wecc/wecc_estimate.csv.gz` | hourly calibrated gross load of the 407 WECC counties, 2018–2022 (MW) | generated by `wecc_estimate.py`; 65 MB, don't read |
| `wecc/node_estimate.csv.gz` | hourly WECC240 node load, 2018–2022 (MW, uncalibrated) | generated by `node_estimate.py`; 21 MB, don't read |
| `wecc/node_estimate_cf.csv` | county → node contribution factors (`county_st,node,cf,method`) | generated by `node_estimate.py` |

### County weather (`wecc/weather/`)

`ST` is a WECC state, `COUNTY` the `fips` county name with spaces replaced by
underscores. Every county of the 13 WECC states is covered, including those
outside WECC.

| Path | Purpose | Notes |
|---|---|---|
| `wecc/weather/*/*/W_*.csv.gz` | `ST/COUNTY/W_YYYY.csv.gz`: hourly NSRDB weather of a county and year | generated by `wecc weather ST YYYY`; 3,678 files, 317 MB (~85 kB each); 2018–2022 for all 734 counties, 2015–2017 and 2023–2025 for a few |

### County loads (`wecc/loads/`)

A snapshot of the `eudoxys/loads` cache (cache versions flattened), by state
and county as for weather. 2018 is the reference year.

| Path | Purpose | Notes |
|---|---|---|
| `wecc/loads/*/*/R.csv.gz` | hourly 2018 residential load (`loads.residential.Residential`) | `wecc loads ST 2018`; 734 files, 176 MB |
| `wecc/loads/*/*/C.csv.gz` | hourly 2018 commercial load (`loads.commercial.Commercial`) | `wecc loads ST 2018`; 734 files, 145 MB |
| `wecc/loads/*/*/T_elec_1h_training.csv.gz` | hourly 2018 sector loads and weather (`loads.total.Total` training data) | `wecc loads ST 2018`; 734 files, 176 MB |
| `wecc/loads/*/*/R??.csv.gz` | raw ResStock 2018 data by building type (`RSD`, `RSA`, `RSM`, `RMM`, `RMH`) | `wecc loads ST 2018`; only types present in the county; 2,846 files, 11.6 GB in all; don't read (up to ~10 MB each) |
| `wecc/loads/*/*/C??.csv.gz` | raw ComStock 2018 data by building type (`CLF` … `CMW`, see `loads.comstock.COMstock.BUILDING_TYPES`) | `wecc loads ST 2018`; only types present in the county; 4,971 files, 5.5 GB in all; don't read (up to ~3 MB each) |
| `wecc/loads/*/*/Estimate_2018-2022.csv.gz` | hourly uncalibrated `elec_total_MW` estimate 2018–2022 of a WECC county | cache of `wecc_estimate.py`; 407 files, 197 MB |
| `wecc/loads/*/*/20??/C.csv.gz` | stray commercial load files in year folders (`AZ/Apache/2020`, `CA/Alameda/2018`, `CA/Alameda/2022`) | 2018 data despite the folder name; not read by any code; 3 files |
| `wecc/loads/*/units.csv.gz` | Census housing units of each county of a state (`loads.units.Units`) | 13 files |
| `wecc/loads/*/MWH_2018-2022.csv` | monthly retail MWh of each county of a state (`loads.energy`) | 13 files, 0.4 MB total |
| `wecc/loads/*/CF_2018-2022.csv` | county share of state monthly energy (`loads.energy`) | 13 files, 0.4 MB total |
| `wecc/loads/*/T_2018-2022_None_1MS.csv.gz` | monthly county energy of a state (`loads.energy.Energy`) | 13 files, 0.4 MB total |
| `wecc/loads/agriculture.csv.gz` | NREL county agricultural energy, 2019 (`loads.agriculture`) | 5.8 MB |
| `wecc/loads/industry.csv.gz` | NREL county industrial energy, 2019 (`loads.industry`) | 4.2 MB |
| `wecc/loads/floorarea_2019.csv.gz` | OpenEI commercial floor area by county (`loads.floorarea`) | 0.2 MB |
| `wecc/loads/floorarea_region?_2019.csv.gz` | OpenEI commercial floor area by region (`loads.floorarea`) | 5 files |

## Repository

| Path | Purpose | Notes |
|---|---|---|
| `README.md` | user overview | |
| `CLAUDE.md` | assistant guidance | |
| `DESIGN.md` | package design | |
| `MANIFEST.md` | this file | |
| `CONTRIBUTING.md` | contributor guide | approved-issue rule |
| `TODO.md` | roadmap | |
| `pyproject.toml` | packaging | version here |
| `requirements.txt` | dependencies | |
| `Makefile` | `make docs` | |
| `LICENSE` | MIT | |
| `COPYRIGHT.md` | copyright notice | |
| `.gitignore` | | |
| `.gitattributes` | | |
| `wecc/.gitignore` | generated-output ignores | |
| `.github/workflows/*.yaml` | CI: tests, docs, approved-issue check | |
| `.github/check_manifest.py` | checks this file | |

## Don't read

`docs/` (generated), `.venv/`, caches, `**/__marimo__/` session files, and the data files marked "don't read" above (use `head`).
