# Sweeps study, 30 Nov 2026

Desktop design studies on the simulated patient population, each with its pass rule written in `PROTOCOL.md` before any run. Results and verdicts are in `RESULTS.md`. Aggregate numbers are in the JSON files.

- Row 8: dose step size sweep, 1,000 patients, 60,000 simulated runs (`row8_step.py`).
- VT-02: simulated pressure change at recorded dose step sizes (`vt02_steps.py`). Pass.
- VT-18: delay sweep, 200 patients (`vt18_delay.py`). Fail at every delay tested.
- VT-20: five dosing rules (`vt20_proxy.py`). Not run as specified. `RESULTS.md` lists what is missing.

The scripts import the team's simulated patient and bench models, which are not in this folder. Set `TWINCARE_ROBUSTNESS` and `TWINCARE_ANALYSIS_OUT` to their folders to rerun. Per-run CSV outputs are left out. These are model results, not clinical results.
