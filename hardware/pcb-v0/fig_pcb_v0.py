"""Figure: top view of the TwinCare cut circuit v0 board, drawn from the board file itself.

Reads twincare_cut_v0.kicad_pcb (made by gen_pcb.py) and draws
the outline, pads, part outlines, tracks of both layers and vias at true scale. The dose path (DOSE_PWM, the link
between the two AND gates, DOSE_OUT) is the accent. Nothing is drawn that the board file does not hold; labels
name parts that are in it. House style: fig/tcstyle.py. 6.5 x 2.6 in, vector PDF and 300 dpi PNG.
Run: ../interim-report-v2/.venv/bin/python fig_pcb_v0.py [output_base]
     default output: pcb_v0_top.pdf and .png beside the board file.
"""
import os, sys, math
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("TWINCARE_ROOT", ".")
sys.path.insert(0, os.path.join(ROOT, "interim-report-v2", "final", "fig"))
import tcstyle as tc
from tcstyle import INK, MUTED, MID, HAIR, SOFT, ACC
from matplotlib.patches import Rectangle, Circle
import matplotlib.pyplot as plt

PCB = os.path.join(ROOT, "pcb-v0", "twincare_cut_v0.kicad_pcb")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "pcb-v0", "pcb_v0_top")
DOSE = {"DOSE_PWM", "GATE_LINK", "DOSE_OUT"}


# ------------------------------------------------------------------ read the board
def tokenize(s):
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in "()":
            yield c; i += 1
        elif c.isspace():
            i += 1
        elif c == '"':
            j = i + 1
            while s[j] != '"':
                j += 1
            yield ("s", s[i + 1:j]); i = j + 1
        else:
            j = i
            while j < n and not s[j].isspace() and s[j] not in "()":
                j += 1
            yield s[i:j]; i = j


def parse(s):
    st = [[]]
    for t in tokenize(s):
        if t == "(":
            st.append([])
        elif t == ")":
            x = st.pop(); st[-1].append(x)
        else:
            st[-1].append(t[1] if isinstance(t, tuple) else t)
    return st[0][0]


K = lambda n, k: [c for c in n if isinstance(c, list) and c and c[0] == k]
O = lambda n, k: (K(n, k) or [None])[0]
root = parse(open(PCB).read())
nets = {int(n[1]): n[2] for n in K(root, "net")}
e = O(root, "gr_rect")
X0, Y0 = float(O(e, "start")[1]), float(O(e, "start")[2])
X1, Y1 = float(O(e, "end")[1]), float(O(e, "end")[2])
BW, BH = X1 - X0, Y1 - Y0

fps = {}
for fp in K(root, "footprint"):
    at = O(fp, "at"); fx, fy = float(at[1]), float(at[2])
    ref = next(p[2] for p in K(fp, "property") if p[1] == "Reference")
    pads, lines, circles = [], [], []
    for pd in K(fp, "pad"):
        pa, sz = O(pd, "at"), O(pd, "size"); nn = O(pd, "net")
        pads.append(dict(x=fx + float(pa[1]), y=fy + float(pa[2]), sx=float(sz[1]), sy=float(sz[2]),
                         shape=pd[3], kind=pd[2], net=nn[2] if nn else None))
    for ln in K(fp, "fp_line"):
        if O(ln, "layer")[1] == "F.SilkS":
            a, b = O(ln, "start"), O(ln, "end")
            lines.append(((fx + float(a[1]), fy + float(a[2])), (fx + float(b[1]), fy + float(b[2]))))
    for cr in K(fp, "fp_circle"):
        c, ed = O(cr, "center"), O(cr, "end")
        circles.append((fx + float(c[1]), fy + float(c[2]), math.hypot(float(ed[1]) - float(c[1]), float(ed[2]) - float(c[2]))))
    fps[ref] = dict(x=fx, y=fy, pads=pads, lines=lines, circles=circles)
segs = [((float(O(s, "start")[1]), float(O(s, "start")[2])), (float(O(s, "end")[1]), float(O(s, "end")[2])),
         float(O(s, "width")[1]), O(s, "layer")[1], nets[int(O(s, "net")[1])]) for s in K(root, "segment")]
vias = [(float(O(v, "at")[1]), float(O(v, "at")[2]), float(O(v, "size")[1])) for v in K(root, "via")]
fab = [r for r in K(root, "gr_rect") if O(r, "layer")[1] == "F.Fab"][0]
FAB = (float(O(fab, "start")[1]), float(O(fab, "start")[2]), float(O(fab, "end")[1]), float(O(fab, "end")[2]))

# ------------------------------------------------------------------ figure frame
# The board is drawn turned a quarter turn clockwise: its bottom edge (lights, switch, test points) is on the
# left, so each of those parts gets its own label, and the ESP32-S3 sockets are on the right.
W, Hh = 6.5, 2.6
fig, ax = tc.canvas(W, Hh)
S = 2.46 / BW                      # inches per mm: true proportions
BX, BY = 1.86, 0.07                # lower-left corner of the drawn board (in)
PT = 72 * S                        # points per mm, for true-scale line widths
DW, DH = BH * S, BW * S            # drawn width and height (in)


def P(x, y):
    return BX + (Y1 - y) * S, BY + (X1 - x) * S


def box(xa, ya, xb, yb):
    (u0, v0), (u1, v1) = P(xa, ya), P(xb, yb)
    return (min(u0, u1), min(v0, v1)), abs(u1 - u0), abs(v1 - v0)


def part_xy(ref):
    p = fps[ref]["pads"]
    xs = [q["x"] for q in p]; ys = [q["y"] for q in p]
    return P((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)


# board and the plug-in area of the ESP32-S3 board
xy, w, h = box(X0, Y0, X1, Y1)
ax.add_patch(Rectangle(xy, w, h, fc="white", ec=INK, lw=tc.LW, zorder=1))
xy, w, h = box(*FAB)
ax.add_patch(Rectangle(xy, w, h, fc=SOFT, ec=MID, lw=tc.LW_THIN, ls=(0, (3, 2)), zorder=1.2))
tc.text(ax, xy[0] + w / 2, xy[1] + h * 0.42, "ESP32-S3\nboard (U1)\nplugs in here", size=tc.FS_SMALL,
        color=MUTED, ha="center", va="center", z=3)

# tracks: bottom layer light, top layer darker, dose path in the accent (bottom-layer part dashed)
for layer, col, z in (("B.Cu", HAIR, 2), ("F.Cu", MID, 3)):
    for a, b, w_, L, net in segs:
        if L != layer or net in DOSE:
            continue
        (xa, ya), (xb, yb) = P(*a), P(*b)
        ax.plot([xa, xb], [ya, yb], color=col, lw=w_ * PT, solid_capstyle="round", zorder=z)
for a, b, w_, L, net in segs:
    if net in DOSE:
        (xa, ya), (xb, yb) = P(*a), P(*b)
        ax.plot([xa, xb], [ya, yb], color=ACC, lw=max(w_ * PT, tc.LW_BOLD), solid_capstyle="round", zorder=4,
                ls="-" if L == "F.Cu" else (0, (2.2, 1.2)))
for x, y, d in vias:
    ax.add_patch(Circle(P(x, y), d / 2 * S, fc=INK, ec="none", zorder=5))

# part outlines and pads
for ref, f in fps.items():
    for a, b in f["lines"]:
        (xa, ya), (xb, yb) = P(*a), P(*b)
        ax.plot([xa, xb], [ya, yb], color=INK, lw=0.45, zorder=6)
    for cx, cy, r in f["circles"]:
        ax.add_patch(Circle(P(cx, cy), r * S, fc="none", ec=INK, lw=0.45, zorder=6))
    for q in f["pads"]:
        ec = ACC if q["net"] in DOSE else INK
        if q["kind"] == "np_thru_hole":
            ax.add_patch(Circle(P(q["x"], q["y"]), q["sx"] / 2 * S, fc=SOFT, ec=INK, lw=0.45, zorder=6))
        elif q["shape"] == "circle":
            ax.add_patch(Circle(P(q["x"], q["y"]), q["sx"] / 2 * S, fc="white", ec=ec, lw=0.5, zorder=7))
        else:
            cx, cy = P(q["x"], q["y"])
            ax.add_patch(Rectangle((cx - q["sy"] / 2 * S, cy - q["sx"] / 2 * S), q["sy"] * S, q["sx"] * S,
                                   fc="white", ec=ec, lw=0.5, zorder=7))

# names on the two logic chips, inside their outlines
for ref, s_ in (("U3", "U3 latch"), ("U4", "U4 gates")):
    x, y = part_xy(ref)
    ax.text(x, y, s_, fontsize=tc.FS_SMALL, color=INK, ha="center", va="center", zorder=9, fontweight="bold",
            rotation=90, bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.5))


# ------------------------------------------------------------------ callouts
def callout(ref_xy, lx, ly, s_, side, color=INK, weight="normal"):
    """Label at (lx, ly) with a thin leader to the part."""
    px, py = ref_xy
    ha = "right" if side == "L" else "left"
    tc.text(ax, lx, ly, s_, size=tc.FS_SMALL, color=color, ha=ha, va="center", weight=weight)
    ex = lx + (0.05 if side == "L" else -0.05)
    ax.plot([ex, px], [ly, py], color=MUTED, lw=tc.LW_THIN, zorder=10)
    ax.add_patch(Circle((px, py), 0.014, fc=MUTED, ec="none", zorder=10))


LX, RX = BX - 0.12, BX + DW + 0.12
pin = lambda ref, k: P(fps[ref]["pads"][k]["x"], fps[ref]["pads"][k]["y"])
# left: the parts along the board's front edge, in their order on the board
left = [("D2", "D2 red: cut tripped", INK, "normal"), ("TP2", "TP2: WDI", INK, "normal"),
        ("TP3", "TP3: WDO_N", INK, "normal"), ("TP4", "TP4: latch output", INK, "normal"),
        ("D1", "D1 amber: dose passes", INK, "normal"), ("TP1", "TP1: dose signal out", ACC, "bold"),
        ("S1", "S1 override: closed cuts the dose", INK, "normal"), ("TP5", "TP5: ground for the probe", INK, "normal"),
        ("SW1", "SW1 arm: a person re-arms after a cut", INK, "normal")]
LABEL_Y = {"TP5": 0.49, "SW1": 0.335}      # TP5 and SW1 sit close together: spread their labels
for ref, s_, col, wt in left:
    x, y = part_xy(ref)
    callout((x, y), LX, LABEL_Y.get(ref, y), s_, "L", color=col, weight=wt)
xy_c1 = [P(q["x"], q["y"]) for r in ("C1A", "C1B", "C1C") for q in fps[r]["pads"]]
c1 = (sum(c[0] for c in xy_c1) / 6, sum(c[1] for c in xy_c1) / 6)
callout(c1, LX, 2.53, "C1 (three capacitors): 65 ms wait", "L")
# right: the ESP32-S3 side and the chips near the top
callout(pin("J2", 0), RX, 2.47, "3V3 from the ESP32-S3 board", "R")
callout(pin("J2", 2), RX, 2.27, "Dose signal in (GPIO4)", "R", color=ACC, weight="bold")
callout(part_xy("U2"), RX, 2.07, "U2 watchdog (MAX6746)", "R")
callout(part_xy("H2"), RX, 0.12, "M3 mounting hole (four)", "R")

# ------------------------------------------------------------------ key and scale
kx, ky = RX + 0.02, 1.72
items = [("acc", "Dose path: in, two gates, out"), ("accB", "Dose path, bottom layer"), ("F", "Track, top layer"),
         ("B", "Track, bottom layer")]
for k, (kind, s_) in enumerate(items):
    y = ky - 0.16 * k
    col = {"acc": ACC, "accB": ACC, "F": MID, "B": HAIR}[kind]
    ax.plot([kx, kx + 0.22], [y, y], color=col, lw=1.6 if kind in ("F", "B") else tc.LW_BOLD + 0.3, solid_capstyle="butt",
            ls=(0, (2.2, 1.2)) if kind == "accB" else "-")
    tc.text(ax, kx + 0.29, y, s_, size=tc.FS_SMALL, color=INK, va="center")
tc.text(ax, kx, ky - 0.68, "%.0f x %.0f mm, two copper layers" % (BW, BH), size=tc.FS_SMALL, color=MUTED, va="center")
y = ky - 0.88
ax.plot([kx, kx + 10 * S], [y, y], color=INK, lw=tc.LW)
for xx in (kx, kx + 10 * S):
    ax.plot([xx, xx], [y - 0.025, y + 0.025], color=INK, lw=tc.LW)
tc.text(ax, kx + 10 * S + 0.06, y, "10 mm", size=tc.FS_SMALL, color=MUTED, va="center")

META = {"Creator": None, "Producer": None, "CreationDate": None}
fig.savefig(OUT + ".pdf", metadata=META)
fig.savefig(OUT + ".png", dpi=300, metadata={"Software": None})
print("wrote", OUT + ".pdf", "and .png")
