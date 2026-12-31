# eudoxys/wecc — package design (draft 3)

Status: network model proposed, 2026-12-31 (to be reviewed)

## Purpose

`wecc` provides hourly weather and loads of the counties in the 13 western
states, and a substation-level transmission model of the US part of WECC for any
hour from 2019, by default in August 2025. This document covers the transmission
model. The county data are described in `wecc.weather`, `wecc.loads`, and
`MANIFEST.md`.

Coverage of the model: the 407 counties that `fips` labels `WECC`. Excluded:
Canada, Mexico, the ties to them and to the other interconnections, and lines
below 100 kV.

## Decisions settled

The decisions of [`east`](https://github.com/eudoxys/east/blob/main/DESIGN.md)
apply, except where a row here says otherwise. "East #4" is decision 4 there.

| # | Decision |
|---|---|
| 1 | The model imports `east` for all that does not depend on the region, and does not copy it. A correction in `east` then applies to both. The cost is that a change in `east` can break `wecc`. |
| 2 | WECC counties are passed to `east.network.network` with the label `EAST`, and all others with `ERCOT`, because it selects by these labels. |
| 3 | An unnamed point (`NOT AVAILABLE`) that stays on the network is a substation. Only points that the catalog names `TAPnnn` are junctions. Changes East #4. |
| 4 | The Intermountain-Adelanto line is removed, because it is a DC line that the catalog marks as AC. |
| 5 | The Pacific DC Intertie and the Intermountain DC line are fixed transfers: a load at one end and a generator at the other, which always runs. Changes East #7. |
| 6 | An AC optimal power flow of the full network at the hour of highest load sets the transfers of a month. They are constant in the month, so that `Model` and Arras projects agree. `DC_TRANSFERS` keeps the result, and other months are calculated when needed. |
| 7 | Plants are those of EIA Form 860M in the month. Changes East #8. |
| 8 | Wind, solar, and hydro in `Model` have their output of the hour (East #15), not the mean of the year. |
| 9 | Geothermal plants are a technology of their own. |
| 10 | County loads are the 2018 profiles of `loads.Total`, scaled in each hour to the demand of each balancing authority on EIA Form 930. |
| 11 | The boundary rules for Texas (East #8 and #10b) are not used. |
| 12 | An Arras project holds the network at 230 kV and above. Changes East #13. |
| 13 | The default month is August 2025. The first year is 2019, the first full year of Form 930. |
| 14 | IPOPT, from the `casadi` package, solves the optimal power flow. The PYPOWER solver gives the same result, but takes 12 minutes instead of 10 seconds. |

## Conventions inherited from sibling packages

- Times are UTC, hour-beginning. Units are in column names.
- Bus and node numbers start at 1 and are positions in their table.
- PYPOWER cases follow `pptools`, including `geodata` and `geotags`.

## Module layout

```
wecc/
  model.py       Model(time): builds and solves the model; optimize(): DC line flows
  opf.py         solve(): AC optimal power flow
  network.py     network(county): substations and lines; DC_LINES, DC_TRANSFERS
  plants.py      inventory(year,month): plants in service
  demand.py      demand(year,month): hourly county loads
  arras.py       study(year,month), save(year,month): Arras project
  README.md      how the model was made, from the original sources
  weather.py     update(state,year): county weather files
  loads.py       update(state,year): county load files
  cli.py         wecc weather, loads, build, opf, arras
```

## Assumptions (not in the catalogs)

Those of `east`, and those in `wecc/README.md`.

## Dependencies and gaps in sibling packages

| need | status |
|---|---|
| network, dispatch, power flow, Arras project | `east` ✔ |
| a year other than 2018 | `east.arras` has a fixed year, which `wecc.arras.Study` replaces while it runs |
| DC lines that always run, and whose flow is decided | none in `east`; decisions 5 and 6 |
| geothermal plants | none in `east`; decision 9 |
| county loads without NSRDB credentials | `loads` asks for NSRDB weather only to make a cache key (`listed_energy`) |
| Form 930 without an API key | `eia` needs a key from 2019 on; the same data are in public six-month files |

## Known issues to handle

- Some lines are overloaded at the peak, where the catalog has too few lines or its
  typical ratings are too low.
- The Trans Bay Cable and the ties to Canada and Mexico are left out.

There is no pass/fail validation threshold yet.

## Open questions

1. Should the dispatch follow the recorded output of all plants, not only wind,
   solar, and hydro? That would remove the excess of coal.
2. Should the parts for recent years be shared with `east`?
3. Should the flow of the DC lines change by the hour?
4. Should batteries follow their recorded output?
5. Should imports from Canada be added from EIA Form 930?
6. Should the model be compared with `wecc240`, or with published path flows?
