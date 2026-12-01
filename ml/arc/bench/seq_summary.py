"""Summarise the GRU / CNN sweep (seq.py outputs). Picks one configuration per (H, architecture) by mean tune AUROC over
the 5 seeds (tune set only), then reports its test and A6-test results as mean and range over seeds.
Usage: python -I seq_summary.py out/seq > out/seq_summary.json"""
import glob, json, sys, collections
import numpy as np

runs = [json.load(open(f)) for f in sorted(glob.glob(f"{sys.argv[1] if len(sys.argv) > 1 else 'out/seq'}/seq_*.json"))]
G = collections.defaultdict(list)
for r in runs: G[(r["H"], r["arch"], r["hidden"], r["lr"])].append(r)
best = {}
for (H, a, h, lr), rs in G.items():
    m = np.mean([r["tune_auroc"] for r in rs])
    if (H, a) not in best or m > best[(H, a)][0]: best[(H, a)] = (m, h, lr, rs)
out = {}
for (H, a), (m, h, lr, rs) in sorted(best.items()):
    f = lambda ts, key: [r[ts][key] if key in r[ts] else r[ts]["alarm_at_tune_threshold"][key] for r in rs]
    out[f"H{H}_{a}"] = dict(hidden=h, lr=lr, seeds=len(rs), tune_auroc_mean=m, params=rs[0]["params"],
                           **{f"{ts}_{k}": [float(np.mean(f(ts, k))), float(np.min(f(ts, k))), float(np.max(f(ts, k)))]
                              for ts in ("test", "a6test") for k in ("auroc", "auprc", "auroc_map_ge_75", "sensitivity", "false_per_h", "median_lead_min")})
print(json.dumps(dict(runs=len(runs), configs=len(G), selected=out), indent=1))
