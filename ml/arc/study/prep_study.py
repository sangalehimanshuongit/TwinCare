"""Slurm job. Raw VitalDB tracks -> one store of 1-min and 2-s arrays, episodes, the window table and the frozen split.
Raw files are untrusted data: parsed only as gzip CSV (time, value), never executed.
Usage: python -I prep_study.py <data_dir> <out_dir> <mac_case_ids.json> <a6_split.json>
Rules: see PREREG.md sections 1 to 3.
"""
import csv, gzip, io, json, sys, pathlib, collections, hashlib, multiprocessing as mp
import numpy as np

D, OUT = pathlib.Path(sys.argv[1]).expanduser(), pathlib.Path(sys.argv[2]).expanduser()
A6 = json.loads(pathlib.Path(sys.argv[4]).read_text())
MACIDS = sorted({int(k.split("_", 1)[0]) for k in np.load(sys.argv[3]).files})  # the 3,507 cases kept by the Mac benchmark
OUT.mkdir(parents=True, exist_ok=True)
VP = ("NEPI", "PHEN", "EPI", "DOPA", "VASO")
TR = {"map": "Solar8000_ART_MBP", "sbp": "Solar8000_ART_SBP", "dbp": "Solar8000_ART_DBP", "hr": "Solar8000_HR", **{k.lower(): f"Orchestra_{k}_RATE" for k in VP}}
RANGE = {"map": (20, 200), "sbp": (20, 300), "dbp": (5, 200), "hr": (30, 220)}
PAD1, PAD2, HIST, H = 60, 300, 10, 10


def read(p):
    t, v = [], []
    with gzip.open(p, "rt", newline="") as f:
        r = csv.reader(io.StringIO(f.read(80_000_000))); next(r, None)
        for row in r:
            if len(row) < 2: continue
            try: a, b = float(row[0]), float(row[1])
            except ValueError: continue
            if np.isfinite(a): t.append(a); v.append(b)
    t, v = np.array(t, float), np.array(v, float); o = np.argsort(t, kind="stable"); return t[o], v[o]


def minute_median(t, v, lo, hi, n):
    ok = np.isfinite(v) & (v > lo) & (v < hi); m = (t[ok] // 60).astype(int); x = v[ok]; out = np.full(n, np.nan)
    keep = (m >= 0) & (m < n); m, x = m[keep], x[keep]
    if len(m) == 0: return out
    o = np.argsort(m, kind="stable"); m, x = m[o], x[o]
    for g in np.split(np.arange(len(m)), np.flatnonzero(np.diff(m)) + 1):
        if len(g) >= 5: out[m[g[0]]] = np.median(x[g])
    return out


def bins2s(t, v, lo, hi, n2):
    """Last valid sample in each 2-s bin, carried forward at most 5 bins (10 s)."""
    ok = np.isfinite(v) & (v > lo) & (v < hi); b = (t[ok] // 2).astype(int); x = v[ok]
    keep = (b >= 0) & (b < n2); b, x = b[keep], x[keep]
    out = np.full(n2, np.nan); out[b] = x  # sorted by time, so the last sample in a bin wins
    idx = np.where(np.isfinite(out), np.arange(n2), -1); last = np.maximum.accumulate(idx)
    fill = (last >= 0) & (np.arange(n2) - last <= 5)
    res = np.full(n2, np.nan); res[fill] = out[last[fill]]; return res


def episodes(t, v):
    ok = np.isfinite(v) & (v > 20) & (v < 200); t, v = t[ok], v[ok]; ev, i, n = [], 0, len(t)
    while i < n:
        if v[i] < 65:
            j = i
            while j + 1 < n and v[j + 1] < 65 and t[j + 1] - t[j] <= 10: j += 1
            if t[j] - t[i] + 2 >= 60: ev.append([t[i] / 60, t[j] / 60])
            i = j + 1
        else: i += 1
    merged = []
    for s, e in ev:
        if merged and s - merged[-1][1] < 5: merged[-1][1] = e
        else: merged.append([s, e])
    return np.array(merged, float).reshape(-1, 2)


def one(args):
    cid, files = args
    try:
        t, v = read(files["map"])
    except Exception as e:
        return cid, f"unreadable MAP ({type(e).__name__})"
    if len(t) == 0: return cid, "empty MAP track"
    n = int(t.max() // 60) + 1
    if n > 24 * 60: n = 24 * 60
    m = minute_median(t, v, *RANGE["map"], n)
    if np.isfinite(m).sum() < 30: return cid, "< 30 valid MAP minutes"
    r = dict(n=n, map=m, ep=episodes(t, v), map2=bins2s(t, v, *RANGE["map"], n * 30))
    for k in ("sbp", "dbp", "hr"):
        if k in files:
            tt, vv = read(files[k]); r[k] = minute_median(tt, vv, *RANGE[k], n)
            if k == "hr": r["hr2"] = bins2s(tt, vv, *RANGE[k], n * 30)
        else:
            r[k] = np.full(n, np.nan)
            if k == "hr": r["hr2"] = np.full(n * 30, np.nan)
    grid = np.arange(n) * 60 + 59
    for k in VP:
        k = k.lower(); rate = np.zeros(n)
        if k in files:
            tt, vv = read(files[k]); ok = np.isfinite(vv); tt, vv = tt[ok], vv[ok]
            if len(tt):
                idx = np.searchsorted(tt, grid, side="right") - 1
                rate = np.where(idx >= 0, vv[np.clip(idx, 0, None)], 0.0); rate = np.clip(np.nan_to_num(rate), 0, None)
        r[k] = rate
    r["has_inf"] = any(k.lower() in files for k in VP)
    return cid, r


def main():
    clin = {}
    with open(D / "cases.csv", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f): clin[int(row["caseid"])] = row
    want = collections.defaultdict(set)
    with open(D / "trks.csv", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            nm = row["tname"].replace("/", "_")
            if nm in TR.values(): want[int(row["caseid"])].add(nm)
    files = collections.defaultdict(dict); inv = {v: k for k, v in TR.items()}
    for p in (D / "raw").glob("*.csv.gz"):
        cid, nm = p.name.split("_", 1); nm = nm[:-7]
        if nm in inv: files[int(cid)][inv[nm]] = p
    excl = collections.Counter(); todo = []
    for cid in sorted(want):
        if "Solar8000_ART_MBP" not in want[cid]: continue
        got = {TR[k] for k in files.get(cid, {})}
        if not want[cid] <= got: excl["download incomplete"] += 1; continue
        todo.append((cid, files[cid]))
    with mp.Pool(int(__import__("os").environ.get("SLURM_CPUS_PER_TASK", 4))) as pool:
        res = pool.map(one, todo, chunksize=8)
    data = {}
    for cid, r in res:
        if isinstance(r, str): excl[r] += 1
        else: data[cid] = r
    cids = np.array(sorted(data)); C = len(cids)
    n1 = np.array([data[c]["n"] for c in cids]); off1 = np.concatenate([[0], np.cumsum(n1 + PAD1)]); off2 = np.concatenate([[0], np.cumsum(30 * n1 + PAD2)])
    S = {}
    for k in ("map", "sbp", "dbp", "hr", *[v.lower() for v in VP]):
        a = np.full(off1[-1], np.nan, np.float32)
        for i, c in enumerate(cids): a[off1[i] + PAD1: off1[i + 1]] = data[c][k]
        S["m_" + k] = a
    for k in ("map2", "hr2"):
        a = np.full(off2[-1], np.nan, np.float16)
        for i, c in enumerate(cids): a[off2[i] + PAD2: off2[i + 1]] = data[c][k]
        S["s_" + k] = a
    ep = [(i, s, e) for i, c in enumerate(cids) for s, e in data[c]["ep"]]
    S.update(case=cids, n1=n1, off1=off1, off2=off2, subj=np.array([int(clin[c]["subjectid"]) for c in cids]),
             has_inf=np.array([data[c]["has_inf"] for c in cids]), ep_case=np.array([e[0] for e in ep], int),
             ep_on=np.array([e[1] for e in ep]), ep_end=np.array([e[2] for e in ep]))
    depts = sorted({clin[c]["department"] for c in cids}); S["dept"] = np.array([depts.index(clin[c]["department"]) for c in cids])
    S["bolus"] = np.array([any(float(clin[c].get(k) or 0) > 0 for k in ("intraop_eph", "intraop_phe", "intraop_epi")) for c in cids])
    np.savez(OUT / "store.npz", **S)

    # ---- split (PREREG section 3) ----
    sid = dict(zip(cids.tolist(), S["subj"].tolist()))
    a6t = set(A6["test_subjects"]); a6cases = set(A6["test_cases"])
    mac_sid = {int(clin[c]["subjectid"]) for c in MACIDS}
    u = np.array(sorted({s for s in mac_sid if s not in a6t})); r = np.random.default_rng(501); r.shuffle(u)
    mac_train = sorted(u[: int(.6 * len(u))].tolist())
    rl = np.random.default_rng(2026); mt = np.array(mac_train); rl.shuffle(mt); locked = set(mt[: len(mt) // 3].tolist())
    rest = np.array(sorted({s for s in sid.values() if s not in a6t and s not in locked})); rr = np.random.default_rng(2026 + 1); rr.shuffle(rest)
    ntr = int(.65 * len(rest)); train, tune = set(rest[:ntr].tolist()), set(rest[ntr:].tolist())
    ri = np.random.default_rng(7); tr_sorted = np.array(sorted(train)); ri.shuffle(tr_sorted); inner = set(tr_sorted[: len(tr_sorted) // 10].tolist())
    assert not (train & tune) and not (train & locked) and not (tune & locked) and not ((train | tune | locked) & a6t)
    split = dict(seed=2026, train=sorted(train), tune=sorted(tune), locked_test=sorted(locked), a6_subjects=sorted(a6t), inner_val=sorted(inner),
                 mac_train_subjects=len(mac_train), mac_cases_listed=len(MACIDS))
    js = json.dumps(split, sort_keys=True); (OUT / "split.json").write_text(js)
    (OUT / "split.sha256").write_text(hashlib.sha256(js.encode()).hexdigest() + "\n")

    # ---- windows (PREREG section 2) ----
    code = {}
    for i, c in enumerate(cids):
        s = sid[int(c)]
        code[i] = 0 if s in train else 1 if s in tune else 2 if s in locked else (3 if int(c) in a6cases else 4) if s in a6t else 5
    rows = []
    for i, c in enumerate(cids):
        d = data[c]; m, hr, n = d["map"], d["hr"], d["n"]; e = d["ep"]; ons = e[:, 0] if len(e) else np.zeros(0)
        vpon = np.zeros(n, bool)
        for k in VP: vpon |= d[k.lower()] > 0
        for t in range(HIST, n):
            x = m[t - HIST:t]
            if not np.isfinite(x).all() or x[-1] < 65: continue
            if len(e) and ((e[:, 0] <= t) & (t <= e[:, 1])).any(): continue
            if np.isfinite(hr[t - HIST:t]).sum() < 7: continue
            lab = int(((ons > t) & (ons <= t + H)).any())
            fut = m[t:t + H]
            if not lab and (len(fut) < H or np.isfinite(fut).mean() < 0.5): continue
            rows.append((i, t, lab, x[-1], int(vpon[t - HIST:t].any()), code[i], int(sid[int(c)] in inner)))
    A = np.array(rows, np.float64)
    W = dict(wc=A[:, 0].astype(np.int32), wt=A[:, 1].astype(np.int32), y=A[:, 2].astype(np.int8), map_last=A[:, 3].astype(np.float32),
             vp10=A[:, 4].astype(np.int8), set=A[:, 5].astype(np.int8), inner=A[:, 6].astype(bool))
    np.savez(OUT / "windows_H10.npz", **W)
    names = ["train", "tune", "locked_test", "a6_test", "a6_other_unused", "other"]
    counts = dict(raw_cases_with_map=sum("Solar8000_ART_MBP" in w for w in want.values()), kept=C, people=len(set(sid.values())), excluded=dict(excl),
                  valid_map_hours=float(np.isfinite(S["m_map"]).sum() / 60), episodes=len(ep), cases_with_infusion=int(S["has_inf"].sum()),
                  departments={dn: int((S["dept"] == j).sum()) for j, dn in enumerate(depts)},
                  windows={names[k]: int((W["set"] == k).sum()) for k in range(6)}, positives={names[k]: int(W["y"][W["set"] == k].sum()) for k in range(6)},
                  cases_by_set={names[k]: int(sum(1 for v in code.values() if v == k)) for k in range(6)},
                  people_by_set=dict(train=len(train), tune=len(tune), locked_test=len(locked), a6=len(a6t)),
                  mac_kept_cases_found=int(len(set(MACIDS) & set(cids.tolist()))), depts=depts)
    (OUT / "prep_counts.json").write_text(json.dumps(counts, indent=1)); print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
