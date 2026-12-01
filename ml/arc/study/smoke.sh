#!/bin/bash
#SBATCH --job-name=tc-smoke
#SBATCH --partition=cpu2022-bf24,cpu2021-bf24
#SBATCH --cpus-per-task=16
#SBATCH --mem=96G
#SBATCH --time=05:00:00
#SBATCH --output=/home/%u/twincare/study/run/logs/%x-%j.out
# End-to-end smoke test of the whole loop on a 10 % case subsample. The smoke copy has NO locked-test or A6 rows:
# its "test" and "a6" sets are relabelled tune cases, so the real locked test is never loaded.
set -e
source ~/twincare/venv/bin/activate
SM=~/twincare/study_smoke; rm -rf $SM; mkdir -p $SM/prep $SM/run/logs
cp ~/twincare/study/prep/store.npz ~/twincare/study/prep/prep_counts.json ~/twincare/study/prep/split.json $SM/prep/
python -I - <<'PY'
import numpy as np, pathlib
sm = pathlib.Path.home() / "twincare/study_smoke/prep"; w = np.load(pathlib.Path.home() / "twincare/study/prep/windows_H10.npz"); W = {k: w[k] for k in w.files}
keep = np.isin(W["set"], [0, 1]); W = {k: v[keep] for k, v in W.items()}
cases = np.unique(W["wc"]); rng = np.random.default_rng(0); sub = rng.choice(cases, len(cases) // 10, replace=False)
k = np.isin(W["wc"], sub); W = {k_: v[k] for k_, v in W.items()}
tuc = np.unique(W["wc"][W["set"] == 1]); t2, t3 = tuc[: len(tuc) // 3], tuc[len(tuc) // 3: len(tuc) // 2]
W["set"] = np.where(np.isin(W["wc"], t2), 2, np.where(np.isin(W["wc"], t3), 3, W["set"])).astype(np.int8)
np.savez(sm / "windows_H10.npz", **W); print({s: int((W["set"] == s).sum()) for s in range(4)})
PY
cd ~/twincare/study/code
export TC_ROOT=$SM TC_SMOKE=1 TC_NOSUBMIT=1 TC_MAX_ROUNDS=2 TC_REPS=200
python -I checks.py
python -I driver.py 0
echo SMOKE_DONE
ls $SM/run/final $SM/run/figs
