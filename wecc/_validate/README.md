Validation
----------

There is no pass/fail threshold yet. Flows and voltages have not been compared with
measurements or published models. The checks below show that the model is
consistent, and compare its generation by fuel with EIA data.

All were run on 2026-12-31 for August 2025, with the versions in `wecc/README.md`.
No credentials were available, which changed two inputs of the run:

  - `eia` reads Form 930 from the EIA API, with a key. Here, the same records were
    taken from the public file `EIA930_BALANCE_2025_Jul_Dec.csv`.

  - `loads` asks for NSRDB weather to make the cache key of the data center
    energy. Here, the 2018 reference weather was used for the key. The energy
    itself uses the reference weather in any case.

## DC line flow

Is the result of `wecc.model.optimize` an optimum, and how much does it depend on the
assumptions?

### Procedure

1. Run `wecc opf --year 2025 --month 8`.
2. Give the plant output, voltages, shunts, and DC flows to `pypower.api.runpf`.
3. Solve the same problem with `pypower.api.runopf` (solver PIPS), with the ratings
   raised by the overloads of step 1, starting from the result of step 1.
4. Change one assumption at a time, and run `optimize` again.

### Results

| | IPOPT (`wecc.opf`) | PIPS (PYPOWER) |
|---|---|---|
| Pacific DC Intertie, MW | 3,065.1 | 3,065.2 |
| Intermountain, MW | 2,400.0 | 2,400.0 |
| cost, $/h | 2,497,925 | 2,497,690 |

The load is 134.5 GW and the losses 3.3 GW. The power balance is met to 1e-6 MVA. The
PYPOWER power flow differs by at most 0.001 pu, 0.005 degrees, and 0.03 MVA. 22 of 9,109
branches exceed their rating, by 1,141 MVA in all.

| Change | Pacific, MW | Intermountain, MW |
|---|---|---|
| none | 3,065 | 2,400 |
| start from no DC flow, or from the limits | 3,207, 3,075 | 2,400 |
| price of overloads $100, $1,000, $4,000 | 3,022, 3,118, 2,914 | 2,400 |
| voltage 0.90 to 1.10 pu, 0.97 to 1.05 pu | 3,041, 3,128 | 2,400 |
| batteries give the reported 1.8 GW | 2,860 | 2,400 |
| coal 30% more expensive, or gas combined cycle | 3,102, 2,894 | 2,400 |

The start matters because the shunts are sized there. The cost, overloads included,
is flat near the optimum: $2,725,500/h at 3,065 MW, $2,726,600 at 2,500 MW, and
$2,776,800 with no flow on the Pacific line.

| Other hours (UTC) | Pacific, MW | Intermountain, MW |
|---|---|---|
| August 21 22:00 | 2,608 | 2,400 |
| August 22 02:00 | 2,833 | 2,400 |
| August 22 04:00 | 2,797 | 2,400 |
| August 22 12:00 | 1,536 | 1,596 |
| August 10 11:00 | 2,605 | 1,950 |

## Written case solves in PYPOWER

`wecc build` for the hour of highest load, solved with `pypower.api.runpf`: it converges,
and differs by less than 0.00001 pu and 0.001 MW. Losses are 3.4 GW, no load is shed,
voltage is 0.957 to 1.019 pu, and 80 branches exceed their rating.

## Arras project

### Procedure

1. Save August 2025 at 230 kV and above.
2. Run `arras --run wecc_2025_08_qsts.glm` in `models`, and compare `outputs` with
   `data/wecc_2025_08_hours.csv`.
3. Solve the hour of highest load of the `.py` model with the CVXOPF solvers of
   Arras PyPower.

### Results

Every one of the 744 hours has a solution, and no load is shed.

| | lowest | mean | highest |
|---|---|---|---|
| load, with the 5.5 GW that the DC lines take, GW | 77.9 | 105.2 | 140.0 |
| losses, GW | 1.5 | 2.3 | 3.7 |
| lowest voltage, pu | 0.939 | 0.964 | 0.981 |
| highest voltage, pu | 1.009 | 1.031 | 1.100 |
| branches over their catalog rating | 3 | 19 | 38 |

One bus is just above 1.1 pu in one hour (August 8 01:00). The DC lines deliver at
least 99.5% of what they take, because losses are shared among all generators.

Arras Energy 26.0.0 ran all 744 hours without a failure, in 21 minutes. The lowest
and highest voltage of each hour agree to the 4 decimals of the hours file, and the
total generation within 0.5 MW.

`CVXOPF-DC` and `CVXOPF-SOCP` (cvxopf 0.1.0) solve the hour of highest load. The SOCP
relaxation is not exact, so its voltages are not a power flow solution.
`CVXOPF-AC`, and windows of more than one hour, were not tried.

## Generation by fuel

Mean of August 2025, GW. The measured values are the sum of the balancing
authorities in the regions CAL, NW, and SW on Form 930.

| | model | Form 930 |
|---|---|---|
| gas | 34.5 | 38.3 |
| coal | 18.7 | 12.0 |
| hydro | 16.3 | 16.7 |
| solar | 15.0 | 14.2 |
| wind | 7.8 | 9.3 |
| nuclear | 7.2 | 7.1 |

Coal is too high because the dispatch is least cost, and coal costs less than gas in
`east.attach.COST`.

### Known gaps

- The flows of the network at 230 kV and above have not been compared with those of
  the full model.
- 98 to 322 of the 1,641 buses need more reactive power than their generators and
  support have. The power flow does not enforce these limits.
- Only August 2025 has been run.
