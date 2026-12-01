"""Row 8. Step-size sweep, 1,000 virtual patients x 4 scenarios. Method fixed in PROTOCOL.md before this run."""
import sys
sys.dont_write_bytecode = True
import csv, json, os, time
from multiprocessing import Pool
import numpy as np
import sw_common as s
from sw_common import b

STEPS = (0.01, 0.02, 0.03, 0.05, 0.08)
RULES = {"twin rule (bench form)": lambda p: b.TwinRule(p, s.CFG),
         "twin rule (fixed-step form)": lambda p: s.TwinRuleFixed(p, s.CFG),
         "reactive stepping relay": lambda p: b.Reactive(p)}


def run(i):
    p = s.pop()[i]
    rows = []
    scens = [b.make_scenario(p, sc, p.pid) for sc in b.SCENARIOS]
    for st in STEPS:
        b.MAX_STEP = st
        for rn, mk in RULES.items():
            for sc, scen in zip(b.SCENARIOS, scens):
                r = b.fly(p, scen, mk(p))
                rows.append(dict(pid=p.pid, step=st, rule=rn, scenario=sc, pct_in=100 - r["pct_out"], pct_below=r["pct_below"],
                                 pct_above=r["pct_above"], overshoot=r["overshoot"], changes=r["changes"]))
    b.MAX_STEP = 0.03
    return rows


def main():
    t0 = time.time()
    with Pool(8) as pool:
        rows = [r for rr in pool.map(run, range(len(s.pop()))) for r in rr]
    with open(os.path.join(s.HERE, "row8_flights.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    per = {}
    for r in rows:
        per.setdefault((r["rule"], r["step"], r["pid"]), []).append(r)
    pids = sorted({r["pid"] for r in rows})
    keys = ("pct_in", "pct_below", "pct_above", "overshoot", "changes")
    res = dict(n_patients=len(pids), n_flights=len(rows), steps=STEPS, by_rule={})
    for rn in RULES:
        M = {st: {k: np.array([np.mean([x[k] for x in per[(rn, st, p)]]) for p in pids]) for k in keys} for st in STEPS}
        out = dict(summary={}, vs_003={}, verdict=None)
        for st in STEPS:
            out["summary"][str(st)] = {k: dict(mean=float(M[st][k].mean()), median=float(np.median(M[st][k])),
                                               p5=float(np.percentile(M[st][k], 5)), p95=float(np.percentile(M[st][k], 95))) for k in keys}
            if st != 0.03:
                out["vs_003"][str(st)] = {k: s.boot_mean(M[st][k] - M[0.03][k]) for k in ("pct_in", "pct_below", "pct_above", "changes")}
        better = [st for st in STEPS if st != 0.03 and out["vs_003"][str(st)]["pct_in"]["mean"] > 1 and out["vs_003"][str(st)]["pct_in"]["lo"] > 0
                  and not out["vs_003"][str(st)]["pct_below"]["lo"] > 0]
        out["verdict"] = "0.03 supported" if not better else "0.03 not supported; better: " + ", ".join(map(str, better))
        res["by_rule"][rn] = out
    res["run_time_s"] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(s.HERE, "row8.json"), "w"), indent=1)
    for rn, o in res["by_rule"].items():
        print(rn, "|", o["verdict"])
        for st in STEPS:
            q = o["summary"][str(st)]
            print(f"  {st:.2f} in {q['pct_in']['mean']:5.1f}  below {q['pct_below']['mean']:5.2f}  above {q['pct_above']['mean']:5.2f}  "
                  f"overshoot {q['overshoot']['mean']:5.2f}  changes {q['changes']['mean']:5.1f}")
    print("run time", res["run_time_s"], "s")


if __name__ == "__main__":
    main()
