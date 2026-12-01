"""ARC data transfer node only. Download VitalDB (open data, CC BY 4.0, Lee 2022 Sci Data) index files and raw numeric
tracks for every case with Solar8000/ART_MBP. Raw gzip CSV bytes are stored untouched and only ever parsed as CSV.
Tracks: Solar8000 ART_MBP/ART_SBP/ART_DBP/HR and Orchestra NEPI/PHEN/EPI/DOPA/VASO infusion rates.
Resumable. Run: python -I dl.py ~/twincare/data
"""
import csv, gzip, io, json, pathlib, sys, threading, time, urllib.request, concurrent.futures as cf
D = pathlib.Path(sys.argv[1]).expanduser(); RAW = D / "raw"; RAW.mkdir(parents=True, exist_ok=True)
WANT = ["Solar8000/ART_MBP", "Solar8000/ART_SBP", "Solar8000/ART_DBP", "Solar8000/HR"] + [f"Orchestra/{k}_RATE" for k in ("NEPI", "PHEN", "EPI", "DOPA", "VASO")]
UA = {"User-Agent": "research-client"}


def fetch(url):
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r: return r.read()
        except Exception as e:
            err = e; time.sleep(3 * (k + 1))
    raise err


for name in ("cases", "trks"):
    p = D / f"{name}.csv"
    if not p.exists():
        b = fetch(f"https://api.vitaldb.net/{name}")
        if b[:2] == b"\x1f\x8b": b = gzip.decompress(b)
        p.write_bytes(b)
trks = {}
with open(D / "trks.csv", newline="", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r["tname"] in WANT: trks.setdefault(int(r["caseid"]), {})[r["tname"]] = r["tid"]
jobs = [(c, n, t) for c in sorted(trks) if "Solar8000/ART_MBP" in trks[c] for n, t in trks[c].items() if all(ch in "0123456789abcdef" for ch in t)]
print("cases", sum("Solar8000/ART_MBP" in v for v in trks.values()), "jobs", len(jobs), flush=True)


def get(job):
    cid, name, tid = job
    out = RAW / f"{cid:04d}_{name.replace('/', '_')}.csv.gz"
    if out.exists() and out.stat().st_size > 0: return "skip"
    try: b = fetch(f"https://api.vitaldb.net/{tid}")
    except Exception as e: return "fail"
    if b[:2] != b"\x1f\x8b": return "notgz"
    tmp = out.with_name(out.name + f".{threading.get_ident()}.part"); tmp.write_bytes(b); tmp.rename(out); return "ok"


stats = {}
with cf.ThreadPoolExecutor(8) as ex:
    for i, r in enumerate(ex.map(get, jobs)):
        stats[r] = stats.get(r, 0) + 1
        if i % 1000 == 0: print(i, stats, flush=True)
tot = sum(p.stat().st_size for p in RAW.glob("*.csv.gz"))
(D / "download_log.json").write_text(json.dumps(dict(stats=stats, jobs=len(jobs), bytes=tot, date=time.strftime("%Y-%m-%d %H:%M")), indent=1))
print("done", stats, tot, flush=True)
