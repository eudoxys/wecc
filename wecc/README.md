# How the WECC model was made

This page follows the data from the original sources to the network in
`wecc.model.Model` and the Arras project written by `wecc.arras.save`. A copy is
in the `data` folder of each project.

The method is that of the Eastern Interconnection model. Its record,
[`east/README.md`](https://github.com/eudoxys/east/blob/main/east/README.md),
describes each step. This page gives the sources and counts for WECC, and the
steps that differ.

The catalogs give where lines and plants are, how large they are, and what they
connect. They do not give impedances, ratings, transformers, shunts, costs, or
reactive limits. Those are **assumptions**, listed [below](#assumptions).

## Original sources

| Data | Original source | Read from | Retrieved |
|---|---|---|---|
| Power lines, power plants | HIFLD layers, dated up to June 2022 (see `east/README.md`) | `infrastructure/` of the Eudoxys data archive | 2026-12-30 |
| County boundaries | US Census Bureau 2017 cartographic boundaries | `east` package | 2026-12-30 |
| Interconnection of each county | [`fips`](https://www.eudoxys.com/fips) 26.12.0 | package | 2026-12-30 |
| County loads, 2018 | [`loads`](https://www.eudoxys.com/loads) 26.12.0, commit `4b3609f`: all sectors, data centers included | package and archive | 2026-12-30 |
| Monthly generation of each plant, 2018 | [EIA Form 923](https://www.eia.gov/electricity/data/eia923/) | [`eia`](https://www.eudoxys.com/eia) | when a model is built |
| Hourly generation by fuel, 2018 | [EIA Form 930](https://www.eia.gov/electricity/gridmonitor/), from July 2018 | `eia` | when a model is built |

## Steps that differ from `east`

| Step | `east` | `wecc` | Why |
|---|---|---|---|
| Unnamed points where lines meet | junctions, without plants or load | substations | In the West, the catalog has no name for 173 of them, e.g., at Diablo Canyon and Moss Landing. The mean distance from a plant to its substation, weighted by capacity, falls from 5.4 to 3.3 km. |
| DC lines | left out | two are fixed transfers | Without the Pacific DC Intertie and the Intermountain line, the peak hour has no AC solution. |
| Intermountain-Adelanto line | | removed from the AC lines | The catalog marks this DC line as AC. |
| Plants in service | operating or on standby in the catalog | also those with generation in 2018 in Form 923 | The catalog is of 2022. This adds 123 plants, 7.8 GW, e.g., Navajo, Boardman, and Inland Empire. |
| Wind, solar, and hydro in `Model` | mean of the year | their 2018 output in that hour, as in `east.arras` | With the means, 146 GW is available for a load of 148 GW. |
| Geothermal plants | none | a technology of their own | 58 plants, 2.5 GW, would otherwise be dispatched last. |
| County load corrections | three | none | The errors in `loads` are fixed. |
| Texas counties on ERCOT | left out | not needed | El Paso is the only Texas county that `fips` labels `WECC`. |
| Lowest voltage of an Arras project | 345 kV | 230 kV | At 345 kV only 292 buses are left. |

## Building the full model

**1. Network** (`wecc.network`, `east.network`). Lines of 100 kV and above with
both ends in the 407 counties that `fips` labels `WECC`. The largest connected
network is kept, which has 97% of the line length. It has 5,131 substations and
1,349 taps where three or more lines meet.

**2. Buses and transformers.** 7,496 buses, 8,093 lines (149,700 km), and 1,016
transformers.

**3. Generators.** 2,727 plants, 219.7 GW. 625 connect to the substation that
their catalog row names, and the rest to the nearest one that can carry them.

| Technology | Plants | GW | | Technology | Plants | GW |
|---|---|---|---|---|---|---|
| hydro (with pumped storage) | 592 | 55.3 | | gas steam | 14 | 3.5 |
| gas combined cycle | 153 | 54.0 | | geothermal | 58 | 2.5 |
| coal | 44 | 29.0 | | biomass | 159 | 1.9 |
| gas turbine | 277 | 24.1 | | oil | 36 | 0.8 |
| wind | 283 | 20.8 | | other | 21 | 0.4 |
| solar | 1,061 | 19.9 | | battery | 26 | 0.2 |
| nuclear | 3 | 7.3 | | | | |

**4. County loads** (`wecc.demand`). 752 TWh in 2018, with a peak of 148.3 GW on
July 24 at 23:00 UTC and a minimum of 50.2 GW on October 28 at 09:00 UTC.

**5. Loads at buses.** As in `east`. Counties with no substation are served from
the nearest one, up to 127 km away. The limit on the load of a bus moves 0.24 GW,
up to 80 km.

**6. DC lines** (`wecc.model.add_dc_lines`). Each is a load at one end and a
generator with no cost at the other. In a month, it carries its largest transfer
times the ratio of the highest load of the month to that of the year.

| Line | From | To | Largest transfer |
|---|---|---|---|
| Pacific DC Intertie | Celilo | Sylmar West | 3,100 MW |
| Intermountain | Intermountain | Adelanto | 1,800 MW |

**7. Solution** (`wecc.model.Model`). As in `east`: a least-cost DC dispatch,
shunts sized to hold voltage, and an AC power flow.

## Making an Arras project

`wecc.arras.save(month)` or `wecc arras --month MONTH` follows steps 7 to 9 of
`east/README.md`, with the files named `wecc_2018_MM`. For July, the network at
230 kV and above has 1,641 buses, 1,887 lines, 158 transformers, and 154
equivalents of lower-voltage lines. The ratings of 52 branches are raised. The
loads in the project files include what the DC lines send.

## Assumptions

All assumptions of `east` apply (see its `DESIGN.md`), and these are added:

| Item | Value | Set in |
|---|---|---|
| Largest transfer on each DC line | in the table above | `wecc.network.DC_LINES` |
| Transfer in a month | in proportion to the highest load of the month | `wecc.model.add_dc_lines` |
| Direction of DC transfers | always north to south | `wecc.network.DC_LINES` |
| Losses on DC lines | none | `wecc.model.add_dc_lines` |
| Marginal cost of geothermal plants | $5/MWh | `wecc.model.GEOTHERMAL` |

## What to be careful about

- **The model has not been compared with measured flows or voltages**, and its
  dispatch is least cost, not what happened in 2018.
- **Canada and Mexico are not included**, and neither are imports from them and
  exports to them.
- **Local overloads.** At the peak, 136 branches exceed their assumed rating, and
  23 exceed it by half or more. Eight of these are in Los Angeles County. The
  highest is a 0.3 km line at the Newman plant in El Paso, at 5 times its rating.
- **Plants that opened after 2018** are included if the catalog has them.

The checks that were made are in
[`wecc/_validate/README.md`](https://github.com/eudoxys/wecc/blob/main/wecc/_validate/README.md),
and the reasons for each choice in
[`DESIGN.md`](https://github.com/eudoxys/wecc/blob/main/DESIGN.md).
