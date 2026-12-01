"""VT-02. Simulated MAP change 5 to 10 min after a dose step against the recorded range 0.3 to 4.8 mmHg (DI-15).
Method fixed in PROTOCOL.md before this run."""
import sys
sys.dont_write_bytecode = True
import json, math, os, time
from multiprocessing import Pool
import numpy as np
import pandas as pd
import sw_common as s
from sw_common import vp

LO, HI = 0.3, 4.8
AN = os.environ.get("TWINCARE_ANALYSIS_OUT", "analysis/out")
T = np.arange(300, 600, dtype=float)


def frac(Td, tau):
    """Mean over 300 to 599 s of the unit step response of the SP (first order plus delay)."""
    r = np.where(T > Td, 1 - np.exp(-(T - Td) / tau), 0.0)
    return float(r.mean())


def steps():
    st = pd.read_csv(os.path.join(AN, "a1_steps.csv")); ctl = pd.read_csv(os.path.join(AN, "a1_controls.csv"))
    inc = st[(st.drug == "NEPI") & (st.sign == 1)]
    return inc[inc.uid.isin(ctl.uid)].ddose.to_numpy(), inc.ddose.to_numpy()


def patient_b(i, du57=None):
    p = s.pop()[i]
    du57 = steps()[0]
    ch = [float(vp.step_response(p, du=float(d), T=600)[300:600].mean()) for d in du57]
    ch03 = float(vp.step_response(p, du=0.03, T=600)[300:600].mean())
    return dict(pid=p.pid, gain=p.gain_target, delay=p.delay, mean57=float(np.mean(ch)), step003=ch03)


def main():
    t0 = time.time()
    du57, du69 = steps()
    res = dict(n57=len(du57), n69=len(du69), mean_du57=float(du57.mean()), median_du57=float(np.median(du57)))
    # SP default
    f = frac(120, 180)
    K = 85.0
    sp57 = K * f * du57.mean(); sp69 = K * f * du69.mean(); k0 = 0.0
    res["sp_default"] = dict(K=K, Td=120, tau=180, frac_300_600=f, mean_change_57=sp57, mean_change_69=sp69, step003=K * f * 0.03,
                             K0_change=k0, inside_57=LO <= sp57 <= HI, K0_fails=not (LO <= k0 <= HI))
    res["verdict"] = "pass" if res["sp_default"]["inside_57"] and res["sp_default"]["K0_fails"] else "fail"
    # grid
    Ks = (12, 20, 40, 60, 77, 85, 100, 115, 150, 171, 200, 250)
    dus = (0.01, 0.016, 0.02, 0.023, 0.03, 0.05, 0.08)
    grid = {}
    for Td in (60, 120, 180):
        fr = frac(Td, 180)
        g = {}
        for k in Ks:
            row = {str(d): k * fr * d for d in dus}
            row["recorded57"] = k * fr * du57.mean()
            g[str(k)] = row
        grid[str(Td)] = dict(frac=fr, table=g,
                             outside=[(k, d) for k in Ks for d in list(dus) + ["recorded57"] if not LO <= g[str(k)][str(d)] <= HI],
                             K_range_inside_recorded57=[LO / (fr * du57.mean()), HI / (fr * du57.mean())],
                             K_range_inside_step003=[LO / (fr * 0.03), HI / (fr * 0.03)])
    res["sp_grid"] = grid
    # patient B, 1,000 patients
    with Pool(8) as pool:
        rows = pool.map(patient_b, range(len(s.pop())))
    m57 = np.array([r["mean57"] for r in rows]); m03 = np.array([r["step003"] for r in rows]); g = np.array([r["gain"] for r in rows])
    res["patient_b"] = dict(n=len(rows), mean57_pct=[float(np.percentile(m57, q)) for q in (5, 25, 50, 75, 95)],
                            share_inside_57=float(((m57 >= LO) & (m57 <= HI)).mean()), share_above_57=float((m57 > HI).mean()), share_below_57=float((m57 < LO).mean()),
                            share_inside_step003=float(((m03 >= LO) & (m03 <= HI)).mean()), share_above_step003=float((m03 > HI).mean()),
                            gain_of_first_above_57=float(g[m57 > HI].min()) if (m57 > HI).any() else None,
                            gain_of_last_inside_57=float(g[(m57 <= HI)].max()))
    pd.DataFrame(rows).to_csv(os.path.join(s.HERE, "vt02_patientB.csv"), index=False)
    res["run_time_s"] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(s.HERE, "vt02.json"), "w"), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ("n57", "mean_du57", "median_du57", "sp_default", "verdict")}, indent=1, default=float))
    for Td, gd in grid.items():
        print("Td", Td, "frac", round(gd["frac"], 3), "K inside (recorded steps)", [round(x) for x in gd["K_range_inside_recorded57"]],
              "K inside (0.03 step)", [round(x) for x in gd["K_range_inside_step003"]])
        print("   outside:", gd["outside"])
    print(json.dumps(res["patient_b"], indent=1))
    print("run time", res["run_time_s"])


if __name__ == "__main__":
    main()
