"""Study 1. Twin 5 min MAP forecast against no change after the 117 isolated norepinephrine rate changes of A1 (VitalDB).
Method fixed in PROTOCOL_1.md before this script was run. Design study on open surgical data, not treatment guidance.
Run: <venv python> study1_vitaldb.py   (writes study1_pairs.csv and study1.json beside this file)
"""
import json, os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("TWINCARE_ROOT", ".")
VDB = f"{ROOT}/datasets/vitaldb"
STEPS = f"{ROOT}/interim-report-v2/analysis/out/a1_steps.csv"
DT = 2
K, TD, TAU, H = 100.0, 120.0, 180.0, 300
NE_UG_ML = 20.0
ORIGINS = (0, 60, 120, 180)
SEED, B = 20261126, 2000
W60 = 60 // DT          # 30 readings
MINVALID = 20


def clean_map(d):
    m = d["ART_MBP"].to_numpy(float)
    bad = ~((m > 20) & (m < 200))
    if "ART_SBP" in d and "ART_DBP" in d:
        s = d["ART_SBP"].to_numpy(float); di = d["ART_DBP"].to_numpy(float)
        both = np.isfinite(s) & np.isfinite(di)
        with np.errstate(invalid="ignore"):
            bad |= both & ((m < di) | (m > s) | (s - di < 5) | (s > 250))
    bad |= ~np.isfinite(m)
    v = np.where(bad, np.nan, m)
    # rule 3: >25 mmHg from the median of valid readings in the previous 60 s, if at least 15 exist
    prev = pd.Series(v).shift(1).rolling(W60, min_periods=15).median().to_numpy()
    with np.errstate(invalid="ignore"):
        jump = np.isfinite(prev) & (np.abs(v - prev) > 25)
    n_rule = dict(rule12=int(np.isfinite(m).sum() - np.isfinite(v).sum()), rule3=int(jump.sum()))
    v = np.where(jump, np.nan, v)
    return v, n_rule


def mean60(v):
    """Mbar at each index n: mean of valid readings n-29..n, NaN if fewer than 20 valid."""
    s = pd.Series(v)
    mu = s.rolling(W60, min_periods=MINVALID).mean().to_numpy()
    return mu


def twin_e(u):
    """e_hat on the 2 s grid, delay 60 samples, e_hat(0) = u(0)."""
    nd = int(round(TD / DT)); a = DT / TAU
    e = np.empty(len(u)); x = u[0]
    for n in range(len(u)):
        e[n] = x
        x = x + a * ((u[n - nd] if n >= nd else u[0]) - x)
    return e


def slope_at(dh, n):
    idx = [n - 30 * j for j in (4, 3, 2, 1, 0)]
    t = np.array([-240, -180, -120, -60, 0], float)
    y = np.array([dh[i] if i >= 0 else np.nan for i in idx])
    ok = np.isfinite(y)
    if ok.sum() < 3: return 0.0, int(ok.sum())
    sl = np.polyfit(t[ok], y[ok], 1)[0]
    return max(0.0, float(sl)), int(ok.sum())


def main():
    st = pd.read_csv(STEPS)
    st = st[st.drug == "NEPI"].reset_index(drop=True)
    clin = pd.read_csv(f"{VDB}/clinical_data.csv").set_index("caseid")
    rows, drops, art = [], [], {}
    for cid, g in st.groupby("caseid"):
        d = pd.read_parquet(f"{VDB}/extracted/{cid:04d}.parquet") if os.path.exists(f"{VDB}/extracted/{cid:04d}.parquet") else None
        if d is None:
            import glob
            f = glob.glob(f"{VDB}/extracted/{cid:04d}*.parquet") or glob.glob(f"{VDB}/extracted/*{cid}*.parquet")
            d = pd.read_parquet(f[0])
        w = clin.loc[cid, "weight"] if cid in clin.index else np.nan
        if not (w > 0):
            for _, r in g.iterrows(): drops.append(dict(uid=int(r.uid), caseid=int(cid), reason="no weight"))
            continue
        x = d["NEPI_RATE"].astype(float)
        first = x.first_valid_index()
        x.iloc[:first] = 0.0
        x = x.ffill().to_numpy()
        u = x * NE_UG_ML / w / 60.0
        e = twin_e(u)
        v, nr = clean_map(d)
        art[int(cid)] = nr
        mb = mean60(v)
        dh = K * e - mb
        n = len(v)
        for _, r in g.iterrows():
            i0 = int(r.t_s) // DT
            assert abs(x[i0] - r.rate1) < 1e-4 and abs(x[i0 - 1] - r.rate0) < 1e-4, (cid, r.uid)
            got = 0
            for k in ORIGINS:
                n0 = i0 + k // DT; nt = n0 + H // DT
                if nt >= n or not np.isfinite(mb[n0]) or not np.isfinite(mb[nt]):
                    continue
                s, nv = slope_at(dh, n0)
                p = u[n0] - e[n0]
                f_tw = mb[n0] + K * p - s * H
                f_ns = mb[n0] + K * p
                rows.append(dict(uid=int(r.uid), caseid=int(cid), sign=int(r.sign), origin=k, ddose=float(u[i0] - u[i0 - 1]),
                                 mbar=float(mb[n0]), target=float(mb[nt]), p=float(p), Kp=float(K * p), s_mmHg_min=60 * s, slope_pts=nv,
                                 f_twin=float(f_tw), f_noslope=float(f_ns), f_nochange=float(mb[n0])))
                got += 1
            if got == 0: drops.append(dict(uid=int(r.uid), caseid=int(cid), reason="no usable origin (60 s mean or target missing)"))
    df = pd.DataFrame(rows)
    df["ae_twin"] = (df.f_twin - df.target).abs(); df["ae_noslope"] = (df.f_noslope - df.target).abs(); df["ae_nc"] = (df.f_nochange - df.target).abs()
    df["se_twin"] = df.f_twin - df.target; df["se_noslope"] = df.f_noslope - df.target; df["se_nc"] = df.f_nochange - df.target
    df.to_csv(f"{HERE}/study1_pairs.csv", index=False)

    rng = np.random.default_rng(SEED)

    def boot(sub, cols):
        groups = [g[cols].to_numpy() for _, g in sub.groupby("caseid")]
        est = sub[cols].to_numpy().mean(axis=0)
        bs = np.empty((B, len(cols)))
        for b in range(B):
            pick = rng.integers(0, len(groups), len(groups))
            bs[b] = np.concatenate([groups[i] for i in pick]).mean(axis=0)
        lo, hi = np.percentile(bs, 2.5, axis=0), np.percentile(bs, 97.5, axis=0)
        return {c: [round(float(est[j]), 3), round(float(lo[j]), 3), round(float(hi[j]), 3)] for j, c in enumerate(cols)}

    df["d_twin"] = df.ae_twin - df.ae_nc
    df["d_noslope"] = df.ae_noslope - df.ae_nc
    cols = ["ae_twin", "ae_nc", "d_twin", "ae_noslope", "d_noslope", "se_twin", "se_nc", "se_noslope"]

    def block(sub):
        out = dict(n_pairs=int(len(sub)), n_changes=int(sub.uid.nunique()), n_cases=int(sub.caseid.nunique()))
        out.update(boot(sub, cols))
        out["share_pairs_twin_closer"] = round(float((sub.ae_twin < sub.ae_nc).mean()), 3)
        return out

    res = dict(label="design study, open surgical data (VitalDB), retrospective", protocol="PROTOCOL_1.md",
               twin=dict(K=K, Td_s=TD, tau_s=TAU, horizon_s=H), origins_s=ORIGINS, bootstrap=dict(unit="case", B=B, seed=SEED),
               changes_in=int(len(st)), changes_in_increases=int((st.sign > 0).sum()), changes_in_decreases=int((st.sign < 0).sum()),
               cases_in=int(st.caseid.nunique()), drops=drops,
               artefact_readings_removed=dict(rule12=int(sum(a["rule12"] for a in art.values())), rule3=int(sum(a["rule3"] for a in art.values()))),
               all=block(df), increases=block(df[df.sign > 0]), decreases=block(df[df.sign < 0]),
               by_origin={str(k): block(df[df.origin == k]) for k in ORIGINS},
               context=dict(median_abs_Kp_mmHg_at_origin0=round(float(df[df.origin == 0].Kp.abs().median()), 2),
                            share_pairs_slope_positive=round(float((df.s_mmHg_min > 0).mean()), 3),
                            median_slope_term_mmHg=round(float((df.s_mmHg_min * 5).median()), 2),
                            mean_slope_term_mmHg=round(float((df.s_mmHg_min * 5).mean()), 2),
                            subjects=None))
    try:
        subj = pd.read_csv(f"{VDB}/clinical_data.csv").set_index("caseid")["subjectid"]
        res["context"]["subjects"] = int(subj.loc[df.caseid.unique()].nunique())
    except Exception:
        pass
    json.dump(res, open(f"{HERE}/study1.json", "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("changes_in", "cases_in", "artefact_readings_removed", "all", "increases", "decreases", "context")}, indent=1))
    print("drops", len(drops), pd.Series([d["reason"] for d in drops]).value_counts().to_dict() if drops else {})
    for k in ORIGINS:
        b = res["by_origin"][str(k)]
        print(k, b["n_pairs"], b["ae_twin"], b["ae_nc"], b["d_twin"], b["d_noslope"])


if __name__ == "__main__":
    main()
