"""Slurm array task: train one candidate config with 3 seeds, write seed-mean tune predictions. Never opens the locked test.
Usage: python -I train.py <tasks.json>   (SLURM_ARRAY_TASK_ID picks the config)"""
import json, os, sys, time, traceback, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, tc

tasks = json.loads(pathlib.Path(sys.argv[1]).read_text()); cid = tasks[int(os.environ.get("SLURM_ARRAY_TASK_ID", 0))]
cfg = json.loads((tc.RUN / "configs" / f"{cid}.json").read_text()); assert tc.cid_of(cfg) == cid
pred = tc.RUN / "preds" / f"{cid}.npz"
if pred.exists(): print("done already", cid); sys.exit(0)
mdir = tc.RUN / "models" / cid; mdir.mkdir(parents=True, exist_ok=True)
S, W = tc.load(("train", "tune")); t0 = time.time(); info = dict(cid=cid, desc=tc.describe(cfg), job=os.environ.get("SLURM_JOB_ID"),
    array=os.environ.get("SLURM_ARRAY_JOB_ID"), node=os.environ.get("SLURMD_NODENAME"), seeds={})
T = None
if cfg["family"] not in ("lgb", "hgb"):
    import torch; dev = "cuda" if torch.cuda.is_available() else "cpu"
    if os.environ.get("SLURM_JOB_PARTITION", "").startswith("gpu") and dev != "cuda": raise SystemExit("GPU job without a working CUDA device")
    T = tc.seq_tensors(S, dev); info["device"] = torch.cuda.get_device_name(0) if dev == "cuda" else "cpu"
for seed in (0, 1, 2):
    ts = time.time()
    r = tc.fit_tree(cfg, S, W, seed, mdir) if cfg["family"] in ("lgb", "hgb") else tc.fit_seq(cfg, S, W, seed, mdir, T)
    info["seeds"][seed] = dict(r, sec=round(time.time() - ts, 1)); print(seed, info["seeds"][seed], flush=True)
tu = np.flatnonzero(W["set"] == 1)
P = tc.predict_tree(cfg, S, W, tu, mdir, (0, 1, 2)) if cfg["family"] in ("lgb", "hgb") else tc.predict_seq(cfg, S, W, tu, mdir, (0, 1, 2), T)
info["sec"] = round(time.time() - t0, 1); info["seed_auc"] = [float(tc.fast_auc(W["y"][tu], p)) for p in P]
np.savez(pred, p=P.mean(0).astype(np.float32), P=P.astype(np.float32))
(tc.RUN / "meta" / f"{cid}.json").write_text(json.dumps(info, indent=1)); print(json.dumps(info))
