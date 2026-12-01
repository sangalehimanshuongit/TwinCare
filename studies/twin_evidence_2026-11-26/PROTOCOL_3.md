# Protocol 3. Coverage of a candidate 80 % band for the twin's 5 min forecast

Written 26 November 2026, 18:16 CST (clock from `date`: 18:15:53 CST), after Study 2 was run and before any Study 3 coverage, quantile or split-half error was computed. Before writing it, only the code structure was read and the existing replica check was run (`study2_virtual.check_replica()`: 20 flights, passed). Desktop simulation, not treatment guidance.

## Question
If the twin's 5 min forecast gets a simple 80 % band, built from forecast errors on half of the desktop study set, how often does the true pressure fall inside that band on the other half?

## Why
DI-04 and VT-04 require that the true pressure falls inside the twin's 80 % band 70 to 90 % of the time. The twin code (`bench.py`, `virtual_patient.py`, `common.py`) defines no band, so Study 2 reported no coverage. This study tests one candidate band rule. It is descriptive and is not VT-04.

## Patients, flights, twin, dosing and forecasts (unchanged from Study 2)
- Same 1,000 patients (`common.population()`, seed 501013, pid 1000 to 1999), same four scenarios (ramp, sudden, transient, faults), same flight seeds, same twin (K = 100, theta = 120 s, tau = 180 s, adapt off), same dosing path (`fly_logged`, the logged copy of `bench.fly_approval` at 0 s approval, no recheck), same wander conditions (`off`: wander series set to zero; `on`: as drawn), same forecast origins (every minute mark from 300 s whose 60 s device mean exists) and same truth (mean true MAP over t+241 to t+300 s). Code is imported from `study2_virtual.py`, which is not changed.
- Forecast forms: twin as specified, M_hat = Mbar + K p - s x 300 (`twin`); slope term off, M_hat = Mbar + K p (`noslope`).

## Reproduction check (must pass before coverage is read)
The rerun's mean over 1,000 patients of the per-patient MAE, wander off, must equal Study 2's 1.83 (twin), 1.79 (slope off) and 1.75 (no change) to two decimals. If it does not, the study stops and reports why. The replica check of `study2_virtual.py` (20 flights) is also rerun.

## Band rule (candidate, fixed now)
In one sentence: the band is the forecast plus the 10th and 90th percentiles of the signed errors seen on the calibration half.
- Split by patient index i in `POP` (0 to 999): calibration half = even i (500 patients); test half = odd i (500 patients).
- Signed error = truth minus forecast.
- On the calibration half, pool the signed errors of all forecast pairs (all four scenarios) of the setting and form, and take q10 and q90 with `numpy.percentile` (default linear method).
- Band for any forecast F: [F + q10, F + q90]. Band width = q90 - q10 (mmHg).
- A test pair is covered when F + q10 <= truth <= F + q90.
- Coverage = covered test-half pairs / all test-half pairs, pooled over the test patients and their four flights.

## Cases
1. Primary, within setting: each wander condition (`off`, `on`) x each form (`twin`, `noslope`); calibrate and test within the same condition. 4 cases.
2. Cross setting: band calibrated with wander `off`, tested on wander `on`, for each form. 2 cases.
3. By scenario (descriptive): each wander condition x each scenario (ramp, sudden, transient, faults) x each form, calibrated and tested within that cell. 16 cases.
4. Subsets of the test half, for each primary case, using that case's band: (a) pairs made within 5 min after a dose step, (b) all other pairs.

## Subset definition
The study's logs hold no list of dose step times; they hold the dose in force at every second (`doses`) and after each minute decision (`log`). Doses change only at minute marks. A pair with origin t is "after a step" when the dose changed in the 300 s before the forecast origin, counting a change made at the origin itself: that is, when the dose in force after the decision at any mark m in {t-240, t-180, t-120, t-60, t} differs from the dose in force just before that decision. Otherwise the pair is "other". (A change exactly at t-300 is 300 s old at the origin and counts as other.)

## Interval
95 % percentile bootstrap that resamples the 500 test-half patients with replacement (each resampled patient brings all its pairs in the case), 2,000 resamples, numpy `default_rng(20261126)`; coverage in each resample is pooled covered pairs over pooled pairs. The calibration quantiles are held fixed, so the interval does not include calibration-half uncertainty. One generator is used in the fixed order of the cases above.

## Reading rule, fixed now
For each case: coverage of 70 to 90 % with the whole 95 % interval inside 70 to 90 % "meets the VT-04 window"; otherwise "does not". The reading applies to the candidate band in this desktop study only. It is not VT-04 and is not a pass of DI-04. Results are reported as found; the method is not changed after the run, and any later analysis is labelled exploratory.

## Outputs
- `study3_band.py` (new; imports from `study2_virtual.py`).
- `study3_pairs.csv`: one row per forecast pair and form: patient index, pid, half, wander, scenario, form, time (origin, s), truth, forecast, after-step flag.
- `results_3.json`: reproduction check, quantiles, band widths, coverage with intervals and readings, subsets, counts.
- `RESULTS_3.md`: run date and time, what was run, tables, reading, limits.

## Known limits, stated before the run
- The band is a candidate rule; the twin code has no band yet.
- Calibration and test patients come from the same generator (patient B code, same ranges), so they share the structure the calibration half learned; coverage on real patients may be lower.
- Pairs within a patient are correlated; the bootstrap resamples patients for this reason.
- The band is one width for all forecasts; it does not widen after dose steps or with wander.

## Run
`python3 study3_band.py`
