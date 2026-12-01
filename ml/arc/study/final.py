"""One-time locked-test evaluation (PREREG section 9). Writes the lock first; a second run refuses.
Scores the final incumbent, the Mac incumbent, the current-MAP model and the MAP alarm on the locked test and the A6 set.
Usage: TC_FINAL=1 python -I final.py"""
import json, os, sys, time, pathlib, platform
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, tc
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score

assert os.environ.get("TC_FINAL") == "1"
if tc.lock_path().exists() and os.environ.get("TC_FINAL_RESUME") != "1": raise SystemExit("locked test already used once")
tc.lock_path().write_text(json.dumps(dict(opened=time.strftime("%Y-%m-%d %H:%M:%S"), job=os.environ.get("SLURM_JOB_ID"), resume=os.environ.get("TC_FINAL_RESUME") == "1")) + "\n")
os.environ["TC_FINAL_ACTIVE"] = "1"  # this process wrote the lock, so it alone may open the locked test
st = json.loads((tc.RUN / "state.json").read_text()); FIN = st["incumbent"]; B = st["baselines"]; REPS = 1000
OUT = tc.RUN / "final"; OUT.mkdir(exist_ok=True)
S, W = tc.load(("train", "tune", "test", "a6")); depts = json.loads((tc.PREP / "prep_counts.json").read_text())["depts"]
models = {"final": FIN, "mac_gb_small": B["macgb"], "current_map_gb": B["curmap"]}
cfgs = {k: json.loads((tc.RUN / "configs" / f"{v}.json").read_text()) for k, v in models.items()}
T = None
if any(c["family"] not in ("lgb", "hgb") or (c["family"] == "ens" and any(m.split("-")[0] in ("gru", "tcn", "tf") for m in c["members"])) for c in cfgs.values()):
    import torch; T = tc.seq_tensors(S, "cuda" if torch.cuda.is_available() else "cpu")
P = {}
for k, c in cfgs.items(): P[k] = tc.predict(c, S, W, np.arange(len(W["y"])), T=T)
P["map_alarm"] = -W["map_last"].astype(np.float64)
seed_P = {}
if cfgs["final"]["family"] != "ens":
    mdir = tc.RUN / "models" / FIN; idx = np.arange(len(W["y"]))
    seed_P = tc.predict_tree(cfgs["final"], S, W, idx, mdir, (0, 1, 2)) if cfgs["final"]["family"] in ("lgb", "hgb") else tc.predict_seq(cfgs["final"], S, W, idx, mdir, (0, 1, 2), T)
tu = np.flatnonzero(W["set"] == 1)

# Platt calibration of the final model on tune (logit scale)
lg = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
pl = LogisticRegression(C=1e6).fit(lg(P["final"][tu])[:, None], W["y"][tu]); P["final_cal"] = pl.predict_proba(lg(P["final"])[:, None])[:, 1]
names = ["final_cal", "mac_gb_small", "current_map_gb", "map_alarm"]

# thresholds at 1 FA/h on tune (fine grid)
cs_tu = tc.case_struct(S, W, tu); thr = {}
for k in names:
    g = tc.make_grid(P[k][tu], 1500); M = tc.event_matrix(cs_tu, P[k][tu], g); kk, fa = tc.op_point(M.sum(0)); thr[k] = float(g[kk])
person = {i: int(S["subj"][i]) for i in range(len(S["case"]))}


def ece(y, p, bins=10):
    q = np.quantile(p, np.linspace(0, 1, bins + 1)); b = np.clip(np.searchsorted(q, p, side="right") - 1, 0, bins - 1)
    rel = [(float(p[b == i].mean()), float(y[b == i].mean()), int((b == i).sum())) for i in range(bins) if (b == i).any()]
    return float(sum(n * abs(a - o) for a, o, n in rel) / len(y)), rel


def calib(y, p):
    cl = LogisticRegression(C=1e6).fit(lg(p)[:, None], y); e, rel = ece(y, p)
    return dict(brier=float(np.mean((p - y) ** 2)), brier_ref=float(np.mean((y.mean() - y) ** 2)), slope=float(cl.coef_[0, 0]), intercept=float(cl.intercept_[0]),
                ece=e, reliability=rel, mean_pred=float(p.mean()), observed=float(y.mean()))


def leads(cs, s, th):
    L = []
    for ci, g, ts, ons, hi in cs:
        al = s[g] >= th
        for o in ons:
            lead = o - ts; el = (lead >= tc.H) & (lead <= tc.LOOK)
            if not el.any(): continue
            a = (lead > 0) & (lead <= tc.LOOK) & al
            if a.any(): L.append(float(lead[a].max()))
    return L


def evaluate(setname, code):
    ix = np.flatnonzero(W["set"] == code); y = W["y"][ix].astype(np.float64); cs = tc.case_struct(S, W, ix); caseof = tc.case_of_window(cs, len(ix))
    CW = tc.boot_weights(cs, person, REPS, 99 + code); R = dict(set=setname, windows=int(len(ix)), positives=int(y.sum()), cases=len(cs),
        people=int(len({person[c] for c, *_ in cs})), scored_hours=float(len(ix) / 60), models={}, paired_vs_alarm={})
    hi = W["map_last"][ix] >= 75; vp = W["vp10"][ix] == 1; boots = {}
    for k in names:
        s = P[k][ix]; a, ab = tc.wauc_boot(y, s, CW, caseof); a75, ab75 = tc.wauc_boot(y[hi], s[hi], CW, caseof[hi]); a65, ab65 = tc.wauc_boot(y[~hi], s[~hi], CW, caseof[~hi])
        g = tc.make_grid(s, 1500); M = tc.event_matrix(cs, s, g); G0 = M.sum(0); GB = np.einsum("rc,ckj->rkj", CW, M)
        Mf = tc.event_matrix(cs, s, np.array([thr[k]])); F0 = Mf.sum(0)[0]; FB = np.einsum("rc,cj->rj", CW, Mf[:, 0]); rat = tc.ratio  # tune threshold, fixed
        L_ = leads(cs, s, thr[k])
        fixed = dict(threshold=thr[k], sens=float(rat(F0[1], F0[0])), sens_ci=tc.ci(rat(FB[:, 1], FB[:, 0])), fa_per_h=float(F0[3] / (F0[5] / 60)),
                     fa_ci=tc.ci(FB[:, 3] / (FB[:, 5] / 60)), sens_any=float(rat(F0[2], F0[0])), sens_any_ci=tc.ci(rat(FB[:, 2], FB[:, 0])),
                     sens_from_map75=float(rat(F0[8], F0[7])), sens_from_map75_ci=tc.ci(rat(FB[:, 8], FB[:, 7])), episodes=int(F0[0]), episodes_from_map75=int(F0[7]),
                     time_alerting=float(F0[6] / F0[5]), median_lead_min=float(np.median(L_)) if L_ else None)
        ev = tc.event_stats(M, CW)
        sens_curve = rat(G0[:, 1], G0[:, 0]); fa_curve = G0[:, 3] / (G0[:, 5] / 60)
        def fa_at(sv, fv, target=0.8):
            ok = sv >= target; return float(fv[np.flatnonzero(ok)[-1]]) if ok.any() else np.nan
        fa80 = fa_at(sens_curve, fa_curve); fa80b = [fa_at(rat(GB[r, :, 1], GB[r, :, 0]), GB[r, :, 3] / (GB[r, :, 5] / 60)) for r in range(REPS)]
        stv = {}
        for nm, msk in (("vp_on", vp), ("vp_off", ~vp), ("map_ge75", hi), ("map_65_75", ~hi)):
            if y[msk].sum() > 5 and (1 - y[msk]).sum() > 5:
                v, vb = tc.wauc_boot(y[msk], s[msk], CW[:200], caseof[msk]); stv[nm] = dict(auroc=v, ci=tc.ci(vb), windows=int(msk.sum()), positives=int(y[msk].sum()))
        dep = S["dept"][W["wc"][ix]]
        for j, dn in enumerate(depts):
            msk = dep == j
            if y[msk].sum() > 5 and (1 - y[msk]).sum() > 5:
                v, vb = tc.wauc_boot(y[msk], s[msk], CW[:200], caseof[msk]); stv["dept:" + dn] = dict(auroc=v, ci=tc.ci(vb), windows=int(msk.sum()), positives=int(y[msk].sum()))
        R["models"][k] = dict(auroc=a, auroc_ci=tc.ci(ab), auprc=float(average_precision_score(y, s)), auroc_map_ge75=a75, auroc_map_ge75_ci=tc.ci(ab75),
                              auroc_map_65_75=a65, auroc_map_65_75_ci=tc.ci(ab65), at_tune_threshold=fixed,
                              repicked_1fa=dict(sens=ev["sens"], sens_ci=tc.ci(ev["boot_sens"]), sens_from_map75=ev["sens_hi"], sens_from_map75_ci=tc.ci(ev["boot_sens_hi"]),
                                                sens_any=ev["sens_any"], sens_any_ci=tc.ci(ev["boot_sens_any"])),
                              fa_per_h_for_80pct=fa80, fa_per_h_for_80pct_ci=tc.ci(fa80b), strata=stv,
                              curve=dict(fa=fa_curve[::3].tolist(), sens=sens_curve[::3].tolist(), sens_any=rat(G0[::3, 2], G0[::3, 0]).tolist()))
        if k in ("final_cal", "map_alarm", "mac_gb_small", "current_map_gb"): R["models"][k]["calibration"] = calib(y, s) if k != "map_alarm" else None
        boots[k] = dict(ab=ab, ab75=ab75, s75=rat(FB[:, 8], FB[:, 7]), sens=rat(FB[:, 1], FB[:, 0]), sens_rp=ev["boot_sens"], sens75_rp=ev["boot_sens_hi"], m=R["models"][k])
    A = boots["map_alarm"]
    for k in names[:-1]:
        b = boots[k]; m = b["m"]; am = A["m"]
        R["paired_vs_alarm"][k] = dict(d_auroc=m["auroc"] - am["auroc"], d_auroc_ci=tc.ci(b["ab"] - A["ab"]),
            d_auroc_map_ge75=m["auroc_map_ge75"] - am["auroc_map_ge75"], d_auroc_map_ge75_ci=tc.ci(b["ab75"] - A["ab75"]),
            d_sens_tune_thr=m["at_tune_threshold"]["sens"] - am["at_tune_threshold"]["sens"], d_sens_tune_thr_ci=tc.ci(b["sens"] - A["sens"]),
            d_sens_from_map75_tune_thr=m["at_tune_threshold"]["sens_from_map75"] - am["at_tune_threshold"]["sens_from_map75"], d_sens_from_map75_tune_thr_ci=tc.ci(b["s75"] - A["s75"]),
            d_sens_repicked=m["repicked_1fa"]["sens"] - am["repicked_1fa"]["sens"], d_sens_repicked_ci=tc.ci(b["sens_rp"] - A["sens_rp"]),
            d_sens_from_map75_repicked=m["repicked_1fa"]["sens_from_map75"] - am["repicked_1fa"]["sens_from_map75"], d_sens_from_map75_repicked_ci=tc.ci(b["sens75_rp"] - A["sens75_rp"]))
    # calibration CI for the final model
    sl, ec = [], []
    for r in range(200):
        w = CW[r][caseof]; rep = np.repeat(np.arange(len(ix)), w.astype(int)); yy, pp = y[rep], P["final_cal"][ix][rep]
        sl.append(LogisticRegression(C=1e6).fit(lg(pp)[:, None], yy).coef_[0, 0]); ec.append(ece(yy, pp)[0])
    R["models"]["final_cal"]["calibration"].update(slope_ci=tc.ci(sl), ece_ci=tc.ci(ec))
    if len(seed_P): R["seed_auroc"] = [float(tc.fast_auc(y, p[ix])) for p in seed_P]
    return R


res = dict(label="Design study on the ARC cluster, not a test of record", final_cid=FIN, final_desc=tc.describe(cfgs["final"]), thresholds_tune_1fa=thr,
           platt=dict(coef=float(pl.coef_[0, 0]), intercept=float(pl.intercept_[0])), job=os.environ.get("SLURM_JOB_ID"), node=platform.node())
res["locked_test"] = evaluate("locked_test", 2); res["a6"] = evaluate("a6", 3)
# excellence (PREREG section 10)
L = res["locked_test"]; pv = L["paired_vs_alarm"]["final_cal"]; cal = L["models"]["final_cal"]["calibration"]
res["excellent"] = dict(c1_auroc75_gain=pv["d_auroc_map_ge75"], c1_ci=pv["d_auroc_map_ge75_ci"], c1=bool(pv["d_auroc_map_ge75"] >= 0.10 and pv["d_auroc_map_ge75_ci"][0] > 0),
                        c2_sens75_gain=pv["d_sens_from_map75_tune_thr"], c2_ci=pv["d_sens_from_map75_tune_thr_ci"], c2=bool(pv["d_sens_from_map75_tune_thr_ci"][0] > 0),
                        c3_slope=cal["slope"], c3_ece=cal["ece"], c3=bool(0.8 <= cal["slope"] <= 1.2 and cal["ece"] < 0.02))
res["excellent"]["all"] = res["excellent"]["c1"] and res["excellent"]["c2"] and res["excellent"]["c3"]
fm = L["models"]["final_cal"]["at_tune_threshold"]
res["di03b"] = dict(target="80% warned >=10 min ahead at <=1 FA/h", sens=fm["sens"], sens_ci=fm["sens_ci"], fa=fm["fa_per_h"], met=bool(fm["sens"] >= 0.8 and fm["fa_per_h"] <= 1.0),
                    fa_for_80=L["models"]["final_cal"]["fa_per_h_for_80pct"], fa_for_80_ci=L["models"]["final_cal"]["fa_per_h_for_80pct_ci"])
# department shift (PREREG section 9)
th = depts.index("Thoracic surgery"); ixT = np.flatnonzero((W["set"] == 2) & (S["dept"][W["wc"]] == th))
if (tc.RUN / "shift_done.json").exists() and len(ixT):
    cfg = cfgs["final"]; leaves = cfg["members"] if cfg["family"] == "ens" else [FIN]; ps = []
    for m in leaves:
        c = json.loads((tc.RUN / "configs" / f"{m}.json").read_text()); md = tc.RUN / "models_shift" / m
        ps.append((tc.predict_tree(c, S, W, ixT, md, (0, 1, 2)) if c["family"] in ("lgb", "hgb") else tc.predict_seq(c, S, W, ixT, md, (0, 1, 2), T)).mean(0))
    psh = np.mean(ps, 0); y = W["y"][ixT].astype(float); cs = tc.case_struct(S, W, ixT); caseof = tc.case_of_window(cs, len(ixT)); CW = tc.boot_weights(cs, person, REPS, 7)
    a1, b1 = tc.wauc_boot(y, P["final"][ixT], CW, caseof); a2, b2 = tc.wauc_boot(y, psh, CW, caseof); a0, b0 = tc.wauc_boot(y, P["map_alarm"][ixT], CW, caseof)
    res["dept_shift"] = dict(windows=int(len(ixT)), cases=len(cs), auroc_full_model=a1, auroc_full_ci=tc.ci(b1), auroc_without_thoracic_training=a2, auroc_shift_ci=tc.ci(b2),
                             d_shift_minus_full=a2 - a1, d_ci=tc.ci(b2 - b1), auroc_alarm=a0, d_shift_minus_alarm_ci=tc.ci(b2 - b0))
np.savez_compressed(OUT / "preds_final.npz", **{k: P[k][W["set"] >= 2].astype(np.float32) for k in names}, y=W["y"][W["set"] >= 2], set=W["set"][W["set"] >= 2],
                    map_last=W["map_last"][W["set"] >= 2], wc=W["wc"][W["set"] >= 2], wt=W["wt"][W["set"] >= 2])
(OUT / "final.json").write_text(json.dumps(res, indent=1, default=float)); print(json.dumps({k: res[k] for k in ("excellent", "di03b")}, indent=1, default=float))
