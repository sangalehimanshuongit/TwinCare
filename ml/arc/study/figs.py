"""Figures for REPORT.md (vector PDF + 300 dpi PNG, 6.5 in wide, 8 pt sans). Runs on ARC after final.py.
Usage: python -I figs.py"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, tc
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"], "font.size": 8, "axes.titlesize": 8,
                     "axes.labelsize": 8, "legend.fontsize": 7, "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "svg.fonttype": "none"})
OUT = tc.RUN / "figs"; OUT.mkdir(exist_ok=True)
F = json.loads((tc.RUN / "final" / "final.json").read_text()); L = F["locked_test"]["models"]
board = json.loads((tc.RUN / "leaderboard.json").read_text()); st = json.loads((tc.RUN / "state.json").read_text())
STY = {"final_cal": ("Final model (study winner)", "#0B6E99", "-"), "mac_gb_small": ("Mac gradient boosting (start)", "#C4661F", "--"),
       "current_map_gb": ("Current-MAP model", "#7A7A7A", "-."), "map_alarm": ("MAP alarm", "#222222", ":")}


def save(fig, name):
    fig.savefig(OUT / f"{name}.pdf"); fig.savefig(OUT / f"{name}.png", dpi=300); plt.close(fig)


# Figure 1: locked-test trade-off and AUROC by stratum
fig, ax = plt.subplots(1, 2, figsize=(6.5, 2.7), gridspec_kw=dict(width_ratios=[1.25, 1]))
for k, (lab, col, ls) in STY.items():
    c = L[k]["curve"]; fa, se = np.array(c["fa"]), np.array(c["sens"]); o = np.argsort(fa)
    ax[0].plot(fa[o], 100 * se[o], ls=ls, color=col, lw=1.3, label=lab)
    t = L[k]["at_tune_threshold"]; ax[0].plot(t["fa_per_h"], 100 * t["sens"], "o", color=col, ms=3.5)
ax[0].plot(1, 80, "*", color="#B00020", ms=9, zorder=5); ax[0].annotate("DI-03b target", (1, 80), (1.15, 84), fontsize=7, color="#B00020")
ax[0].set_xlim(0, 4); ax[0].set_ylim(0, 100); ax[0].set_xlabel("False alerts per hour (locked test)"); ax[0].set_ylabel("Drops warned ≥10 min ahead (%)")
ax[0].legend(loc="lower right", frameon=False); ax[0].set_title("a  Warning rate against false alerts", loc="left")
ks = list(STY); x = np.arange(2); w = 0.2; HATCH = {"final_cal": "", "mac_gb_small": "////", "current_map_gb": "....", "map_alarm": "xxxx"}
for i, k in enumerate(ks):
    v = [L[k]["auroc"], L[k]["auroc_map_ge75"]]; lo = [L[k]["auroc_ci"][0], L[k]["auroc_map_ge75_ci"][0]]; hi = [L[k]["auroc_ci"][1], L[k]["auroc_map_ge75_ci"][1]]
    ax[1].bar(x + (i - 1.5) * w, v, w, color=STY[k][1], yerr=[np.subtract(v, lo), np.subtract(hi, v)], capsize=1.5, error_kw=dict(lw=0.7), label=STY[k][0],
               hatch=HATCH[k], edgecolor="white", lw=0)
ax[1].set_xticks(x, ["All windows", "Windows starting\nat MAP ≥ 75"]); ax[1].set_ylim(0.5, 0.95); ax[1].set_ylabel("AUROC (95 % CI)")
ax[1].set_title("b  Ranking skill, locked test", loc="left"); ax[1].legend(frameon=False, fontsize=6, loc="upper center", ncol=2, columnspacing=0.8, handlelength=1.5)
ax[1].set_ylim(0.5, 1.12); ax[1].set_yticks(np.arange(0.5, 1.01, 0.1))
fig.tight_layout(); save(fig, "arc_locked_test")

# Figure 2: the loop, round by round (tune set)
fig, ax = plt.subplots(1, 2, figsize=(6.5, 2.5))
famc = {"lgb": "#0B6E99", "gru": "#C4661F", "tcn": "#6B8E23", "tf": "#8E44AD", "ens": "#B00020", "hgb": "#7A7A7A"}
cand = [b for b in board if b["kind"] == "candidate"]
for j, (key, lab) in enumerate((("sens", "Tune sensitivity at 1 FA/h (%)"), ("auroc", "Tune AUROC"))):
    for f, col in famc.items():
        pts = [(b["round"] + np.random.default_rng(hash(b["cid"]) % 2**32).uniform(-.18, .18), b[key]) for b in cand if b["family"] == f]
        if pts: ax[j].scatter(*zip(*pts), s=7, color=col, alpha=.75, lw=0, label={"lgb": "LightGBM", "gru": "GRU", "tcn": "TCN", "tf": "Transformer", "ens": "Ensemble", "hgb": "HGB"}[f])
    inc = [(h["round"], h.get("new_" + ("sens" if key == "sens" else "auroc"), h["incumbent_" + ("sens" if key == "sens" else "auroc")])) for h in st["history"]]
    ax[j].step([r for r, _ in inc], [v for _, v in inc], where="post", color="k", lw=1.1, label="Incumbent after round")
    if key == "sens": ax[j].yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{100*v:.0f}"))
    ax[j].set_xlabel("Round"); ax[j].set_ylabel(lab); ax[j].set_xticks(range(len(st["history"])))
ax[0].legend(frameon=False, ncol=2, loc="lower right", fontsize=6); ax[0].set_title("a  Primary endpoint", loc="left"); ax[1].set_title("b  AUROC", loc="left")
fig.tight_layout(); save(fig, "arc_rounds")

# Figure 3: calibration on the locked test
fig, ax = plt.subplots(1, 1, figsize=(3.2, 2.8))
for k in ("final_cal", "mac_gb_small"):
    rel = L[k]["calibration"]["reliability"]; ax.plot([r[0] for r in rel], [r[1] for r in rel], marker="o", ms=3, ls=STY[k][2], color=STY[k][1], label=STY[k][0])
m = max(max(r[0], r[1]) for r in L["final_cal"]["calibration"]["reliability"]) * 1.05; ax.plot([0, m], [0, m], color="#999", lw=0.7)
c = L["final_cal"]["calibration"]; ax.text(0.03, 0.97, f"Final: slope {c['slope']:.2f}, ECE {c['ece']:.3f}", transform=ax.transAxes, va="top", fontsize=7)
ax.set_xlabel("Mean predicted risk (per tenth of windows)"); ax.set_ylabel("Observed drop rate"); ax.legend(frameon=False, loc="lower right"); fig.tight_layout(); save(fig, "arc_calibration")
print("figures:", sorted(p.name for p in OUT.iterdir()))
