"""VT-06 extra run, 30 Nov 2026: 300 hardware cuts on the development board (Freenove ESP32-S3, firmware 2.1, watchdog circuit on the breadboard).
Each 'c' arms the circuit, freezes the life pulse and times WDO_N and DOSE_OUT falling. Pass mark (fixed before the run, from the test table): every cut within 100 ms and the cut held after restart.
Usage: cut300.py PORT LOGFILE N"""
import os, sys, termios, time, select, re, statistics as st
port, logf, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
a = termios.tcgetattr(fd); a[0] = 0; a[1] = 0; a[3] = 0
a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL; a[4] = a[5] = termios.B115200
a[6][termios.VMIN] = 0; a[6][termios.VTIME] = 0; termios.tcsetattr(fd, termios.TCSANOW, a)
log = open(logf, "a")
def out(s):
    line = time.strftime("%Y-%m-%dT%H:%M:%S") + " " + s; print(line, flush=True); log.write(line + "\n"); log.flush()
def tx(c, wants, sec=4.0):
    os.write(fd, (c + "\n").encode()); buf = ""; t0 = time.time(); got = []
    while time.time() - t0 < sec:
        r, _, _ = select.select([fd], [], [], 0.02)
        if r:
            try: buf += os.read(fd, 4096).decode(errors="replace")
            except BlockingIOError: pass
            lines = buf.replace("\r", "").split("\n")
            for l in lines[:-1]:
                got.append(l.strip())
                if any(w in l for w in wants): return got
            buf = lines[-1]
    return got + ["NO REPLY"]
time.sleep(2)
out("# VT-06 extra run start, %d cuts planned" % N)
out(" | ".join(tx("p", ["PINS"]))); out(" | ".join(tx("z", ["cleared"])))
ms = []; held = 0; fails = 0
for i in range(1, N + 1):
    tx("d", ["dose on"], 2.0)
    g = tx("c", ["PASS", "FAIL"])
    s = " | ".join(x for x in g if x)
    m = re.search(r"WDO_N low after ([\d.]+) ms, DOSE_OUT low after ([\d.]+) ms, cut held after restart: (\w+)", s)
    ok = "PASS" in s and m is not None
    if m: ms.append(float(m.group(2))); held += m.group(3) == "yes"
    if not ok: fails += 1
    out("cut %3d | %s" % (i, s))
    time.sleep(0.4)
out("# end: %d cuts, %d passed, %d failed, held after restart %d, DOSE_OUT cut ms min %.1f median %.1f max %.1f mean %.2f SD %.2f" % (
    N, N - fails, fails, held, min(ms), st.median(ms), max(ms), st.mean(ms), st.pstdev(ms)))
out(" | ".join(tx("s", ["WDI"]))); tx("x", ["dose off"], 2.0)
