# Twin forecast evidence, 26 Nov 2026

The digital twin (a running model of this patient) forecasts blood pressure 5 minutes ahead. These design studies check whether that forecast beats the simplest guess, "no change". This matters because the clinician sees the forecast when deciding whether to dose again. A forecast worse than "no change" would mislead. Each protocol (`PROTOCOL_1.md` to `PROTOCOL_3.md`) was written before its run. Results are in `RESULTS.md` and `RESULTS_3.md`.

- Study 1 (`study1_vitaldb.py`): timed changes in the norepinephrine rate (a common vasopressor) in VitalDB, an open surgical dataset.
- Study 2 (`study2_virtual.py`): the same comparison on virtual patients.
- Study 3 (`study3_band.py`): how often the true pressure falls inside a candidate 80 % band around the forecast.
- `spread_direction.py`, `boot_lead.py`, `boot_signed.py`: follow-up checks of spread and direction. The bootstrap checks resample the data many times to see how stable a result is.

Short answer from `RESULTS.md`: with its slope term, the forecast did worse than "no change" in both studies. The slope term is the part that carries the recent trend forward. Without the slope term it was no worse on surgical data and better on virtual patients.

Only code and summary results are published. Files with individual pairs are left out. VitalDB data comes from [vitaldb.net](https://vitaldb.net). To rerun, set `VITALDB_EXTRACTED` and `TWINCARE_ROOT`.
