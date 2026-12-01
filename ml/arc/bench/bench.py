"""TwinCare forecaster benchmark on VitalDB (open surgical data, CC BY 4.0; Lee 2022 Sci Data).

Task (fixed before results): at each minute t, from the last 10 one-minute MAP and HR values, predict whether a
hypotension episode (MAP < 65 mmHg sustained >= 60 s, see prep.py) starts within the next H = 5 or 10 min.
Windows excluded: any of the 10 MAP minutes missing, fewer than 7 HR minutes, last-minute MAP < 65, or t inside an episode
(already hypotensive). A window whose future has < 50 % valid MAP minutes and no onset is dropped (unknown label).
Split by subject: the 135 A6 test subjects are held out; their 137 A6 test cases form the continuity test (other surgeries of those people are unused); the other subjects are split
60/20/20 into train / tune / new test (seed 501). Every threshold and calibration is set on tune, then applied once to test.

Alarm scoring (DI-03): an alert is on at a scored minute when score >= threshold. A run of alert minutes counts once at its
start and again every 10 min while on. A count is false if no episode starts within the next 20 min. An episode is warned
>= H min ahead if an alert was on at a scored minute 20 to H min before onset; lead time = onset minus first alert in the
20 min before onset. Sensitivity at 1 FA/h: the lowest tune-set threshold with <= 1 false alert per scored hour.

Usage: python -I bench.py [cases.npz] [out_dir]   (env: B=bootstrap reps, default 500; SEED=501)
"""
import json, os, pathlib, sys, time
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import roc_auc_score, average_precision_score

HERE = pathlib.Path(__file__).resolve().parent
NPZ = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out/cases.npz"
OUT = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "out"
CLIN = pathlib.Path(os.environ.get("CLIN", "cases.csv"))
B = int(os.environ.get("B", 500)); SEED = int(os.environ.get("SEED", 501))
HIST, LOOK, REALERT = 10, 20, 10
T0 = time.time()
log = lambda *a: print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)


def load():
    z = np.load(NPZ); cases = {}
    for k in z.files:
        c, f = k.split("_", 1); cases.setdefault(int(c), {})[f] = z[k]
    return cases


def windows(d, H):
    m, h, vp, ep = d["map"].astype(float), d["hr"].astype(float), d["vp"], d["ep"]
    n = len(m); ons = ep[:, 0] if len(ep) else np.zeros(0)
    rows = []
    for t in range(HIST, n):
        x = m[t - HIST:t]
        if not np.isfinite(x).all() or x[-1] < 65: continue
        if len(ep) and ((ep[:, 0] <= t) & (t <= ep[:, 1])).any(): continue
        y = h[t - HIST:t]; ok = np.isfinite(y)
        if ok.sum() < 7: continue
        if not ok.all(): y = np.interp(np.arange(HIST), np.flatnonzero(ok), y[ok])
        lab = int(((ons > t) & (ons <= t + H)).any())
        fut = m[t:t + H]
        if not lab and (len(fut) < H or np.isfinite(fut).mean() < 0.5): continue
        vpw = bool(vp[max(0, t - HIST):t].any()) if bool(d.get("inf_known", True)) else np.nan
        rows.append((t, lab, vpw, *x, *y))
    return np.array(rows, float).reshape(-1, 3 + 2 * HIST)


def derived(X):
    mp, hr = X[:, :HIST], X[:, HIST:]; k = np.arange(HIST) - (HIST - 1) / 2; k5 = np.arange(5) - 2
    s10 = mp @ k / (k @ k); s5 = mp[:, -5:] @ k5 / (k5 @ k5); hs = hr @ k / (k @ k)
    return np.column_stack([s10, s5, mp.std(1), mp.min(1), mp.max(1), mp[:, -1] - mp[:, 0], hs, hr.std(1), hr[:, -1] - hr[:, 0]])


def trend_score(X, H):
    """Linear-trend extrapolation: OLS line through the last 5 one-minute MAP values, extended H minutes. Score = minus predicted MAP."""
    k5 = np.arange(5) - 2; mp = X[:, HIST - 5:HIST]
    slope = mp @ k5 / (k5 @ k5); return -(mp.mean(1) + slope * (2 + H))


# ---------------- alarm scoring ----------------
def score_case(ts, sc, ons, mp_at, thr, H):
    al = sc >= thr; at = ts[al]
    warnable = warned = warned_any = 0; leads = []; hi_w = hi_n = 0
    for o in ons:
        lead = o - ts
        el = (lead >= H) & (lead <= LOOK)
        if not el.any(): continue
        warnable += 1; w = bool((el & al).any()); warned += w
        a = (lead > 0) & (lead <= LOOK) & al
        if a.any(): warned_any += 1; leads.append(float(lead[a].max()))
        hi = mp_at(o, H) >= 75
        hi_n += hi; hi_w += hi and w
    false_c = counts = 0
    if len(at):
        brk = np.flatnonzero(np.diff(at) != 1) + 1
        for run in np.split(at, brk):
            for s in run[::REALERT]:
                counts += 1; false_c += not ((ons > s) & (ons <= s + LOOK)).any()
    return np.array([warnable, warned, warned_any, false_c, counts, len(ts), al.sum(), hi_n, hi_w], float), leads


class Scorer:
    def __init__(self, W, S, cases, H):
        self.H = H; self.items = []
        for c in np.unique(W["case"]):
            i = W["case"] == c; d = cases[int(c)]; m = d["map"].astype(float)
            def mp_at(o, H, m=m):
                j = int(np.floor(o - H)) - 1
                return m[j] if 0 <= j < len(m) and np.isfinite(m[j]) else -1
            self.items.append((int(c), W["t"][i], np.flatnonzero(i), d["ep"][:, 0] if len(d["ep"]) else np.zeros(0), mp_at))
        self.subj = S

    def run(self, scores, thr):
        per, L = {}, []
        for c, ts, idx, ons, mp_at in self.items:
            a, l = score_case(ts, scores[idx], ons, mp_at, thr, self.H); per[c] = a; L += l
        return per, L

    @staticmethod
    def summ(per, L=None):
        a = np.sum(list(per.values()), 0); h = a[5] / 60
        return dict(warnable=int(a[0]), warned=int(a[1]), sensitivity=a[1] / a[0] if a[0] else np.nan, sensitivity_any_lead=a[2] / a[0] if a[0] else np.nan,
                    false_per_h=a[3] / h, alert_counts=int(a[4]), scored_hours=h, time_alerting=a[6] / a[5],
                    episodes_from_map75=int(a[7]), sensitivity_from_map75=a[8] / a[7] if a[7] else np.nan,
                    median_lead_min=float(np.median(L)) if L else np.nan)

    def pick(self, scores, limit=1.0):
        """Lowest threshold whose false alert rate is <= limit (bisection on score quantiles)."""
        qs = np.quantile(scores, np.linspace(0, 1, 2001)); lo, hi = 0, 2000
        if self.summ(self.run(scores, qs[hi])[0])["false_per_h"] > limit: return float(qs[hi])
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.summ(self.run(scores, qs[mid])[0])["false_per_h"] <= limit: hi = mid
            else: lo = mid
        return float(qs[hi])

    def boot(self, per, rng, reps):
        subj = np.array([self.subj[c] for c in per]); A = np.array(list(per.values()))
        u, inv = np.unique(subj, return_inverse=True); G = np.zeros((len(u), A.shape[1]))
        np.add.at(G, inv, A); se, fa, sa = [], [], []
        for _ in range(reps):
            s = G[rng.integers(0, len(u), len(u))].sum(0); se.append(s[1] / s[0] if s[0] else np.nan); fa.append(s[3] / (s[5] / 60)); sa.append(s[2] / s[0] if s[0] else np.nan)
        return dict(sensitivity_ci=np.nanpercentile(se, [2.5, 97.5]).tolist(), false_per_h_ci=np.percentile(fa, [2.5, 97.5]).tolist(),
                    sensitivity_any_lead_ci=np.nanpercentile(sa, [2.5, 97.5]).tolist())


def boot_auc(y, scores, groups, rng, reps):
    """Subject-bootstrap 95 % CIs for AUROC and AUPRC of several models on the same resamples, plus paired difference vs the alarm."""
    u, inv = np.unique(groups, return_inverse=True); idx_by = [np.flatnonzero(inv == k) for k in range(len(u))]
    R = {k: dict(auroc=[], auprc=[], d_auroc=[]) for k in scores}
    for _ in range(reps):
        pick = rng.integers(0, len(u), len(u)); ii = np.concatenate([idx_by[k] for k in pick])
        yy = y[ii]
        if yy.min() == yy.max(): continue
        base = roc_auc_score(yy, scores["alarm"][ii])
        for k, s in scores.items():
            a = roc_auc_score(yy, s[ii]); R[k]["auroc"].append(a); R[k]["auprc"].append(average_precision_score(yy, s[ii])); R[k]["d_auroc"].append(a - base)
    return {k: {m: np.percentile(v, [2.5, 97.5]).tolist() for m, v in r.items()} for k, r in R.items()}


def calib(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6); lg = np.log(p / (1 - p))
    cl = LogisticRegression(C=1e6).fit(lg[:, None], y)
    return dict(brier=float(np.mean((p - y) ** 2)), brier_ref=float(np.mean((y.mean() - y) ** 2)), slope=float(cl.coef_[0, 0]), intercept=float(cl.intercept_[0]),
                mean_pred=float(p.mean()), observed=float(y.mean()))


def platt(s_tune, y_tune):
    mu, sd = s_tune.mean(), s_tune.std() + 1e-9
    cl = LogisticRegression(C=1e6).fit(((s_tune - mu) / sd)[:, None], y_tune)
    return lambda s: cl.predict_proba(((s - mu) / sd)[:, None])[:, 1]


def run(H, cases, sid, split, clin):
    log("H", H, "building windows")
    parts = []
    for c, d in cases.items():
        w = windows(d, H)
        if len(w): parts.append(np.column_stack([np.full(len(w), c), w]))
    A = np.vstack(parts)
    W = dict(case=A[:, 0].astype(int), t=A[:, 1].astype(int), y=A[:, 2].astype(int), vp=A[:, 3], X=A[:, 4:])
    W["subj"] = np.array([sid[c] for c in W["case"]]); W["set"] = np.array([split[s] for s in W["subj"]])
    # continuity test = exactly the A6 test cases; other surgeries of the same people are left out of every set
    W["set"] = np.where((W["set"] == "a6test") & ~np.isin(W["case"], list(A6CASES)), "a6extra", W["set"])
    W["bolus"] = np.array([clin.get(c, False) for c in W["case"]])
    log("windows", len(W["y"]), "positive rate", W["y"].mean())
    X = W["X"]; XD = np.column_stack([X, derived(X)])
    tr, tu = W["set"] == "train", W["set"] == "tune"
    out = dict(H=H, windows={k: int((W["set"] == k).sum()) for k in ("train", "tune", "test", "a6test")},
               positives={k: int(W["y"][W["set"] == k].sum()) for k in ("train", "tune", "test", "a6test")},
               cases={k: int(len(np.unique(W["case"][W["set"] == k]))) for k in ("train", "tune", "test", "a6test")},
               subjects={k: int(len(np.unique(W["subj"][W["set"] == k]))) for k in ("train", "tune", "test", "a6test")})
    S = {}
    S["alarm"] = -X[:, HIST - 1]
    S["trend"] = trend_score(X, H)
    mu1, sd1 = X[tr, :HIST].mean(0), X[tr, :HIST].std(0)
    lr1 = LogisticRegression(max_iter=2000).fit((X[tr, :HIST] - mu1) / sd1, W["y"][tr]); S["logreg_map"] = lr1.predict_proba((X[:, :HIST] - mu1) / sd1)[:, 1]
    mu2, sd2 = X[tr].mean(0), X[tr].std(0)
    lr2 = LogisticRegression(max_iter=2000).fit((X[tr] - mu2) / sd2, W["y"][tr]); S["logreg_map_hr"] = lr2.predict_proba((X - mu2) / sd2)[:, 1]
    log("fitting HGB")
    hgb = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=200, l2_regularization=1.0,
                                         early_stopping=True, validation_fraction=0.1, random_state=SEED).fit(XD[tr], W["y"][tr])
    S["gboost"] = hgb.predict_proba(XD)[:, 1]
    hgbs = HistGradientBoostingClassifier(max_iter=60, learning_rate=0.1, max_depth=3, min_samples_leaf=200, early_stopping=False,
                                          random_state=SEED).fit(XD[tr], W["y"][tr])
    S["gboost_small"] = hgbs.predict_proba(XD)[:, 1]
    log("fitting MLP")
    mlp = MLPClassifier(hidden_layer_sizes=(16,), alpha=1e-3, batch_size=512, learning_rate_init=1e-3, max_iter=40, early_stopping=False, tol=1e-5,
                        n_iter_no_change=5, random_state=SEED).fit((X[tr] - mu2) / sd2, W["y"][tr])
    S["mlp16"] = mlp.predict_proba((X - mu2) / sd2)[:, 1]
    nodes = sum(len(p.nodes) for it in hgb._predictors for p in it)
    out["model_size"] = {
        "alarm": dict(numbers=1, bytes=4, macs=0), "trend": dict(numbers=2, bytes=8, macs=6),
        "logreg_map": dict(numbers=int(lr1.coef_.size + 1 + 2 * HIST), bytes=4 * int(lr1.coef_.size + 1 + 2 * HIST), macs=HIST),
        "logreg_map_hr": dict(numbers=int(lr2.coef_.size + 1 + 4 * HIST), bytes=4 * int(lr2.coef_.size + 1 + 4 * HIST), macs=2 * HIST),
        "mlp16": dict(numbers=int(sum(w.size for w in mlp.coefs_) + sum(b.size for b in mlp.intercepts_) + 4 * HIST),
                      bytes=4 * int(sum(w.size for w in mlp.coefs_) + sum(b.size for b in mlp.intercepts_) + 4 * HIST), macs=2 * HIST * 16 + 16),
        "gboost": dict(trees=int(hgb.n_iter_), nodes=int(nodes), bytes=int(13 * nodes), max_depth_comparisons=int(hgb.n_iter_) * 4),
        "gboost_small": dict(trees=60, nodes=int(sum(len(p.nodes) for it in hgbs._predictors for p in it)),
                             bytes=int(13 * sum(len(p.nodes) for it in hgbs._predictors for p in it)), max_depth_comparisons=60 * 3)}
    out["hgb_iterations"] = int(hgb.n_iter_); out["mlp_epochs"] = int(mlp.n_iter_)

    names = list(S)
    Pc = {k: platt(S[k][tu], W["y"][tu]) for k in ("alarm", "trend")}
    P = {k: (Pc[k](S[k]) if k in Pc else S[k]) for k in names}
    rng = np.random.default_rng(SEED + H)
    tune_scorer = Scorer({k: v[tu] for k, v in W.items()}, sid, cases, H)
    thr = {k: tune_scorer.pick(S[k][tu]) for k in names}; log("thresholds", thr)
    out["threshold_tune"] = thr
    out["alarm_threshold_mmHg"] = -thr["alarm"]
    curves = {}
    for ts_name in ("test", "a6test"):
        te = W["set"] == ts_name; y = W["y"][te]; g = W["subj"][te]
        R = dict(window_auc={}, calibration={}, alarm_at_tune_threshold={}, strata={})
        for k in names:
            R["window_auc"][k] = dict(auroc=roc_auc_score(y, S[k][te]), auprc=average_precision_score(y, S[k][te]))
            R["calibration"][k] = calib(y, P[k][te])
        log(ts_name, "bootstrap AUC")
        ci = boot_auc(y, {k: S[k][te] for k in names}, g, rng, B)
        for k in names: R["window_auc"][k].update(auroc_ci=ci[k]["auroc"], auprc_ci=ci[k]["auprc"], d_auroc_vs_alarm_ci=ci[k]["d_auroc"])
        sc = Scorer({k: v[te] for k, v in W.items()}, sid, cases, H)
        for k in names:
            per, L = sc.run(S[k][te], thr[k]); R["alarm_at_tune_threshold"][k] = dict(**sc.summ(per, L), **sc.boot(per, rng, B))
        # DI-03d: each model at the MAP alarm's own test false-alert rate (threshold moved on test, context only), paired subject bootstrap
        pa, _ = sc.run(S["alarm"][te], thr["alarm"]); fa_a = sc.summ(pa)["false_per_h"]; R["matched_to_alarm_fa"] = {}
        subj_c = np.array([sid[c] for c in pa]); uu, inv = np.unique(subj_c, return_inverse=True)
        for k in names:
            if k == "alarm": continue
            th = sc.pick(S[k][te], limit=fa_a); pk, _ = sc.run(S[k][te], th); sk = sc.summ(pk)
            D = np.zeros((len(uu), 3)); np.add.at(D, inv, np.array([[pk[c][1], pa[c][1], pa[c][0]] for c in pa]))
            d = []
            for _ in range(B):
                x = D[rng.integers(0, len(uu), len(uu))].sum(0); d.append((x[0] - x[1]) / x[2])
            R["matched_to_alarm_fa"][k] = dict(alarm_fa_per_h=fa_a, model_fa_per_h=sk["false_per_h"], model_sensitivity=sk["sensitivity"],
                                               alarm_sensitivity=sc.summ(pa)["sensitivity"], difference=sk["sensitivity"] - sc.summ(pa)["sensitivity"],
                                               difference_ci=np.percentile(d, [2.5, 97.5]).tolist())
        strata = dict(map_ge_75=W["X"][te, HIST - 1] >= 75, map_65_75=W["X"][te, HIST - 1] < 75, infusion_on=W["vp"][te] == 1, infusion_off=W["vp"][te] == 0,
                      case_bolus=W["bolus"][te], case_no_bolus=~W["bolus"][te])
        for sn, msk in strata.items():
            yy = y[msk]; d = dict(windows=int(msk.sum()), positives=int(yy.sum()))
            if len(yy) and yy.min() != yy.max() and yy.sum() >= 10:
                cis = boot_auc(yy, {k: S[k][te][msk] for k in names}, g[msk], rng, max(100, B // 5))
                for k in names: d[k] = dict(auroc=roc_auc_score(yy, S[k][te][msk]), auprc=average_precision_score(yy, S[k][te][msk]), auroc_ci=cis[k]["auroc"])
            R["strata"][sn] = d
        if ts_name == "test":
            for k in names:
                pts = []
                for q in np.linspace(0.30, 0.9995, 45):
                    s = sc.summ(*sc.run(S[k][te], float(np.quantile(S[k][te], q)))); pts.append([s["false_per_h"], s["sensitivity"], s["time_alerting"], s["median_lead_min"]])
                curves[k] = sorted(pts)
            R["curves_test"] = curves
            for k in names:
                hit = [p for p in curves[k] if p[1] >= 0.8]; R.setdefault("fa_per_h_for_80pct", {})[k] = min(p[0] for p in hit) if hit else None
                at1 = [p for p in curves[k] if p[0] <= 1.0]; R.setdefault("best_sens_at_1fa_on_test_curve", {})[k] = max(p[1] for p in at1) if at1 else None
            np.savez_compressed(OUT / f"pred_test_H{H}.npz", case=W["case"][te], t=W["t"][te], y=y, **{k: S[k][te] for k in names})
        out[ts_name] = R
        log(ts_name, {k: round(R["window_auc"][k]["auroc"], 3) for k in names}, {k: round(R["alarm_at_tune_threshold"][k]["sensitivity"], 3) for k in names})
    return out


if __name__ == "__main__":
    cases = load(); log("cases", len(cases))
    clin = pd.read_csv(CLIN).set_index("caseid")
    sid = {c: int(clin.loc[c, "subjectid"]) for c in cases}
    bol = {c: bool((clin.loc[c, ["intraop_eph", "intraop_phe", "intraop_epi"]].fillna(0) > 0).any()) for c in cases}
    a6 = json.loads((HERE / "out/a6_split.json").read_text()) if (HERE / "out/a6_split.json").exists() else json.loads(pathlib.Path(os.environ["A6SPLIT"]).read_text())
    a6t = set(a6["test_subjects"]); A6CASES = set(a6["test_cases"])
    u = np.array(sorted({s for s in sid.values() if s not in a6t})); r = np.random.default_rng(SEED); r.shuffle(u)
    a, b = int(.6 * len(u)), int(.8 * len(u))
    split = {s: "a6test" for s in a6t} | {s: "train" for s in u[:a]} | {s: "tune" for s in u[a:b]} | {s: "test" for s in u[b:]}
    res = dict(label="VitalDB surgical cases (one hospital, not ICU), desktop analysis", cases=len(cases), subjects=len(set(sid.values())),
               a6_test_cases_present=sum(c in set(a6["test_cases"]) for c in cases), seed=SEED, bootstrap=B,
               valid_map_hours=float(sum(np.isfinite(d["map"]).sum() for d in cases.values()) / 60),
               episodes=int(sum(len(d["ep"]) for d in cases.values())))
    for H in (10, 5):
        res[f"H{H}"] = run(H, cases, sid, split, bol)
        (OUT / "bench.json").write_text(json.dumps(res, indent=1, default=float))
    log("done")
