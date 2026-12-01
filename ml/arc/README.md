# Cluster study on ARC (16 Nov 2026)

This folder holds a study run on ARC, the University of Calgary's shared computing cluster. It is a design study, used to choose the design. It is not the formal test of the finished system. The folder holds the code and the summary results. It holds no patient data, no individual records and no trained models.

**Why it matters:** an early warning gives the clinician time to adjust the dose before pressure falls. We needed to know whether a larger model could warn often enough to be useful.

**Question:** can a larger model warn of a blood pressure drop at least 10 minutes ahead, often enough to meet our target? A drop means MAP (mean arterial pressure) below 65 mmHg. The target, design input DI-03, is 80 % of drops warned with no more than 1 false alert per hour. A false alert is a warning with no drop after it.

**Data:** VitalDB, open surgical records (CC BY 4.0, download from [vitaldb.net](https://vitaldb.net)). 3,507 operations, split by person into three sets. The train set fits the models, the tune set chooses between them, and the locked test set is scored once at the end.

**Result:** 59 candidate models over three rounds. The final model averages two models: LightGBM (many small decision trees) and a small transformer (a type of neural network). On the locked test (669 operations, 945 drops) it warned of 57 % of drops at 0.95 false alerts per hour. A plain alarm, which sounds when pressure crosses a fixed line, warned of 43 % at 0.77. AUROC, a ranking score where 1.0 is perfect and 0.5 is chance, was 0.841. Its 95 % confidence interval was 0.828 to 0.854. Reaching 80 % needed 2.0 false alerts per hour, so DI-03 is not met.

**What changed:** the board runs a smaller logistic regression. Compute used: 0.62 GPU-hours (hours on a graphics processor).

Slurm is the job queue that runs work on the cluster. An `.sbatch` file is one Slurm job.

## Folders

| Path | What it does |
|---|---|
| `bench/dl_vitaldb.py`, `bench/run_dl.sh` | Download VitalDB recordings on the cluster's data transfer node, the computer set aside for downloads |
| `bench/prep.py`, `bench/prep.sbatch` | Turn raw recordings into one-minute MAP, heart rate and vasopressor (blood pressure drug) arrays, plus drop episodes (`cases.npz`) |
| `bench/a6_test_ids.py` | Rebuild the earlier list of held-out people (`a6_split.json`) |
| `bench/bench.py`, `bench/bench.sbatch` | Baselines, the simple methods to beat: MAP alarm, trend, logistic regression, gradient boosting and a 16-unit network, each on 5 random splits |
| `bench/seq.py`, `bench/seq.sbatch`, `bench/seq_summary.py` | Sweep of two neural networks that read readings in time order (GRU and 1D CNN), 80 runs queued at once as a Slurm array |
| `bench/submit.sh` | Queues the prep, bench and seq jobs one after another |
| `study/PREREG.md` | Task, measures, selection rule and stopping rule, fixed before the first run so results could not steer the rules |
| `study/dl.py` | Download raw VitalDB recordings for the study |
| `study/prep_study.py`, `study/prep.sbatch` | Build windows and the person split, then run `checks.py` |
| `study/checks.py` | Leakage checks, which make sure test information cannot slip into training: no person in two sets, no future data in the inputs |
| `study/tc.py` | Shared inputs, models and scoring |
| `study/train.py` | Train one candidate on a normal processor or a graphics processor |
| `study/driver.py` | The loop. It scores a round and keeps a candidate only if it beats the best by the set margin. It stops after two rounds with no gain, then queues the final test |
| `study/shift.py` | Retrain without one surgery department, to test whether the model works on a department it never saw |
| `study/final.py` | Score the locked test once. A lock file refuses a second run, so the test cannot be retried for a better score |
| `study/figs.py`, `study/esp32.py` | Figures, and the model's size and speed on the ESP32-S3 board chip |
| `study/smoke.sh`, `study/smoke_final.sh` | Quick trial of the whole loop on a 10 % copy with no locked-test rows |
| `results/` | Summary results: `final.json` (locked test), `leaderboard.json` (every candidate on the tune set), `state.json` (rounds, GPU-hours), `checks.json`, `esp32.json`, `prep_counts.json` |

## Rerun on a Slurm cluster

1. Make a Python environment at `$HOME/twincare/venv` with numpy, pandas, pyarrow, scikit-learn, lightgbm, torch and matplotlib.
2. Copy `study/` to `$HOME/twincare/study/code/`. Put `cases.npz` (from `bench/prep.py`) and `a6_split.json` (from `bench/a6_test_ids.py`) in `$HOME/twincare/study/inputs/` as `mac_cases.npz` and `a6_split.json`.
3. On the data transfer node: `python3 -I $HOME/twincare/study/code/dl.py $HOME/twincare/data`
4. `cd $HOME/twincare/study/code && sbatch prep.sbatch`
5. When prep ends: `sbatch -c 4 --mem=32G -t 1:00:00 --wrap="source $HOME/twincare/venv/bin/activate && python -I driver.py 0"`

The loop then queues its own jobs each round, stops by its rule and runs `final.py` once. The partition names (job queue names) in the `.sbatch` files and `driver.py` are ARC's. Change them for another cluster. A rerun needs an empty `$HOME/twincare/study/run/`, because the lock file blocks a second locked-test run.
