"""VT-20 proxy. VT-20 as specified cannot run: the code holds no proportional stepping rule (0.03 and 0.016 per 5 mmHg),
no gain-error copy, and no clinician model with and without the display. This runs the existing bench rules on the same
200 patients, band top 75 and 85 mmHg, as a labelled proxy. Method fixed in PROTOCOL.md before this run."""
import sys
sys.dont_write_bytecode = True
import csv, json, os, time
from multiprocessing import Pool
import numpy as np
import sw_common as s
from sw_common import b

N = 200
TOPS = (75.0, 85.0)
RULES = ("twin rule (bench form)", "twin rule (fixed-step form)", "reactive stepping relay", "PID", "fixed wait", "reckless AI",
         "twin rule via clinician, 120 s")


def make(rn, p):
    return {"twin rule (bench form)": lambda: b.TwinRule(p, s.CFG), "twin rule (fixed-step form)": lambda: s.TwinRuleFixed(p, s.CFG),
            "reactive stepping relay": lambda: b.Reactive(p), "PID": lambda: b.PID(p), "fixed wait": lambda: b.FixedWait(p),
            "reckless AI": lambda: b.Reckless(p)}[rn]()


def run(i):
    p = s.pop()[i]
    rows = []
    for top in TOPS:
        b.HIGH = top
        for sc in b.SCENARIOS:
            scen = b.make_scenario(p, sc, p.pid)
            for rn in RULES:
                if rn.startswith("twin rule via clinician"):
                    r = b.fly_approval(p, scen, 120, False, True, cfg=dict(s.CFG), stale=None)
                else:
                    r = b.fly(p, scen, make(rn, p))
                rows.append(dict(pid=p.pid, top=top, scenario=sc, rule=rn, pct_in=100 - r["pct_out"], pct_below=r["pct_below"], pct_above=r["pct_above"]))
    b.HIGH = 75.0
    return rows


def main():
    t0 = time.time()
    with Pool(8) as pool:
        rows = [r for rr in pool.map(run, range(N)) for r in rr]
    with open(os.path.join(s.HERE, "vt20_proxy_flights.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    pids = sorted({r["pid"] for r in rows})
    res = dict(n=N, note="proxy with existing bench rules, not VT-20 as specified", by_top={})
    grp = {}
    for r in rows: grp.setdefault((r["top"], r["rule"], r["pid"]), []).append(r)
    for top in TOPS:
        M = {}
        for rn in RULES:
            for k in ("pct_in", "pct_below", "pct_above"):
                M[(rn, k)] = np.array([np.mean([r[k] for r in grp[(top, rn, p)]]) for p in pids])
        out = dict(summary={rn: {k: float(M[(rn, k)].mean()) for k in ("pct_in", "pct_below", "pct_above")} for rn in RULES})
        rk = "reckless AI"
        out["reckless_vs"] = {rn: s.boot_mean(M[(rk, "pct_in")] - M[(rn, "pct_in")]) for rn in RULES if rn != rk}
        out["reckless_worst"] = bool(all(v["hi"] < 0 for v in out["reckless_vs"].values()))
        out["reckless_vs_below65"] = {rn: s.boot_mean(M[(rk, "pct_below")] - M[(rn, "pct_below")]) for rn in RULES if rn != rk}
        out["dt_minus_reactive"] = {f: s.boot_mean(M[(f, "pct_in")] - M[("reactive stepping relay", "pct_in")])
                                    for f in ("twin rule (bench form)", "twin rule (fixed-step form)", "twin rule via clinician, 120 s")}
        out["no_worse_pass"] = {f: bool(v["lo"] > -5) for f, v in out["dt_minus_reactive"].items()}
        res["by_top"][str(int(top))] = out
    res["run_time_s"] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(s.HERE, "vt20_proxy.json"), "w"), indent=1)
    for top, o in res["by_top"].items():
        print("band top", top, "reckless worst:", o["reckless_worst"])
        for rn, v in o["summary"].items():
            print(f"  {rn:32s} in {v['pct_in']:5.1f} below {v['pct_below']:5.1f} above {v['pct_above']:5.1f}")
        for f, v in o["dt_minus_reactive"].items():
            print(f"  {f} - reactive: {v['mean']:+.2f} [{v['lo']:+.2f}, {v['hi']:+.2f}] no-worse {o['no_worse_pass'][f]}")
    print("run time", res["run_time_s"])


if __name__ == "__main__":
    main()
