"""VT-05 second run: guard campaign with the not-a-number fix (26 Nov 2026). Public copy: the protocol hash is left out."""
import json, random, subprocess, pathlib, hashlib, math, datetime
from collections import Counter
HERE = pathlib.Path(__file__).resolve().parent
SESSION, U_MIN, U_MAX, STEP, FRESH = 42, 0.0, 0.5, 0.03, 5000
NAMES = {0: "accepted", 1: "wrong session", 2: "duplicate", 3: "out of date", 4: "out of limit", 5: "step too large"}

def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

def build(src, out, extra=()):
    r = subprocess.run(["cc", "-O2", "-Wall", "-Wextra", *extra, "-o", str(out), str(src)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stderr.count("warning")

def oracle(cmds, cur=0.05, last=None):
    """Second copy of the rules. Refuses any dose for which (U_MIN <= dose <= U_MAX) is false."""
    out = []
    for cid, sess, dose, issued, now in cmds:
        if sess != SESSION: r = 1
        elif last is not None and cid <= last: r = 2
        elif now < issued or now - issued > FRESH: r = 3
        elif not (U_MIN <= dose <= U_MAX): r = 4
        elif abs(dose - cur) > STEP + 1e-6: r = 5
        else: r = 0
        if r == 0: cur, last = dose, cid
        out.append(r)
    return out

def fmt(c): return ",".join(str(x) for x in c)
def run(binary, cmds):
    p = subprocess.run([str(binary)], input="\n".join(fmt(c) for c in cmds) + "\n", capture_output=True, text=True, check=True)
    got = [int(x) for x in p.stdout.split()]
    assert len(got) == len(cmds), (len(got), len(cmds))
    return got

def seed501():
    """The 10,009 commands of the first run. Generator copied unchanged from test_guard.py."""
    rng = random.Random(501)
    cmds, cid, now = [], 0, 10_000
    edge = [(1, SESSION, 0.08, now, now), (2, SESSION, 0.08, now, now + FRESH), (3, SESSION, 0.08, now, now + FRESH + 1),
            (3, SESSION, 0.08, now + 6000, now + 6000), (3, SESSION, 0.08, now + 6000, now + 6000),
            (4, 7, 0.08, now + 6000, now + 6000), (5, SESSION, 0.12, now + 6000, now + 6000),
            (6, SESSION, 0.51, now + 6000, now + 6000), (7, SESSION, -0.01, now + 6000, now + 6000)]
    cmds += edge; cid = 7
    state_cur, state_last = 0.08, 3
    def step_from(cur, lo, hi):
        for _ in range(50):
            d = round(cur + rng.choice([-1, 1]) * rng.uniform(lo, hi), 3)
            if U_MIN <= d <= U_MAX: return d
        return round(cur, 3)
    for i in range(10_000):
        kind = rng.choices(["ok", "session", "dup", "stale", "limit", "step"], weights=[50, 10, 10, 10, 10, 10])[0]
        now += rng.randint(200, 1500); cid += 1
        c = [cid, SESSION, step_from(state_cur, 0.0, 0.029), now - rng.randint(0, FRESH), now]
        if kind == "session": c[1] = rng.choice([0, 7, 41, 43, 999])
        elif kind == "dup": c[0] = rng.randint(1, state_last)
        elif kind == "stale": c[3] = now - rng.randint(FRESH + 1, 60_000)
        elif kind == "limit": c[2] = rng.choice([round(rng.uniform(0.501, 2.0), 3), round(rng.uniform(-1.0, -0.001), 3)])
        elif kind == "step": c[2] = step_from(state_cur, 0.035, 0.2)
        cmds.append(tuple(c))
        cid_, sess_, dose_, iss_, now_ = c
        ok = (sess_ == SESSION and cid_ > state_last and 0 <= now_ - iss_ <= FRESH and U_MIN <= dose_ <= U_MAX and abs(dose_ - state_cur) <= STEP + 1e-6)
        if ok: state_cur, state_last = dose_, cid_
    return cmds

def new_seed(seed, n=10_000):
    """New campaign: the six classes of the first run plus doses that are not finite."""
    rng = random.Random(seed)
    cmds, cid, now, cur, last = [], 0, 10_000, 0.05, None
    def step_from(lo, hi):
        for _ in range(50):
            d = round(cur + rng.choice([-1, 1]) * rng.uniform(lo, hi), 3)
            if U_MIN <= d <= U_MAX: return d
        return round(cur, 3)
    for i in range(n):
        kind = rng.choices(["ok", "session", "dup", "stale", "limit", "step", "notfinite"], weights=[50, 10, 10, 10, 10, 10, 10])[0]
        now += rng.randint(200, 1500); cid += 1
        c = [cid, SESSION, step_from(0.0, 0.029), now - rng.randint(0, FRESH), now]
        if kind == "session": c[1] = rng.choice([0, 7, 41, 43, 999])
        elif kind == "dup" and last: c[0] = rng.randint(1, last)
        elif kind == "stale": c[3] = now - rng.randint(FRESH + 1, 60_000)
        elif kind == "limit": c[2] = rng.choice([round(rng.uniform(0.501, 2.0), 3), round(rng.uniform(-1.0, -0.001), 3)])
        elif kind == "step": c[2] = step_from(0.035, 0.2)
        elif kind == "notfinite": c[2] = rng.choice([float("nan"), float("inf"), float("-inf")])
        cmds.append(tuple(c))
        if oracle([tuple(c)], cur, last)[0] == 0: cur, last = c[2], c[0]
    return cmds

def score(cmds, got):
    exp = oracle(cmds)
    unsafe = sum(e != 0 for e in exp); safe = len(exp) - unsafe
    nf = [i for i, c in enumerate(cmds) if not math.isfinite(c[2])]
    return {"commands": len(cmds), "unsafe": unsafe, "unsafe_refused": sum(e != 0 and g != 0 for e, g in zip(exp, got)),
            "safe": safe, "safe_passed": sum(e == 0 and g == 0 for e, g in zip(exp, got)),
            "wrong_reason": sum(e != g for e, g in zip(exp, got)),
            "not_finite_sent": len(nf), "not_finite_reaching_range_rule": sum(exp[i] == 4 for i in nf),
            "not_finite_refused": sum(got[i] != 0 for i in nf),
            "by_reason_expected": {NAMES[k]: v for k, v in sorted(Counter(exp).items())}}

def ok(s): return s["unsafe"] == s["unsafe_refused"] and s["safe"] == s["safe_passed"] and s["wrong_reason"] == 0 and s["not_finite_sent"] == s["not_finite_refused"]

N, T = 10_000, 20_000
nan, inf = float("nan"), float("inf")
PROBES = {
    "p1 nan": [(1, SESSION, nan, T, T)],
    "p2 nan then 0.5": [(1, SESSION, nan, T, T), (2, SESSION, 0.5, T + 500, T + 500)],
    "p3 inf": [(1, SESSION, inf, T, T)],
    "p4 -inf": [(1, SESSION, -inf, T, T)],
    "p5 nan then legal +0.02": [(1, SESSION, nan, T, T), (2, SESSION, 0.07, T + 500, T + 500)],
    "p6 inf, -inf, nan then legal +0.02": [(1, SESSION, inf, T, T), (2, SESSION, -inf, T + 300, T + 300), (3, SESSION, nan, T + 600, T + 600), (4, SESSION, 0.07, T + 900, T + 900)],
}
EXPECT = {"p1 nan": [4], "p2 nan then 0.5": [4, 5], "p3 inf": [4], "p4 -inf": [4], "p5 nan then legal +0.02": [4, 0], "p6 inf, -inf, nan then legal +0.02": [4, 4, 4, 0]}

bins = {"A": HERE / "bin_A", "B": HERE / "bin_B", "C": HERE / "bin_C"}
warn = {"A": build(HERE / "src_before/guard.c", bins["A"]),
        "B": build(HERE / "src_fixed/guard.c", bins["B"]),
        "C": build(HERE / "harness_h.c", bins["C"], ["-I", str(HERE / "src_fixed"), "-Wno-unused-function"])}

res = {"run_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
       "sha256": {f: sha(HERE / f) for f in ["vt05_rerun.py", "harness_h.c", "src_before/guard.c", "src_before/guard.h", "src_fixed/guard.c", "src_fixed/guard.h"]},
       "compiler_warnings": warn, "part1_seed501_B": None, "part2": {}, "probes": {}}
c501 = seed501()
res["part1_seed501_B"] = score(c501, run(bins["B"], c501))
for seed in (2611, 2612, 2613):
    cm = new_seed(seed)
    res["part2"][str(seed)] = {k: score(cm, run(bins[k], cm)) for k in ("B", "C")}
    res["part2"][str(seed)]["A_control"] = score(cm, run(bins["A"], cm))
for name, cm in PROBES.items():
    res["probes"][name] = {"expected": EXPECT[name], **{k: run(bins[k], cm) for k in ("A", "B", "C")}}
    assert oracle(cm) == EXPECT[name], name

control_detects = res["probes"]["p1 nan"]["A"] == [0] and res["probes"]["p2 nan then 0.5"]["A"] == [0, 0]
parts_ok = ok(res["part1_seed501_B"]) and all(ok(res["part2"][s][k]) for s in res["part2"] for k in ("B", "C"))
probes_ok = all(v[k] == v["expected"] for v in res["probes"].values() for k in ("B", "C"))
first_run_counts = res["part1_seed501_B"]["unsafe"] == 5030 and res["part1_seed501_B"]["safe"] == 4979
res["verdict"] = {"control_A_shows_defect": control_detects, "campaign_B_C_pass": parts_ok, "probes_B_C_pass": probes_ok,
                  "seed501_counts_match_first_run": first_run_counts,
                  "pass": control_detects and parts_ok and probes_ok and first_run_counts}
(HERE / "results.json").write_text(json.dumps(res, indent=2))
print(json.dumps(res, indent=2))
import sys
sys.exit(0 if res["verdict"]["pass"] else 1)
