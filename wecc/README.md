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
| Power lines, and the substation names of plants | HIFLD layers, dated up to June 2022 (see `east/README.md`) | `infrastructure/` of the Eudoxys data archive | 2026-12-30 |
| County boundaries | US Census Bureau 2017 cartographic boundaries | `east` package | 2026-12-30 |
| Interconnection of each county | [`fips`](https://www.eudoxys.com/fips) 26.12.0 | package | 2026-12-30 |
| County load profiles, 2018 | [`loads`](https://www.eudoxys.com/loads) 26.12.0, commit `4b3609f`: all sectors, data centers included | package and archive | 2026-12-30 |
| Hourly demand by balancing authority, and generation by fuel, of the month | [EIA Form 930](https://www.eia.gov/electricity/gridmonitor/) | [`eia`](https://www.eudoxys.com/eia) | 2026-12-31 for August 2025 |
| Counties and sales of each utility | [EIA Form 861](https://www.eia.gov/electricity/data/eia861/) of the year | `eia` | 2026-12-31 for 2025 |
| Generators in service in the month | [EIA Form 860M](https://www.eia.gov/electricity/data/eia860m/) | `eia` | 2026-12-31 for August 2025 |
| Generation of each plant in the month | [EIA Form 923](https://www.eia.gov/electricity/data/eia923/) | `eia` | 2026-12-31 for August 2025 |

## Steps that differ from `east`

These are the differences from `east` 26.12 (commit `905bea5`), which is for 2018.

| Step | `east` | `wecc` | Why |
|---|---|---|---|
| Period | 2018 | any month from 2019, by default August 2025 | |
| County loads | `loads.Total` for 2018 | the 2018 profiles, scaled in each hour to the measured demand of each balancing authority | `loads` has no 2025 loads |
| Plants | catalog of 2022 | Form 860M of the month, one row per plant and technology | The catalog lacks about 25 GW of solar and 22 GW of batteries, and has plants that have retired. |
| Unnamed points where lines meet | junctions, without plants or load | substations | In the West, the catalog has no name for 173 of them, e.g., at Diablo Canyon and Moss Landing. |
| DC lines | left out | two are fixed transfers, set by an AC optimal power flow | They carry 5.5 GW at the peak. |
| Intermountain-Adelanto line | | removed from the AC lines | The catalog marks this DC line as AC. |
| Wind, solar, and hydro in `Model` | mean of the year | their output in that hour, as in `east.arras` | At the peak, hydro and solar are far above their mean. |
| Geothermal plants | none | a technology of their own | They would otherwise be dispatched last. |
| Texas counties on ERCOT | left out | not needed | El Paso is the only Texas county that `fips` labels `WECC`. |
| Lowest voltage of an Arras project | 345 kV | 230 kV | At 345 kV only 292 buses are left. |

## Building the full model

The numbers are for August 2025.

**1. Network** (`wecc.network`, `east.network`). Lines of 100 kV and above with
both ends in the 407 counties that `fips` labels `WECC`. The largest connected
network is kept, which has 97% of the line length. It has 5,131 substations and
1,349 taps where three or more lines meet.

**2. Buses and transformers.** 7,496 buses, 8,093 lines (149,700 km), and 1,016
transformers.

**3. Generators** (`wecc.plants`). 3,621 plants, 262.8 GW. 621 connect to the
substation that the catalog names, and the rest to the nearest one that can carry
them.

| Technology | Plants | GW | | Technology | Plants | GW |
|---|---|---|---|---|---|---|
| hydro (with pumped storage) | 565 | 50.5 | | gas steam | 28 | 7.7 |
| gas combined cycle | 134 | 49.2 | | nuclear | 3 | 7.3 |
| solar | 1,579 | 45.5 | | geothermal | 62 | 2.6 |
| wind | 329 | 30.6 | | biomass | 143 | 1.4 |
| gas turbine | 349 | 24.3 | | oil | 45 | 0.8 |
| battery | 324 | 21.8 | | other | 24 | 0.4 |
| coal | 36 | 20.6 | | | | |

**4. County loads** (`wecc.demand`). 74.2 TWh in the month, with a peak of 134.5 GW
on August 22 at 00:00 UTC (17:00 PDT on August 21) and a minimum of 72.4 GW. This
is the demand that 28 balancing authorities reported, less 3% for transmission
losses. At the peak they reported 138.7 GW.

A county is divided among the authorities whose utilities serve it. The scale from
the 2018 profile to the measured demand is 0.86 to 1.73, except for the public
utility districts of Grant and Douglas Counties, WA (3.5), where data centers were
built after 2018.

**5. Loads at buses.** As in `east`. Counties with no substation are served from
the nearest one, up to 127 km away. The limit on the load of a bus moves 0.07 GW,
up to 54 km.

**6. DC lines** (`wecc.model.optimize`, `wecc.opf`). An AC optimal power flow of
the full network at the hour of highest load decides their flow. It has real and
reactive balance at all 7,496 buses, voltage from 0.95 to 1.05 pu, and the limits
of plants, branches, and DC lines. A rating can be exceeded for $200/MVAh.

| Line | From | To | Limits, MW | Flow, MW |
|---|---|---|---|---|
| Pacific DC Intertie | Celilo | Sylmar West | -3,100 to 3,220 | 3,065 |
| Intermountain | Intermountain | Adelanto | -1,400 to 2,400 | 2,400 |

These flows are used in every hour of the month (`wecc.network.DC_TRANSFERS`). In
the model, a DC line is a load at one end and a generator at the other.

**7. Solution** (`wecc.model.Model`). As in `east`: a least-cost DC dispatch,
shunts sized to hold voltage, and an AC power flow.

## Making an Arras project

`wecc.arras.save(year,month)` or `wecc arras --year YEAR --month MONTH` follows
steps 7 to 9 of `east/README.md`, with the files named `wecc_YYYY_MM`. For August
2025, the network at 230 kV and above has 1,641 buses, 1,887 lines, 158
transformers, and 154 equivalents of lower-voltage lines. The ratings of 11
branches are raised. The loads in the project files include what the DC lines
take. In the CVXOPF model, the output of a DC line is fixed (`Pmin` is `Pmax`).

Wind, solar, and hydro limits follow the month's measured output. The output of all
other plants is least cost, not what was measured.

## Assumptions

All assumptions of `east` apply (see its `DESIGN.md`), and these are added:

| Item | Value | Set in |
|---|---|---|
| Transmission losses in reported demand | 3% | `wecc.demand.LOSSES` |
| Division of counties among balancing authorities | by service territory and sales, then fitted | `wecc.demand.authorities` |
| Limits of the DC lines | path ratings | `wecc.network.DC_LINES` |
| DC flow in a month | constant, that of the peak hour | `wecc.model.dc_transfers` |
| Losses on DC lines | none | `wecc.model.add_dc_lines` |
| Price of exceeding a rating in the optimal power flow | $200/MVAh | `wecc.opf.OVERLOAD` |
| Marginal cost of geothermal plants | $5/MWh | `wecc.model.GEOTHERMAL` |

## What to be careful about

- **Dispatch is least cost.** In August 2025 it gives 55% more coal generation than
  was measured, and 10% less from gas. See `wecc/_validate/README.md`.
- **Flows and voltages have not been compared with measurements.**
- **DC flow is constant.** The optimum is lower in hours of low load, e.g., 1,536 MW
  on the Pacific line at 12:00 UTC on August 22.
- **Batteries and pumped storage are out of service**, as in `east`. The authorities
  reported 1.8 GW from batteries at the peak hour, and more in the evening.
- **The lines are of 2022.** Lines built after that are missing.
- **Data centers built after 2018** raise the load of a whole balancing authority,
  not of their county.
- **Canada and Mexico are not included**, and neither are imports from them and
  exports to them.
- **Local overloads.** At the peak, 80 branches exceed their assumed rating, 4 of
  them by half or more.

The checks that were made are in
[`wecc/_validate/README.md`](https://github.com/eudoxys/wecc/blob/main/wecc/_validate/README.md),
and the reasons for each choice in
[`DESIGN.md`](https://github.com/eudoxys/wecc/blob/main/DESIGN.md).
