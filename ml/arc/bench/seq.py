"""Sequence models (GRU, 1D CNN) for the TwinCare forecaster benchmark. Same task, windows, split, tune-set threshold and
alarm scoring as bench.py (imported), so results sit in the same table. Inputs: the last 10 one-minute MAP and HR values.
One run = one (H, architecture, hidden size, learning rate, seed). Run on ARC as a Slurm array (seq.sbatch) or locally:
  python -I seq.py cases.npz out_dir TASK_ID
Model selection uses the tune set only (mean tune AUROC over seeds, see seq_summary.py).
"""
import itertools, json, os, pathlib, sys, time
import numpy as np, pandas as pd, torch, torch.nn as nn
from sklearn.metrics import roc_auc_score, average_precision_score

TASK = int(os.environ.get("SLURM_ARRAY_TASK_ID", os.environ.get("TASK", 0)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # our own code folder only (python -I drops it)
import bench as bm

GRID = list(itertools.product((10, 5), ("gru", "cnn"), (16, 64), (1e-3, 3e-3), range(5)))
H, ARCH, HID, LR, SEED = GRID[TASK]
OUT = bm.OUT / "seq"; OUT.mkdir(parents=True, exist_ok=True)
torch.manual_seed(SEED); np.random.seed(SEED); torch.set_num_threads(int(os.environ.get("SLURM_CPUS_PER_TASK", 4)))
dev = "cuda" if torch.cuda.is_available() else "cpu"


class GRU(nn.Module):
    def __init__(s, h):
        super().__init__(); s.r = nn.GRU(2, h, batch_first=True); s.o = nn.Linear(h, 1)
    def forward(s, x): return s.o(s.r(x)[0][:, -1]).squeeze(-1)


class CNN(nn.Module):
    def __init__(s, h):
        super().__init__()
        s.c = nn.Sequential(nn.Conv1d(2, h, 3, padding=1), nn.ReLU(), nn.Conv1d(h, h, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool1d(1))
        s.o = nn.Linear(h, 1)
    def forward(s, x): return s.o(s.c(x.transpose(1, 2)).squeeze(-1)).squeeze(-1)


cases = bm.load(); clin = pd.read_csv(bm.CLIN).set_index("caseid")
sid = {c: int(clin.loc[c, "subjectid"]) for c in cases}
a6 = json.loads((bm.HERE / "out/a6_split.json").read_text()); a6t = set(a6["test_subjects"])
u = np.array(sorted({s for s in sid.values() if s not in a6t})); r = np.random.default_rng(501); r.shuffle(u)
a, b = int(.6 * len(u)), int(.8 * len(u))
split = {s: "a6test" for s in a6t} | {s: "train" for s in u[:a]} | {s: "tune" for s in u[a:b]} | {s: "test" for s in u[b:]}
parts = []
for c, d in cases.items():
    w = bm.windows(d, H)
    if len(w): parts.append(np.column_stack([np.full(len(w), c), w]))
A = np.vstack(parts)
W = dict(case=A[:, 0].astype(int), t=A[:, 1].astype(int), y=A[:, 2].astype(int), X=A[:, 4:])
W["subj"] = np.array([sid[c] for c in W["case"]]); W["set"] = np.array([split[s] for s in W["subj"]])
W["set"] = np.where((W["set"] == "a6test") & ~np.isin(W["case"], a6["test_cases"]), "a6extra", W["set"])
X = W["X"]; tr = W["set"] == "train"; tu = W["set"] == "tune"
mu, sd = X[tr].mean(0), X[tr].std(0)
seqx = lambda m: torch.tensor(((X[m] - mu) / sd).reshape(-1, 2, bm.HIST).transpose(0, 2, 1), dtype=torch.float32)
net = (GRU if ARCH == "gru" else CNN)(HID).to(dev)
opt = torch.optim.Adam(net.parameters(), lr=LR, weight_decay=1e-5)
pw = torch.tensor((1 - W["y"][tr].mean()) / W["y"][tr].mean(), device=dev)
lossf = nn.BCEWithLogitsLoss(pos_weight=pw ** 0.5)
xtr, ytr = seqx(tr), torch.tensor(W["y"][tr], dtype=torch.float32); xtu = seqx(tu)


def predict(x):
    net.eval(); out = []
    with torch.no_grad():
        for i in range(0, len(x), 65536): out.append(torch.sigmoid(net(x[i:i + 65536].to(dev))).cpu().numpy())
    net.train(); return np.concatenate(out)


best, best_state, bad, t0 = -1, None, 0, time.time()
for ep in range(40):
    perm = torch.randperm(len(xtr))
    for i in range(0, len(perm), 1024):
        j = perm[i:i + 1024]; opt.zero_grad(); l = lossf(net(xtr[j].to(dev)), ytr[j].to(dev)); l.backward(); opt.step()
    auc = roc_auc_score(W["y"][tu], predict(xtu))
    if auc > best + 1e-4: best, best_state, bad = auc, {k: v.clone() for k, v in net.state_dict().items()}, 0
    else: bad += 1
    if bad >= 5: break
net.load_state_dict(best_state)
S = predict(seqx(np.ones(len(X), bool)))
res = dict(H=H, arch=ARCH, hidden=HID, lr=LR, seed=SEED, epochs=ep + 1, train_s=time.time() - t0, device=dev,
           params=int(sum(p.numel() for p in net.parameters())), tune_auroc=best)
thr = bm.Scorer({k: v[tu] for k, v in W.items()}, sid, cases, H).pick(S[tu]); res["threshold_tune"] = thr
rng = np.random.default_rng(SEED)
for ts in ("test", "a6test"):
    te = W["set"] == ts; y = W["y"][te]; sc = bm.Scorer({k: v[te] for k, v in W.items()}, sid, cases, H)
    per, L = sc.run(S[te], thr)
    ci = bm.boot_auc(y, {"alarm": -X[te, bm.HIST - 1], "seq": S[te]}, W["subj"][te], rng, int(os.environ.get("B", 200)))
    m75 = X[te, bm.HIST - 1] >= 75
    res[ts] = dict(auroc=roc_auc_score(y, S[te]), auprc=average_precision_score(y, S[te]), auroc_ci=ci["seq"]["auroc"], auprc_ci=ci["seq"]["auprc"],
                   d_auroc_vs_alarm_ci=ci["seq"]["d_auroc"], auroc_map_ge_75=roc_auc_score(y[m75], S[te][m75]), calibration=bm.calib(y, S[te]),
                   alarm_at_tune_threshold=dict(**sc.summ(per, L), **sc.boot(per, rng, 200)))
    if ts == "test": np.save(OUT / f"pred_{TASK:03d}.npy", S[te].astype(np.float32))
(OUT / f"seq_{TASK:03d}.json").write_text(json.dumps(res, indent=1, default=float))
print(json.dumps({k: res[k] for k in ("H", "arch", "hidden", "lr", "seed", "epochs", "tune_auroc")}), res["test"]["auroc"], res["test"]["alarm_at_tune_threshold"]["sensitivity"])
