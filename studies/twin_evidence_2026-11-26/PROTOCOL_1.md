# Protocol 1. Twin 5 min forecast against no change after timed norepinephrine rate changes (VitalDB)

Written 26 Nov 2026, before any forecast in this study was computed. Design study on open surgical data, not treatment guidance.

## Question
After an isolated, timed norepinephrine rate change in the VitalDB recordings, does the twin's 5 min MAP forecast have a lower absolute error than a forecast of no change (MAP stays at its current 60 s mean)?

## Changes studied
- The 117 isolated norepinephrine rate changes of study A1, taken unchanged from `interim-report-v2/analysis/out/a1_steps.csv` (rows with drug NEPI): no change and no unknown rate on any recorded vasopressor pump (PHEN, NEPI, EPI, VASO, DOPA) from 5 min before to 10 min after, MAP coverage at least 80 % in both windows. 69 increases (14 are starts from zero), 48 decreases. Starts from zero stay in.
- Every forecast window below ends by 480 s after the change, so it lies inside A1's 600 s quiet window.

## Twin (fixed, nothing fitted to these cases)
- Values: K = 100 mmHg per ug/kg/min, Td = 120 s, tau = 180 s, horizon h = 300 s. Report Equations eq:twin, eq:forecast.
- Dose record u(t): NEPI_RATE (mL/h) x 20 ug/mL / weight (kg) / 60, in ug/kg/min, weight from `clinical_data.csv`. Rate is 0 before the pump first reports; later gaps are forward-filled for the twin's own record (a pump holds its rate). A1's isolation rule already requires a known rate from -5 to +10 min.
- e_hat runs on the 2 s grid from the start of the case, e_hat(0) = u(0): e_hat[n+1] = e_hat[n] + (2/180)(u[n-60] - e_hat[n]), with u[n-60] = u[0] for n < 60. p(t) = u(t) - e_hat(t).
- Mbar(t): mean of the valid MAP readings in the 60 s ending at t (the 30 readings at indices n-29..n), missing if fewer than 20 of 30 are valid (the device's 40 of 60 rule).
- Unexplained fall d_hat(t) = K e_hat(t) - Mbar(t) (P0 cancels from the slope and the forecast, so it is dropped).
- Slope s(t): least-squares slope (mmHg/s) of d_hat at the five one-minute values t-240, t-180, t-120, t-60, t s, floored at 0. If fewer than 3 of the 5 values exist, s = 0.
- Twin forecast: M_hat(t+300) = Mbar(t) + K p(t) - s(t) x 300.
- No-change forecast: Mbar(t).

## Forecast origins and target
- Origins at 0, 60, 120 and 180 s after each change. The change time is A1's `t_s`, the first 2 s sample at the new rate; origin index n0 = t_s/2 + k/2.
- Target: Mbar(origin + 300 s), the 60 s mean MAP ending 300 s after the origin, same validity rule.
- A forecast pair is used only if Mbar(origin) and the target both exist. A change drops out if none of its four origins gives a pair. Drop-outs are counted and reported with reasons.

## Artefact handling (applied before any 60 s mean)
A 2 s MAP reading is invalid if any of these holds:
1. MAP <= 20 or >= 200 mmHg (the device range check, as in A1).
2. Systolic and diastolic exist and MAP is outside diastolic to systolic, or pulse pressure < 5 mmHg, or systolic > 250 mmHg (the implausibility labels of robustness study r3).
3. MAP differs by more than 25 mmHg from the median of the valid readings (after rules 1 and 2) in the previous 60 s, when at least 15 such readings exist (the device signal check's 25 mmHg jump rule, simplified).
No other cleaning. Nothing is interpolated.

## Outcomes
- Primary: mean absolute error (MAE) of each forecast over all usable forecast pairs (each change contributes up to four), and the paired difference MAE(twin) - MAE(no change). Negative favours the twin.
- 95 % interval for each MAE and for the difference: percentile bootstrap, 2,000 resamples of cases (VitalDB caseid) with replacement, seed 20261126. Changes and origins within a resampled case go together.
- Same, split by increases and decreases (bootstrap within each subset).
- Descriptive only: the same by origin (0, 60, 120, 180 s), and the mean signed error (bias) of each forecast.
- Number of cases and changes used, and drop-outs with reasons.

## Pre-declared sensitivity analysis
- Slope term off: s = 0, so M_hat = Mbar + K p. Same outcomes, same bootstrap.

## Reading rule, fixed now
- Twin better: upper end of the 95 % interval of the paired difference below 0.
- Twin worse: lower end above 0.
- Otherwise: no difference detected at this sample size. Reported as such, with the interval.
- Whatever the result, the method above is not changed after the run. Any later idea is labelled exploratory.

## Known limits, stated before the run
- Surgical patients under anaesthesia, treated by clinicians; MAP moves for many reasons the twin cannot see.
- Isolation covers recorded vasopressor pumps only. Other drugs and hand boluses are not in the extract.
- A1's 10 min quiet window after each change selects on the future, as A1 noted.
- K = 100 is the twin's bench value; A1's own estimate is 77 (12 to 165). The study tests the twin as specified, not a fitted twin.
- Small n: 117 changes in about 60 cases, so the interval will be wide.

## Run
`python3 study1_vitaldb.py`
