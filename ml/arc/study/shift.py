"""Department-shift check, training half (PREREG section 9): retrain the final config on train minus Thoracic surgery.
Uses train and tune only. Usage: python -I shift.py <final_cid>"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, tc

cid = sys.argv[1]; cfg = json.loads((tc.RUN / "configs" / f"{cid}.json").read_text())
leaves = cfg["members"] if cfg["family"] == "ens" else [cid]
S, W = tc.load(("train", "tune")); depts = json.loads((tc.PREP / "prep_counts.json").read_text())["depts"]
th = depts.index("Thoracic surgery"); drop = np.isin(W["wc"], np.flatnonzero(S["dept"] == th)) & (W["set"] == 0)
W["set"] = np.where(drop, 9, W["set"]).astype(np.int8); print("train windows dropped (thoracic):", int(drop.sum()), flush=True)
for m in leaves:
    c = json.loads((tc.RUN / "configs" / f"{m}.json").read_text()); out = tc.RUN / "models_shift" / m; out.mkdir(parents=True, exist_ok=True)
    for seed in (0, 1, 2):
        r = tc.fit_tree(c, S, W, seed, out) if c["family"] in ("lgb", "hgb") else tc.fit_seq(c, S, W, seed, out); print(m, seed, r, flush=True)
(tc.RUN / "shift_done.json").write_text(json.dumps(dict(cid=cid, leaves=leaves, dropped_train_windows=int(drop.sum()))))
