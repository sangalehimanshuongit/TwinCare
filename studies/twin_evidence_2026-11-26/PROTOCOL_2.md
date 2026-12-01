# Protocol 2. Twin 5 min forecast error on the desktop study set of 1,000 virtual patients

Written 26 Nov 2026, after Study 1 was run and before any Study 2 simulation or forecast was computed. Desktop simulation, not treatment guidance.

## Question
What is the twin's 5 min MAP forecast error on the existing desktop study set, with slow wander off and with it on?

## Patients (existing code path, unchanged)
- Study set: `interim-report-v2/full/robustness/common.py`, `population()`: 1,000 independent draws, seed 501013, pid 1000 to 1999, ranges `virtual_patient.RANGES` (sensitivity 40 to 250 mmHg per ug/kg/min, log), one in six line delays from the 180 to 425 s tail, wander SD 2.3 to 5.7 mmHg, wander memory 47 to 197 s, device noise SD 0.5 to 2.0 mmHg. This is the same set the approval-delay study `r4_delay.py` uses.
- Patient model: `interim-report-v2/analysis/virtual_patient.py`, class `Patient`, the code of patient B (report Equation eq:patientB in form): line delay, line mixing compartment, drug compartment, saturating (Emax) effect on vascular resistance, first-order baroreflex, MAP = CVP + P (1 + E - d + x) plus wander. It is not the twin's equation.
- Flights: `bench.make_scenario` for the four scenarios ramp, sudden, transient, faults; 7,200 s at 1 Hz; seeds 910000 + pid x 10 + scenario index. The faults scenario contains a dropout, a flush, a flat line and a -10 mmHg bias that the device reads.

## Twin and dosing
- Twin: `bench.Twin` with K = 100 mmHg per ug/kg/min, theta = 120 s, tau = 180 s, adapt = False (no updates of sensitivity or drift, as in r4).
- Dosing during the flight: the existing path `bench.fly_approval(p, scen, delay=0, twin_on=False, reval_on=False, cfg=dict(K=100, theta=120, tau=180))`, the 0 s approval, no-recheck arm of r4 at the bench twin values. Its rule is `bench.TwinRule.propose` (step toward 70 mmHg, at most 0.03, dose grid 0.005), which is not identical to report Equation eq:rule (fixed 0.03 steps). The study script copies this loop and adds logging only; a check must show it reproduces `fly_approval`'s output exactly for the first 5 patients in all 4 scenarios, wander on, or the study stops.

## Forecast
- Origins: every minute mark t = 300, 360, ..., 6,840 s at which the device's 60 s mean exists (`Signal.mean()` not None), after that minute's dose decision has been applied.
- Mbar(t) = `Signal.mean()` (mean of valid device readings in the last 60 s, noise, faults and bias included).
- p(t) = u(t) - e_hat(t), e_hat = `bench.Twin.e`.
- Unexplained fall d_hat = K e_hat - Mbar at the five one-minute marks t-240 to t. Slope s = least-squares slope of d_hat against time (mmHg/s), floored at 0; s = 0 if fewer than 3 of the 5 values exist. Same rule as Protocol 1.
- Twin forecast (primary): M_hat = Mbar(t) + K p(t) - s(t) x 300 (report Equation eq:forecast).
- Slope off: M_hat = Mbar + K p. A check must show it equals `bench.Twin.forecast_ss(Mbar, u)` (drift is 0 with adapt off) to 1e-9.
- No-change forecast: Mbar(t), for comparison.
- Truth: mean of the true MAP (patient output, wander included when on; device noise, bias and faults excluded) over seconds t+241 to t+300.

## Conditions
- Wander on: the scenario's wander series as drawn.
- Wander off: the same scenario with the wander series set to zero; everything else, including noise and faults, unchanged.

## Outcomes
- Per patient: MAE over all usable origins in all four flights. Primary: mean over the 1,000 patients of the per-patient MAE, with a 95 % percentile bootstrap interval over patients (2,000 resamples, seed 20261126). Both wander conditions.
- Same for slope off and for no change, and the paired per-patient difference twin minus no change, with interval.
- Descriptive: the same by scenario, pooled MAE over all forecasts, and the share of patients with MAE at or under 3 mmHg (the DI-04 mark), wander off. This study is a design study and does not stand in for VT-04.
- 80 % band: the code (`bench.py`, `virtual_patient.py`, `common.py`) defines no forecast band, so band coverage is not computed. Reported as not done.

## Reading rule, fixed now
Results are reported as found. The method is not changed after the run. Any later idea is labelled exploratory.

## Known limits, stated before the run
- The patients are model output. The forecast can only be as wrong as patient B allows, and patient B's ranges for reflex and Emax are assumed.
- Twin and dosing rule interact: the doses the twin forecasts are the ones its own rule chose.
- The dosing rule of the code path differs from eq:rule as above.

## Run
`python3 study2_virtual.py`
