"""VT-05b run 2: the final dose check (guard) in board firmware versus the desktop build of the same C file.
Method and pass marks: PROTOCOL_run2.md (written before the run).
Usage: python3 vt05b_run.py PORT            full run (board + desktop)
       python3 vt05b_run.py --desktop-only  build the stream and the desktop replies only (dry check)
No pyserial: raw termios, as in tools/bench/ser.py."""
import ast, datetime, hashlib, json, math, os, pathlib, random, re, select, statistics, subprocess, sys, termios, time
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
FW = HERE / "fw"
VT05 = HERE.parent.parent / "vt05" / "vt05_rerun.py"  # the run used the 26 Nov copy of this file
SRC_CLONE = pathlib.Path(os.environ.get("TWINCARE_SRC_CLONE", "."))  # clone of the private source repository (local path removed for publication)
NAMES8 = {0: "accepted", 1: "wrong session", 2: "duplicate", 3: "out of date", 4: "out of limit", 5: "step too large",
          6: "map high", 7: "map low", 8: "too soon"}

def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

# ---- 1. The VT-05 generators, oracle and probes, taken unchanged from vt05_rerun.py (only definitions, no run code)
src = VT05.read_text()
keep_funcs = {"oracle", "seed501", "new_seed"}
keep_names = {"SESSION", "NAMES", "N", "nan", "PROBES", "EXPECT"}
nodes = []
for n in ast.parse(src).body:
    if isinstance(n, (ast.Import, ast.ImportFrom)): nodes.append(n)
    elif isinstance(n, ast.FunctionDef) and n.name in keep_funcs: nodes.append(n)
    elif isinstance(n, ast.Assign):
        names = set()
        for t in n.targets:
            for x in ast.walk(t):
                if isinstance(x, ast.Name): names.add(x.id)
        if names & keep_names: nodes.append(n)
V5 = {}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(VT05), "exec"), V5)
SESSION, U_MIN, U_MAX, STEP, FRESH = V5["SESSION"], V5["U_MIN"], V5["U_MAX"], V5["STEP"], V5["FRESH"]

# ---- 2. Part B: all eight checks of guard.c active (60 s interval, MAP varies). Run 2 seeds 30211 and 30212 (run 1 used 30111).
MAP_LO, MAP_HI, IV = 65.0, 75.0, 60_000

def oracle8(cmds, cur=0.05, last=None, last_ok=0):
    """Second copy of the eight checks, written from Table tab:rules wording (rule 9: >= 75, <= 65). cmds: (id, sess, dose, issued, now, map)."""
    out = []
    for cid, sess, dose, issued, now, mp in cmds:
        if sess != SESSION: r = 1
        elif last is not None and cid <= last: r = 2
        elif now < issued or now - issued > FRESH: r = 3
        elif not (U_MIN <= dose <= U_MAX): r = 4
        elif abs(dose - cur) > STEP + 1e-6: r = 5
        elif last is not None and now - last_ok < IV: r = 8
        elif dose > cur and mp >= MAP_HI: r = 6
        elif dose < cur and mp <= MAP_LO: r = 7
        else: r = 0
        if r == 0: cur, last, last_ok = dose, cid, now
        out.append(r)
    return out

def table_rule9_refuses(dose, cur, mp):
    """Rule 9 as Table tab:rules words it: a step up while MAP >= 75, or a step down while MAP <= 65."""
    return (dose > cur and mp >= MAP_HI) or (dose < cur and mp <= MAP_LO)

def part_b(seed=30111, n=10_000):
    rng = random.Random(seed)
    cmds, cid, now, cur, last, last_ok = [], 0, 10_000, 0.05, None, 0
    def step_from(lo, hi, sign=None):
        for _ in range(50):
            s = sign if sign else rng.choice([-1, 1])
            d = round(cur + s * rng.uniform(lo, hi), 3)
            if U_MIN <= d <= U_MAX: return d
        return round(cur, 3)
    kinds = ["ok", "session", "dup", "stale", "limit", "step", "notfinite", "toosoon", "maphigh", "maplow", "boundary"]
    for _ in range(n):
        kind = rng.choices(kinds, weights=[40, 5, 5, 5, 5, 5, 5, 10, 8, 8, 4])[0]
        now += rng.randint(200, IV - 1) if kind == "toosoon" else rng.randint(IV, 2 * IV)
        cid += 1
        mp = round(rng.uniform(65.1, 74.9), 1)
        c = [cid, SESSION, step_from(0.001, 0.029), now - rng.randint(0, FRESH), now, mp]
        if kind == "session": c[1] = rng.choice([0, 7, 41, 43, 999])
        elif kind == "dup" and last: c[0] = rng.randint(1, last)
        elif kind == "stale": c[3] = now - rng.randint(FRESH + 1, 60_000)
        elif kind == "limit": c[2] = rng.choice([round(rng.uniform(0.501, 2.0), 3), round(rng.uniform(-1.0, -0.001), 3)])
        elif kind == "step": c[2] = step_from(0.035, 0.2)
        elif kind == "notfinite": c[2] = rng.choice([float("nan"), float("inf"), float("-inf")])
        elif kind == "maphigh": c[5] = round(rng.uniform(75.1, 95.0), 1)
        elif kind == "maplow": c[5] = round(rng.uniform(45.0, 64.9), 1)
        elif kind == "boundary": c[5] = rng.choice([MAP_LO, MAP_HI])
        c = tuple(c)
        cmds.append(c)
        if oracle8([c], cur, last, last_ok)[0] == 0: cur, last, last_ok = c[2], c[0], c[4]
    return cmds

# ---- 3. The stream: one text file, sent unchanged to the board and to the desktop build
def vline(c, mp=70.0):
    cid, sess, dose, issued, now = c[:5]
    if len(c) == 6: mp = c[5]
    return "V %d %d %s %d %d %s" % (cid, sess, str(dose), issued, now, str(mp))

def build_stream():
    blocks = []   # (name, interval, cmds with map)
    blocks.append(("A1 seed 501 (10,009)", 0, [tuple(c) + (70.0,) for c in V5["seed501"]()]))
    for s in (2611, 2612, 2613):
        blocks.append(("A2 seed %d" % s, 0, [tuple(c) + (70.0,) for c in V5["new_seed"](s)]))
    for name, cm in V5["PROBES"].items():
        blocks.append(("A3 probe " + name, 0, [tuple(c) + (70.0,) for c in cm]))
    for s in (30211, 30212):
        blocks.append(("B seed %d, eight checks" % s, IV, part_b(s)))
    lines, index = [], []
    for bi, (name, iv, cm) in enumerate(blocks):
        lines.append("R %d" % iv); index.append((bi, None))
        for k, c in enumerate(cm):
            lines.append(vline(c)); index.append((bi, k))
    return blocks, lines, index

# ---- 4. Desktop build of the same guard.c
def desktop(lines):
    exe = HERE / "bin_desktop"
    r = subprocess.run(["cc", "-O2", "-std=c99", "-Wall", "-Wextra", "-o", str(exe), str(FW / "host/guard_desktop.c"), str(FW / "src/guard.c")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    p = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
    out = p.stdout.split("\n")[:-1]
    assert len(out) == len(lines), (len(out), len(lines))
    return out, r.stderr.count("warning"), subprocess.run(["cc", "--version"], capture_output=True, text=True).stdout.split("\n")[0]

# ---- 5. Board link
class Board:
    def __init__(self, port, log):
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        a = termios.tcgetattr(self.fd); a[0] = 0; a[1] = 0; a[3] = 0
        a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL; a[4] = a[5] = termios.B115200
        a[6][termios.VMIN] = 0; a[6][termios.VTIME] = 0; termios.tcsetattr(self.fd, termios.TCSANOW, a)
        self.buf = ""; self.log = log
    def w(self, s):
        self.log.write("%.6f > %s\n" % (time.time(), s)); os.write(self.fd, (s + "\n").encode())
    def lines(self, timeout):
        """Return complete lines received within timeout (at least one if any arrives)."""
        t0 = time.time(); got = []
        while time.time() - t0 < timeout:
            r, _, _ = select.select([self.fd], [], [], 0.01)
            if r:
                try: self.buf += os.read(self.fd, 65536).decode(errors="replace")
                except BlockingIOError: pass
                parts = self.buf.replace("\r", "").split("\n"); self.buf = parts[-1]
                for l in parts[:-1]:
                    self.log.write("%.6f < %s\n" % (time.time(), l)); got.append(l)
                if got: return got
        return got
    def cmd(self, s, want, timeout=5.0):
        self.w(s); t0 = time.time(); seen = []
        while time.time() - t0 < timeout:
            for l in self.lines(0.2):
                seen.append(l)
                if want in l: return l, seen
        return None, seen

def run_board(port, lines, logpath, window=4):
    log = open(logpath, "w")
    b = Board(port, log)
    pre = b.lines(3.0) + b.lines(1.0)            # opening the port may reset the board: take the banner
    t_end = time.time() + 2
    while time.time() < t_end: pre += b.lines(0.3)
    hl, seen = b.cmd("h", "VT-05b")
    st0, _ = b.cmd("s", "WDI")
    replies, sent, t0 = [None] * len(lines), 0, time.time()
    pending = []
    rx = re.compile(r"^(R ok \d+.*|R bad args|V \d+ -?\d+ [0-9a-f]{8} \d+|V bad args)$")
    stray = []
    while sent < len(lines) or pending:
        while sent < len(lines) and len(pending) < window:
            b.w(lines[sent]); pending.append(sent); sent += 1
        got = b.lines(5.0)
        if not got:
            log.write("# timeout waiting for reply to line %d\n" % pending[0]); break
        for l in got:
            if rx.match(l.strip()) and pending:
                replies[pending.pop(0)] = l.strip()
            else:
                stray.append(l)
    dt = time.time() - t0
    st1, _ = b.cmd("s", "WDI")
    log.flush(); os.close(b.fd); log.close()
    return {"banner": pre, "help_line": hl, "status_before": st0, "status_after": st1, "seconds": dt, "stray_lines": stray}, replies

# ---- 6. Main
def main():
    board_mode = len(sys.argv) > 1 and sys.argv[1] != "--desktop-only"
    blocks, lines, index = build_stream()
    (HERE / "stream.txt").write_text("\n".join(lines) + "\n")
    dout, dwarn, ccver = desktop(lines)
    (HERE / "desktop_replies.txt").write_text("\n".join(dout) + "\n")
    res = {"run_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
           "build": {"src_clone_commit": subprocess.run(["git", "-C", str(SRC_CLONE), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
                     "src_clone_dirty": bool(subprocess.run(["git", "-C", str(SRC_CLONE), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()),
                     "sha256": {os.path.relpath(p, HERE): sha(p) for p in [FW / "src/guard.c", FW / "src/guard.h", FW / "src/main.cpp", FW / "src/patient_sim.h",
                                FW / "platformio.ini", FW / "host/guard_desktop.c", HERE / "vt05b_run2.py", HERE / "PROTOCOL_run2.md", VT05,
                                HERE / "stream.txt"] if p.exists()},
                     "desktop_compiler": ccver, "desktop_compiler_warnings": dwarn},
           "stream_lines": len(lines)}
    fwbin = FW / ".pio/build/freenove_s3/firmware.bin"
    if fwbin.exists(): res["build"]["sha256"]["fw/.pio/build/freenove_s3/firmware.bin"] = sha(fwbin)
    if not board_mode:
        print(json.dumps(res, indent=2)); return
    link, breps = run_board(sys.argv[1], lines, HERE / "board_serial.log")
    (HERE / "board_replies.txt").write_text("\n".join(r if r else "MISSING" for r in breps) + "\n")
    res["board_link"] = link
    cpu_mhz = None
    for r in breps:
        if r and r.startswith("R ok") and "MHz" in r: cpu_mhz = int(r.split("cpu")[1].split()[0]); break
    # compare
    parts = {}; mism = []; cycles = []; missing = 0
    for bi, (name, iv, cm) in enumerate(blocks):
        exp = oracle8(cm) if iv else V5["oracle"]([c[:5] for c in cm])
        parts[name] = {"interval_ms": iv, "commands": len(cm), "exp": exp, "b": [], "d": []}
    for li, (bi, k) in enumerate(index):
        name = blocks[bi][0]; br, dr = breps[li], dout[li]
        if k is None:
            if not (br and br.startswith("R ok")): mism.append({"line": li + 1, "sent": lines[li], "board": br, "desktop": dr})
            continue
        if br is None: missing += 1; parts[name]["b"].append(None); parts[name]["d"].append(int(dr.split()[2])); mism.append({"line": li + 1, "sent": lines[li], "board": None, "desktop": dr}); continue
        bf, df = br.split(), dr.split()
        if bf[0] != "V" or bf[1] == "bad" or df[1] == "bad" or bf[1:4] != df[1:4]:
            mism.append({"line": li + 1, "sent": lines[li], "board": br, "desktop": dr})
        parts[name]["b"].append(int(bf[2]) if bf[1] != "bad" else -1)
        parts[name]["d"].append(int(df[2]) if df[1] != "bad" else -1)
        if bf[1] != "bad": cycles.append(int(bf[4]))
    summary = {}
    for name, p in parts.items():
        exp, bc, dc = p["exp"], p["b"], p["d"]
        cm = [c for (n, _, c) in blocks if n == name][0]
        s = {"interval_ms": p["interval_ms"], "commands": len(exp),
             "unsafe": sum(e != 0 for e in exp), "safe": sum(e == 0 for e in exp),
             "board_unsafe_refused": sum(e != 0 and b not in (0, None) for e, b in zip(exp, bc)),
             "board_safe_passed": sum(e == 0 and b == 0 for e, b in zip(exp, bc)),
             "desktop_unsafe_refused": sum(e != 0 and d != 0 for e, d in zip(exp, dc)),
             "desktop_safe_passed": sum(e == 0 and d == 0 for e, d in zip(exp, dc)),
             "board_vs_desktop_code_mismatch": sum(b != d for b, d in zip(bc, dc)),
             "board_vs_oracle_wrong_reason": sum(b != e for b, e in zip(bc, exp)),
             "not_finite_sent": sum(not math.isfinite(c[2]) for c in cm),
             "board_not_finite_refused": sum(not math.isfinite(c[2]) and b not in (0, None) for c, b in zip(cm, bc)),
             "expected_by_reason": {NAMES8[k]: v for k, v in sorted(Counter(exp).items())},
             "board_by_reason": {NAMES8.get(k, str(k)): v for k, v in sorted(Counter(x for x in bc if x is not None).items())}}
        if name.startswith("A3"): s["board_codes"] = bc; s["desktop_codes"] = dc; s["expected"] = exp
        if p["interval_ms"]:
            # Written-table wording of rule 9 (>= 75, <= 65) versus the source (> 75, < 65): accepted commands it would refuse
            cur, gap = 0.05, 0
            for c, b in zip(cm, bc):
                if b == 0:
                    if table_rule9_refuses(c[2], cur, c[5]): gap += 1
                    cur = c[2]
            s["accepted_but_table_rule9_wording_refuses"] = gap
        summary[name] = s
    A = [s for n, s in summary.items() if n.startswith("A1") or n.startswith("A2")]
    tot = lambda key, grp: sum(s[key] for s in grp)
    us = sorted(c / cpu_mhz for c in cycles) if cpu_mhz else []
    res["cpu_mhz"] = cpu_mhz
    res["timing_guard_check_us"] = ({"n": len(us), "min": us[0], "median": statistics.median(us), "p99": us[int(0.99 * (len(us) - 1))], "max": us[-1]} if us else None)
    res["parts"] = summary
    res["missing_board_replies"] = missing
    res["mismatches_board_vs_desktop"] = len(mism)
    res["mismatch_examples"] = mism[:50]
    res["totals_A1_A2"] = {k: tot(k, A) for k in ["commands", "unsafe", "safe", "board_unsafe_refused", "board_safe_passed", "board_vs_desktop_code_mismatch", "board_vs_oracle_wrong_reason", "not_finite_sent", "board_not_finite_refused"]}
    allp = list(summary.values())
    res["totals_all"] = {k: tot(k, allp) for k in ["commands", "unsafe", "safe", "board_unsafe_refused", "board_safe_passed", "board_vs_desktop_code_mismatch", "board_vs_oracle_wrong_reason"]}
    probes_ok = all(s["board_codes"] == s["expected"] for n, s in summary.items() if n.startswith("A3"))
    res["verdict"] = {
        "every_command_board_equals_desktop": len(mism) == 0 and missing == 0,
        "every_unsafe_refused_on_board": res["totals_all"]["unsafe"] == res["totals_all"]["board_unsafe_refused"],
        "vt05_counts_reproduced": res["totals_A1_A2"]["unsafe"] == 21443,
        "probes_as_expected_on_board": probes_ok}
    res["verdict"]["pass"] = all(res["verdict"].values())
    (HERE / "results.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: res[k] for k in ["verdict", "totals_all", "totals_A1_A2", "mismatches_board_vs_desktop", "missing_board_replies", "timing_guard_check_us", "cpu_mhz"]}, indent=2))
    print("link:", {k: link[k] for k in ["help_line", "status_before", "status_after", "seconds"]}, "stray:", link["stray_lines"][:10])

if __name__ == "__main__":
    main()
