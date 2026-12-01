# Study 3. Coverage of a candidate 80 % band for the twin's 5 min forecast

**Date.** Protocol saved 26 November 2026, 18:16:14 CST (`PROTOCOL_3.md`). Run started 26 November 2026, 18:17:02 CST, and took 27 s on 8 processes. Desktop simulation, not treatment guidance.

**What was run.** `study3_band.py` reran Study 2 unchanged (1,000 patients of `common.population()`, seed 501013; four scenarios ramp, sudden, transient, faults; wander `off` and `on`; same flight seeds, twin, dosing path and forecasts, imported from `study2_virtual.py`). It then applied the band rule fixed in `PROTOCOL_3.md`: calibration half = even patient index (500), test half = odd index (500); q10 and q90 of the pooled signed errors (truth minus forecast) on the calibration half; band = [forecast + q10, forecast + q90]; coverage = share of test-half pairs with the truth inside the band. Intervals: 95 % percentile bootstrap over the 500 test patients, 2,000 resamples, seed 20261126, calibration held fixed.

**Checks.**
- Replica check of `fly_logged` against `bench.fly_approval`: passed on 20 flights.
- Reproduction of Study 2 (mean over patients of per-patient MAE, mmHg): wander off twin 1.827, slope off 1.787, no change 1.752 (Study 2: 1.83, 1.79, 1.75; match to two decimals, and to three decimals with `study2.json`). Wander on 6.200, 4.491, 5.184, also equal to `study2.json`. Forecast counts 433,710 (off) and 433,676 (on), as in Study 2.
- Primary coverages and quantiles were recomputed from `study3_pairs.csv` in a separate script and agreed to four decimals.

## Coverage of the candidate band, test half

| Calibrated / tested | Form | Coverage | 95 % interval | Band width (mmHg) | q10, q90 (mmHg) | Reading |
|---|---|---:|---|---:|---|---|
| off / off | Twin as specified | 80.7 % | 80.3 to 81.1 | 4.87 | -1.07, +3.81 | meets the VT-04 window |
| off / off | Slope term off | 80.9 % | 80.3 to 81.4 | 6.17 | -3.86, +2.31 | meets the VT-04 window |
| on / on | Twin as specified | 80.6 % | 79.9 to 81.3 | 18.94 | -6.24, +12.70 | meets the VT-04 window |
| on / on | Slope term off | 80.5 % | 79.8 to 81.2 | 14.28 | -7.67, +6.61 | meets the VT-04 window |
| off / on (cross setting) | Twin as specified | 28.5 % | 28.0 to 29.1 | 4.87 | -1.07, +3.81 | does not |
| off / on (cross setting) | Slope term off | 44.8 % | 44.0 to 45.5 | 6.17 | -3.86, +2.31 | does not |

Each within-setting row has 216,846 (off) or 216,836 (on) test pairs from 500 patients.

## Subsets, test half, band of the same setting

"After a step": the dose changed at a decision mark in the 300 s before the origin, the origin included (the logs hold no step list; the flag is built from the logged dose series, as fixed in the protocol). Share of test pairs after a step: 23.5 % (off), 58.0 % (on).

| Setting | Form | After a step (pairs) | Coverage, 95 % interval | Reading | Other (pairs) | Coverage, 95 % interval | Reading |
|---|---|---:|---|---|---:|---|---|
| off | Twin | 51,043 | 52.8 % (52.0 to 53.6) | does not | 165,803 | 89.3 % (89.1 to 89.5) | meets |
| off | Slope off | 51,043 | 49.8 % (48.6 to 50.9) | does not | 165,803 | 90.4 % (90.2 to 90.7) | does not |
| on | Twin | 125,731 | 75.7 % (74.9 to 76.4) | meets | 91,105 | 87.4 % (86.8 to 87.9) | meets |
| on | Slope off | 125,731 | 76.6 % (75.9 to 77.3) | meets | 91,105 | 86.0 % (85.3 to 86.6) | meets |

## By scenario (descriptive), calibrated and tested within each cell

| Setting | Scenario | Twin: coverage (interval), width | Slope off: coverage (interval), width |
|---|---|---|---|
| off | ramp | 80.2 % (79.6 to 80.8), 2.19 | 80.2 % (79.3 to 81.1), 4.07 |
| off | sudden | 81.1 % (80.4 to 81.7), 1.71 | 80.7 % (79.9 to 81.5), 3.48 |
| off | transient | 81.3 % (80.4 to 82.1), 5.91 | 81.7 % (80.7 to 82.8), 9.64 |
| off | faults | 80.5 % (80.0 to 81.0), 11.80 | 80.7 % (79.9 to 81.6), 9.53 |
| on | ramp | 80.4 % (79.4 to 81.3), 17.50 | 80.4 % (79.5 to 81.3), 12.72 |
| on | sudden | 80.9 % (80.2 to 81.6), 19.42 | 80.4 % (79.6 to 81.2), 13.69 |
| on | transient | 80.2 % (79.3 to 81.1), 18.19 | 80.8 % (80.0 to 81.6), 15.72 |
| on | faults | 80.6 % (79.8 to 81.3), 20.54 | 80.7 % (80.0 to 81.5), 14.96 |

All 16 cells meet the VT-04 window by the fixed rule.

## Reading by the fixed rule
- Within a setting, all four primary cases meet the VT-04 window: coverage 80.5 to 80.9 %, with every interval inside 70 to 90 %.
- Across settings, a band calibrated with wander off and tested with wander on does not: 28.5 % (twin) and 44.8 % (slope off).
- After a dose step, wander off, the band does not: 52.8 % (twin) and 49.8 % (slope off). The other pairs cover 89 to 90 %, and for slope off the interval passes 90 %, so that subset does not meet the window either. With wander on, both subsets meet it.
- Band widths: 4.9 mmHg (twin) and 6.2 mmHg (slope off) with wander off; 18.9 and 14.3 mmHg with wander on.
- This study is descriptive. It is not VT-04 and is not a pass of DI-04.

## Limits
- The band is a candidate rule, chosen for this study. The twin code (`bench.py`, `virtual_patient.py`, `common.py`) has no band yet.
- Calibration and test patients come from the same generator (patient B code, same ranges, same scenarios), so the test half shares the structure the calibration half learned. A pooled coverage near 80 % is expected under that condition and says little about real patients. The cross-setting and after-step rows show how far coverage falls when conditions differ from calibration.
- One fixed width for every forecast: the band does not widen after dose steps or with wander.
- The interval resamples test patients only; it holds q10 and q90 fixed, so it leaves out calibration uncertainty.
- The study inherits Study 2's limits: model patients, doses chosen by the twin's own rule (`TwinRule.propose`, not eq:rule), and truth as true MAP.

## Files and rerun
- `PROTOCOL_3.md`: the protocol, saved before the run.
- `study3_band.py`: imports `study2_virtual.py`, which is unchanged.
- `study3_pairs.csv` (1,734,772 rows, about 100 MB): one row per forecast pair and form; columns patient index `i`, `pid`, `half`, `wander`, `scenario`, `form`, `time_s` (origin), `truth`, `forecast`, `after_step`.
- `results_3.json`: reproduction check, quantiles, widths, coverages with intervals and readings, subsets, counts.

```
cd studies/twin_evidence_2026-11-26
python3 study3_band.py   # about 30 s on 8 processes
```

**Review.** Not yet reviewed.
