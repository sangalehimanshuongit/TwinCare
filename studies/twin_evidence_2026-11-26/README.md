# Twin forecast evidence, 26 Nov 2026

Design studies of the twin's 5-minute pressure forecast. Each protocol (`PROTOCOL_1.md` to `PROTOCOL_3.md`) was written before its run. Results are in `RESULTS.md` and `RESULTS_3.md`.

- Study 1 (`study1_vitaldb.py`): timed norepinephrine rate changes in VitalDB, an open surgical dataset.
- Study 2 (`study2_virtual.py`): the same comparison on virtual patients.
- Study 3 (`study3_band.py`): how often the true pressure falls inside a candidate 80 % band around the forecast.
- `spread_direction.py`, `boot_lead.py`, `boot_signed.py`: follow-up spread, direction and bootstrap checks.

Short answer from `RESULTS.md`: with its slope term the forecast did worse than "no change" in both studies. Without the slope term it was no worse on surgical data and better on virtual patients.

Only code and aggregate results are published. Row-level pair files are left out. VitalDB data comes from [vitaldb.net](https://vitaldb.net). Set `VITALDB_EXTRACTED` and `TWINCARE_ROOT` to rerun.
