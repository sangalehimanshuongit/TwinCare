# Cluster study on ARC (16 Nov 2026)

Design study, not a test of record. This folder holds the code and the aggregate results. It holds no patient data, no rows and no trained models.

**Question:** can a larger model warn of a blood pressure drop (MAP below 65 mmHg) at least 10 minutes ahead, often enough to meet DI-03 (80 % of drops warned at no more than 1 false alert per hour)?

**Data:** VitalDB, open surgical records (CC BY 4.0, download from [vitaldb.net](https://vitaldb.net)). 3,507 operations, split by person into train, tune and a locked test set.

**Result:** 59 candidate models over three rounds. The final model averages a LightGBM model and a small transformer. On the locked test (669 operations, 945 drops) it warned 57 % of drops at 0.95 false alerts per hour. A plain MAP alarm warned 43 % at 0.77. AUROC 0.841 (95 % CI 0.828 to 0.854). Reaching 80 % needed 2.0 false alerts per hour, so DI-03 is not met. The board runs a smaller logistic regression. Compute: 0.62 GPU-hours.

## Folders

| Path | What it does |
|---|---|
| `bench/dl_vitaldb.py`, `bench/run_dl.sh` | Download VitalDB tracks on the cluster's data transfer node |
| `bench/prep.py`, `bench/prep.sbatch` | Raw tracks to 1-minute MAP, heart rate and vasopressor arrays, plus drop episodes (`cases.npz`) |
| `bench/a6_test_ids.py` | Rebuild the earlier held-out person list (`a6_split.json`) |
| `bench/bench.py`, `bench/bench.sbatch` | Baselines: MAP alarm, trend, logistic regression, gradient boosting, 16-unit network, 5 split seeds |
| `bench/seq.py`, `bench/seq.sbatch`, `bench/seq_summary.py` | GRU and 1D CNN sweep, 80 runs as a Slurm array |
| `bench/submit.sh` | Chains prep, bench and seq jobs |
| `study/PREREG.md` | Task, metrics, selection rule and stopping rule, fixed before the first run |
| `study/dl.py` | Download raw VitalDB tracks for the study |
| `study/prep_study.py`, `study/prep.sbatch` | Build windows and the person split, then run `checks.py` |
| `study/checks.py` | Leakage checks: disjoint people, no future data in features |
| `study/tc.py` | Shared features, models and scoring |
| `study/train.py` | Train one candidate (CPU or GPU array task) |
| `study/driver.py` | The loop: score a round, keep a candidate only if it beats the best by the set margin, stop after two rounds with no gain, then queue the final test |
| `study/shift.py` | Retrain without one surgery department to test transfer |
| `study/final.py` | Score the locked test once. A lock file refuses a second run |
| `study/figs.py`, `study/esp32.py` | Figures, and model size and speed on the ESP32-S3 |
| `study/smoke.sh`, `study/smoke_final.sh` | Whole loop on a 10 % copy with no locked-test rows |
| `results/` | Aggregate results: `final.json` (locked test), `leaderboard.json` (every candidate on the tune set), `state.json` (rounds, GPU-hours), `checks.json`, `esp32.json`, `prep_counts.json` |

## Rerun on a Slurm cluster

1. Make a Python environment at `$HOME/twincare/venv` with numpy, pandas, pyarrow, scikit-learn, lightgbm, torch and matplotlib.
2. Copy `study/` to `$HOME/twincare/study/code/`. Put `cases.npz` (from `bench/prep.py`) and `a6_split.json` (from `bench/a6_test_ids.py`) in `$HOME/twincare/study/inputs/` as `mac_cases.npz` and `a6_split.json`.
3. On the data transfer node: `python3 -I $HOME/twincare/study/code/dl.py $HOME/twincare/data`
4. `cd $HOME/twincare/study/code && sbatch prep.sbatch`
5. When prep ends: `sbatch -c 4 --mem=32G -t 1:00:00 --wrap="source $HOME/twincare/venv/bin/activate && python -I driver.py 0"`

The loop then submits its own CPU and GPU arrays each round, stops by its rule and runs `final.py` once. The partition names in the `.sbatch` files and `driver.py` are ARC's: change them for another cluster. A rerun needs an empty `$HOME/twincare/study/run/`, because the lock file blocks a second locked-test run.
