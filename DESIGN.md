# eudoxys/wecc — package design (draft 2)

Status: network model proposed, 2026-12-30 (to be reviewed)

## Purpose

`wecc` provides hourly weather and loads of the counties in the 13 western
states, and a substation-level transmission model of the US part of WECC for any
hour of 2018. This document covers the transmission model. The county data are
described in `wecc.weather`, `wecc.loads`, and `MANIFEST.md`.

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
| 5 | The Pacific DC Intertie and the Intermountain DC line are fixed transfers: a load at one end and a generator at the other. Changes East #7. `east.dispatch` cannot decide the flow of a DC line. |
| 6 | A DC line carries its largest transfer times the ratio of the highest load of the month to that of the year. It is constant in a month, so that `Model` and Arras projects agree. |
| 7 | Plants that Form 923 shows generating in 2018 are in service whatever their status in the catalog. Changes East #8. |
| 8 | Wind, solar, and hydro in `Model` have their 2018 output of the hour (East #15), not the mean of the year. |
| 9 | Geothermal plants are a technology of their own. |
| 10 | Loads are `loads.Total` without corrections, data centers included. |
| 11 | The boundary rules for Texas (East #8 and #10b) are not used. |
| 12 | An Arras project holds the network at 230 kV and above. Changes East #13. |

## Conventions inherited from sibling packages

- Times are UTC, hour-beginning. Units are in column names.
- Bus and node numbers start at 1 and are positions in their table.
- PYPOWER cases follow `pptools`, including `geodata` and `geotags`.

## Module layout

```
wecc/
  model.py       Model(time): builds and solves the model; summary(), write()
  network.py     network(county): substations and lines; DC_LINES
  demand.py      demand(): hourly county loads
  arras.py       study(month), save(month): Arras project
  README.md      how the model was made, from the original sources
  weather.py     update(state,year): county weather files
  loads.py       update(state,year): county load files
  cli.py         wecc weather, loads, build, arras
```

## Assumptions (not in the catalogs)

Those of `east`, and:

| Item | Value | Where to change it |
|---|---|---|
| Largest transfer on each DC line | 3,100 and 1,800 MW, north to south | `network.DC_LINES` |
| Transfer in a month | in proportion to the highest load of the month | `model.add_dc_lines` |
| Marginal cost of geothermal plants | $5/MWh | `model.GEOTHERMAL` |

## Dependencies and gaps in sibling packages

| need | status |
|---|---|
| network, dispatch, power flow, Arras project | `east` ✔ |
| DC lines whose flow the dispatch decides | none in `east`; decision 5 |
| geothermal plants | none in `east`; decision 9 |
| county loads without NSRDB credentials | `loads` asks for NSRDB weather only to make a cache key (`listed_energy`) |

## Known issues to handle

- Some lines are overloaded at the peak, most of all near Los Angeles and El
  Paso, where the catalog has too few lines or its typical ratings are too low.
- The Trans Bay Cable and the ties to Canada and Mexico are left out.

There is no pass/fail validation threshold yet.

## Open questions

1. Should the dispatch decide the flow of DC lines? This needs a change in `east`.
2. Should the choices in decisions 3, 7, and 8 also be made in `east`?
3. Should imports from Canada be added from EIA Form 930?
4. Should the model be compared with `wecc240`, or with published path flows?
