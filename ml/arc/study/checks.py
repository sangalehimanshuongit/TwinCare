"""Leakage checks (PREREG section 5). Uses train and tune only. Writes run/checks.json; exits 1 on failure.
1. Person sets disjoint. 2. Features and sequence inputs unchanged when all data from minute t on are replaced by noise.
3. Label-shuffled model AUROC near 0.5 (scored by the driver from the 'shuffle' candidate). 4. No locked-test prediction exists."""
import json, sys, pathlib, copy
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, tc

out = {}; sp = json.loads((tc.PREP / "split.json").read_text())
sets = {k: set(sp[k]) for k in ("train", "tune", "locked_test", "a6_subjects")}
out["disjoint_persons"] = all(not (sets[a] & sets[b]) for a in sets for b in sets if a < b)
S, W = tc.load(("train", "tune"))
subj_tr = set(S["subj"][np.unique(W["wc"][W["set"] == 0])]); subj_tu = set(S["subj"][np.unique(W["wc"][W["set"] == 1])])
out["windows_respect_split"] = bool(subj_tr <= sets["train"] and subj_tu <= sets["tune"])
rng = np.random.default_rng(0); idx = np.sort(rng.choice(len(W["y"]), 300, replace=False)); bad = []
flags = list(tc.FEATS)
base, names = tc.tab(S, W, idx, flags)
for j, i in enumerate(idx):
    c, t = int(W["wc"][i]), int(W["wt"][i]); S2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in S.items()}
    a1, e1 = S["off1"][c] + tc.PAD1 + t, S["off1"][c + 1]; a2, e2 = S["off2"][c] + tc.PAD2 + 30 * t, S["off2"][c + 1]
    for k in list(S2):
        if k.startswith("m_") and k not in ("m_cum65", "m_last65", "m_vpfirst", "m_vpon"): S2[k][a1:e1] = rng.uniform(0, 300, e1 - a1)
        if k.startswith("s_"): S2[k][a2:e2] = rng.uniform(0, 300, e2 - a2)
    tc.derive(S2); f2, _ = tc.tab(S2, W, idx[j:j + 1], flags)
    if not np.allclose(np.nan_to_num(base[j], nan=-7), np.nan_to_num(f2[0], nan=-7), atol=1e-4): bad.append(int(i))
out["tab_future_invariant"] = dict(windows_tested=len(idx), failures=bad[:10], n_fail=len(bad))
try:
    import torch
    cfg = dict(family="gru", seq=dict(res="both", L1=60, ch=["map", "hr", "bp", "vp"]), hp={})
    T = tc.seq_tensors(S, "cpu"); b1, b2 = tc._bidx(S, W, idx, "cpu"); x1, x2 = tc.gather(T, b1, b2, cfg); sb = []
    for j, i in enumerate(idx[:100]):
        c, t = int(W["wc"][i]), int(W["wt"][i]); T2 = {k: v.clone() for k, v in T.items()}
        a1, e1 = S["off1"][c] + tc.PAD1 + t, S["off1"][c + 1]; a2, e2 = S["off2"][c] + tc.PAD2 + 30 * t, S["off2"][c + 1]
        for k in T2:
            if k.startswith(("m_", "mm_")): T2[k][a1:e1] = 99.0
            else: T2[k][a2:e2] = 99.0
        y1, y2 = tc.gather(T2, b1[j:j + 1], b2[j:j + 1], cfg)
        if not (torch.equal(y1[0], x1[j]) and torch.equal(y2[0], x2[j])): sb.append(int(i))
    out["seq_future_invariant"] = dict(windows_tested=100, n_fail=len(sb))
except ImportError:
    out["seq_future_invariant"] = "torch missing"
out["no_locked_predictions"] = not any("test" in p.name for p in (tc.RUN / "preds").glob("*")) and not tc.lock_path().exists()
out["pass"] = bool(out["disjoint_persons"] and out["windows_respect_split"] and out["tab_future_invariant"]["n_fail"] == 0
                   and isinstance(out["seq_future_invariant"], dict) and out["seq_future_invariant"]["n_fail"] == 0 and out["no_locked_predictions"])
(tc.RUN / "checks.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1)); sys.exit(0 if out["pass"] else 1)
