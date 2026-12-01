"""Self-improving loop driver. Runs as a small Slurm job, never on the login node.
Round r: (1) score round r-1 on tune against the incumbent (person bootstrap, paired), (2) apply the PREREG selection rule,
(3) check the stopping rule, (4) propose round r candidates from the leaderboard, (5) submit them as Slurm arrays and
queue driver round r+1 after them. When the loop stops it queues the one-time final evaluation.
Usage: python -I driver.py <round>
"""
import json, os, sys, time, pathlib, subprocess, random, copy, hashlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, tc

HERE = pathlib.Path(__file__).resolve().parent
R = int(sys.argv[1]); RUN = tc.RUN
for d in ("configs", "preds", "models", "meta", "rounds", "logs"): (RUN / d).mkdir(parents=True, exist_ok=True)
STATE = RUN / "state.json"
st = json.loads(STATE.read_text()) if STATE.exists() else dict(round=0, incumbent=None, no_improve=0, gpu_hours=0.0, stopped=False, history=[], jobs=[])
MAX_ROUNDS, GPU_CAP, REPS, BOOT_SEED = int(os.environ.get("TC_MAX_ROUNDS", 8)), 150.0, int(os.environ.get("TC_REPS", 1000)), 2026
LOG = open(RUN / "logs" / f"driver_r{R}.log", "a")
def log(*a): s = time.strftime("%H:%M:%S ") + " ".join(map(str, a)); print(s, flush=True); LOG.write(s + "\n"); LOG.flush()


PENDING = []


def sbatch(args):
    if os.environ.get("TC_NOSUBMIT") == "1":  # smoke test: run the job inline after this driver finishes
        PENDING.append(args); return f"inline{len(PENDING)}"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SLURM_", "SBATCH_"))}
    out = subprocess.run(["sbatch", "--parsable", *args], capture_output=True, text=True, env=env)
    if out.returncode: raise RuntimeError(out.stderr)
    jid = out.stdout.strip().split(";")[0]; st["jobs"].append(dict(round=R, job=jid, args=" ".join(args), t=time.strftime("%Y-%m-%d %H:%M")))
    with open(RUN / "job_ids.txt", "a") as f: f.write(f"{time.strftime('%Y-%m-%d %H:%M')} round {R} job {jid} {' '.join(a for a in args if not a.startswith('--wrap'))}\n")
    return jid


def save_cfg(cfg):
    cid = tc.cid_of(cfg); p = RUN / "configs" / f"{cid}.json"
    if not p.exists(): p.write_text(json.dumps(cfg, sort_keys=True, indent=1))
    return cid


# ---------------- search space ----------------
LGB_HP = dict(lr=[0.02, 0.03, 0.05, 0.1], leaves=[7, 15, 31, 63, 127], min_child=[50, 100, 200, 500, 1000], ff=[0.5, 0.7, 0.8, 0.9, 1.0], l2=[0.0, 1.0, 10.0])
OPT_FEATS = ["hist30", "hist60", "bp", "s2", "vp", "hx", "time"]
SEQ_HP = dict(hidden=[32, 64, 128], layers=[1, 2, 3], drop=[0.0, 0.1, 0.2], lr=[3e-4, 1e-3, 3e-3], wd=[1e-4, 1e-2])
SEQ_S = dict(res=["1m", "2s", "both"], L1=[10, 30, 60], ch=[["map", "hr"], ["map", "hr", "bp"], ["map", "hr", "vp"], ["map", "hr", "bp", "vp"]])
LGB_DEF = dict(lr=0.05, leaves=31, min_child=200, ff=0.8, l2=1.0, max_trees=3000)
SEQ_DEF = dict(hidden=64, layers=2, drop=0.1, lr=1e-3, wd=1e-4, epochs=12, patience=3)
lgb = lambda feats, **hp: dict(family="lgb", feats=["base", *sorted(feats)], hp={**LGB_DEF, **hp})
seq = lambda fam, res, L1, ch, **hp: dict(family=fam, seq=dict(res=res, L1=L1, ch=ch), hp={**SEQ_DEF, **hp})
BASELINES = dict(macgb=dict(family="hgb", feats=["base"], hp=dict(trees=60, lr=0.1, depth=3, min_leaf=200)),
                 curmap=dict(family="hgb", feats=["curmap"], hp=dict(trees=60, lr=0.1, depth=3, min_leaf=200)),
                 shuffle=dict(family="lgb", feats=["base"], hp={**LGB_DEF, "max_trees": 300}, shuffle=True))


def round0():
    C = [lgb([]), lgb(["hist30", "hist60"]), lgb(["bp"]), lgb(["s2"]), lgb(["vp"]), lgb(["hx"]), lgb(["time"]),
         lgb(["hist30", "hist60", "bp", "s2", "vp", "hx"]), lgb(OPT_FEATS)]
    ALL = ["map", "hr", "bp", "vp"]
    C += [seq("gru", "1m", 30, ALL), seq("tcn", "1m", 60, ALL), seq("tf", "1m", 60, ALL), seq("gru", "2s", 30, ALL), seq("tcn", "2s", 30, ALL),
          seq("tf", "2s", 30, ALL), seq("tcn", "both", 60, ALL), seq("gru", "both", 30, ALL)]
    return C


def mutate(cfg, rng):
    c = copy.deepcopy(cfg); c.pop("shuffle", None)
    for _ in range(rng.choice([1, 1, 2])):
        if c["family"] == "lgb":
            if rng.random() < 0.4:
                f = rng.choice(OPT_FEATS); fs = set(c["feats"]) - {"base"}; fs ^= {f}; c["feats"] = ["base", *sorted(fs)]
            else:
                k = rng.choice(sorted(LGB_HP)); c["hp"][k] = rng.choice([v for v in LGB_HP[k] if v != c["hp"].get(k)])
        else:
            r = rng.random()
            if r < 0.15: c["family"] = rng.choice([f for f in ("gru", "tcn", "tf") if f != c["family"]])
            elif r < 0.45:
                k = rng.choice(sorted(SEQ_S)); opts = [v for v in SEQ_S[k] if v != c["seq"][k]]; c["seq"][k] = rng.choice(opts)
            else:
                k = rng.choice(sorted(SEQ_HP)); c["hp"][k] = rng.choice([v for v in SEQ_HP[k] if v != c["hp"].get(k)])
    return c


def propose(board, seen, rng):
    """Mutations of the top-2 tree and top-2 sequence configs, a feature crossover of the top-2 tree configs, then dedupe."""
    rows = [b for b in board if b["kind"] == "candidate" and b["family"] != "ens"]
    rank = lambda fam: sorted([b for b in rows if (b["family"] == "lgb") == fam], key=lambda b: (-b["sens"], -b["auroc"]))
    tops_t, tops_s = rank(True)[:2], rank(False)[:2]
    out = []
    if len(tops_t) == 2:
        a, b = [json.loads((RUN / "configs" / f"{x['cid']}.json").read_text()) for x in tops_t]
        out.append(dict(a, feats=["base", *sorted((set(a["feats"]) | set(b["feats"])) - {"base"})]))
    for tops, n in ((tops_t, 10), (tops_s, 6)):
        if not tops: continue
        parents = [json.loads((RUN / "configs" / f"{x['cid']}.json").read_text()) for x in tops]; tries = 0
        while sum(1 for o in out if (o["family"] == "lgb") == (parents[0]["family"] == "lgb")) < n and tries < 500:
            tries += 1; c = mutate(parents[0] if rng.random() < 0.6 or len(parents) == 1 else parents[1], rng)
            if tc.cid_of(c) not in seen and tc.cid_of(c) not in {tc.cid_of(o) for o in out}: out.append(c)
    return [o for o in out if tc.cid_of(o) not in seen]


# ---------------- scoring ----------------
def score_all(cids, inc, S, W, tu, cs, CW, WW, y, person, cache):
    """WW here is the window-to-case map."""
    def get(cid):
        if cid in cache: return cache[cid]
        if cid == "alarm": p = -W["map_last"][tu].astype(np.float64)
        else:
            cfg = json.loads((RUN / "configs" / f"{cid}.json").read_text())
            p = np.mean([np.load(RUN / "preds" / f"{m}.npz")["p"] for m in cfg["members"]], 0) if cfg["family"] == "ens" else np.load(RUN / "preds" / f"{cid}.npz")["p"].astype(np.float64)
        M = tc.event_matrix(cs, p, tc.make_grid(p)); ev = tc.event_stats(M, CW); a, ab = tc.wauc_boot(y, p, CW, WW)
        hi = W["map_last"][tu] >= 75; a75, ab75 = tc.wauc_boot(y[hi], p[hi], CW, WW[hi])
        cache[cid] = dict(p=p, ev=ev, auc=a, aucb=ab, a75=a75, a75b=ab75); return cache[cid]
    out = {}
    I, A = get(inc), get("alarm")
    for cid in cids:
        r = get(cid); ds = r["ev"]["boot_sens"] - I["ev"]["boot_sens"]; da = r["aucb"] - I["aucb"]
        out[cid] = dict(sens=r["ev"]["sens"], sens_ci=tc.ci(r["ev"]["boot_sens"]), fa=r["ev"]["fa"], sens_any=r["ev"]["sens_any"], sens_hi=r["ev"]["sens_hi"],
                        auroc=r["auc"], auroc_ci=tc.ci(r["aucb"]), auroc75=r["a75"], d_auroc75_alarm=r["a75"] - A["a75"], d_auroc75_alarm_ci=tc.ci(r["a75b"] - A["a75b"]),
                        d_sens=r["ev"]["sens"] - I["ev"]["sens"], d_sens_lb1=float(np.nanpercentile(ds, 5)), d_sens_ci=tc.ci(ds),
                        d_auroc=r["auc"] - I["auc"], d_auroc_ci=tc.ci(da))
    return out


def accepts(s):
    a = s["d_sens"] >= 0.01 and s["d_sens_lb1"] > 0 and s["d_auroc"] >= -0.002
    b = s["d_auroc"] >= 0.005 and s["d_auroc_ci"][0] > 0 and s["d_sens"] >= 0
    return bool(a or b), ("a" if a else "") + ("b" if b else "")


def size_of(cid):
    cfg = json.loads((RUN / "configs" / f"{cid}.json").read_text())
    if cfg["family"] == "ens": return sum(size_of(m) for m in cfg["members"])
    m = json.loads((RUN / "meta" / f"{cid}.json").read_text()) if (RUN / "meta" / f"{cid}.json").exists() else {}
    s = m.get("seeds", {}); tot = 0
    for v in s.values(): tot += 12 * v.get("nodes", 0) + 4 * v.get("params", 0)
    return tot


def gpu_hours(array_ids):
    tot = 0.0
    for a in array_ids:
        out = subprocess.run(["sacct", "-j", a, "-X", "-n", "-P", "--format=ElapsedRaw,AllocTRES"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            el, tres = line.split("|")[:2]; g = [int(x.split("=")[1]) for x in tres.split(",") if x.startswith("gres/gpu=")]
            if g and el.isdigit(): tot += int(el) * g[0] / 3600
    return tot


def submit_round(cands, extra_cpu=()):
    rd = RUN / "rounds" / f"r{R}"; rd.mkdir(exist_ok=True)
    cpu = [save_cfg(c) for c in cands if c["family"] in ("lgb", "hgb")] + list(extra_cpu); gpu = [save_cfg(c) for c in cands if c["family"] not in ("lgb", "hgb", "ens")]
    (rd / "tasks_cpu.json").write_text(json.dumps(cpu)); (rd / "tasks_gpu.json").write_text(json.dumps(gpu)); deps = []
    common = [f"--output={RUN}/logs/%x-%A_%a.out", f"--chdir={HERE}"]
    if cpu: deps.append(sbatch([f"--job-name=tc-r{R}-cpu", "--partition=cpu2022-bf24,cpu2021-bf24", "--cpus-per-task=16", "--mem=96G", "--time=10:00:00",
                                f"--array=0-{len(cpu)-1}", *common, f"--wrap=source ~/twincare/venv/bin/activate && python -I train.py {rd}/tasks_cpu.json"]))
    if gpu: deps.append(sbatch([f"--job-name=tc-r{R}-gpu", "--partition=gpu-l40,gpu-a100,gpu-h100", "--gres=gpu:1", "--cpus-per-task=8", "--mem=96G", "--time=10:00:00",
                                f"--array=0-{len(gpu)-1}", *common, f"--wrap=source ~/twincare/venv/bin/activate && python -I train.py {rd}/tasks_gpu.json"]))
    st.setdefault("arrays", {})[str(R)] = deps
    nxt = sbatch([f"--job-name=tc-driver-r{R+1}", "--partition=cpu2022-bf24,cpu2021-bf24", "--cpus-per-task=8", "--mem=64G", "--time=12:00:00",
                  f"--dependency=afterany:{':'.join(deps)}", *common, f"--wrap=source ~/twincare/venv/bin/activate && python -I driver.py {R+1}"])
    log("round", R, "submitted", len(cpu), "cpu", len(gpu), "gpu tasks; arrays", deps, "next driver", nxt)
    return cpu + gpu


def main():
    if st["stopped"]: log("loop already stopped"); return
    board_p = RUN / "leaderboard.json"; board = json.loads(board_p.read_text()) if board_p.exists() else []
    seen = {p.stem for p in (RUN / "configs").glob("*.json")}
    if R == 0:
        if not (RUN / "checks.json").exists() or not json.loads((RUN / "checks.json").read_text())["pass"]: raise SystemExit("leakage checks missing or failed")
        base = {k: save_cfg(v) for k, v in BASELINES.items()}; st["baselines"] = base; st["incumbent"] = base["macgb"]
        submit_round(round0(), extra_cpu=list(base.values())); st["round"] = 0; STATE.write_text(json.dumps(st, indent=1)); return

    # ---- (1) score round R-1 ----
    prev = R - 1; rd = RUN / "rounds" / f"r{prev}"
    cids = [c for f in ("tasks_cpu.json", "tasks_gpu.json") for c in json.loads((rd / f).read_text())]
    missing = [c for c in cids if not (RUN / "preds" / f"{c}.npz").exists()]
    if missing: log("missing predictions (failed or timed out):", missing)
    cids = [c for c in cids if c not in missing]
    S, W = tc.load(("train", "tune")); tu = np.flatnonzero(W["set"] == 1); y = W["y"][tu].astype(np.float64)
    cs = tc.case_struct(S, W, tu); person = {i: int(S["subj"][i]) for i in range(len(S["case"]))}
    CW = tc.boot_weights(cs, person, REPS, BOOT_SEED); WW = tc.case_of_window(cs, len(tu)); cache = {}
    inc = st["incumbent"]; base = st["baselines"]
    cand = [c for c in cids if c not in base.values()]
    # ensembles of the best tree and sequence candidates seen so far (no training needed)
    sc0 = score_all(cand + [r["cid"] for r in board if r["kind"] == "candidate" and r["family"] != "ens"], inc, S, W, tu, cs, CW, WW, y, person, cache)
    fam = lambda c: c.split("-")[0]
    tr_ = sorted([c for c in sc0 if fam(c) == "lgb"], key=lambda c: -sc0[c]["sens"]); sq_ = sorted([c for c in sc0 if fam(c) in ("gru", "tcn", "tf")], key=lambda c: -sc0[c]["sens"])
    ens = []
    if tr_ and sq_:
        for mem in ([tr_[0], sq_[0]], tr_[:1] + sq_[:2], tr_[:2] + sq_[:2], sq_[:3]):
            if len(mem) >= 2 and len(set(mem)) == len(mem):
                e = dict(family="ens", members=sorted(mem)); cid = save_cfg(e)
                if cid not in seen and cid not in ens: ens.append(cid)
    cand += ens
    sc = score_all(cand + list(base.values()) + [inc], inc, S, W, tu, cs, CW, WW, y, person, cache)
    rows = []; best = None
    for cid in cand + list(base.values()):
        if cid not in sc: continue
        s = sc[cid]; ok, why = accepts(s) if cid not in base.values() else (False, "")
        meta = json.loads((RUN / "meta" / f"{cid}.json").read_text()) if (RUN / "meta" / f"{cid}.json").exists() else {}
        cfg = json.loads((RUN / "configs" / f"{cid}.json").read_text())
        row = dict(round=prev, cid=cid, family=cfg["family"], kind="baseline" if cid in base.values() else "candidate", desc=tc.describe(cfg),
                   incumbent_at_scoring=inc, accepted_rule=why, size_bytes=size_of(cid), seed_auc=meta.get("seed_auc"), train_sec=meta.get("sec"),
                   job=meta.get("array"), **{k: (round(v, 5) if isinstance(v, float) else v) for k, v in s.items()})
        rows.append(row)
        if ok and (best is None or (s["d_sens"], s["d_auroc"], -row["size_bytes"]) > (sc[best]["d_sens"], sc[best]["d_auroc"], -size_of(best))): best = cid
    if "shuffle" in base and base["shuffle"] in sc: st["shuffle_auroc"] = sc[base["shuffle"]]["auroc"]
    st["gpu_hours"] = round(gpu_hours([a for r_, arr in st.get("arrays", {}).items() for a in arr]), 2)
    for r_ in rows:
        r_["accepted"] = r_["cid"] == best
    board += rows; board_p.write_text(json.dumps(board, indent=1))
    rec = dict(round=prev, scored=len(rows), incumbent_before=inc, accepted=best, incumbent_sens=sc[inc]["sens"], incumbent_auroc=sc[inc]["auroc"],
               gpu_hours_total=st["gpu_hours"], missing=missing)
    if best: st["incumbent"] = best; st["no_improve"] = 0; rec["new_sens"] = sc[best]["sens"]; rec["new_auroc"] = sc[best]["auroc"]
    elif prev > 0: st["no_improve"] += 1
    st["history"].append(rec); log("round", prev, "scored:", json.dumps(rec))
    # round 0 is the opening batch against the starting incumbent; it counts toward the stopping rule like any other round
    if prev == 0 and not best: st["no_improve"] = 1

    # ---- (3) stopping rule ----
    reason = None
    if st["no_improve"] >= 2: reason = "two rounds in a row without an accepted candidate"
    elif R >= MAX_ROUNDS: reason = f"{MAX_ROUNDS} rounds done"
    elif st["gpu_hours"] >= GPU_CAP: reason = "GPU budget used"
    if reason:
        st["stopped"] = True; st["stop_reason"] = reason; log("STOP:", reason, "final incumbent", st["incumbent"])
        fcfg = json.loads((RUN / "configs" / f"{st['incumbent']}.json").read_text())
        leaves = fcfg["members"] if fcfg["family"] == "ens" else [st["incumbent"]]
        needs_gpu = any(m.split("-")[0] in ("gru", "tcn", "tf") for m in leaves)
        part = ["--partition=gpu-l40,gpu-a100,gpu-h100", "--gres=gpu:1"] if needs_gpu else ["--partition=cpu2022-bf24,cpu2021-bf24"]
        common = [f"--output={RUN}/logs/%x-%j.out", f"--chdir={HERE}", "--cpus-per-task=16", "--mem=128G", "--time=16:00:00"]
        j1 = sbatch(["--job-name=tc-final-shift", *part, *common, f"--wrap=source ~/twincare/venv/bin/activate && python -I shift.py {st['incumbent']}"])
        j2 = sbatch(["--job-name=tc-final", *part, *common, f"--dependency=afterok:{j1}", f"--wrap=source ~/twincare/venv/bin/activate && TC_FINAL=1 python -I final.py"])
        j3 = sbatch(["--job-name=tc-figs", "--partition=cpu2022-bf24,cpu2021-bf24", f"--output={RUN}/logs/%x-%j.out", f"--chdir={HERE}", "--cpus-per-task=4", "--mem=32G",
                     "--time=02:00:00", f"--dependency=afterok:{j2}", "--wrap=source ~/twincare/venv/bin/activate && python -I figs.py && python -I esp32.py"])
        log("final jobs", j1, j2, j3); STATE.write_text(json.dumps(st, indent=1)); return

    # ---- (4, 5) propose and submit ----
    rng = random.Random(1000 + R); new = propose(board, seen | set(ens), rng)
    if not new: st["stopped"] = True; st["stop_reason"] = "search space exhausted"; STATE.write_text(json.dumps(st, indent=1)); log("no new candidates"); return
    submit_round(new); st["round"] = R; STATE.write_text(json.dumps(st, indent=1))


def run_pending():
    for args in PENDING:
        wrap = [a for a in args if a.startswith("--wrap=")][0][7:]; arr = [a for a in args if a.startswith("--array=")]
        ids = range(int(arr[0].split("=")[1].split("-")[1]) + 1) if arr else [None]
        for i in ids:
            env = dict(os.environ, **({"SLURM_ARRAY_TASK_ID": str(i)} if i is not None else {}))
            r = subprocess.run(["bash", "-c", wrap], cwd=HERE, env=env)
            log("inline job", wrap[-60:], i, "exit", r.returncode)


if __name__ == "__main__":
    main()
    if os.environ.get("TC_NOSUBMIT") == "1": run_pending()
