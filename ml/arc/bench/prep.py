"""Turn raw VitalDB tracks into per-case 1-min MAP, HR and vasopressor arrays plus hypotension episodes.
Raw files are untrusted data: they are only parsed as gzip CSV (two columns, time and value), never executed.

Rules (fixed before results):
- Valid MAP sample: 20 < MAP < 200 mmHg. Valid HR sample: 30 < HR < 220 /min.
- 1-min MAP and HR: median of valid 2 s samples in the minute, kept if at least 5 valid samples.
- Hypotension event: a run of consecutive valid MAP samples < 65 mmHg lasting at least 60 s (samples no more than 10 s apart).
  Events less than 5 min apart are merged into one episode; the episode onset is the start of its first event.
- Vasopressor infusion on in a minute: any Orchestra NEPI/PHEN/EPI/DOPA/VASO rate > 0 (last value carried forward).
Input: either raw API gzip CSVs (Mac download.py) or one parquet per case (ARC dl_vitaldb.py).
Usage: python -I prep.py [raw_dir] [out_file]
"""
import csv, gzip, io, json, os, pathlib, sys, collections
import numpy as np

HOME = pathlib.Path.home()
RAW = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HOME / "twincare/data/vitaldb_raw"
OUT = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).resolve().parent / "out/cases.npz"
VP = ("NEPI", "PHEN", "EPI", "DOPA", "VASO")


def read(p):
    t, v = [], []
    with gzip.open(p, "rt", newline="") as f:
        r = csv.reader(io.StringIO(f.read(50_000_000)))
        next(r, None)
        for row in r:
            if len(row) < 2: continue
            try: a, b = float(row[0]), float(row[1])
            except ValueError: continue
            if np.isfinite(a): t.append(a); v.append(b)
    t, v = np.array(t, float), np.array(v, float)
    o = np.argsort(t, kind="stable"); return t[o], v[o]


def minute_median(t, v, lo, hi, n):
    ok = np.isfinite(v) & (v > lo) & (v < hi)
    m = (t[ok] // 60).astype(int); x = v[ok]
    out = np.full(n, np.nan)
    if len(m) == 0: return out
    keep = (m >= 0) & (m < n); m, x = m[keep], x[keep]
    order = np.argsort(m, kind="stable"); m, x = m[order], x[order]
    bounds = np.flatnonzero(np.diff(m)) + 1
    for g in np.split(np.arange(len(m)), bounds):
        if len(g) >= 5: out[m[g[0]]] = np.median(x[g])
    return out


def episodes(t, v):
    ok = np.isfinite(v) & (v > 20) & (v < 200); t, v = t[ok], v[ok]
    ev, i, n = [], 0, len(t)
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
    return merged


def from_parquet(p):
    """ARC layout: one parquet per case, columns map, hr, nepi, phen, epi on a 2 s grid (vitaldb.load_case, interval 2)."""
    import pandas as pd
    d = pd.read_parquet(p); t = np.arange(len(d)) * 2.0
    return {k: (t, d[k].to_numpy(float)) for k in d.columns}


PQ = {"map": "Solar8000_ART_MBP", "hr": "Solar8000_HR", "nepi": "Orchestra_NEPI_RATE", "phen": "Orchestra_PHEN_RATE", "epi": "Orchestra_EPI_RATE"}
files = collections.defaultdict(dict)
for p in RAW.glob("*.parquet"):
    files[int(p.stem)]["__parquet__"] = p
for p in RAW.glob("*.csv.gz"):
    cid, name = p.name.split("_", 1)
    files[int(cid)][name.replace(".csv.gz", "")] = p
# Completeness: a raw case is used only if every wanted track listed for it in trks.csv was downloaded.
TRKS = pathlib.Path(os.environ.get("TRKS", RAW.parent / "trks.csv"))
want = collections.defaultdict(set)
if TRKS.exists():
    with open(TRKS, newline="") as fh:
        for r in csv.DictReader(fh):
            nm = r["tname"].replace("/", "_")
            if nm in ("Solar8000_ART_MBP", "Solar8000_HR") or (nm.startswith("Orchestra_") and nm.endswith("_RATE") and nm.split("_")[1] in VP):
                want[int(r["caseid"])].add(nm)
# Optional fallback: the earlier 2 s extract (columns t_s, ART_MBP, HR) for cases whose raw download is missing or incomplete.
OLD = pathlib.Path(os.environ["OLD"]) if os.environ.get("OLD") else None
data, excl, source = {}, collections.Counter(), collections.Counter()
allc = set(files) | ({int(p.stem) for p in OLD.glob("*.parquet")} if OLD else set())
for cid in sorted(allc):
    f = files.get(cid, {})
    inf_known = True
    if f and "__parquet__" not in f and want.get(cid) and not want[cid] <= set(f):
        f = {}
    if not f and OLD and (OLD / f"{cid:04d}.parquet").exists():
        import pandas as pd
        d = pd.read_parquet(OLD / f"{cid:04d}.parquet"); tt = d["t_s"].to_numpy(float)
        if "ART_MBP" not in d: excl["earlier extract without MAP"] += 1; continue
        if "HR" not in d: d["HR"] = np.nan
        f = {"Solar8000_ART_MBP": (tt, d["ART_MBP"].to_numpy(float)), "Solar8000_HR": (tt, d["HR"].to_numpy(float))}
        inf_known = not any(w.startswith("Orchestra_") for w in want.get(cid, ())); source["earlier 2 s extract"] += 1
        read_ = lambda x: x
    elif not f:
        excl["download incomplete"] += 1; continue
    elif "__parquet__" in f:
        tracks = {PQ[k]: v for k, v in from_parquet(f["__parquet__"]).items() if k in PQ}
        f = {k: v for k, v in tracks.items() if np.isfinite(v[1]).any()}
        read_ = lambda x: x
    else:
        read_ = read; source["API download"] += 1
    if "Solar8000_ART_MBP" not in f: excl["no MAP file"] += 1; continue
    t, v = read_(f["Solar8000_ART_MBP"])
    if len(t) == 0: excl["empty MAP track"] += 1; continue
    n = int(t.max() // 60) + 1
    mbp = minute_median(t, v, 20, 200, n)
    if np.isfinite(mbp).sum() < 30: excl["< 30 valid MAP minutes"] += 1; continue
    hr = minute_median(*read_(f["Solar8000_HR"]), 30, 220, n) if "Solar8000_HR" in f else np.full(n, np.nan)
    vp = np.zeros(n, bool); has_inf = False
    for k in VP:
        key = f"Orchestra_{k}_RATE"
        if key not in f: continue
        tt, vv = read_(f[key])
        ok_ = np.isfinite(vv); tt, vv = tt[ok_], vv[ok_]
        if len(tt) == 0: continue
        has_inf = True
        grid = np.arange(n) * 60 + 59
        idx = np.searchsorted(tt, grid, side="right") - 1
        rate = np.where(idx >= 0, vv[np.clip(idx, 0, None)], 0.0)
        vp |= np.nan_to_num(rate) > 0
    data[cid] = dict(map=mbp.astype(np.float32), hr=hr.astype(np.float32), vp=vp, has_inf=has_inf, inf_known=inf_known, ep=np.array(episodes(t, v), float).reshape(-1, 2))
np.savez_compressed(OUT, **{f"{c}_{k}": v for c, d in data.items() for k, v in d.items()})
(OUT.parent / "prep_counts.json").write_text(json.dumps(dict(case_files=len(files), kept=len(data), excluded=dict(excl), source=dict(source),
    valid_map_hours=float(sum(np.isfinite(d["map"]).sum() for d in data.values()) / 60), episodes=int(sum(len(d["ep"]) for d in data.values())),
    cases_with_infusion_track=int(sum(d["has_inf"] for d in data.values())),
    cases_infusion_status_known=int(sum(d["inf_known"] for d in data.values()))), indent=1))
print(open(OUT.parent / "prep_counts.json").read())
