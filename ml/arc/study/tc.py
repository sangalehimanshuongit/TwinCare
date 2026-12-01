"""TwinCare forecaster study library: data access with the locked-test guard, features, models, alarm scoring, bootstrap.
Design study, not a test of record. Rules: PREREG.md.
"""
import json, os, pathlib, hashlib, time
import numpy as np

ROOT = pathlib.Path(os.environ.get("TC_ROOT", "~/twincare/study")).expanduser()
PREP, RUN = ROOT / "prep", ROOT / "run"
PAD1, PAD2, HIST, H, LOOK, REALERT = 60, 300, 10, 10, 20, 10
SETS = dict(train=0, tune=1, test=2, a6=3)
VPK = ("nepi", "phen", "epi", "dopa", "vaso")


# ---------------- data with the lock ----------------
def lock_path(): return RUN / "FINAL_LOCK"


def load(sets=("train", "tune")):
    """Store plus the window rows of the requested sets. The locked test and A6 sets open only inside final.py, once."""
    if {"test", "a6"} & set(sets):
        if os.environ.get("TC_FINAL") != "1": raise PermissionError("locked test requested outside final.py")
        if lock_path().exists() and os.environ.get("TC_FINAL_ACTIVE") != "1": raise PermissionError("locked test already used once")
    z = np.load(PREP / "store.npz"); S = {k: z[k] for k in z.files}
    w = np.load(PREP / "windows_H10.npz"); W = {k: w[k] for k in w.files}
    keep = np.isin(W["set"], [SETS[s] for s in sets]); W = {k: v[keep] for k, v in W.items()}
    derive(S); return S, W


def derive(S):
    """Per-case running quantities that use only data up to and including each minute."""
    off, C = S["off1"], len(S["case"]); m = S["m_map"]
    cum65 = np.zeros(len(m), np.float32); last65 = np.full(len(m), -1e4, np.float32); vpfirst = np.full(len(m), -1e4, np.float32)
    vpon = np.zeros(len(m), bool)
    for k in VPK: vpon |= np.nan_to_num(S["m_" + k]) > 0
    S["m_vpon"] = vpon.astype(np.float32)
    for i in range(C):
        a, b = off[i] + PAD1, off[i + 1]; seg = m[a:b]; lo = np.nan_to_num(seg, nan=999) < 65; ix = np.arange(b - a, dtype=np.float32)
        cum65[a:b] = np.cumsum(lo); last65[a:b] = np.maximum.accumulate(np.where(lo, ix, -1e4))
        v = vpon[a:b]; first = np.flatnonzero(v)
        if len(first): vpfirst[a + first[0]: b] = first[0]
    S["m_cum65"], S["m_last65"], S["m_vpfirst"] = cum65, last65, vpfirst


# ---------------- tabular features ----------------
def _slope(x):
    """Least-squares slope per row, ignoring NaN."""
    L = x.shape[1]; k = np.arange(L, dtype=np.float64); ok = np.isfinite(x); n = ok.sum(1)
    kx = np.where(ok, k, 0.0); xx = np.where(ok, x, 0.0)
    sk, sx = kx.sum(1), xx.sum(1); skk, skx = (kx * kx).sum(1), (kx * xx).sum(1)
    den = n * skk - sk * sk
    with np.errstate(invalid="ignore", divide="ignore"): return np.where(den > 0, (n * skx - sk * sx) / den, np.nan)


def _nan(f, x):
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore"); return f(x, axis=1)


FEATS = ("base", "curmap", "hist30", "hist60", "bp", "s2", "vp", "hx", "time")


def tab(S, W, idx, flags):
    """Features for windows idx. Every value uses minutes < t (1-min) or 2-s bins < 30 t only."""
    c, t = W["wc"][idx].astype(np.int64), W["wt"][idx].astype(np.int64)
    b1 = S["off1"][c] + PAD1 + t
    hist = lambda k, L: S["m_" + k][b1[:, None] - L + np.arange(L)].astype(np.float64)
    cols, names = [], []
    add = lambda nm, v: (cols.append(np.asarray(v, np.float32)), names.append(nm))
    mp = hist("map", HIST)
    if "curmap" in flags: add("map_last", mp[:, -1])
    if "base" in flags:
        hr = hist("hr", HIST); rowmean = _nan(np.nanmean, hr); hr = np.where(np.isfinite(hr), hr, rowmean[:, None])
        for j in range(HIST): add(f"map_m{HIST-j}", mp[:, j])
        for j in range(HIST): add(f"hr_m{HIST-j}", hr[:, j])
        kk = np.arange(HIST) - (HIST - 1) / 2; k5 = np.arange(5) - 2
        add("map_s10", mp @ kk / (kk @ kk)); add("map_s5", mp[:, -5:] @ k5 / (k5 @ k5)); add("map_sd", mp.std(1)); add("map_min", mp.min(1))
        add("map_max", mp.max(1)); add("map_chg", mp[:, -1] - mp[:, 0]); add("hr_s10", hr @ kk / (kk @ kk)); add("hr_sd", hr.std(1)); add("hr_chg", hr[:, -1] - hr[:, 0])
    for L in (30, 60):
        if f"hist{L}" in flags:
            x = hist("map", L); h = hist("hr", L)
            add(f"map_mean{L}", _nan(np.nanmean, x)); add(f"map_sd{L}", _nan(np.nanstd, x)); add(f"map_min{L}", _nan(np.nanmin, x)); add(f"map_max{L}", _nan(np.nanmax, x))
            add(f"map_slope{L}", _slope(x)); add(f"map_dev{L}", mp[:, -1] - _nan(np.nanmean, x)); add(f"map_f70_{L}", _nan(np.nanmean, np.where(np.isfinite(x), x < 70, np.nan)))
            add(f"map_f75_{L}", _nan(np.nanmean, np.where(np.isfinite(x), x < 75, np.nan))); add(f"map_nvalid{L}", np.isfinite(x).sum(1))
            add(f"hr_mean{L}", _nan(np.nanmean, h)); add(f"hr_sd{L}", _nan(np.nanstd, h)); add(f"hr_slope{L}", _slope(h))
    if "bp" in flags:
        s, d = hist("sbp", HIST), hist("dbp", HIST); pp = s - d
        add("sbp_last", s[:, -1]); add("dbp_last", d[:, -1]); add("pp_last", pp[:, -1]); add("pp_mean10", _nan(np.nanmean, pp)); add("pp_slope10", _slope(pp))
        add("sbp_slope10", _slope(s)); add("dbp_slope10", _slope(d)); add("ppr_last", pp[:, -1] / s[:, -1])
    if "s2" in flags:
        b2 = S["off2"][c] + PAD2 + 30 * t
        x2 = S["s_map2"][b2[:, None] - 150 + np.arange(150)].astype(np.float64); h2 = S["s_hr2"][b2[:, None] - 150 + np.arange(150)].astype(np.float64)
        for L in (30, 60, 150):
            x = x2[:, -L:]; add(f"m2_min{L}", _nan(np.nanmin, x)); add(f"m2_max{L}", _nan(np.nanmax, x)); add(f"m2_sd{L}", _nan(np.nanstd, x)); add(f"m2_slope{L}", _slope(x))
        add("m2_last", x2[:, -1]); add("m2_f70_150", _nan(np.nanmean, np.where(np.isfinite(x2), x2 < 70, np.nan)))
        add("h2_sd150", _nan(np.nanstd, h2)); add("h2_slope150", _slope(h2)); add("h2_sd30", _nan(np.nanstd, h2[:, -30:]))
    if "vp" in flags:
        last = lambda k, lag=1: S["m_" + k][b1 - lag]
        add("nepi_last", last("nepi")); add("nepi_d10", last("nepi") - last("nepi", 11)); add("nepi_d30", last("nepi") - last("nepi", 31))
        add("phen_last", last("phen")); add("epi_last", last("epi")); add("vp_on", S["m_vpon"][b1 - 1]); add("vp_min60", hist("vpon", 60).sum(1))
        vf = S["m_vpfirst"][b1 - 1]; add("vp_since_start", np.where(vf > -1e3, t - 1 - vf, -1))
    if "hx" in flags:
        l65 = S["m_last65"][b1 - 1]; add("min_since_lt65", np.where(l65 > -1e3, t - 1 - l65, 600).clip(0, 600)); add("n_min_lt65", S["m_cum65"][b1 - 1])
    if "time" in flags: add("elapsed_min", t)
    return np.column_stack(cols), names


# ---------------- configs ----------------
def cid_of(cfg): return cfg["family"] + "-" + hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:8]


def describe(cfg):
    f = cfg["family"]
    if f in ("lgb", "hgb"): return f"{f} feats={'+'.join(cfg['feats'])} " + " ".join(f"{k}={v}" for k, v in sorted(cfg["hp"].items()))
    if f == "ens": return "ensemble(" + ", ".join(cfg["members"]) + ")"
    s = cfg["seq"]; return f"{f} res={s['res']} L1={s['L1']} ch={'+'.join(s['ch'])} " + " ".join(f"{k}={v}" for k, v in sorted(cfg["hp"].items()))


# ---------------- tree models ----------------
def fit_tree(cfg, S, W, seed, outdir):
    tr = np.flatnonzero((W["set"] == 0) & ~W["inner"]); iv = np.flatnonzero((W["set"] == 0) & W["inner"])
    Xtr, names = tab(S, W, tr, cfg["feats"]); Xiv, _ = tab(S, W, iv, cfg["feats"]); ytr, yiv = W["y"][tr], W["y"][iv]
    if cfg.get("shuffle"):  # leakage guard: labels permuted within the training data
        rs = np.random.default_rng(seed); ytr, yiv = rs.permutation(ytr), rs.permutation(yiv)
    hp = dict(cfg["hp"])
    if os.environ.get("TC_SMOKE") == "1": hp["max_trees"] = min(hp.get("max_trees", 60), 60); hp["trees"] = min(hp.get("trees", 60), 30)
    if cfg["family"] == "hgb":
        from sklearn.ensemble import HistGradientBoostingClassifier
        import pickle
        m = HistGradientBoostingClassifier(max_iter=hp["trees"], learning_rate=hp["lr"], max_depth=hp.get("depth"), min_samples_leaf=hp.get("min_leaf", 200),
                                           early_stopping=False, random_state=seed).fit(np.vstack([Xtr, Xiv]), np.concatenate([ytr, yiv]))
        (outdir / f"seed{seed}.pkl").write_bytes(pickle.dumps(m)); nodes = sum(len(p.nodes) for it in m._predictors for p in it)
        return dict(trees=hp["trees"], nodes=int(nodes), n_features=len(names))
    import lightgbm as lgb
    params = dict(objective="binary", learning_rate=hp["lr"], num_leaves=hp["leaves"], min_child_samples=hp["min_child"], feature_fraction=hp["ff"],
                  bagging_fraction=0.8, bagging_freq=1, lambda_l2=hp.get("l2", 1.0), max_depth=hp.get("depth", -1), seed=seed, verbose=-1,
                  num_threads=int(os.environ.get("SLURM_CPUS_PER_TASK", 8)))
    dtr = lgb.Dataset(Xtr, ytr, feature_name=names); div = lgb.Dataset(Xiv, yiv, reference=dtr)
    b = lgb.train(params, dtr, num_boost_round=hp["max_trees"], valid_sets=[div], callbacks=[lgb.early_stopping(100, verbose=False)])
    b.save_model(str(outdir / f"seed{seed}.txt"), num_iteration=b.best_iteration)
    d = b.dump_model(num_iteration=b.best_iteration); nodes = sum(_count_nodes(t["tree_structure"]) for t in d["tree_info"])
    return dict(trees=int(b.best_iteration), nodes=int(nodes), n_features=len(names))


def _count_nodes(n): return 1 + (_count_nodes(n["left_child"]) + _count_nodes(n["right_child"]) if "left_child" in n else 0)


def predict_tree(cfg, S, W, idx, mdir, seeds):
    X, _ = tab(S, W, idx, cfg["feats"]); P = []
    for s in seeds:
        if cfg["family"] == "hgb":
            import pickle
            P.append(pickle.loads((mdir / f"seed{s}.pkl").read_bytes()).predict_proba(X)[:, 1])
        else:
            import lightgbm as lgb
            P.append(lgb.Booster(model_file=str(mdir / f"seed{s}.txt")).predict(X))
    return np.array(P)


# ---------------- sequence models ----------------
NORM = dict(map=(80, 15), sbp=(120, 25), dbp=(60, 12), hr=(75, 15))


def seq_tensors(S, dev):
    """Normalised channels kept on the device; NaN becomes 0 and a mask channel marks observed values."""
    import torch
    T = {}
    for k, (mu, sd) in NORM.items():
        a = S["m_" + k].astype(np.float32); T["m_" + k] = torch.tensor(np.nan_to_num((a - mu) / sd), device=dev); T["mm_" + k] = torch.tensor(np.isfinite(a).astype(np.float32), device=dev)
    for k in ("nepi", "phen", "epi"): T["m_" + k] = torch.tensor(np.log1p(np.nan_to_num(S["m_" + k]).clip(0)).astype(np.float32), device=dev)
    T["m_vpon"] = torch.tensor(S["m_vpon"], device=dev)
    for k, (mu, sd) in (("map2", NORM["map"]), ("hr2", NORM["hr"])):
        a = S["s_" + k].astype(np.float32); T["s_" + k] = torch.tensor(np.nan_to_num((a - mu) / sd), device=dev); T["sm_" + k] = torch.tensor(np.isfinite(a).astype(np.float32), device=dev)
    return T


def chan_list(ch):
    out = []
    if "map" in ch: out += ["m_map", "mm_map"]
    if "hr" in ch: out += ["m_hr", "mm_hr"]
    if "bp" in ch: out += ["m_sbp", "m_dbp", "mm_sbp"]
    if "vp" in ch: out += ["m_nepi", "m_phen", "m_epi", "m_vpon"]
    return out


def gather(T, b1, b2, cfg):
    """b1: index of minute t in the 1-min store, b2: index of 2-s bin 30t. Returns inputs ending strictly before t."""
    import torch
    s = cfg["seq"]; x1 = x2 = None
    if s["res"] in ("1m", "both"):
        L = s["L1"]; ix = b1[:, None] - L + torch.arange(L, device=b1.device)
        x1 = torch.stack([T[k][ix] for k in chan_list(s["ch"])], -1)
    if s["res"] in ("2s", "both"):
        ix = b2[:, None] - 300 + torch.arange(300, device=b2.device)
        x2 = torch.stack([T[k][ix] for k in ("s_map2", "sm_map2", "s_hr2", "sm_hr2")], -1)
    return x1, x2


def build_net(cfg):
    import torch, torch.nn as nn
    s, hp, fam = cfg["seq"], cfg["hp"], cfg["family"]; h = hp["hidden"]

    class Chomp(nn.Module):
        def __init__(s_, n): super().__init__(); s_.n = n
        def forward(s_, x): return x[..., :-s_.n] if s_.n else x

    class TCN(nn.Module):
        def __init__(s_, cin, L):
            super().__init__(); layers, d, c = [], 1, cin
            while d < L:
                layers += [nn.Conv1d(c, h, 3, padding=2 * d, dilation=d), Chomp(2 * d), nn.GELU(), nn.Dropout(hp["drop"])]; c = h; d *= 2
            s_.net = nn.Sequential(*layers)
        def forward(s_, x): return s_.net(x.transpose(1, 2))[..., -1]

    class GRU(nn.Module):
        def __init__(s_, cin, L): super().__init__(); s_.g = nn.GRU(cin, h, num_layers=hp["layers"], batch_first=True, dropout=hp["drop"] if hp["layers"] > 1 else 0)
        def forward(s_, x): return s_.g(x)[0][:, -1]

    class TF(nn.Module):
        def __init__(s_, cin, L, patch):
            super().__init__(); s_.p = patch; s_.emb = nn.Linear(cin * patch, h); s_.pos = nn.Parameter(torch.zeros(1, L // patch, h))
            s_.enc = nn.TransformerEncoder(nn.TransformerEncoderLayer(h, 4, 2 * h, hp["drop"], batch_first=True, norm_first=True), hp["layers"])
        def forward(s_, x):
            B, L, C = x.shape; z = s_.emb(x.reshape(B, L // s_.p, s_.p * C)) + s_.pos; z = s_.enc(z); return torch.cat([z[:, -1], z.mean(1)], -1)

    def enc(cin, L, patch):
        if fam == "gru": return GRU(cin, L), h
        if fam == "tcn": return TCN(cin, L), h
        return TF(cin, L, patch), 2 * h

    class Net(nn.Module):
        def __init__(s_):
            super().__init__(); dim = 0
            if s["res"] in ("1m", "both"): s_.e1, d1 = enc(len(chan_list(s["ch"])), s["L1"], 1); dim += d1
            if s["res"] in ("2s", "both"): s_.e2, d2 = enc(4, 300, 10); dim += d2
            s_.head = nn.Sequential(nn.Linear(dim, 64), nn.GELU(), nn.Dropout(hp["drop"]), nn.Linear(64, 1))
        def forward(s_, x1, x2):
            z = [m(x) for m, x in ((getattr(s_, "e1", None), x1), (getattr(s_, "e2", None), x2)) if m is not None]
            return s_.head(torch.cat(z, -1)).squeeze(-1)
    return Net()


def _bidx(S, W, idx, dev):
    import torch
    c, t = W["wc"][idx].astype(np.int64), W["wt"][idx].astype(np.int64)
    return torch.tensor(S["off1"][c] + PAD1 + t, device=dev), torch.tensor(S["off2"][c] + PAD2 + 30 * t, device=dev)


def fast_auc(y, s):
    o = np.argsort(s, kind="mergesort"); r = np.empty(len(s)); r[o] = np.arange(1, len(s) + 1)
    _, inv, cnt = np.unique(s, return_inverse=True, return_counts=True)
    sums = np.bincount(inv, r); r = (sums / cnt)[inv]; npos = y.sum(); nneg = len(y) - npos
    return (r[y == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg)


def fit_seq(cfg, S, W, seed, outdir, T=None):
    import torch
    dev = "cuda" if torch.cuda.is_available() else "cpu"; torch.manual_seed(seed); np.random.seed(seed)
    T = T or seq_tensors(S, dev); hp = dict(cfg["hp"])
    if os.environ.get("TC_SMOKE") == "1": hp["epochs"] = 1
    tr = np.flatnonzero((W["set"] == 0) & ~W["inner"]); iv = np.flatnonzero((W["set"] == 0) & W["inner"])
    b1tr, b2tr = _bidx(S, W, tr, dev); b1iv, b2iv = _bidx(S, W, iv, dev)
    ytr = torch.tensor(W["y"][tr].astype(np.float32), device=dev); yiv = W["y"][iv]
    net = build_net(cfg).to(dev); opt = torch.optim.AdamW(net.parameters(), lr=hp["lr"], weight_decay=hp["wd"])
    E, bs = hp["epochs"], 1024; steps = E * (len(tr) // bs + 1); sch = torch.optim.lr_scheduler.OneCycleLR(opt, hp["lr"], total_steps=steps)
    lossf = torch.nn.BCEWithLogitsLoss(); best, best_state, bad, hist = -1, None, 0, []
    for ep in range(E):
        net.train(); perm = torch.randperm(len(tr), device=dev)
        for i in range(0, len(tr), bs):
            j = perm[i:i + bs]; x1, x2 = gather(T, b1tr[j], b2tr[j], cfg)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=dev == "cuda"):
                out = net(x1, x2)
            loss = lossf(out.float(), ytr[j]); opt.zero_grad(set_to_none=True); loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step(); sch.step()
        p = _pred(net, T, b1iv, b2iv, cfg, dev); a = fast_auc(yiv, p); hist.append(round(float(a), 5))
        if a > best: best, bad, best_state = a, 0, {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= hp.get("patience", 3): break
    torch.save(best_state, outdir / f"seed{seed}.pt")
    params = sum(p.numel() for p in net.parameters())
    return dict(params=int(params), inner_auc_by_epoch=hist, best_inner_auc=float(best))


def _pred(net, T, b1, b2, cfg, dev):
    import torch
    net.eval(); out = []
    with torch.no_grad():
        for i in range(0, len(b1), 8192):
            x1, x2 = gather(T, b1[i:i + 8192], b2[i:i + 8192], cfg)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=dev == "cuda"):
                out.append(torch.sigmoid(net(x1, x2).float()).cpu().numpy())
    return np.concatenate(out)


def predict_seq(cfg, S, W, idx, mdir, seeds, T=None):
    import torch
    dev = "cuda" if torch.cuda.is_available() else "cpu"; T = T or seq_tensors(S, dev); b1, b2 = _bidx(S, W, idx, dev); P = []
    for s in seeds:
        net = build_net(cfg).to(dev); net.load_state_dict(torch.load(mdir / f"seed{s}.pt", map_location=dev)); P.append(_pred(net, T, b1, b2, cfg, dev))
    return np.array(P)


def predict(cfg, S, W, idx, seeds=(0, 1, 2), T=None):
    """Seed-mean probability for windows idx. Ensembles average their members."""
    if cfg["family"] == "ens":
        return np.mean([predict(json.loads((RUN / "configs" / f"{m}.json").read_text()), S, W, idx, seeds, T) for m in cfg["members"]], 0)
    mdir = RUN / "models" / cid_of(cfg)
    P = predict_tree(cfg, S, W, idx, mdir, seeds) if cfg["family"] in ("lgb", "hgb") else predict_seq(cfg, S, W, idx, mdir, seeds, T)
    return P.mean(0)


# ---------------- alarm scoring (identical rules to the Mac bench.py) ----------------
def case_struct(S, W, idx):
    """Per case: positions in idx, scored minutes, onsets, MAP at onset - H (for the MAP >= 75 episode stratum)."""
    c = W["wc"][idx]; order = np.lexsort((W["wt"][idx], c)); assert (order == np.arange(len(idx))).all(), "windows must be sorted by case, t"
    out = []; bounds = np.flatnonzero(np.diff(c)) + 1
    epc = S["ep_case"]
    for g in np.split(np.arange(len(idx)), bounds):
        ci = int(c[g[0]]); ts = W["wt"][idx][g].astype(np.float64); ons = S["ep_on"][epc == ci]
        m = S["m_map"][S["off1"][ci] + PAD1: S["off1"][ci + 1]]
        j = np.floor(ons - H).astype(int) - 1; mo = np.where((j >= 0) & (j < len(m)), m[np.clip(j, 0, len(m) - 1)], np.nan)
        out.append((ci, g, ts, ons, np.nan_to_num(mo, nan=-1) >= 75))
    return out


COLS = ["warnable", "warned", "warned_any", "false", "counts", "nwin", "alerting", "hi_n", "hi_w"]


def event_matrix(cs, score, grid):
    """M[case, k, col]: alarm counts for every threshold in grid (ascending)."""
    K = len(grid); M = np.zeros((len(cs), K, len(COLS)))
    for r, (ci, g, ts, ons, hi) in enumerate(cs):
        sc = score[g]; AL = sc[None, :] >= grid[:, None]; n = len(ts)
        if len(ons):
            lead = ons[:, None] - ts[None, :]; el = (lead >= H) & (lead <= LOOK); an = (lead > 0) & (lead <= LOOK)
            wn = el.any(1); w = (AL.astype(np.float32) @ el.T.astype(np.float32)) > 0; wa = (AL.astype(np.float32) @ an.T.astype(np.float32)) > 0
            M[r, :, 0] = wn.sum(); M[r, :, 1] = (w & wn).sum(1); M[r, :, 2] = (wa & wn).sum(1); M[r, :, 7] = (hi & wn).sum(); M[r, :, 8] = (w & wn & hi).sum(1)
            nofut = ~(((ons[None, :] > ts[:, None]) & (ons[None, :] <= ts[:, None] + LOOK)).any(1))
        else:
            nofut = np.ones(n, bool)
        prev = np.concatenate([[False], np.diff(ts) == 1])
        start = AL & ~(np.concatenate([np.zeros((K, 1), bool), AL[:, :-1]], 1) & prev[None, :])
        si = np.maximum.accumulate(np.where(start, np.arange(n)[None, :], -1), 1); counted = AL & (((np.arange(n)[None, :] - si) % REALERT) == 0)
        M[r, :, 3] = (counted & nofut[None, :]).sum(1); M[r, :, 4] = counted.sum(1); M[r, :, 5] = n; M[r, :, 6] = AL.sum(1)
    return M


def make_grid(score, K=400):
    q = np.concatenate([np.linspace(0, .7, 40, endpoint=False), np.linspace(.7, .9999, K - 40)])
    return np.unique(np.quantile(score, q))


def op_point(G, limit=1.0):
    """G[..., K, col] summed counts -> index of the lowest threshold with FA/h <= limit."""
    fa = G[..., 3] / (G[..., 5] / 60); ok = fa <= limit
    k = np.where(ok.any(-1), ok.argmax(-1), G.shape[-2] - 1); return k, fa


def ratio(a, b):
    with np.errstate(invalid="ignore", divide="ignore"): return np.where(b > 0, a / b, np.nan)


def boot_weights(cs, person_of_case, reps, seed):
    persons = np.array([person_of_case[ci] for ci, *_ in cs]); u, inv = np.unique(persons, return_inverse=True)
    rng = np.random.default_rng(seed); Wp = rng.multinomial(len(u), np.full(len(u), 1 / len(u)), size=reps).astype(np.float64)
    return Wp[:, inv]  # reps x cases


def event_stats(M, CW, limit=1.0):
    """Point and bootstrap values of sensitivity at the 1 FA/h operating point (threshold re-picked in each resample)."""
    G0 = M.sum(0); k0, fa0 = op_point(G0, limit)
    GB = np.einsum("rc,ckj->rkj", CW, M); kb, fab = op_point(GB, limit); r = np.arange(len(CW))
    pick = lambda G, k, col: G[..., k, col] if G.ndim == 2 else G[r, k, col]
    sens = lambda G, k: ratio(pick(G, k, 1), pick(G, k, 0))
    return dict(k=int(k0), sens=float(sens(G0, k0)), fa=float(fa0[k0]), sens_any=float(ratio(G0[k0, 2], G0[k0, 0])), sens_hi=float(ratio(G0[k0, 8], G0[k0, 7])),
                n_ep=int(G0[0, 0]), n_ep_hi=int(G0[0, 7]),
                boot_sens=sens(GB, kb), boot_sens_hi=ratio(GB[r, kb, 8], GB[r, kb, 7]), boot_sens_any=ratio(GB[r, kb, 2], GB[r, kb, 0]))


def case_of_window(cs, n):
    caseof = np.zeros(n, int)
    for r, (ci, g, *_) in enumerate(cs): caseof[g] = r
    return caseof


def wauc_boot(y, s, CW, caseof):
    """AUROC point estimate and one value per bootstrap row of case weights CW (reps x cases); caseof maps windows to cases."""
    _, inv = np.unique(s, return_inverse=True); G = inv.max() + 1; y = y.astype(np.float64)
    def one(w):
        pos = np.bincount(inv, w * y, G); neg = np.bincount(inv, w * (1 - y), G)
        below = np.cumsum(neg) - neg; return (pos * (below + 0.5 * neg)).sum() / (pos.sum() * neg.sum())
    return float(one(np.ones(len(y)))), np.array([one(cw[caseof]) for cw in CW])


def ci(a, lo=2.5, hi=97.5): a = np.asarray(a, float); a = a[np.isfinite(a)]; return [float(np.percentile(a, lo)), float(np.percentile(a, hi))] if len(a) else [np.nan, np.nan]
