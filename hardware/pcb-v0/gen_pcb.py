"""TwinCare cut circuit v0: generate a KiCad 8 board (.kicad_pcb), a netlist CSV and a BOM CSV.

Design source: TwinCare Safety Circuit v1.1 Assembly and Test Guide (safety-circuit-guide-v2/guide.tex),
Figure 2 (schematic), Table 1 (wire key), Table 2 (parts), Figure 3 (U2 pins), Figure 5 (U3 and U4 pins).
Every net and pin follows that guide. Board form: a carrier that the bought Freenove ESP32-S3 WROOM board
(FNK0099) plugs into through two 1x20 pin-socket rows, with the cut circuit beside it.

All footprints are drawn here (library "TwinCare:"), not taken from the KiCad libraries, because KiCad is not
installed on this machine. Replace each with the matching KiCad library footprint and check it against the
datasheet before fabrication. Tracks come from a simple two-layer grid router in this file (0.254 mm grid,
8 directions, vias). There is no KiCad DRC behind them: check_pcb.py checks connectivity and clearance.

Run: ../interim-report-v2/.venv/bin/python gen_pcb.py   (needs numpy only)
"""
import csv, heapq, math, os, uuid
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "twincare_cut_v0.kicad_pcb")

# ---------------------------------------------------------------- board and rules (mm)
W, H = 66.04, 71.12          # board outline, origin top left, y down
OX, OY = 100.0, 50.0         # offset of the board inside the KiCad page
G = 0.254                    # router grid
CLR = 0.20                   # copper clearance checked by check_pcb.py
MARGIN = 0.06                # extra clearance the router keeps on top of CLR
EDGE = 0.40                  # copper to board edge
W_SIG, W_PWR = 0.30, 0.50    # track widths; power falls back to 0.40 where 0.50 does not fit
VIA_D, VIA_DRILL = 0.80, 0.40
POWER = {"GND", "3V3"}

U = lambda *a: str(uuid.uuid5(uuid.NAMESPACE_URL, "twincare-cut-v0/" + "/".join(map(str, a))))

# ---------------------------------------------------------------- parts
# Each pad: (number, dx, dy, shape, sx, sy, drill or None, net or None, pin name)
parts = []   # dicts: ref, value, mpn, fp, x, y, pads, gfx (list), label (silk text, pos)


def add(ref, value, mpn, fp, x, y, pads, gfx, ref_at, desc=None, desc_at=None, fab=None):
    parts.append(dict(ref=ref, value=value, mpn=mpn, fp=fp, x=x, y=y, pads=pads, gfx=gfx,
                      ref_at=ref_at, desc=desc, desc_at=desc_at, fab=fab))


def rect_gfx(x0, y0, x1, y1, layer="F.SilkS"):
    return [("line", layer, (x0, y0), (x1, y0)), ("line", layer, (x1, y0), (x1, y1)),
            ("line", layer, (x1, y1), (x0, y1)), ("line", layer, (x0, y1), (x0, y0))]


def socket_1x20(ref, x, y, nets, names):
    pads = []
    for k in range(20):
        shape = "rect" if k == 0 else "circle"
        pads.append((str(k + 1), 2.54 * k, 0.0, shape, 1.7, 1.7, 1.0, nets[k], names[k]))
    gfx = rect_gfx(-1.4, -1.4, 2.54 * 19 + 1.4, 1.4)
    return pads, gfx


def dip14(nets, names):
    pads = []
    for p in range(1, 15):
        if p <= 7:
            dx, dy = 2.54 * (p - 1), 0.0
        else:
            dx, dy = 2.54 * (14 - p), -7.62
        pads.append((str(p), dx, dy, "rect" if p == 1 else "circle", 1.6, 1.6, 0.8, nets[p - 1], names[p - 1]))
    gfx = rect_gfx(-1.3, -6.35, 2.54 * 6 + 1.3, -1.27)
    gfx += [("arc_notch", "F.SilkS", (-1.3, -3.81), 0.9)]   # notch at the left end (pin 1 side)
    return pads, gfx


def axial(p, nets, orient="h", names=("1", "2")):
    """Two-lead part at pitch p; orient h = second pad to the right, v = second pad below."""
    dx, dy = (p, 0.0) if orient == "h" else (0.0, p)
    pads = [("1", 0.0, 0.0, "circle", 1.6, 1.6, 0.8, nets[0], names[0]),
            ("2", dx, dy, "circle", 1.6, 1.6, 0.8, nets[1], names[1])]
    return pads, dx, dy


def resistor(ref, value, x, y, nets, orient="h", ref_side="auto"):
    pads, dx, dy = axial(7.62, nets, orient)
    if orient == "h":
        gfx = rect_gfx(1.4, -1.0, 6.22, 1.0)
        ref_at = (3.81, 0.0)
    else:
        gfx = rect_gfx(-1.0, 1.4, 1.0, 6.22)
        ref_at = (0.0, 3.81)
    add(ref, value, "", "TwinCare:R_Axial_P7.62mm_" + ("H" if orient == "h" else "V"), x, y, pads, gfx, ref_at,
        fab=("in", 0))


def capacitor(ref, value, mpn, x, y, nets, orient="v", pitch=5.08):
    pads, dx, dy = axial(pitch, nets, orient)
    if orient == "h":
        gfx = rect_gfx(1.0, -1.1, pitch - 1.0, 1.1)
        ref_at = (pitch / 2, 0.0)
    else:
        gfx = rect_gfx(-1.1, 1.0, 1.1, pitch - 1.0)
        ref_at = (0.0, pitch / 2)
    add(ref, value, mpn, "TwinCare:C_P5.08mm_" + ("H" if orient == "h" else "V"), x, y, pads, gfx, ref_at,
        fab=("in", 0))


# ---- U1 sockets. Pin order read from the silkscreen of the team's Freenove board (bench photo, 19 Nov 2026):
# top row, left (antenna end) to right: TX RX 1 2 42 41 40 39 38 37 36 35 0 45 48 47 21 20 19 GND
# bottom row, left to right:           3V3 EN 4 5 6 7 15 16 17 18 8 3 46 9 10 11 12 13 14 5V
TOP = ["TX", "RX", "GPIO1", "GPIO2", "GPIO42", "GPIO41", "GPIO40", "GPIO39", "GPIO38", "GPIO37", "GPIO36",
       "GPIO35", "GPIO0", "GPIO45", "GPIO48", "GPIO47", "GPIO21", "GPIO20", "GPIO19", "GND"]
BOT = ["3V3", "EN", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO15", "GPIO16", "GPIO17", "GPIO18", "GPIO8",
       "GPIO3", "GPIO46", "GPIO9", "GPIO10", "GPIO11", "GPIO12", "GPIO13", "GPIO14", "5V"]
GPIO_NET = {"3V3": "3V3", "GPIO4": "DOSE_PWM", "GPIO5": "WDI", "GPIO7": "DOSE_OUT",
            "GPIO15": "OVR_N", "GPIO16": "WDO_N"}
ROW_GAP = 25.40   # ASSUMED: 10 x 2.54 mm, estimated from the bench photo; measure the board before ordering
J1Y, J2Y = 2.54, 2.54 + ROW_GAP
pads, gfx = socket_1x20("J1", 2.54, J1Y, [("GND" if n == "GND" else None) for n in TOP], TOP)
add("J1", "Socket 1x20", "", "TwinCare:PinSocket_1x20_P2.54mm", 2.54, J1Y, pads, gfx, (-0.2, -2.6))
pads, gfx = socket_1x20("J2", 2.54, J2Y, [GPIO_NET.get(n) for n in BOT], BOT)
add("J2", "Socket 1x20", "", "TwinCare:PinSocket_1x20_P2.54mm", 2.54, J2Y, pads, gfx, (-0.2, 2.6))

# ---- U2 MAX6746 in SOT23-8 (pins 1-4 down the left side, 5-8 up the right side)
U2X, U2Y = 13.97, 41.91
u2_nets = {1: "3V3", 2: "SWT", 3: "SRT", 4: "GND", 5: "GND", 6: "WDI", 7: "WDO_N", 8: "3V3"}
u2_names = {1: "MR", 2: "SWT", 3: "SRT", 4: "GND", 5: "WDS", 6: "WDI", 7: "RESET", 8: "VCC"}
PX, PSX, PSY = 1.1375, 1.325, 0.40     # pad centre x, pad size: from the KiCad SOT-23-8 pattern, to check
ys = [-0.975, -0.325, 0.325, 0.975]
pads = []
for i, yy in enumerate(ys):
    pads.append((str(i + 1), -PX, yy, "rect", PSX, PSY, None, u2_nets[i + 1], u2_names[i + 1]))
    pads.append((str(8 - i), PX, yy, "rect", PSX, PSY, None, u2_nets[8 - i], u2_names[8 - i]))
gfx = [("line", "F.SilkS", (-0.3, -1.55), (0.3, -1.55)), ("line", "F.SilkS", (-0.3, 1.55), (0.3, 1.55)),
       ("circle", "F.SilkS", (-1.9, -1.9), 0.15)]
add("U2", "MAX6746KA29+T", "MAX6746KA29+T", "TwinCare:SOT-23-8", U2X, U2Y, pads, gfx, (0.0, -2.6))
# fan-out stubs from the 0.65 mm pitch pads to router grid points (offsets are whole grid steps)
STUB_Y = [-10 * G, -2 * G, 2 * G, 10 * G]
stubs = []   # (net, width, [points])
for i, yy in enumerate(ys):
    for side, pin in ((-1, i + 1), (1, 8 - i)):
        net = u2_nets[pin]
        w = 0.40 if net in POWER else W_SIG
        pts = [(U2X + side * PX, U2Y + yy), (U2X + side * 2.0, U2Y + yy), (U2X + side * 11 * G, U2Y + STUB_Y[i])]
        stubs.append((net, w, pts, ("U2", str(pin))))

# ---- U3 74HC74 and U4 74HC08, DIP-14, pin 1 at bottom left
u3n = ["WDO_N", "3V3", "ARM", "3V3", "DOSE_EN", None, "GND", None, None, "3V3", "GND", "GND", "3V3", "3V3"]
u3p = ["1CLR", "1D", "1CLK", "1PRE", "1Q", "1QN", "GND", "2QN", "2Q", "2PRE", "2CLK", "2D", "2CLR", "VCC"]
u4n = ["DOSE_EN", "DOSE_PWM", "GATE_LINK", "GATE_LINK", "OVR_N", "DOSE_OUT", "GND", None, "GND", "GND", None,
       "GND", "GND", "3V3"]
u4p = ["1A", "1B", "1Y", "2A", "2B", "2Y", "GND", "3Y", "3A", "3B", "4Y", "4A", "4B", "VCC"]
pads, gfx = dip14(u3n, u3p)
add("U3", "SN74HC74N", "SN74HC74N", "TwinCare:DIP-14_W7.62mm", 25.40, 50.80, pads, gfx, (7.62, -3.81))
pads, gfx = dip14(u4n, u4p)
add("U4", "SN74HC08N", "SN74HC08N", "TwinCare:DIP-14_W7.62mm", 45.72, 50.80, pads, gfx, (7.62, -3.81))

# ---- capacitors
capacitor("C1A", "10nF film", "10n J 100 film (makerspace)", 3.81, 38.10, ["SWT", "GND"])
capacitor("C1B", "2.2nF C0G", "222 ceramic (makerspace)", 6.35, 38.10, ["SWT", "GND"])
capacitor("C1C", "680pF C0G", "681 ceramic (makerspace)", 8.89, 38.10, ["SWT", "GND"])
capacitor("C2", "10nF", "103 ceramic (makerspace)", 11.43, 45.72, ["SRT", "GND"])
capacitor("C3", "100nF", "104 ceramic (makerspace)", 19.05, 38.10, ["3V3", "GND"])
capacitor("C4", "100nF", "104 ceramic (makerspace)", 25.40, 38.10, ["3V3", "GND"], orient="h")
capacitor("C5", "100nF", "104 ceramic (makerspace)", 45.72, 38.10, ["3V3", "GND"], orient="h")

# ---- resistors
resistor("R2", "100k", 22.86, 35.56, ["WDI", "GND"], orient="v")
resistor("R6", "100k", 25.40, 55.88, ["ARM", "GND"])
resistor("R1", "100k", 45.72, 55.88, ["DOSE_PWM", "GND"])
resistor("R3", "10k", 63.50, 43.18, ["3V3", "OVR_N"], orient="v")
resistor("R5", "1k", 3.81, 58.42, ["3V3", "D2_A"])
resistor("R4", "330", 35.56, 58.42, ["D1_A", "DOSE_OUT"])

# ---- LEDs (pad 1 = cathode, square), switch, test points, holes
ROW = 64.77
def led(ref, value, x, y, nets, desc):
    pads = [("1", 0.0, 0.0, "rect", 1.8, 1.8, 0.9, nets[0], "K"), ("2", 2.54, 0.0, "circle", 1.8, 1.8, 0.9, nets[1], "A")]
    gfx = [("circle", "F.SilkS", (1.27, 0.0), 2.9)]
    add(ref, value, "", "TwinCare:LED_D5.0mm", x, y, pads, gfx, (1.27, -3.7), desc=desc, desc_at=(1.27, 4.0))
led("D2", "Red 5mm", 8.89, ROW, ["WDO_N", "D2_A"], "D2 red")
led("D1", "Amber 5mm", 33.02, ROW, ["GND", "D1_A"], "D1 amber")

pads = [("1", 0.0, 0.0, "circle", 1.6, 1.6, 0.9, "GND", "1"), ("2", 2.54, 0.0, "circle", 1.6, 1.6, 0.9, "OVR_N", "COM"),
        ("3", 5.08, 0.0, "circle", 1.6, 1.6, 0.9, None, "3")]
add("S1", "Slide switch SPDT", "", "TwinCare:SW_Slide_1P2T_P2.54mm", 48.26, ROW, pads,
    rect_gfx(-1.9, -2.0, 6.98, 2.0), (2.54, -3.0), desc="S1 override", desc_at=(2.54, 3.6))

def tp(ref, x, y, net, desc, ref_at=(0.0, -2.6)):
    add(ref, "TestPoint", "", "TwinCare:TestPoint_Loop_D2.0mm", x, y, [("1", 0.0, 0.0, "circle", 2.0, 2.0, 1.0, net, "1")],
        [("circle", "F.SilkS", (0.0, 0.0), 1.5)], ref_at, desc=desc, desc_at=(0.0, 2.7))
tp("TP2", 15.24, ROW, "WDI", "WDI")
tp("TP3", 20.32, ROW, "WDO_N", "WDO_N")
tp("TP4", 25.40, ROW, "DOSE_EN", "EN")
tp("TP1", 40.64, ROW, "DOSE_OUT", "OUT")
tp("TP5", 57.15, 60.96, "GND", "GND", ref_at=(2.9, 0.0))   # moved from (59.69, 58.42) to make room for SW1

# ---- SW1 re-arm push button (report s3a.tex:89, appD.tex:8): a person re-arms; no processor pin on ARM.
# 6 mm THT tactile switch, 4 pins, 6.5 x 4.5 mm pin grid (ASSUMED, as KiCad SW_PUSH_6mm). Pins 1-2 and 3-4
# are taken as the internally joined pairs; check against the chosen part's datasheet.
pads = [("1", 0.0, 0.0, "circle", 2.0, 2.0, 1.1, "3V3", "A"), ("2", 6.5, 0.0, "circle", 2.0, 2.0, 1.1, "3V3", "A"),
        ("3", 0.0, 4.5, "circle", 2.0, 2.0, 1.1, "ARM", "B"), ("4", 6.5, 4.5, "circle", 2.0, 2.0, 1.1, "ARM", "B")]
add("SW1", "Push button 6mm", "", "TwinCare:SW_PUSH_6mm_THT", 55.88, 53.34, pads,
    rect_gfx(1.25, -1.0, 5.25, 5.5), (3.25, 2.25))

HOLES = [("H1", 3.81, 33.02), ("H2", 62.23, 3.81), ("H3", 3.81, 67.31), ("H4", 62.23, 67.31)]
for ref, x, y in HOLES:
    add(ref, "M3", "", "TwinCare:MountingHole_3.2mm_M3", x, y, [("", 0.0, 0.0, "np", 3.2, 3.2, 3.2, None, "")],
        [("circle", "F.SilkS", (0.0, 0.0), 2.9)], (0.0, 0.0), fab=("none", 0))

# ---------------------------------------------------------------- nets
NETS = ["GND", "3V3", "WDI", "WDO_N", "SWT", "SRT", "ARM", "DOSE_EN", "DOSE_PWM", "GATE_LINK", "OVR_N", "DOSE_OUT",
        "D1_A", "D2_A"]
NET_ID = {n: i + 1 for i, n in enumerate(NETS)}

# absolute pad list
APADS = []   # dict ref, num, x, y, shape, sx, sy, drill, net, layers, name
for p in parts:
    for (num, dx, dy, shape, sx, sy, drill, net, name) in p["pads"]:
        layers = {"F", "B"} if drill else {"F"}
        APADS.append(dict(ref=p["ref"], num=num, x=p["x"] + dx, y=p["y"] + dy, shape=shape, sx=sx, sy=sy,
                          drill=drill, net=net, layers=layers, name=name))

# ---------------------------------------------------------------- router
NX, NY = int(round(W / G)) + 1, int(round(H / G)) + 1
XS = np.arange(NX) * G
YS = np.arange(NY) * G
GX, GY = np.meshgrid(XS, YS)   # [j, i]


def window(cx0, cy0, cx1, cy1, pad):
    i0 = max(0, int((cx0 - pad) / G)); i1 = min(NX, int((cx1 + pad) / G) + 2)
    j0 = max(0, int((cy0 - pad) / G)); j1 = min(NY, int((cy1 + pad) / G) + 2)
    return j0, j1, i0, i1


def dist_pad(pd, X, Y):
    if pd["shape"] in ("circle", "np"):
        return np.hypot(X - pd["x"], Y - pd["y"]) - pd["sx"] / 2
    dx = np.maximum(np.abs(X - pd["x"]) - pd["sx"] / 2, 0)
    dy = np.maximum(np.abs(Y - pd["y"]) - pd["sy"] / 2, 0)
    return np.hypot(dx, dy)


def dist_seg(a, b, hw, X, Y):
    ax, ay = a; bx, by = b
    vx, vy = bx - ax, by - ay
    L2 = vx * vx + vy * vy
    t = np.zeros_like(X) if L2 == 0 else np.clip(((X - ax) * vx + (Y - ay) * vy) / L2, 0, 1)
    return np.hypot(X - (ax + t * vx), Y - (ay + t * vy)) - hw


segments = []   # dict net, a, b, w, layer ('F'/'B')
vias = []       # dict net, x, y
for net, w, pts, key in stubs:
    for a, b in zip(pts[:-1], pts[1:]):
        segments.append(dict(net=net, a=a, b=b, w=w, layer="F", stub=key))

REACH = 1.5


def dist_fields(net):
    """Distance from each grid point to the nearest copper of another net, per layer (clamped at REACH)."""
    d = {"F": np.full((NY, NX), REACH), "B": np.full((NY, NX), REACH)}
    dpad_any = np.full((NY, NX), REACH)
    for pd in APADS:
        r = max(pd["sx"], pd["sy"]) / 2
        j0, j1, i0, i1 = window(pd["x"] - r, pd["y"] - r, pd["x"] + r, pd["y"] + r, REACH)
        X, Y = GX[j0:j1, i0:i1], GY[j0:j1, i0:i1]
        dd = dist_pad(pd, X, Y)
        dpad_any[j0:j1, i0:i1] = np.minimum(dpad_any[j0:j1, i0:i1], dd)
        if pd["net"] == net and net is not None:
            continue
        layers = {"F", "B"} if pd["shape"] == "np" else pd["layers"]
        if pd["shape"] == "np":
            dd = dd - 0.6          # keep copper well clear of the mounting holes
        for L in layers:
            d[L][j0:j1, i0:i1] = np.minimum(d[L][j0:j1, i0:i1], dd)
    for s in segments:
        if s["net"] == net:
            continue
        (ax, ay), (bx, by) = s["a"], s["b"]
        j0, j1, i0, i1 = window(min(ax, bx), min(ay, by), max(ax, bx), max(ay, by), REACH)
        X, Y = GX[j0:j1, i0:i1], GY[j0:j1, i0:i1]
        dd = dist_seg(s["a"], s["b"], s["w"] / 2, X, Y)
        d[s["layer"]][j0:j1, i0:i1] = np.minimum(d[s["layer"]][j0:j1, i0:i1], dd)
    # escape room: other nets keep out of a disc just outside each U2 fan-out end, so every pin can leave
    for snet, w, pts, key in stubs:
        if snet == net:
            continue
        (ex, ey), (px, py) = pts[-1], pts[-2]
        side = 1.0 if ex > px else -1.0
        cx, cy = ex + side * 1.0, ey
        j0, j1, i0, i1 = window(cx, cy, cx, cy, REACH + 0.8)
        X, Y = GX[j0:j1, i0:i1], GY[j0:j1, i0:i1]
        dd = np.hypot(X - cx, Y - cy) - 0.8
        for L in ("F", "B"):
            d[L][j0:j1, i0:i1] = np.minimum(d[L][j0:j1, i0:i1], dd)
    for v in vias:
        if v["net"] == net:
            continue
        j0, j1, i0, i1 = window(v["x"], v["y"], v["x"], v["y"], REACH)
        X, Y = GX[j0:j1, i0:i1], GY[j0:j1, i0:i1]
        dd = np.hypot(X - v["x"], Y - v["y"]) - VIA_D / 2
        for L in ("F", "B"):
            d[L][j0:j1, i0:i1] = np.minimum(d[L][j0:j1, i0:i1], dd)
    return d, dpad_any


EDGE_D = np.minimum(np.minimum(GX, W - GX), np.minimum(GY, H - GY))
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
LAYERS = ("F", "B")


def cell(x, y):
    return int(round(y / G)), int(round(x / G))


def terminals(ref, num):
    """Grid cells (layer, j, i) where a route may attach to this pad."""
    for net, w, pts, key in stubs:
        if key == (ref, num):
            j, i = cell(*pts[-1])
            return [("F", j, i)]
    pd = next(p for p in APADS if p["ref"] == ref and p["num"] == num)
    j, i = cell(pd["x"], pd["y"])
    return [(L, j, i) for L in sorted(pd["layers"])]


def astar(net, width, starts, goals, d, dpad_any):
    hw = width / 2
    okT = {L: (d[L] >= hw + CLR + MARGIN) & (EDGE_D >= hw + EDGE) for L in LAYERS}
    okV = (np.minimum(d["F"], d["B"]) >= VIA_D / 2 + CLR + MARGIN) & (EDGE_D >= VIA_D / 2 + EDGE) & \
          (dpad_any >= VIA_D / 2 + 0.25)
    for (L, j, i) in list(starts) + list(goals):
        okT[L][j, i] = True
    goalset = set(goals)
    gx = np.mean([g[2] for g in goals]); gy = np.mean([g[1] for g in goals])
    def h(j, i):
        dx, dy = abs(i - gx), abs(j - gy)
        return (max(dx, dy) - min(dx, dy)) + 1.4142 * min(dx, dy)
    best = {}
    prev = {}
    pq = []
    for (L, j, i) in starts:
        s = (L, j, i, 8)
        best[s] = 0.0
        heapq.heappush(pq, (h(j, i), 0.0, s))
    TURN, VIA = 0.6, 12.0
    end = None
    while pq:
        f, g, s = heapq.heappop(pq)
        if best.get(s, 1e18) < g - 1e-9:
            continue
        L, j, i, dr = s
        if (L, j, i) in goalset:
            end = s
            break
        # moves in the plane
        for k, (di, dj) in enumerate(DIRS):
            ni, nj = i + di, j + dj
            if not (0 <= ni < NX and 0 <= nj < NY) or not okT[L][nj, ni]:
                continue
            if di and dj and not (okT[L][j, ni] or okT[L][nj, i]):
                continue
            c = 1.4142 if (di and dj) else 1.0
            if dr != 8 and dr != k:
                c += TURN
            # mild layer preference: horizontal on F, vertical on B
            if (L == "F" and di == 0) or (L == "B" and dj == 0):
                c += 0.15
            ns = (L, nj, ni, k)
            ng = g + c
            if ng < best.get(ns, 1e18):
                best[ns] = ng; prev[ns] = s
                heapq.heappush(pq, (ng + h(nj, ni), ng, ns))
        # via
        if okV[j, i]:
            L2 = "B" if L == "F" else "F"
            if okT[L2][j, i]:
                ns = (L2, j, i, 8)
                ng = g + VIA
                if ng < best.get(ns, 1e18):
                    best[ns] = ng; prev[ns] = s
                    heapq.heappush(pq, (ng + h(j, i), ng, ns))
    if end is None:
        return None
    path = [end]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    return path[::-1]


def commit(net, width, path):
    """Turn a grid path into segments and vias."""
    pts = [(s[0], s[1], s[2]) for s in path]
    run = [pts[0]]
    def flush(run):
        if len(run) < 2:
            return
        # merge collinear points
        keep = [run[0]]
        for a, b, c in zip(run, run[1:], run[2:]):
            d1 = (b[1] - a[1], b[2] - a[2]); d2 = (c[1] - b[1], c[2] - b[2])
            if d1 != d2:
                keep.append(b)
        keep.append(run[-1])
        for a, b in zip(keep[:-1], keep[1:]):
            segments.append(dict(net=net, a=(a[2] * G, a[1] * G), b=(b[2] * G, b[1] * G), w=width, layer=a[0]))
    for p in pts[1:]:
        if p[0] != run[-1][0]:
            flush(run)
            vias.append(dict(net=net, x=p[2] * G, y=p[1] * G))
            run = [p]
        else:
            run.append(p)
    flush(run)


def tree_cells(net, connected_pads):
    cells = set()
    for (ref, num) in connected_pads:
        cells.update(terminals(ref, num))
    for s in segments:
        if s["net"] != net or s.get("stub"):   # fan-out stubs join the tree only through terminals()
            continue
        (ax, ay), (bx, by) = s["a"], s["b"]
        n = max(1, int(math.hypot(bx - ax, by - ay) / (G / 2)))
        for t in range(n + 1):
            x = ax + (bx - ax) * t / n; y = ay + (by - ay) * t / n
            j, i = cell(x, y)
            if abs(j * G - y) < 1e-6 and abs(i * G - x) < 1e-6:
                cells.add((s["layer"], j, i))
    for v in vias:
        if v["net"] == net:
            j, i = cell(v["x"], v["y"])
            cells.update({("F", j, i), ("B", j, i)})
    return cells


ORDER = ["WDO_N", "WDI", "SWT", "SRT", "GATE_LINK", "D2_A", "D1_A", "DOSE_EN", "ARM", "DOSE_PWM", "OVR_N",
         "DOSE_OUT", "3V3", "GND"]
log = []


def route_all():
    for net in ORDER:
        pins = [(p["ref"], p["num"]) for p in APADS if p["net"] == net]
        xy = {k: next((p["x"], p["y"]) for p in APADS if (p["ref"], p["num"]) == k) for k in pins}
        # Prim order by straight-line distance
        done = [pins[0]]; todo = pins[1:]
        while todo:
            nxt = min(todo, key=lambda k: min(math.dist(xy[k], xy[c]) for c in done))
            todo.remove(nxt)
            d, dpad_any = dist_fields(net)
            starts = tree_cells(net, done)
            goals = terminals(*nxt)
            widths = [W_PWR, 0.40] if net in POWER else [W_SIG, 0.25]
            path = None
            for w in widths:
                path = astar(net, w, starts, goals, d, dpad_any)
                if path:
                    commit(net, w, path)
                    break
            log.append((net, nxt, "ok" if path else "FAILED", w if path else None))
            if not path:
                print("FAILED", net, nxt)
            done.append(nxt)


# ---------------------------------------------------------------- KiCad writer
def f(v):
    return ("%.4f" % v).rstrip("0").rstrip(".")


def P(x, y):
    return "%s %s" % (f(x + OX), f(y + OY))


def write_pcb():
    o = []
    o.append('(kicad_pcb (version 20240108) (generator "twincare_gen_pcb") (generator_version "8.0")')
    o.append('  (general (thickness 1.6) (legacy_teardrops no))')
    o.append('  (paper "A4")')
    o.append('  (title_block (title "TwinCare cut circuit v0") (date "2026-11-25") (rev "v0") '
             '(comment 1 "Carrier for Freenove ESP32-S3 WROOM board. Not fabricated. Not checked in KiCad DRC."))')
    o.append('  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (32 "B.Adhes" user "B.Adhesive") '
             '(33 "F.Adhes" user "F.Adhesive") (34 "B.Paste" user) (35 "F.Paste" user) '
             '(36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen") (38 "B.Mask" user) '
             '(39 "F.Mask" user) (40 "Dwgs.User" user "User.Drawings") (41 "Cmts.User" user "User.Comments") '
             '(44 "Edge.Cuts" user) (45 "Margin" user) (46 "B.CrtYd" user "B.Courtyard") '
             '(47 "F.CrtYd" user "F.Courtyard") (48 "B.Fab" user) (49 "F.Fab" user))')
    o.append('  (setup (pad_to_mask_clearance 0) (allow_soldermask_bridges_in_footprints no))')
    o.append('  (net 0 "")')
    for n in NETS:
        o.append('  (net %d "%s")' % (NET_ID[n], n))
    for p in parts:
        fx, fy = p["x"], p["y"]
        o.append('  (footprint "%s" (layer "F.Cu") (uuid "%s") (at %s)' % (p["fp"], U("fp", p["ref"]), P(fx, fy)))
        rx, ry = p["ref_at"]
        hide = " (hide yes)" if p["ref"].startswith("H") else ""
        o.append('    (property "Reference" "%s" (at %s %s 0) (layer "F.SilkS")%s (uuid "%s") '
                 '(effects (font (size 1 1) (thickness 0.15))))' % (p["ref"], f(rx), f(ry), hide, U("ref", p["ref"])))
        o.append('    (property "Value" "%s" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "%s") '
                 '(effects (font (size 1 1) (thickness 0.15))))' % (p["value"], U("val", p["ref"])))
        if p["mpn"]:
            o.append('    (property "MPN" "%s" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "%s") '
                     '(effects (font (size 1 1) (thickness 0.15))))' % (p["mpn"], U("mpn", p["ref"])))
        for k, g in enumerate(p["gfx"]):
            if g[0] == "line":
                _, layer, a, b = g
                o.append('    (fp_line (start %s %s) (end %s %s) (stroke (width 0.12) (type solid)) (layer "%s") (uuid "%s"))'
                         % (f(a[0]), f(a[1]), f(b[0]), f(b[1]), layer, U("g", p["ref"], k)))
            elif g[0] == "circle":
                _, layer, c, r = g
                o.append('    (fp_circle (center %s %s) (end %s %s) (stroke (width 0.12) (type solid)) (fill none) (layer "%s") (uuid "%s"))'
                         % (f(c[0]), f(c[1]), f(c[0] + r), f(c[1]), layer, U("g", p["ref"], k)))
            elif g[0] == "arc_notch":
                _, layer, c, r = g
                o.append('    (fp_arc (start %s %s) (mid %s %s) (end %s %s) (stroke (width 0.12) (type solid)) (layer "%s") (uuid "%s"))'
                         % (f(c[0]), f(c[1] - r), f(c[0] + r), f(c[1]), f(c[0]), f(c[1] + r), layer, U("g", p["ref"], k)))
        for (num, dx, dy, shape, sx, sy, drill, net, name) in p["pads"]:
            if shape == "np":
                o.append('    (pad "" np_thru_hole circle (at %s %s) (size %s %s) (drill %s) (layers "*.Cu" "*.Mask") (uuid "%s"))'
                         % (f(dx), f(dy), f(sx), f(sy), f(drill), U("pad", p["ref"], num)))
                continue
            netstr = (' (net %d "%s")' % (NET_ID[net], net)) if net else ""
            pin = ' (pinfunction "%s")' % name if name else ""
            if drill:
                o.append('    (pad "%s" thru_hole %s (at %s %s) (size %s %s) (drill %s) (layers "*.Cu" "*.Mask")%s%s (uuid "%s"))'
                         % (num, shape, f(dx), f(dy), f(sx), f(sy), f(drill), netstr, pin, U("pad", p["ref"], num)))
            else:
                o.append('    (pad "%s" smd roundrect (at %s %s) (size %s %s) (layers "F.Cu" "F.Paste" "F.Mask") '
                         '(roundrect_rratio 0.25)%s%s (uuid "%s"))'
                         % (num, f(dx), f(dy), f(sx), f(sy), netstr, pin, U("pad", p["ref"], num)))
        o.append('  )')
    # board edge
    o.append('  (gr_rect (start %s) (end %s) (stroke (width 0.1) (type default)) (fill none) (layer "Edge.Cuts") (uuid "%s"))'
             % (P(0, 0), P(W, H), U("edge")))
    # silkscreen texts
    for k, (txt, x, y, size) in enumerate(SILK_TEXT):
        o.append('  (gr_text "%s" (at %s) (layer "F.SilkS") (uuid "%s") (effects (font (size %s %s) (thickness %s))))'
                 % (txt, P(x, y), U("txt", k), f(size), f(size), f(0.15 if size <= 1.0 else 0.22)))
    # U1 outline on F.Fab and F.SilkS corner marks
    o.append('  (gr_rect (start %s) (end %s) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab") (uuid "%s"))'
             % (P(U1_BOX[0], U1_BOX[1]), P(U1_BOX[2], U1_BOX[3]), U("u1box")))
    for s in segments:
        o.append('  (segment (start %s) (end %s) (width %s) (layer "%s") (net %d) (uuid "%s"))'
                 % (P(*s["a"]), P(*s["b"]), f(s["w"]), "F.Cu" if s["layer"] == "F" else "B.Cu", NET_ID[s["net"]],
                    U("seg", s["net"], s["a"], s["b"], s["layer"])))
    for v in vias:
        o.append('  (via (at %s) (size %s) (drill %s) (layers "F.Cu" "B.Cu") (net %d) (uuid "%s"))'
                 % (P(v["x"], v["y"]), f(VIA_D), f(VIA_DRILL), NET_ID[v["net"]], U("via", v["net"], v["x"], v["y"])))
    # ground zone on the bottom layer: left unfilled; KiCad fills it (press B) and its DRC must check it
    o.append('  (zone (net %d) (net_name "GND") (layer "B.Cu") (uuid "%s") (hatch edge 0.5) '
             '(connect_pads (clearance 0.3)) (min_thickness 0.25) (filled_areas_thickness no) '
             '(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) '
             '(polygon (pts (xy %s) (xy %s) (xy %s) (xy %s))))'
             % (NET_ID["GND"], U("zone"), P(0.5, 0.5), P(W - 0.5, 0.5), P(W - 0.5, H - 0.5), P(0.5, H - 0.5)))
    o.append(')')
    with open(OUT, "w") as fh:
        fh.write("\n".join(o) + "\n")


U1_BOX = (1.2, 1.0, 52.2, J2Y + 1.55)   # approximate outline of the plugged-in board, F.Fab only
SILK_TEXT = [
    ("TwinCare cut circuit v0", 44.45, 33.02, 1.2),
    ("U1 Freenove ESP32-S3 plugs in here, USB end right", 27.0, 15.24, 1.0),
]


def write_csv():
    rows = []
    for p in APADS:
        if p["net"]:
            part = next(q for q in parts if q["ref"] == p["ref"])
            rows.append((p["net"], p["ref"], p["num"], p["name"], part["value"]))
    rows.sort(key=lambda r: (NETS.index(r[0]), r[1], int(r[2]) if r[2].isdigit() else 0))
    with open(os.path.join(HERE, "netlist.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["net", "ref", "pin", "pin_name", "part"])
        w.writerows(rows)
    bom = [
        ("U2", 1, "MAX6746KA29+T", "Watchdog timer, 2.925 V threshold, push-pull RESET", "SOT23-8 (soldered direct, no PA0089 adapter)", "DigiKey (spare set on hand)"),
        ("U3", 1, "SN74HC74N", "Dual D flip-flop, one half used as the latch", "DIP-14, 7.62 mm", "Makerspace"),
        ("U4", 1, "SN74HC08N", "Quad 2-input AND, two gates in series", "DIP-14, 7.62 mm", "Makerspace"),
        ("C1A", 1, "10 nF film, marking 10n J 100", "Part of C1 = 12.9 nF on SWT (sets t_WD)", "THT, 5.08 mm pitch", "Makerspace"),
        ("C1B", 1, "2.2 nF C0G ceramic, marking 222", "Part of C1", "THT, 5.08 mm pitch", "Makerspace"),
        ("C1C", 1, "680 pF C0G ceramic, marking 681", "Part of C1", "THT, 5.08 mm pitch", "Makerspace"),
        ("C2", 1, "10 nF ceramic, marking 103", "SRT capacitor (reset pulse)", "THT, 5.08 mm pitch", "Makerspace"),
        ("C3,C4,C5", 3, "100 nF ceramic, marking 104", "Supply decoupling at U2, U3, U4", "THT, 5.08 mm pitch", "Makerspace"),
        ("R1,R2,R6", 3, "100 kohm, 1/4 W", "Pull-downs on DOSE_PWM, WDI, ARM (R6 holds ARM low until SW1 is pressed)", "Axial, 7.62 mm pitch", "Makerspace"),
        ("R3", 1, "10 kohm, 1/4 W", "OVR_N pull-up", "Axial, 7.62 mm pitch", "Makerspace"),
        ("R4", 1, "330 ohm, 1/4 W", "D1 series resistor", "Axial, 7.62 mm pitch", "Makerspace"),
        ("R5", 1, "1 kohm, 1/4 W", "D2 series resistor", "Axial, 7.62 mm pitch", "Makerspace"),
        ("D1", 1, "5 mm LED, amber", "Dose signal passes", "THT, 2.54 mm pitch", "Makerspace"),
        ("D2", 1, "5 mm LED, red", "Watchdog fault (WDO_N low)", "THT, 2.54 mm pitch", "Makerspace"),
        ("S1", 1, "Slide switch SPDT, 3 pins", "Override: closed to GND cuts the dose", "THT, 2.54 mm pitch (assumed)", "Makerspace"),
        ("SW1", 1, "Tactile push button, 6 mm, 4-pin THT", "Re-arm: a person presses to set the latch (3V3 to ARM)", "THT, 6.5 x 4.5 mm (assumed)", "Makerspace stock (s5.tex:22)"),
        ("TP1-TP5", 5, "Wire loop or 1-pin header", "Test points DOSE_OUT, WDI, WDO_N, DOSE_EN, GND", "THT, 1.0 mm drill", "Makerspace"),
        ("J1,J2", 2, "Female pin socket 1x20, 2.54 mm", "Sockets for the Freenove ESP32-S3 board (U1)", "THT, 2.54 mm pitch", "To order"),
        ("U1", 1, "Freenove ESP32-S3 WROOM board FNK0099", "Firmware, plugs into J1 and J2", "Module board, not soldered", "Have one (Amazon.ca)"),
        ("H1-H4", 4, "M3 mounting hole", "Standoffs", "3.2 mm NPTH", "-"),
        ("PCB", 1, "2-layer FR-4, 1.6 mm, %.2f x %.2f mm" % (W, H), "This board", "-", "Fabricator quote needed"),
    ]
    with open(os.path.join(HERE, "bom.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["refs", "qty", "value_or_part", "function", "package", "source"])
        w.writerows(bom)


if __name__ == "__main__":
    route_all()
    write_pcb()
    write_csv()
    nf = sum(1 for r in log if r[2] != "ok")
    print("parts %d, pads %d, segments %d, vias %d, connections %d, failed %d"
          % (len([p for p in parts if not p["ref"].startswith("H")]), len(APADS), len(segments), len(vias), len(log), nf))
    for r in log:
        if r[3] is not None and r[0] in POWER and r[3] < W_PWR:
            print("power fallback 0.40 mm:", r[0], r[1])
