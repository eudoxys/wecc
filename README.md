<!--
Template for a new Eudoxys package; delete this comment once filled in.
Follow the eudoxys-package skill (github.com/eudoxys/claude), section 13.

1. (Done) Template placeholders replaced: package `wecc`, env prefix `WECC`,
   year 2026; folder renamed to `wecc/`.
2. Fill in the prose placeholders in README.md, CLAUDE.md, DESIGN.md (or
   delete it if the design fits in the package docstring), and TODO.md.
3. Enable GitHub Pages (source: GitHub Actions).
4. Run `pytest`, `make docs`, and `python .github/check_manifest.py`.
-->

[![Validation](https://github.com/eudoxys/wecc/actions/workflows/validate.yaml/badge.svg)](https://github.com/eudoxys/wecc/actions/workflows/validate.yaml)
[![Documentation](https://github.com/eudoxys/wecc/actions/workflows/deploy-pages.yaml/badge.svg)](https://github.com/eudoxys/wecc/actions/workflows/deploy-pages.yaml)

WECC data in support of other Eudoxys packages

`wecc` holds hourly weather and electric loads of the counties in the western
states, and builds a substation-level transmission model of the US part of WECC at
100 kV and above. The model uses the methods of
[`east`](https://github.com/eudoxys/east): it takes power lines from the
[Eudoxys data archive](https://github.com/eudoxys/archive), plants and measured
demand from EIA, and county load profiles from
[`loads`](https://github.com/eudoxys/loads), finds a least-cost dispatch for
any hour from 2019 (default August 2025), solves the AC power flow, and writes a PYPOWER case. It also
saves a month as an [Arras Energy](https://github.com/arras-energy/arras)
project.

The catalogs have no impedances, ratings, transformers, or shunts, so the model
uses typical values and sizes its own shunts. See [DESIGN.md](DESIGN.md) for the
assumptions, and [wecc/README.md](wecc/README.md) for how the model was made.

# Documentation

See https://www.eudoxys.com/wecc

# Installation

Install using Eudoxys Package Manager:

    pip install --upgrade eudoxys
    epm install wecc

Install using `pip`:

    pip install git+https://github.com/eudoxys/wecc

# Maintenance

## Update docs

    make docs

## Run tests

    pip install -e . pytest
    pytest

The tests need no network or credentials and take about a minute; see
[`wecc/_test/README.md`](wecc/_test/README.md).

## Cache build

The first `wecc build` downloads the line and plant catalogs (about 40 MB), the
2018 loads of 407 counties, and EIA Forms 860M, 861, 923, and 930. This takes about
five minutes. Two keys are needed: `eia` needs an EIA API key for Form 930 (see
[`eia`](https://www.eudoxys.com/eia)), and `loads` needs NSRDB credentials to
calculate the data center loads the first time (see
[`weather`](https://www.eudoxys.com/weather)). To read the county loads again, run

    python3 -c "from wecc.demand import profiles; profiles(refresh=True)"

# Examples

## Command line

Build the transmission model at the hour of the highest load of August 2025:

    wecc build -o peak

This writes the case and tables to `peak`, and prints

    time                       2025-08-22 00:00:00+00:00
    nodes                                           6480
    buses                                           7496
    lines                                           8093
    transformers                                    1016
    generators                                      3621
    capacity_GW                                  262.753
    dc_lines_MW                                   5465.0
    shed_MW                                          0.0
    converged                                       True
    load_GW                                    134.49826
    losses_GW                                   3.393803
    V_min                                       0.957295
    V_max                                       1.018871
    buses_outside_0.95_1.05                            0
    capacitor_GVAr                               37.2522
    reactor_GVAr                                 22.1752
    shunts                                          1382
    branches_over_rating                              80

Use `-t` for another hour (UTC), e.g., `wecc build -t "2025-08-10 11:00" -o low`.

Find the optimal flow of the DC lines at the peak of a month, with an AC optimal
power flow of the full network:

    wecc opf --year 2025 --month 8

Save August 2025 as the Arras project `~/arras-projects/wecc_2025_08`, and open it:

    wecc arras --year 2025 --month 8
    ulimit -n 4096
    arras wecc_2025_08

The first command takes about five minutes. The `ulimit` command is needed on
macOS, because QSTS opens about 2,400 files.

Add the weather or load files of a state and year:

    wecc weather NV 2023
    wecc loads NV 2018

## Python

    from wecc import Model
    model = Model()
    print(model.buses[["name","base_kV","load_MW","Vm_pu"]])
    model.write("peak")

The AC power flow must start from the voltages stored in the case.

## Acknowledgments

- This work was authored in part for the U.S. Department of Energy (DOE) by the National Laboratory of the Rockies under Contract No. DE-AC36-08GO28308 through a grant from the Grid Controls and Communications Devision and by Lawrence Livermore National Laboratory under Contract DE-AC52-07NA27344 through a grant from the Advanced Grid Modeling Program.
