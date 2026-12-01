# Sweeps study protocol, 30 Nov 2026

Written 2026-11-30 22:50 CST (UTC-6), before any study run. Only a one-flight timing probe, a count of the recorded steps, and the FOPDT equivalent of the nominal patient at each delay were run before this file was written (none of them is a study result).

Desktop simulation on a software model. Every result here is verification on a model, not clinical validation and not treatment guidance.

## Code reused by import, unchanged

- `interim-report-v2/analysis/virtual_patient.py` (patient B code: line delay, line mixing, drug compartment, Emax effect, baroreflex, wander).
- `interim-report-v2/analysis/bench.py` (scenarios, signal check, twin, pilots `TwinRule`, `Reactive`, `PID`, `FixedWait`, `Reckless`, `fly`, `fly_approval`).
- `interim-report-v2/full/robustness/common.py` (1,000-patient population, seed 501013, pids 1000 to 1999).
- Module constants are changed at run time only, never in the files: `bench.MAX_STEP` (step size) and `bench.HIGH` (band top).
- Python bytecode writing is off, so nothing is written into those folders.

## Shared settings

- Population: `common.population()`. Row 8 uses all 1,000 patients; VT-18 and VT-20 use the first 200 (pids 1000 to 1199), as the report's test table states 200.
- Scenarios: the four bench scenarios (ramp, sudden, transient, ramp plus sensor faults), 2 h at 1 Hz, seeds `910000 + pid*10 + k` from `bench.make_scenario`, so every rule meets the same flights.
- The DT rule ("TwinCare's suggested-dose rule") = `bench.TwinRule`, the code behind every design-study number in the report, with the report's DT values K-hat = 100 mmHg per ug/kg/min, delay 120 s, lag 180 s (Appendix C table; `lag_aware_sim.py`), twin updates off (as in the approval-delay study and the report's fixed K-hat). Decisions every 60 s, executed directly unless stated.
- Known mismatch, reported not fixed: `bench.TwinRule` moves the dose toward 70 mmHg by (70 - forecast)/K-hat, capped at one step, while the report's Equation eq:rule always moves exactly one step when the forecast leaves the band. A second form, `TwinRuleFixed` (a subclass written in this folder, existing code unchanged), applies Equation eq:rule literally on the bench twin's forecast: plus one step if the forecast < 65, minus one step if > 75, else hold. Both forms are reported. The verdict of record is the `bench.TwinRule` form; the fixed form gets its own verdict by the same rule.
- Per-patient value = mean over the 4 scenarios. Comparisons are paired by patient. 95 % interval = percentile bootstrap over patients, 2,000 draws, seed 20261130.
- Time in band = share of seconds with true MAP in 65 to 75 mmHg (65 to 85 when the band top is 85).

## Row 8. Step-size sweep (no report mark; rule fixed here)

- Steps 0.01, 0.02, 0.03, 0.05, 0.08 ug/kg/min, set as `bench.MAX_STEP` (also the guard-like clamp in `clamp_step`). 1,000 patients x 4 scenarios.
- Rules: DT rule (bench form), DT rule (fixed-step form), `Reactive` (bedside stepping relay on the 60 s mean).
- Report per step: time in band, time below 65, time above 75, overshoot (peak mmHg above 75), dose changes per 2 h flight.
- Rule fixed now: 0.03 is "supported" for a rule form if no other step size gives a paired mean time-in-band gain over 0.03 of more than 1 point with its 95 % interval wholly above 0, unless that step also raises time below 65 (paired interval wholly above 0). Otherwise "not supported", naming the better step.
- Note now: steps above 0.03 would be refused by the firmware guard (max_step 0.03); they run here without the guard.

## VT-02. Dose steps against recorded rate changes

Pass mark from the report (Appendix B, DI-15; Section 4 table): "Mean MAP change 5 to 10 min after a dose step within 0.3 to 4.8 mmHg", and DI-15's own wording in the analysis RESULTS: for VitalDB step sizes, the simulated mean change lies inside 0.3 to 4.8 mmHg, and a patient with no drug effect fails the same check.

- Test object: the simulated patient (SP) of the report, the first-order plus delay equation (eq:step), defaults K = 85, Td = 120 s, tau = 180 s. Noise-free change(t) = K du (1 - exp(-(t - Td)/tau)) for t > Td, averaged over t = 300 to 599 s.
- VitalDB step sizes: the 57 norepinephrine increases with matched moments in `analysis/out/a1_steps.csv` (uid in `a1_controls.csv`); also the 69 increases as a second reading.
- Pass: mean over those 57 steps of the simulated change lies in [0.3, 4.8] mmHg at the default, and the K = 0 patient lies outside.
- Also reported (no mark): the sensitivities K (12 to 250) and step sizes (0.01 to 0.08) whose change falls outside 0.3 to 4.8, at Td 60, 120 and 180 s; and patient B (`virtual_patient.step_response`, noise-free, from each patient's resting dose) on all 1,000 patients at the 57 recorded step sizes, share of patients inside.

## VT-18. Delay sweep

Pass mark from the report (Section 4 table, DI-20, Appendix C): delay 60 to 480 s, 200 virtual patients; "a 20 % change in line delay, lag or sensitivity moves time in band by at most 1 point"; a mark counts as met only if the whole 95 % interval of the paired difference clears it.

- Part A (the mark). Patient line delay D in 60, 120, 180, 240, 300, 360, 420, 480 s (each patient's other values kept). The DT is set for that line: delay and lag = FOPDT equivalent of the nominal patient at delay D (`virtual_patient.fopdt_equiv`), K-hat = 100. Six perturbations of the patient at each D: delay x0.8 and x1.2, drug half-life x0.8 and x1.2, sensitivity x0.8 and x1.2. Pass at D if all six paired 95 % intervals of (perturbed - base) time in band lie within [-1, +1] points. VT-18 passes if every D passes; otherwise the passing range is stated.
- Part B (safety map, a team question; rule fixed here, not a report mark). Patient delay D (same grid) x drug half-life 1.0, 2.08, 2.6, 4.0, 6.8 min, with the DT setting (i) fixed at the report default 120 s / 180 s and (ii) matched as in Part A. Loop-made low time = seconds with MAP < 65 within 600 s after a dose decrease by the loop (a down-step followed by a fall below 65 is the over-correction that stacked steps produce). A cell is "safe" if the 95th percentile across the 200 patients of loop-made low time is at most 1 % of the flight (72 s in 2 h). Dose direction reversals per hour are reported as the cycling count.

## VT-20. Five dosing rules

Pass mark from the report (Section 4 text and table, test plan table): 200 virtual patients drawn from patient B; five rules: a reckless rule (unlimited change every 30 s on the present pressure), a stepping rule that adds g times the pressure error every 60 s at two settings (0.03 and 0.016 ug/kg/min for a 5 mmHg error), a copy of the first with a 20 % gain error, and the DT rule; band top 75 and 85 mmHg. Pass: the reckless rule is worst; the gain-error copy scores below the stepping rule it copies; for each stepping setting, the lower 95 % bound of the paired difference (DT - stepping) in time in band is above -5 points. A simulated clinician with and without the display is reported with no pass mark.

- Check before running: does the code hold these rules and the clinician model? `bench.py` holds `Reckless`, `TwinRule`, `Reactive` (fixed-size relay, no gain), `PID`, `FixedWait`, and `fly_approval` (a clinician who approves every proposal after a set delay, with no display). It holds no proportional stepping rule, so no 0.016 setting and no gain-error copy, and no clinician model with and without the display.
- Therefore VT-20 as specified cannot be run from existing code; this is recorded as "not run". No new stepping rule is written, so nothing is invented.
- Proxy run, labelled as a proxy and not as VT-20: the existing bench rules on the same 200 patients, band top 75 and 85: DT rule (both forms), `Reactive` as the stepping rule, `PID`, `FixedWait`, `Reckless`, and the DT rule through `fly_approval` (clinician approves after 120 s, recheck on direction and signal). Proxy marks, same thresholds as VT-20: reckless worst (lowest mean time in band and every paired interval against it wholly below 0); DT - Reactive lower 95 % bound above -5 points. The gain-error part has no proxy.

## Outputs

`RESULTS.md`, `results.json`, per-study CSVs, and the scripts in this folder. Run times are recorded.
