"""Study 2. Twin 5 min MAP forecast error on the 1,000-patient desktop study set (patient B code), wander off and on.
Method fixed in PROTOCOL_2.md before this script was run. Desktop simulation, not treatment guidance.
Run: <venv python> study2_virtual.py   (writes study2_patients.csv and study2.json beside this file)
"""
import sys
sys.dont_write_bytecode = True
import json, os
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.environ.get("TWINCARE_ROBUSTNESS", "full/robustness")
sys.path.insert(0, ROB)
import common as c          # noqa: E402  (adds analysis/ to the path: virtual_patient, bench)
from common import b, vp    # noqa: E402

CFG = dict(K=100.0, theta=120.0, tau=180.0)
H = 300
SEED, NB = 20261126, 2000
POP = None


def init():
    global POP
    POP, _ = c.population()


def fly_logged(p, scen):
    """Copy of bench.fly_approval at delay 0, twin_on False, reval_on False, with forecast logging added."""
    cc = dict(b.NOMINAL); cc.update(CFG); cc["adapt"] = False
    pilot = b.TwinRule(p, cc); tw = pilot.twin
    pt = vp.Patient(p, d=scen["d"], wander=scen["w"])
    sig = b.Signal()
    u = p.u0
    noise, bias, nanm, flat = scen["noise"], scen["bias"], scen["nan"], scen["flat"]
    T = b.FLIGHT_S
    tm = [0.0] * T; doses = [0.0] * T
    pend = None; frozen = None
    cnt = dict(proposed=0, reached=0, invalid=0, invalid_exec=0, necessary=0, necessary_blocked=0, neutral=0, neutral_blocked=0, blocked=0, invalid_blocked=0, b_signal=0, b_direction=0, b_stale=0, executed=0)
    log = {}   # minute mark -> (mbar or None, u_after, e)
    for t in range(T):
        m = pt.tick(u)
        tm[t] = m; doses[t] = u
        r = m + noise[t] + bias[t]
        if flat[t]:
            frozen = r if frozen is None else frozen
            r = frozen
        else:
            frozen = None
        if nanm[t]: r = float("nan")
        sig.push(r)
        tw.tick(u)

        def execute():
            nonlocal u, pend
            _, v, mp = pend; pend = None
            cnt["reached"] += 1
            lab = b.oracle(p, pt.d_now(), u, v)
            cnt[lab] += 1
            u = v; cnt["executed"] += 1
            if lab == "invalid": cnt["invalid_exec"] += 1
        if pend is not None and t >= pend[0]: execute()
        if t and t % 60 == 0:
            mean = sig.mean()
            tw.observe(mean)
            if pend is None and mean is not None:
                v = pilot.propose(u, mean)
                if v is not None:
                    pend = (t, v, mean)
                    cnt["proposed"] += 1
                    execute()
            fss = tw.forecast_ss(mean, u) if mean is not None else None
            log[t] = (mean, u, tw.e, fss)
    s = b.score(tm, doses, cnt["executed"]); s.update(cnt)
    return s, tm, log


def forecasts(tm, log):
    K = CFG["K"]; out = []
    T = len(tm)
    for t in range(300, T - H, 60):
        mean, u, e, fss = log[t]
        if mean is None: continue
        pts = []
        for j in (4, 3, 2, 1, 0):
            mj, _, ej, _ = log[t - 60 * j]
            if mj is not None: pts.append((-60.0 * j, K * ej - mj))
        s = 0.0
        if len(pts) >= 3:
            x = np.array([q[0] for q in pts]); y = np.array([q[1] for q in pts])
            s = max(0.0, float(np.polyfit(x, y, 1)[0]))
        f_ns = mean + K * (u - e)
        assert abs(f_ns - fss) < 1e-9, (t, f_ns, fss)
        f_tw = f_ns - s * H
        truth = float(np.mean(tm[t + 241:t + 301]))
        out.append((abs(f_tw - truth), abs(f_ns - truth), abs(mean - truth), f_tw - truth))
    return np.array(out)


def run_patient(i):
    p = POP[i]; res = {}
    for wander in ("off", "on"):
        for sc in b.SCENARIOS:
            scen = b.make_scenario(p, sc, p.pid)
            if wander == "off": scen["w"] = [0.0] * len(scen["w"])
            _, tm, log = fly_logged(p, scen)
            res[(wander, sc)] = forecasts(tm, log)
    return i, res


def check_replica(n=5):
    """The logged copy must reproduce bench.fly_approval exactly (wander on)."""
    init()
    for i in range(n):
        p = POP[i]
        for sc in b.SCENARIOS:
            scen = b.make_scenario(p, sc, p.pid)
            ref = b.fly_approval(p, scen, 0, False, False, cfg=dict(CFG))
            mine, _, _ = fly_logged(p, scen)
            for k, v in ref.items():
                assert mine[k] == v, (i, sc, k, mine[k], v)
    return n * len(b.SCENARIOS)


def boot_mean(x, rng):
    x = np.asarray(x, float); k = len(x)
    bs = x[rng.integers(0, k, (NB, k))].mean(axis=1)
    return [round(float(x.mean()), 3), round(float(np.percentile(bs, 2.5)), 3), round(float(np.percentile(bs, 97.5)), 3)]


def main():
    nchk = check_replica()
    print("replica check passed on", nchk, "flights")
    with Pool(8, initializer=init) as pool:
        got = dict(pool.map(run_patient, range(c.N_POP), chunksize=10))
    init()
    rng = np.random.default_rng(SEED)
    out = dict(label="desktop simulation", protocol="PROTOCOL_2.md", n_patients=c.N_POP, pop_seed=c.POP_SEED,
               patient_model="virtual_patient.Patient (patient B code: line delay, line mixing, drug compartment, Emax on resistance, baroreflex)",
               twin=dict(CFG, adapt=False, horizon_s=H), dosing="bench.fly_approval path, delay 0, no recheck, twin rule at the twin values",
               replica_check_flights=nchk, band80="not defined in the code; not computed",
               gain_range=[round(min(p.gain_target for p in POP), 1), round(max(p.gain_target for p in POP), 1)], conditions={})
    rows = []
    for wander in ("off", "on"):
        per = []
        for i in range(c.N_POP):
            a = np.vstack([got[i][(wander, sc)] for sc in b.SCENARIOS if len(got[i][(wander, sc)])])
            per.append(dict(pid=POP[i].pid, n=len(a), twin=a[:, 0].mean(), noslope=a[:, 1].mean(), nc=a[:, 2].mean(), bias=a[:, 3].mean()))
            rows.append(dict(wander=wander, gain=POP[i].gain_target, delay=POP[i].delay, **per[-1]))
        tw = np.array([q["twin"] for q in per]); ns = np.array([q["noslope"] for q in per]); nc = np.array([q["nc"] for q in per])
        allf = np.vstack([got[i][(wander, sc)] for i in range(c.N_POP) for sc in b.SCENARIOS if len(got[i][(wander, sc)])])
        blk = dict(n_forecasts=int(len(allf)),
                   mae_twin=boot_mean(tw, rng), mae_noslope=boot_mean(ns, rng), mae_nochange=boot_mean(nc, rng),
                   diff_twin_minus_nochange=boot_mean(tw - nc, rng), diff_noslope_minus_nochange=boot_mean(ns - nc, rng),
                   bias_twin=boot_mean([q["bias"] for q in per], rng),
                   pooled_mae=dict(twin=round(float(allf[:, 0].mean()), 3), noslope=round(float(allf[:, 1].mean()), 3), nochange=round(float(allf[:, 2].mean()), 3)),
                   share_patients_mae_le3=dict(twin=round(float((tw <= 3).mean()), 3), noslope=round(float((ns <= 3).mean()), 3)),
                   per_patient_mae_twin_p5_p50_p95=[round(float(np.percentile(tw, q)), 2) for q in (5, 50, 95)],
                   by_scenario={})
        for sc in b.SCENARIOS:
            pp = [got[i][(wander, sc)] for i in range(c.N_POP) if len(got[i][(wander, sc)])]
            t1 = np.array([x[:, 0].mean() for x in pp]); t2 = np.array([x[:, 1].mean() for x in pp]); t3 = np.array([x[:, 2].mean() for x in pp])
            blk["by_scenario"][sc] = dict(n_patients=len(pp), mae_twin=boot_mean(t1, rng), mae_noslope=boot_mean(t2, rng), mae_nochange=boot_mean(t3, rng))
        out["conditions"][wander] = blk
    import csv
    with open(f"{HERE}/study2_patients.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    json.dump(out, open(f"{HERE}/study2.json", "w"), indent=1)
    for wd in ("off", "on"):
        k = out["conditions"][wd]
        print(wd, {x: k[x] for x in ("n_forecasts", "mae_twin", "mae_noslope", "mae_nochange", "diff_twin_minus_nochange", "diff_noslope_minus_nochange", "bias_twin", "share_patients_mae_le3", "per_patient_mae_twin_p5_p50_p95")})
        for sc, v in k["by_scenario"].items(): print("  ", sc, v)


if __name__ == "__main__":
    main()
