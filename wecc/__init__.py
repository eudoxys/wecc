"""WECC data in support of other Eudoxys packages

Syntax
------

    wecc COMMAND [-h] [--version] [-d] [-w] [OPTIONS ...]
    wecc weather STATE YEAR [-r|--refresh] [-q|--quiet]
    wecc loads STATE YEAR [-r|--refresh] [-q|--quiet]
    wecc build [-t TIME] [-o FOLDER]
    wecc opf [-y YEAR] [-m MONTH]
    wecc arras [-y YEAR] [-m MONTH] [-r ROOT] [-n NAME] [-k KV] [--share SHARE]
               [--storage] [--overwrite]

Positional arguments
--------------------

  - `COMMAND`: one of

    - `weather`: add (or with `--refresh`, re-download) the county weather
      files `wecc/weather/STATE/COUNTY/W_YEAR.csv.gz` for every county of a
      WECC state, from NSRDB via the Eudoxys `weather` package (see
      `wecc.weather`)

    - `loads`: add (or with `--refresh`, rebuild) the county load files in
      `wecc/loads/STATE/COUNTY/` for every county of a WECC state, using the
      Eudoxys `loads` package: the 2018 reference data when `YEAR` is 2018,
      and the hourly load estimate `Estimate_YEAR.csv.gz` of each WECC county
      (see `wecc.loads`)

    - `build`: build the transmission network model for an hour, print
      its summary, and write its files (see `wecc.model`)

    - `opf`: run an AC optimal power flow at the hour of highest load of a month, and
      print the flow of the DC lines (see `wecc.model.optimize`)

    - `arras`: save a month as an Arras Energy project, for CVXOPF and
      QSTS, and print its path (see `wecc.arras`)

Optional arguments
------------------

  - `-d|--debug`: enable debug logging and traceback on exceptions

  - `-h|--help`: show this help message and exit

  - `-k|--kv`: lowest voltage of the Arras project, in kV (default 230)

  - `-m|--month`: month, 1 to 12 (default 8)

  - `-n|--name`: name of the Arras project (default `wecc_YYYY_MM`)

  - `-o|--output`: output folder of `build` (default `wecc_model`)

  - `--overwrite`: replace the models and data of an existing Arras project

  - `-r|--root`: folder of the Arras projects (default `~/arras-projects`)

  - `--share`: least share of an equivalent of lower-voltage lines in the Arras
    project (default 1/3; see `east.arras`)

  - `--storage`: put storage in service in the CVXOPF model

  - `-t|--time`: UTC hour for `build` (default is the hour of the highest load of August
    2025)

  - `-y|--year`: year, 2019 or later (default 2025)

  - `--version`: show the package version and exit

  - `-w|--warning`: enable warning messages from python

Description
-----------

`wecc` has county weather and load data of the western states (`wecc.weather`,
`wecc.loads`), and a transmission network model of the US part of WECC.

The network model has the nodes, lines, transformers, plants, and county loads
at 100 kV and above. It uses the methods of https://www.eudoxys.com/east, and
imports `east` for all that does not depend on the region. How it was made is
described in
[`wecc/README.md`](https://github.com/eudoxys/wecc/blob/main/wecc/README.md).

Given an hour from 2019 on, `wecc.model.Model` returns a network with an AC power flow
solution that is expected to satisfy:

  1. **Nodes.** Every node is a substation of the power line catalog, or a tap
     where three or more lines meet. A node has one bus per voltage, joined by
     transformers. All buses are connected.

  2. **Loads.** The load of every WECC county is assigned to buses in full. Taps
     have no load and no plants.

  3. **Power balance.** Generation equals load plus losses at every bus, to
     within 1e-6 per unit (100 MVA base).

  4. **Voltage.** Every bus is within 5% of nominal voltage.

  5. **DC lines.** What a DC line sends is what it delivers.

What is not promised
--------------------

  - Impedances, ratings, transformers, costs, power factors, and MVAr limits
    are typical values. The catalogs do not have them.

  - The transfers on the DC lines are optimal at the hour of highest load of the
    month, not measured.

  - Shunts are sized by the model so that voltages hold. They are not a record
    of installed equipment, and they fit the hour they were sized for.

  - Some branches exceed their assumed rating (see `Model.summary`), most of all
    at the highest load.

  - The dispatch is not historical. Wind, solar, and hydro plants have their
    measured output available, and all other plants are always available.

  - Canada, Mexico, and the ties to them, to the Eastern Interconnection, and to
    ERCOT are not included.

Data
----

`Model.write` writes these files:

  - `wecc_YYYY_MM.py`: PYPOWER case with the solved operating point. Units that are
    off have status 0.

  - `buses.csv`, `branches.csv`, `generators.csv`: see `wecc.model.Model`

  - `load_shares.csv`: share of each county's load at each bus

Units are in the column names. Impedances are per unit on a 100 MVA base.

```mermaid
flowchart LR
    lines[(powerlines)] --> network
    plants[(EIA Form 860M)] --> assemble
    f923[(EIA Forms 923 and 930)] --> Model
    network --> assemble
    loads --> demand --> assemble
    f930[(EIA Forms 930 and 861)] --> demand
    assemble --> opf[AC OPF] --> dc[DC line flows]
    dc --> Model
    dc --> arras
    assemble --> Model --> case[PYPOWER case and tables]
    assemble --> arras[Arras project of a month]
```

Citation
--------

To cite this dataset or package use the following:

  - Chassin, David P., "WECC data in support of other Eudoxys packages" (2026). URL:
    https://www.eudoxys.com/wecc.
"""

try:
    import importlib.metadata
    __version__ = importlib.metadata.version("wecc")
except Exception: # pylint: disable=broad-exception-caught
    __version__ = "dev"

# re-export the public API
from wecc.cli import main
from wecc.demand import demand
from wecc.model import Model
