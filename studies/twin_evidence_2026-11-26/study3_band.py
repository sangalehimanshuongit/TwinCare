"""Study 3. Coverage of a candidate 80 % band for the twin's 5 min MAP forecast, desktop study set of 1,000 virtual patients.
Method fixed in PROTOCOL_3.md before this script was run. Desktop simulation, not treatment guidance.
Reuses study2_virtual.py unchanged (same patients, flights, seeds, twin, dosing and forecast).
Run: <venv python> study3_band.py   (writes study3_pairs.csv and results_3.json beside this file)
"""
import sys
sys.dont_write_bytecode = True
import json, os, time
from multiprocessing import Pool
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import study2_virtual as s2   # noqa: E402
from study2_virtual import b, c, CFG, H, SEED, NB  # noqa: E402

FORMS = ("twin", "noslope")
WANDERS = ("off", "on")
STUDY2_MAE_OFF = dict(twin=1.83, noslope=1.79, nochange=1.75)   # Study 2, wander off, two decimals


def pairs(p, tm, log):
    """Same origins, slope rule, forecasts and truth as study2_virtual.forecasts, returning signed values and the after-step flag."""
    K = CFG["K"]; out = []
    T = len(tm)

    def u_after(m):
        return p.u0 if m == 0 else log[m][1]
    for t in range(300, T - H, 60):
        mean, u, e, fss = log[t]
        if mean is None: continue
        pts = []
        for j in (4, 3, 2, 1, 0):
            mj, _, ej, _ = log[t - 60 * j]
            if mj is not None: pts.append((-60.0 * j, K * ej - mj))
        sl = 0.0
        if len(pts) >= 3:
            x = np.array([q[0] for q in pts]); y = np.array([q[1] for q in pts])
            sl = max(0.0, float(np.polyfit(x, y, 1)[0]))
        f_ns = mean + K * (u - e)
        assert abs(f_ns - fss) < 1e-9, (t, f_ns, fss)
        f_tw = f_ns - sl * H
        truth = float(np.mean(tm[t + 241:t + 301]))
        # dose changed at a decision mark m in (t-300, t]: dose after decision at m differs from dose before it (= after m-60)
        step = any(u_after(m) != u_after(m - 60) for m in range(t - 240, t + 1, 60))
        out.append((t, truth, f_tw, f_ns, mean, step))
    return out


def run_patient(i):
    p = s2.POP[i]; res = {}
    for wander in WANDERS:
        for sc in b.SCENARIOS:
            scen = b.make_scenario(p, sc, p.pid)
            if wander == "off": scen["w"] = [0.0] * len(scen["w"])
            _, tm, log = s2.fly_logged(p, scen)
            res[(wander, sc)] = pairs(p, tm, log)
    return i, res


def coverage(df_test, q10, q90, rng):
    """Pooled coverage on the test rows, with a patient-resampling bootstrap (calibration fixed)."""
    err = (df_test["truth"] - df_test["forecast"]).to_numpy()
    inside = (err >= q10) & (err <= q90)
    g = pd.DataFrame(dict(i=df_test["i"].to_numpy(), k=inside.astype(int))).groupby("i")["k"].agg(["sum", "count"])
    k = g["sum"].to_numpy(float); n = g["count"].to_numpy(float); m = len(g)
    idx = rng.integers(0, m, (NB, m))
    bs = k[idx].sum(axis=1) / n[idx].sum(axis=1)
    cov = float(inside.mean())
    lo, hi = float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))
    meets = 0.70 <= cov <= 0.90 and lo >= 0.70 and hi <= 0.90
    return dict(coverage=round(cov, 4), ci95=[round(lo, 4), round(hi, 4)], n_pairs=int(len(df_test)), n_patients=int(m),
                reading="meets the VT-04 window" if meets else "does not")


def quant(df_cal):
    err = (df_cal["truth"] - df_cal["forecast"]).to_numpy()
    q10, q90 = (float(v) for v in np.percentile(err, [10, 90]))
    return q10, q90


def main():
    t0 = time.time()
    started = time.strftime("%d %B %Y, %H:%M:%S %Z")
    nchk = s2.check_replica()
    print("replica check passed on", nchk, "flights")
    with Pool(8, initializer=s2.init) as pool:
        got = dict(pool.map(run_patient, range(c.N_POP), chunksize=10))
    s2.init()
    POP = s2.POP

    # long pair table
    recs = []
    for i in range(c.N_POP):
        for wander in WANDERS:
            for sc in b.SCENARIOS:
                for (t, truth, f_tw, f_ns, mean, step) in got[i][(wander, sc)]:
                    recs.append((i, POP[i].pid, wander, sc, t, truth, f_tw, f_ns, mean, step))
    wide = pd.DataFrame(recs, columns=["i", "pid", "wander", "scenario", "time_s", "truth", "f_twin", "f_noslope", "f_nochange", "after_step"])
    wide["half"] = np.where(wide["i"] % 2 == 0, "calibration", "test")

    # reproduction check: mean over patients of per-patient MAE, wander off (and on, reported)
    repro = {}
    for wander in WANDERS:
        d = wide[wide["wander"] == wander]
        r = {}
        for nm, col in (("twin", "f_twin"), ("noslope", "f_noslope"), ("nochange", "f_nochange")):
            r[nm] = round(float((d[col] - d["truth"]).abs().groupby(d["i"]).mean().mean()), 3)
        r["n_forecasts"] = int(len(d))
        repro[wander] = r
    ok = all(round(repro["off"][k], 2) == v for k, v in STUDY2_MAE_OFF.items())
    print("reproduction", repro, "match" if ok else "MISMATCH")
    if not ok:
        json.dump(dict(started=started, reproduction=repro, study2_mae_off=STUDY2_MAE_OFF, stopped="reproduction check failed"),
                  open(f"{HERE}/results_3.json", "w"), indent=1)
        sys.exit("reproduction check failed; study stopped")

    long = pd.concat([wide.assign(form=f, forecast=wide[f"f_{f}"]) for f in FORMS], ignore_index=True)
    long["after_step"] = long["after_step"].astype(int)
    long[["i", "pid", "half", "wander", "scenario", "form", "time_s", "truth", "forecast", "after_step"]].to_csv(
        f"{HERE}/study3_pairs.csv", index=False, float_format="%.4f")

    rng = np.random.default_rng(SEED)
    cal = long[long["half"] == "calibration"]; tst = long[long["half"] == "test"]
    out = dict(label="desktop simulation", protocol="PROTOCOL_3.md", started=started, n_patients=c.N_POP, pop_seed=c.POP_SEED,
               split="calibration = even patient index (500), test = odd patient index (500)",
               band_rule="[forecast + q10, forecast + q90], q10 and q90 of pooled signed errors (truth minus forecast) on the calibration half",
               bootstrap=dict(resamples=NB, seed=SEED, unit="test-half patient", calibration="held fixed"),
               reading_rule="coverage 70 to 90 % with the whole 95 % interval inside 70 to 90 % meets the VT-04 window; otherwise does not. Not VT-04.",
               replica_check_flights=nchk, reproduction=repro, reproduction_match_2dp=ok,
               primary={}, cross_setting={}, by_scenario={}, subsets={})
    bands = {}
    # 1. primary
    for wander in WANDERS:
        for f in FORMS:
            q10, q90 = quant(cal[(cal["wander"] == wander) & (cal["form"] == f)])
            bands[(wander, f)] = (q10, q90)
            r = coverage(tst[(tst["wander"] == wander) & (tst["form"] == f)], q10, q90, rng)
            r.update(q10=round(q10, 3), q90=round(q90, 3), width=round(q90 - q10, 3))
            out["primary"][f"{wander}|{f}"] = r
    # 2. cross setting: calibrated off, tested on
    for f in FORMS:
        q10, q90 = bands[("off", f)]
        r = coverage(tst[(tst["wander"] == "on") & (tst["form"] == f)], q10, q90, rng)
        r.update(q10=round(q10, 3), q90=round(q90, 3), width=round(q90 - q10, 3))
        out["cross_setting"][f"off->on|{f}"] = r
    # 3. by scenario
    for wander in WANDERS:
        for sc in b.SCENARIOS:
            for f in FORMS:
                cs = cal[(cal["wander"] == wander) & (cal["scenario"] == sc) & (cal["form"] == f)]
                q10, q90 = quant(cs)
                r = coverage(tst[(tst["wander"] == wander) & (tst["scenario"] == sc) & (tst["form"] == f)], q10, q90, rng)
                r.update(q10=round(q10, 3), q90=round(q90, 3), width=round(q90 - q10, 3))
                out["by_scenario"][f"{wander}|{sc}|{f}"] = r
    # 4. subsets, using the primary band
    for wander in WANDERS:
        for f in FORMS:
            q10, q90 = bands[(wander, f)]
            d = tst[(tst["wander"] == wander) & (tst["form"] == f)]
            out["subsets"][f"{wander}|{f}|after_step"] = coverage(d[d["after_step"] == 1], q10, q90, rng)
            out["subsets"][f"{wander}|{f}|other"] = coverage(d[d["after_step"] == 0], q10, q90, rng)
    out["share_pairs_after_step_test"] = {w: round(float(tst[(tst["wander"] == w) & (tst["form"] == "twin")]["after_step"].mean()), 4) for w in WANDERS}
    out["run_seconds"] = round(time.time() - t0, 1)
    json.dump(out, open(f"{HERE}/results_3.json", "w"), indent=1)
    for sec in ("primary", "cross_setting", "subsets", "by_scenario"):
        print(sec)
        for k, v in out[sec].items(): print("  ", k, v)
    print("after-step share", out["share_pairs_after_step_test"], "run s", out["run_seconds"])


if __name__ == "__main__":
    main()
