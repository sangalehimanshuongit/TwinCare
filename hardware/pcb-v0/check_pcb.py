"""Independent checks of twincare_cut_v0.kicad_pcb (no KiCad DRC is available on this machine).

Reads only the board file and netlist.csv, not the generator. Writes check_report.txt.
Checks: S-expression parses; board nets match netlist.csv pad for pad; every net is one connected copper
group (pads, tracks, vias); clearance between copper of different nets on the same layer >= 0.20 mm;
no track over a pad of another net; track widths (signal >= 0.25 mm, power >= 0.40 mm); copper and parts
inside the board edge; hole spacing; silkscreen over pads (approximate). The GND zone is unfilled in the
file, so it is not checked here.
Run: ../interim-report-v2/.venv/bin/python check_pcb.py
"""
import csv, math, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "twincare_cut_v0.kicad_pcb")
CLR, W_SIG, W_PWR, EDGE_MIN = 0.20, 0.25, 0.40, 0.30
POWER = {"GND", "3V3"}
EPS = 1e-6
out = []
results = []


def rec(name, ok, detail):
    results.append((name, ok))
    out.append("[%s] %s: %s" % ("PASS" if ok else "FAIL", name, detail))


# ------------------------------------------------------------------ 1. parse
text = open(PCB).read()
depth, mind, instr = 0, 0, False
for ch_i, ch in enumerate(text):
    if ch == '"' and text[ch_i - 1] != "\\":
        instr = not instr
    elif not instr:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            mind = min(mind, depth)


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
            while s[j] != '"' or s[j - 1] == "\\":
                j += 1
            yield ("str", s[i + 1:j]); i = j + 1
        else:
            j = i
            while j < n and not s[j].isspace() and s[j] not in "()":
                j += 1
            yield s[i:j]; i = j


def parse(tokens):
    stack = [[]]
    for t in tokens:
        if t == "(":
            stack.append([])
        elif t == ")":
            x = stack.pop(); stack[-1].append(x)
        else:
            stack[-1].append(t[1] if isinstance(t, tuple) else t)
    return stack[0]


try:
    tree = parse(tokenize(text))
    parsed = len(tree) == 1 and tree[0][0] == "kicad_pcb"
except Exception as e:  # noqa
    parsed, tree = False, None
rec("S-expression parses", depth == 0 and mind >= 0 and parsed,
    "brackets balanced (final depth %d, min depth %d), one top-level kicad_pcb list: %s" % (depth, mind, parsed))
if not parsed:
    open(os.path.join(HERE, "check_report.txt"), "w").write("\n".join(out) + "\n"); sys.exit(1)
root = tree[0]


def kids(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def one(node, key):
    k = kids(node, key)
    return k[0] if k else None


nets = {int(n[1]): n[2] for n in kids(root, "net")}
edge = one(root, "gr_rect")
(x0, y0), (x1, y1) = [tuple(map(float, one(edge, k)[1:3])) for k in ("start", "end")]
BX0, BY0, BX1, BY1 = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)

# ------------------------------------------------------------------ collect copper items
items = []   # dict kind, net, layers, core (type, data), r, ref
pads = []
fp_gfx = []  # (ref, x0, y0, x1, y1) silk bounding boxes, and silk lines
silk_lines = []
silk_texts = []
for fp in kids(root, "footprint"):
    at = one(fp, "at"); fx, fy = float(at[1]), float(at[2])
    rot = float(at[3]) if len(at) > 3 else 0.0
    assert rot == 0.0, "rotated footprints not handled"
    ref = next(p[2] for p in kids(fp, "property") if p[1] == "Reference")
    refprop = next(p for p in kids(fp, "property") if p[1] == "Reference")
    if not any(c == "hide" or (isinstance(c, list) and c[:2] == ["hide", "yes"]) for c in refprop):
        a = one(refprop, "at")
        silk_texts.append((ref, fx + float(a[1]), fy + float(a[2]), 1.0))
    xs, ys = [], []
    for ln in kids(fp, "fp_line"):
        if one(ln, "layer")[1] == "F.SilkS":
            s = one(ln, "start"); e = one(ln, "end")
            p0 = (fx + float(s[1]), fy + float(s[2])); p1 = (fx + float(e[1]), fy + float(e[2]))
            silk_lines.append((ref, p0, p1)); xs += [p0[0], p1[0]]; ys += [p0[1], p1[1]]
    for cr in kids(fp, "fp_circle"):
        c = one(cr, "center"); e = one(cr, "end")
        cx, cy = fx + float(c[1]), fy + float(c[2]); r = math.hypot(float(e[1]) - float(c[1]), float(e[2]) - float(c[2]))
        xs += [cx - r, cx + r]; ys += [cy - r, cy + r]
        silk_lines.append((ref, ("circle", cx, cy, r), None))
    for pd in kids(fp, "pad"):
        num, ptype, shape = pd[1], pd[2], pd[3]
        pa = one(pd, "at"); sz = one(pd, "size")
        px, py = fx + float(pa[1]), fy + float(pa[2]); sx, sy = float(sz[1]), float(sz[2])
        dr = one(pd, "drill"); drill = float(dr[1]) if dr else 0.0
        nn = one(pd, "net"); net = nn[2] if nn else None
        layers = {"F", "B"} if ptype in ("thru_hole", "np_thru_hole") else {"F"}
        if shape == "circle":
            core, r = ("pt", (px, py)), sx / 2
        else:
            core, r = ("box", (px - sx / 2, py - sy / 2, px + sx / 2, py + sy / 2)), 0.0
        it = dict(kind="pad" if ptype != "np_thru_hole" else "hole", net=net, layers=layers, core=core, r=r,
                  ref=ref, num=num, xy=(px, py), drill=drill, size=(sx, sy))
        items.append(it); pads.append(it)
        xs += [px - sx / 2, px + sx / 2]; ys += [py - sy / 2, py + sy / 2]
    fp_gfx.append((ref, min(xs), min(ys), max(xs), max(ys)))
for gt in kids(root, "gr_text"):
    a = one(gt, "at"); size = float(one(one(one(gt, "effects"), "font"), "size")[1])
    silk_texts.append((gt[1], float(a[1]), float(a[2]), size))
for sg in kids(root, "segment"):
    s = one(sg, "start"); e = one(sg, "end")
    a = (float(s[1]), float(s[2])); b = (float(e[1]), float(e[2]))
    items.append(dict(kind="track", net=nets[int(one(sg, "net")[1])], layers={one(sg, "layer")[1][0]},
                      core=("seg", (a, b)), r=float(one(sg, "width")[1]) / 2, ref=None, num=None))
for v in kids(root, "via"):
    a = one(v, "at")
    items.append(dict(kind="via", net=nets[int(one(v, "net")[1])], layers={"F", "B"},
                      core=("pt", (float(a[1]), float(a[2]))), r=float(one(v, "size")[1]) / 2, ref=None, num=None,
                      drill=float(one(v, "drill")[1]), xy=(float(a[1]), float(a[2]))))


# ------------------------------------------------------------------ geometry
def d_pt_seg(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]; L2 = vx * vx + vy * vy
    t = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return math.hypot(p[0] - a[0] - t * vx, p[1] - a[1] - t * vy)


def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def seg_intersect(a, b, c, d):
    d1, d2, d3, d4 = cross(c, d, a), cross(c, d, b), cross(a, b, c), cross(a, b, d)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


def d_seg_seg(a, b, c, d):
    if seg_intersect(a, b, c, d):
        return 0.0
    return min(d_pt_seg(a, c, d), d_pt_seg(b, c, d), d_pt_seg(c, a, b), d_pt_seg(d, a, b))


def d_pt_box(p, bx):
    dx = max(bx[0] - p[0], 0, p[0] - bx[2]); dy = max(bx[1] - p[1], 0, p[1] - bx[3])
    return math.hypot(dx, dy)


def box_edges(bx):
    c = [(bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3])]
    return [(c[i], c[(i + 1) % 4]) for i in range(4)]


def d_seg_box(a, b, bx):
    if d_pt_box(a, bx) == 0 or d_pt_box(b, bx) == 0:
        return 0.0
    return min(d_seg_seg(a, b, e0, e1) for e0, e1 in box_edges(bx))


def core_dist(c1, c2):
    t1, g1 = c1; t2, g2 = c2
    if t1 > t2:
        t1, g1, t2, g2 = t2, g2, t1, g1
    if (t1, t2) == ("pt", "pt"):
        return math.dist(g1, g2)
    if (t1, t2) == ("pt", "seg"):
        return d_pt_seg(g1, *g2)
    if (t1, t2) == ("seg", "seg"):
        return d_seg_seg(*g1, *g2)
    if (t1, t2) == ("box", "pt"):
        return d_pt_box(g2, g1)
    if (t1, t2) == ("box", "seg"):
        return d_seg_box(*g2, g1)
    if (t1, t2) == ("box", "box"):
        dx = max(g2[0] - g1[2], g1[0] - g2[2], 0); dy = max(g2[1] - g1[3], g1[1] - g2[3], 0)
        return math.hypot(dx, dy)
    raise ValueError((t1, t2))


def bbox(it):
    t, g = it["core"]; r = it["r"]
    if t == "pt":
        return (g[0] - r, g[1] - r, g[0] + r, g[1] + r)
    if t == "seg":
        (a, b) = g
        return (min(a[0], b[0]) - r, min(a[1], b[1]) - r, max(a[0], b[0]) + r, max(a[1], b[1]) + r)
    return g


def gap(i1, i2):
    return core_dist(i1["core"], i2["core"]) - i1["r"] - i2["r"]


copper = [it for it in items if it["kind"] != "hole"]
BB = [bbox(it) for it in copper]

# ------------------------------------------------------------------ 2. netlist match
expected = {}
with open(os.path.join(HERE, "netlist.csv")) as fh:
    for row in csv.DictReader(fh):
        expected[(row["ref"], row["pin"])] = row["net"]
board = {(p["ref"], p["num"]): p["net"] for p in pads if p["kind"] == "pad" and p["net"]}
miss = [k for k in expected if board.get(k) != expected[k]]
extra = [k for k in board if k not in expected]
rec("Board pad nets match netlist.csv", not miss and not extra,
    "%d netlist entries, %d netted pads on board, %d mismatched, %d extra" % (len(expected), len(board), len(miss), len(extra)))

# ------------------------------------------------------------------ 3. connectivity
parent = list(range(len(copper)))
def find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]; a = parent[a]
    return a
touch_pairs = 0
for i in range(len(copper)):
    for j in range(i + 1, len(copper)):
        a, b = copper[i], copper[j]
        if a["net"] is None or a["net"] != b["net"] or not (a["layers"] & b["layers"]):
            continue
        A, B = BB[i], BB[j]
        if A[0] > B[2] + EPS or B[0] > A[2] + EPS or A[1] > B[3] + EPS or B[1] > A[3] + EPS:
            continue
        if gap(a, b) <= 1e-4:
            parent[find(i)] = find(j); touch_pairs += 1
by_net = defaultdict(set)
pad_count = defaultdict(int)
for i, it in enumerate(copper):
    if it["kind"] == "pad" and it["net"]:
        by_net[it["net"]].add(find(i)); pad_count[it["net"]] += 1
broken = {n: len(c) for n, c in by_net.items() if len(c) != 1}
lines = ", ".join("%s %d pads" % (n, pad_count[n]) for n in sorted(by_net))
rec("Every net fully connected by copper", not broken,
    "%d nets, %d pads, %d touching same-net pairs; nets split in more than one group: %s. Per net: %s"
    % (len(by_net), sum(pad_count.values()), touch_pairs, broken or "none", lines))
# dangling copper: tracks or vias whose group holds no pad
pad_groups = {find(i) for i, it in enumerate(copper) if it["kind"] == "pad"}
dangling = [it for i, it in enumerate(copper) if it["kind"] in ("track", "via") and find(i) not in pad_groups]
rec("No dangling tracks or vias", not dangling, "%d track or via items outside any pad group" % len(dangling))

# ------------------------------------------------------------------ 4. clearance
viol, viol_pad, pairs, minc, minpair = [], [], 0, 9.0, None
for i in range(len(copper)):
    for j in range(i + 1, len(copper)):
        a, b = copper[i], copper[j]
        if (a["net"] == b["net"] and a["net"] is not None) or not (a["layers"] & b["layers"]):
            continue
        if a["kind"] == "pad" and b["kind"] == "pad" and a["ref"] == b["ref"] and a["net"] is None and b["net"] is None:
            pass
        A, B = BB[i], BB[j]
        if A[0] > B[2] + 1 or B[0] > A[2] + 1 or A[1] > B[3] + 1 or B[1] > A[3] + 1:
            continue
        pairs += 1
        g = gap(a, b)
        if g < minc:
            minc, minpair = g, (a, b)
        if g < CLR - 1e-4:
            viol.append((g, a, b))
        if g < 0 and {"track", "pad"} == {a["kind"], b["kind"]}:
            viol_pad.append((g, a, b))
def name(it):
    return "%s %s.%s" % (it["kind"], it["ref"], it["num"]) if it["ref"] else "%s %s" % (it["kind"], it["net"])
rec("Clearance >= 0.20 mm between different nets (same layer)", not viol,
    "%d nearby pairs measured, %d below 0.20 mm, smallest %.3f mm (%s [%s] to %s [%s])"
    % (pairs, len(viol), minc, name(minpair[0]), minpair[0]["net"], name(minpair[1]), minpair[1]["net"]))
for g, a, b in sorted(viol, key=lambda v: v[0])[:15]:
    out.append("      %.3f mm  %s [%s]  vs  %s [%s]" % (g, name(a), a["net"], name(b), b["net"]))
rec("No track crosses a pad of another net", not viol_pad, "%d track-over-pad overlaps" % len(viol_pad))

# ------------------------------------------------------------------ 5. widths
tracks = [it for it in items if it["kind"] == "track"]
bad_w = [t for t in tracks if 2 * t["r"] < (W_PWR if t["net"] in POWER else W_SIG) - 1e-6]
wp = sorted({round(2 * t["r"], 3) for t in tracks if t["net"] in POWER})
ws = sorted({round(2 * t["r"], 3) for t in tracks if t["net"] not in POWER})
rec("Track widths (signal >= 0.25 mm, GND and 3V3 >= 0.40 mm)", not bad_w,
    "%d tracks, %d too narrow; widths used: power %s mm, signal %s mm" % (len(tracks), len(bad_w), wp, ws))

# ------------------------------------------------------------------ 6. inside the edge
def edge_gap(bb):
    return min(bb[0] - BX0, bb[1] - BY0, BX1 - bb[2], BY1 - bb[3])
cu_edge = min(edge_gap(bb) for bb in BB)
outside = [r for r in fp_gfx if edge_gap(r[1:]) < 0]
rec("Copper at least 0.30 mm inside the board edge", cu_edge >= EDGE_MIN - 1e-6, "closest copper %.3f mm from edge" % cu_edge)
rec("All footprints (pads and silkscreen) inside the board edge", not outside,
    "%d footprints, %d outside: %s; board %.2f x %.2f mm" % (len(fp_gfx), len(outside), [o[0] for o in outside] or "none",
                                                           BX1 - BX0, BY1 - BY0))

# ------------------------------------------------------------------ 7. holes and vias
drilled = [it for it in items if it.get("drill")]
hole_viol = []
for i in range(len(drilled)):
    for j in range(i + 1, len(drilled)):
        a, b = drilled[i], drilled[j]
        g = math.dist(a["xy"], b["xy"]) - a["drill"] / 2 - b["drill"] / 2
        if g < 0.5:
            hole_viol.append((g, name(a), name(b)))
rec("Hole to hole >= 0.50 mm (edge to edge)", not hole_viol, "%d drilled items, %d too close %s" % (len(drilled), len(hole_viol), hole_viol[:3]))
vias = [it for it in items if it["kind"] == "via"]
ring = min(((2 * v["r"] - v["drill"]) / 2 for v in vias), default=None)
rec("Via annular ring >= 0.15 mm", ring is None or ring >= 0.15 - 1e-6, "%d vias, ring %s mm" % (len(vias), ring))

# ------------------------------------------------------------------ 8. silkscreen (approximate)
def text_box(t, x, y, s):
    w = len(t) * 0.92 * s
    return (x - w / 2, y - s / 2 - 0.1, x + w / 2, y + s / 2 + 0.1)
pad_boxes = [(p, bbox(p)) for p in items if p["kind"] in ("pad", "hole")]
silk_hits = []
for t, x, y, s in silk_texts:
    tb = text_box(t, x, y, s)
    for p, pb in pad_boxes:
        if not (tb[0] > pb[2] + 0.1 or pb[0] > tb[2] + 0.1 or tb[1] > pb[3] + 0.1 or pb[1] > tb[3] + 0.1):
            silk_hits.append((t, name(p)))
line_hits = []
for ref, p0, p1 in silk_lines:
    for p, pb in pad_boxes:
        if p1 is None:
            _, cx, cy, r = p0                     # silk circle against the pad's enclosing circle
            pr = p["r"] if p["core"][0] == "pt" else math.hypot(*p["size"]) / 2
            dc = math.dist((cx, cy), p["xy"])
            if dc - pr < r + 0.1 and dc + pr > r - 0.1:
                line_hits.append((ref, name(p)))
            continue
        if core_dist(("seg", (p0, p1)), p["core"]) - p["r"] < 0.1:
            line_hits.append((ref, name(p)))
rec("Silkscreen text clear of pads (approximate text boxes)", not silk_hits,
    "%d texts, %d overlaps %s" % (len(silk_texts), len(silk_hits), silk_hits[:6]))
rec("Silkscreen outlines clear of pads (0.1 mm)", not line_hits, "%d overlaps %s" % (len(line_hits), sorted(set(line_hits))[:6]))
body_ov = []
for i in range(len(fp_gfx)):
    for j in range(i + 1, len(fp_gfx)):
        a, b = fp_gfx[i], fp_gfx[j]
        if {a[0], b[0]} <= {"J1", "J2"}:
            continue
        if not (a[1] >= b[3] or b[1] >= a[3] or a[2] >= b[4] or b[2] >= a[4]):
            body_ov.append((a[0], b[0]))
rec("Footprint outlines do not overlap each other", not body_ov, "%d overlapping pairs %s" % (len(body_ov), body_ov[:8]))

arm_on_u1 = [k for k, n in board.items() if n == "ARM" and k[0] in ("J1", "J2")]
arm_pads = sorted("%s.%s" % k for k, n in board.items() if n == "ARM")
rec("ARM net has no pad on the U1 socket rows", not arm_on_u1,
    "%d ARM pads on J1 or J2; ARM pads: %s" % (len(arm_on_u1), ", ".join(arm_pads)))

# ------------------------------------------------------------------ not checked
out.append("")
out.append("Not checked here: the B.Cu GND zone (unfilled in the file; KiCad fills it and its DRC must check it),")
out.append("solder mask and paste, courtyards, footprint geometry against datasheets, acid traps, thermal relief,")
out.append("current capacity, and any rule that only KiCad's DRC or the fabricator's DFM check applies.")
summary = "%d of %d checks pass" % (sum(ok for _, ok in results), len(results))
out.insert(0, "TwinCare cut circuit v0, self-check of %s\n%s\n" % (os.path.basename(PCB), summary))
open(os.path.join(HERE, "check_report.txt"), "w").write("\n".join(out) + "\n")
print("\n".join(out))
