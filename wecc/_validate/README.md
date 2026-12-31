Validation
----------

No comparison with independent data has been made yet: the flows, voltages, and
dispatch of the network model have not been checked against measurements or
published models. There is no pass/fail threshold. The checks below show only
that the model is consistent.

All were run on 2026-12-30 with the versions in `wecc/README.md` and `east` at
commit `905bea5`. No NSRDB credentials were available. `loads` asks for NSRDB
weather to make the cache key of the data center energy, so the 2018 reference
weather was used for the key. The energy itself uses the reference weather in
any case.

## Written case solves in PYPOWER

Does the written case give the model's solution in another program?

### Procedure

1. Build an hour, e.g., `wecc build -t "2018-10-28 09:00" -o light`.
2. Load `wecc_2018.py` and run `pypower.api.runpf` from the stored voltages.
3. Compare voltages and branch flows with `buses.csv` and `branches.csv`, and
   generator output with its limits.

### Results

All three converge. The largest differences are 0.00001 pu and 0.01 MW. No load is
shed.

| | summer peak | winter evening | lowest load |
|---|---|---|---|
| hour (UTC) | 2018-07-24 23:00 | 2018-01-02 02:00 | 2018-10-28 09:00 |
| load, GW | 148.3 | 100.2 | 50.2 |
| losses, GW | 6.4 | 3.2 | 2.5 |
| on the DC lines, GW | 4.9 | 3.6 | 3.5 |
| voltage, pu | 0.952–1.033 | 0.954–1.026 | 0.951–1.042 |
| capacitors, GVAr | 58 | 26 | 12 |
| reactors, GVAr | 12 | 19 | 20 |
| branches over rating, of 9,109 | 136 | 40 | 8 |
| largest excess over a generator limit | 0.4 MW, 5 MVAr | 0.1 MVAr | 0.4 MW |

## Effect of the steps that differ from `east`

Which of them does the solution need?

| Network and plants | Peak hour | Other hours tried |
|---|---|---|
| method of `east`, with unnamed substations | no AC solution | both solve |
| and with the output of wind, solar, and hydro in the hour | no AC solution | both solve |
| and without the mislabeled DC line | no AC solution | both solve |
| and with both DC lines | solves, voltage up to 1.11 pu | solve, except July 6 23:00 |
| and with the plants that ran in 2018 | solves, 0.952–1.033 pu | solve |
| same, but without the DC lines | no AC solution | not tried |

## Arras projects

Do all hours have a solution, and does QSTS give the one that `save` found?

### Procedure

1. Make the `study` of each month at 230 kV and above.
2. Save July, run `arras --run wecc_2018_07_qsts.glm` in `models`, and compare
   `outputs` with `data/wecc_2018_07_hours.csv`.
3. Solve the hour of highest load of the `.py` model with the CVXOPF solvers of
   Arras PyPower.

### Results

Every hour of all 12 months has a solution, with no load shed and every bus between
0.9 and 1.1 pu. Loads include what the DC lines send.

| Month | load, GW | losses, GW | voltage, pu | ratings raised |
|---|---|---|---|---|
| 1 | 64–113 | 2.1–3.1 | 0.967–1.020 | 10 |
| 2 | 61–124 | 1.9–3.6 | 0.963–1.032 | 11 |
| 3 | 58–106 | 1.9–3.0 | 0.972–1.018 | 4 |
| 4 | 58–112 | 1.9–3.2 | 0.940–1.036 | 8 |
| 5 | 56–123 | 2.2–3.4 | 0.961–1.020 | 11 |
| 6 | 57–142 | 2.2–4.2 | 0.956–1.021 | 24 |
| 7 | 60–153 | 1.8–5.8 | 0.938–1.034 | 52 |
| 8 | 59–147 | 1.8–4.5 | 0.954–1.032 | 37 |
| 9 | 57–136 | 1.7–3.4 | 0.955–1.036 | 22 |
| 10 | 54–110 | 1.7–3.1 | 0.954–1.017 | 12 |
| 11 | 55–104 | 1.7–3.0 | 0.967–1.034 | 7 |
| 12 | 67–115 | 1.7–3.6 | 0.934–1.037 | 8 |

Arras Energy 26.0.0 ran all 744 hours of July without a failure, in 28 minutes.
The lowest and highest voltage of each hour agree to the 4 decimals of the hours
file, and the total generation within 0.5 MW.

`CVXOPF-DC` and `CVXOPF-SOCP` (cvxopf 0.1.0) solve the hour of highest load in 5 s
each. The SOCP relaxation is not exact, so its voltages are not a power flow
solution. `CVXOPF-AC`, and windows of more than one hour, were not tried.

At 345 kV and above, the network has only 292 buses and 342 lines. July solves
there too.

### Known gaps

- The flows of the network at 230 kV and above have not been compared with those of
  the full model.
- 97 to 294 of the 1,641 buses need more reactive power in July than their
  generators and support have. The power flow does not enforce these limits.
