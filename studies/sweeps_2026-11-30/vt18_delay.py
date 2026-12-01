"""VT-18. Delay sweep on 200 virtual patients. Part A: DI-20 mark (20 % change moves time in band <= 1 point).
Part B: safety map over delay x drug half-life, loop-made time below 65. Method fixed in PROTOCOL.md before this run."""
import sys
sys.dont_write_bytecode = True
import csv, json, os, time
from multiprocessing import Pool
import numpy as np
import sw_common as s
from sw_common import b, c, vp

N = 200
DELAYS = (60, 120, 180, 240, 300, 360, 420, 480)
HALF = (1.0, 2.08, 2.6, 4.0, 6.8)
PERT = [("base", 1.0), ("delay", 0.8), ("delay", 1.2), ("half_life", 0.8), ("half_life", 1.2), ("gain", 0.8), ("gain", 1.2)]
FORMS = {"bench": b.TwinRule, "fixed": s.TwinRuleFixed}
_, ROWS = c.population()


def twin_cfg(D):
    v = dict(c.NOMINAL_V); v["delay"] = D
    f = vp.fopdt_equiv(c.make_params(v, 0))
    return dict(K=100.0, theta=f["theta"], tau=f["tau"], adapt=False)


def params(i, **over):
    v = dict(ROWS[i]); v.update(over)
    return c.make_params(v, ROWS[i]["pid"])


def fly4(p, form, cfg, keep=False):
    out = []
    for sc in b.SCENARIOS:
        scen = b.make_scenario(p, sc, p.pid)
        if keep:
            r, tr = b.fly(p, scen, FORMS[form](p, cfg), keep=True)
            low, rev = s.loop_low(tr["tm"], tr["doses"])
            out.append((100 - r["pct_out"], r["pct_below"], low, rev))
        else:
            r = b.fly(p, scen, FORMS[form](p, cfg))
            out.append((100 - r["pct_out"], r["pct_below"], 0, 0))
    return np.mean(np.array(out, float), axis=0)


def part_a(i):
    rows = []
    r0 = ROWS[i]
    for D in DELAYS:
        cfg = twin_cfg(D)
        for k, f in PERT:
            over = dict(delay=D)
            if k == "delay": over["delay"] = D * f
            elif k != "base": over[k] = r0[k] * f
            p = params(i, **over)
            for form in FORMS:
                m = fly4(p, form, cfg)
                rows.append(dict(pid=r0["pid"], D=D, pert=f"{k}x{f}", form=form, pct_in=m[0], pct_below=m[1]))
    return rows


def part_b(i):
    rows = []
    r0 = ROWS[i]
    fixed = dict(K=100.0, theta=120.0, tau=180.0, adapt=False)
    for D in DELAYS:
        matched = twin_cfg(D)
        for h in HALF:
            p = params(i, delay=D, half_life=h)
            for setting, cfg in (("fixed 120/180", fixed), ("matched", matched)):
                for form in FORMS:
                    m = fly4(p, form, cfg, keep=True)
                    rows.append(dict(pid=r0["pid"], D=D, half_life=h, setting=setting, form=form, pct_in=m[0], pct_below=m[1],
                                     loop_low_s=m[2], reversals_per_h=m[3] / 2.0))
    return rows


def main():
    t0 = time.time()
    with Pool(8) as pool:
        A = [r for rr in pool.map(part_a, range(N)) for r in rr]
        tA = time.time() - t0
        B = [r for rr in pool.map(part_b, range(N)) for r in rr]
    for name, rows in (("vt18_partA.csv", A), ("vt18_partB.csv", B)):
        with open(os.path.join(s.HERE, name), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    res = dict(n=N, delays=DELAYS, twin_cfg={str(D): twin_cfg(D) for D in DELAYS}, partA={}, partB={})
    idx = {}
    for r in A: idx[(r["form"], r["D"], r["pert"], r["pid"])] = r
    pids = sorted({r["pid"] for r in A})
    for form in FORMS:
        res["partA"][form] = {}
        for D in DELAYS:
            base = np.array([idx[(form, D, "basex1.0", p)]["pct_in"] for p in pids])
            cell = dict(base_mean=float(base.mean()), effects={})
            ok = True
            for k, f in PERT[1:]:
                cur = np.array([idx[(form, D, f"{k}x{f}", p)]["pct_in"] for p in pids])
                e = s.boot_mean(cur - base)
                e["within_1"] = bool(e["lo"] >= -1 and e["hi"] <= 1)
                ok &= e["within_1"]
                cell["effects"][f"{k}x{f}"] = e
            cell["pass"] = bool(ok)
            res["partA"][form][str(D)] = cell
        res["partA"][form]["pass_delays"] = [D for D in DELAYS if res["partA"][form][str(D)]["pass"]]
        res["partA"][form]["verdict"] = "pass" if len(res["partA"][form]["pass_delays"]) == len(DELAYS) else "fail"
    for form in FORMS:
        res["partB"][form] = {}
        for setting in ("fixed 120/180", "matched"):
            cells = {}
            for D in DELAYS:
                for h in HALF:
                    sel = [r for r in B if r["form"] == form and r["setting"] == setting and r["D"] == D and r["half_life"] == h]
                    low = np.array([r["loop_low_s"] for r in sel]); rev = np.array([r["reversals_per_h"] for r in sel])
                    p95 = float(np.percentile(low, 95))
                    cells[f"{D}|{h}"] = dict(pct_in=float(np.mean([r["pct_in"] for r in sel])), pct_below=float(np.mean([r["pct_below"] for r in sel])),
                                             loop_low_mean_s=float(low.mean()), loop_low_p95_s=p95, reversals_per_h=float(rev.mean()),
                                             safe=bool(p95 <= 72.0))
            res["partB"][form][setting] = cells
    res["run_time_s"] = round(time.time() - t0, 1); res["run_time_partA_s"] = round(tA, 1)
    json.dump(res, open(os.path.join(s.HERE, "vt18.json"), "w"), indent=1)
    for form in FORMS:
        print("PART A", form, res["partA"][form]["verdict"], "passing delays", res["partA"][form]["pass_delays"])
        for D in DELAYS:
            cell = res["partA"][form][str(D)]
            print(f"  D {D:3d} base {cell['base_mean']:5.1f} ", " ".join(f"{k}:{e['mean']:+.2f}[{e['lo']:+.2f},{e['hi']:+.2f}]" for k, e in cell["effects"].items()))
    for form in FORMS:
        for setting, cells in res["partB"][form].items():
            print("PART B", form, setting, "(loop-made low p95 s / safe)")
            for D in DELAYS:
                print(f"  D {D:3d}", "  ".join(f"h{h}:{cells[f'{D}|{h}']['loop_low_p95_s']:6.0f}{'' if cells[f'{D}|{h}']['safe'] else '!'}"
                                                f"/{cells[f'{D}|{h}']['pct_in']:4.1f}" for h in HALF))
    print("run time", res["run_time_s"])


if __name__ == "__main__":
    main()
