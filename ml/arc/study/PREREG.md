# Preregistration: TwinCare hypotension forecaster, ARC self-improving study

Frozen 2026-11-16, before any data in this study was loaded or any model scored. Design study, not a test of record. The SHA-256 of this file is written to `prereg.sha256` on ARC and on the Mac when the first round is submitted. Any later change is listed under "Deviations" in REPORT.md.

## 1. Data
- VitalDB (Lee H-C et al., Sci Data 2022;9:279, CC BY 4.0), every case with a Solar8000/ART_MBP track, downloaded on the ARC data transfer node.
- Tracks: Solar8000 ART_MBP, ART_SBP, ART_DBP, HR. Orchestra NEPI, PHEN, EPI, DOPA, VASO infusion rates.
- 1-min values: median of valid samples in the minute (MAP and SBP/DBP 20 to 200 mmHg (SBP up to 300), HR 30 to 220 /min), kept if at least 5 valid samples. 2-s values: last valid sample in each 2-s bin, carried forward at most 10 s.
- Hypotension episode (same as the Mac benchmark): consecutive valid raw MAP samples < 65 mmHg lasting at least 60 s, sample gaps at most 10 s. Episodes less than 5 min apart merge. Onset is the start of the first event.
- Case kept if it has at least 30 valid 1-min MAP values.

## 2. Task
- At each minute t of a case, predict whether an episode starts in (t, t + 10 min]. Only data up to minute t may be used.
- Windows excluded: any of the last 10 one-minute MAP values missing; fewer than 7 of the last 10 HR values; last-minute MAP < 65 (already hypotensive); t inside an episode; negative windows whose next 10 min have < 50 % valid MAP.
- Horizon: 10 min only (the DI-03b horizon).

## 3. Splits (by person, VitalDB subjectid; seed 2026)
- **A6 continuity set:** the 135 people of the A6 test split. Their 136 A6 test cases are scored once at the end. Their other surgeries are unused.
- **Locked test:** a random one third of the people who were in the Mac benchmark's training set (seed 501 split). No model from any earlier analysis was ever scored on these people. The locked test is scored once, by `final.py`, after the loop stops. `final.py` refuses a second run (lock file).
- **Train / tune:** all other people, split 65 / 35 at random by person.
- People in the data but not in the Mac case list go to train/tune by the same 65/35 rule.

## 4. Metrics
- **Primary endpoint (two parts):**
  1. Event-level sensitivity at 1 false alert per hour: the share of episodes warned at least 10 min ahead (alert on at a scored minute 10 to 20 min before onset), at the lowest threshold whose false alerts per scored hour are at most 1.0. An alert run counts at its start and every 10 min while on. A count is false if no onset follows within 20 min. (Identical to the Mac benchmark.)
  2. Window-level AUROC.
- **Secondary:** AUPRC, sensitivity at any lead (1 to 20 min), median lead time, Brier score, calibration slope and intercept, expected calibration error (10 equal-count bins).
- **Strata:** windows whose last-minute MAP is ≥ 75 vs 65 to 75. Episodes whose MAP 10 min before onset was ≥ 75. Vasopressor infusion running in the last 10 min vs not. Department.
- **Uncertainty:** person-level bootstrap (all cases of a person move together), 1,000 resamples for decisions and final CIs. Threshold re-picked inside each resample for the "at 1 FA/h" sensitivity. Paired differences use the same resamples.

## 5. Baselines and guards (scored every round)
- **MAP alarm** (score = minus last-minute MAP). This is the "current MAP only" selection-bias guard.
- **Current-MAP gradient boosting** (last-minute MAP only). A candidate that does not beat it at MAP ≥ 75 is learning the selection effect.
- **Mac incumbent:** small gradient boosting on 10-min MAP + HR + 9 summary features.
- **Leakage checks** (must pass before round 1 and on the final model): person sets disjoint; feature values unchanged when data after t is altered; a label-shuffled model has tune AUROC within 0.5 ± 0.02; the locked test has no prediction file before `final.py`.

## 6. Search space
- Gradient boosting (LightGBM) on tabular features from 1-min and 2-s data: history length (10, 30, 60 min), SBP/DBP/pulse pressure, 2-s variability, vasopressor-rate features, episode-history features, elapsed time in case.
- Sequence models on GPU: GRU, temporal convolution (TCN), transformer, on 1-min channels (up to 60 min) and 2-s channels (last 10 min), with the same optional vasopressor channels.
- Equal-weight ensembles of the top candidates from different families.
- Each candidate is trained with 3 seeds. Its prediction is the seed mean. Seed spread is reported.
- Only signals a bedside arterial line and infusion pump provide are allowed. Anaesthetic drug rates, BIS and gas data are not used, because the TwinCare device does not have them.

## 7. Selection rule (on tune only)
- The incumbent starts as the Mac small gradient boosting model, retrained on this study's train set.
- A candidate replaces the incumbent if either:
  - (a) Δ sensitivity at 1 FA/h ≥ +1.0 point, with the one-sided 95 % bootstrap lower bound > 0, and Δ AUROC ≥ −0.002; or
  - (b) Δ AUROC ≥ +0.005 with the 95 % bootstrap lower bound > 0, and Δ sensitivity at 1 FA/h ≥ 0.
- If several qualify, the one with the largest Δ sensitivity wins (ties: larger Δ AUROC, then smaller model).
- Every candidate, accepted or not, goes to the leaderboard.

## 8. Stopping rule
- Stop when two rounds in a row produce no accepted candidate, or after 8 rounds, or when the study has used 150 GPU-hours, whichever comes first.

## 9. Final evaluation (once)
- The final incumbent (its saved seed models, unchanged) is calibrated by Platt scaling on tune, and its 1 FA/h threshold is set on tune.
- Then it is scored once on the locked test and the A6 set, with the MAP alarm, the current-MAP model and the Mac incumbent alongside.
- **Department-shift check:** the final configuration is retrained on train minus Thoracic surgery cases and scored on the locked-test Thoracic cases, beside the full model. (VitalDB has no dates, so a temporal split is not possible. MOVER needs a signed data agreement, so it is not used.)

## 10. "Excellent" (judged on the locked test)
All three must hold:
1. AUROC in windows with last-minute MAP ≥ 75 beats the MAP alarm by at least 0.10, with the paired 95 % CI above 0.
2. Among episodes whose MAP 10 min before onset was ≥ 75, more are warned at 1 FA/h than by the alarm, with the paired 95 % CI above 0.
3. Calibration slope between 0.8 and 1.2 and expected calibration error below 0.02.

DI-03b (80 % warned at least 10 min ahead at ≤ 1 FA/h) is judged separately. If it is not met, the report gives the false-alert rate at which 80 % is reached, with its CI.
