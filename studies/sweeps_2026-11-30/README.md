# Sweeps study, 30 Nov 2026

These are design studies run on a laptop with many simulated patients. A sweep repeats a test across a range of settings, such as dose step size or drug delay. This matters because a dosing approach must work across many kinds of patient, not only one. Each study's pass rule was written in `PROTOCOL.md` before any run, so the results could not shape the rules. Results and verdicts are in `RESULTS.md`. Summary numbers are in the JSON files.

- Row 8 of our test plan: dose step size sweep, 1,000 simulated patients, 60,000 simulated runs (`row8_step.py`).
- VT-02 (verification test 2): simulated pressure change at dose step sizes taken from recorded rate changes (`vt02_steps.py`). Pass.
- VT-18: drug delay sweep, 200 simulated patients (`vt18_delay.py`). Fail at every delay tested.
- VT-20: five dosing rules (`vt20_proxy.py`). Not run as specified. `RESULTS.md` lists what is missing.

The scripts import the team's simulated patient and bench models, which are not in this folder. To rerun, set `TWINCARE_ROBUSTNESS` and `TWINCARE_ANALYSIS_OUT` to their folders. Per-run CSV outputs are left out. These are model results, not clinical results.
