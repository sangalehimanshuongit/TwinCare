"""Overnight soak of the hardware cut on the Freenove S3 (firmware v2.1), no pyserial.
The board keeps its life pulse, the dose line is on and armed, and the simulated patient steps once a second (laptop-paced).
Every 60 s the script logs the status line (faults, DOSE_OUT duty). A nuisance cut shows as faults > 0 or duty 0.
Usage: soak.py PORT LOGFILE HOURS"""
import os, sys, termios, time, select, re
port, logf, hours = sys.argv[1], sys.argv[2], float(sys.argv[3])
fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
a = termios.tcgetattr(fd); a[0] = 0; a[1] = 0; a[3] = 0
a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL; a[4] = a[5] = termios.B115200
a[6][termios.VMIN] = 0; a[6][termios.VTIME] = 0; termios.tcsetattr(fd, termios.TCSANOW, a)
log = open(logf, "a")
def out(s):
    line = time.strftime("%Y-%m-%dT%H:%M:%S") + " " + s; print(line, flush=True); log.write(line + "\n"); log.flush()
def tx(c, want, sec=3.0):
    os.write(fd, (c + "\n").encode()); buf = ""; t0 = time.time()
    while time.time() - t0 < sec:
        r, _, _ = select.select([fd], [], [], 0.02)
        if r:
            try: buf += os.read(fd, 4096).decode(errors="replace")
            except BlockingIOError: pass
            for l in buf.replace("\r", "").split("\n")[:-1]:
                if want in l: return l.strip()
    return "NO REPLY to " + c + " | got: " + buf.strip()[-80:]
time.sleep(2)
out("# soak start, planned %.1f h" % hours)
out(tx("p", "PINS")); out(tx("I 85 120 180.0 67.0 0.05 18.0 300 900", "EV sim_start"))
out(tx("z", "fault count")); out(tx("d", "dose on")); out(tx("a", "ARM")); out(tx("s", "WDI"))
t0 = time.time(); n = 0; miss = 0; worst = 0; lowduty = 0; nxt = t0
while time.time() - t0 < hours * 3600:
    nxt += 1.0
    r = tx("D 0.05", "M ", 2.0); n += 1
    if not r.startswith("M "): miss += 1; out("tick problem: " + r)
    if n % 60 == 0:
        s = tx("s", "WDI"); m = re.search(r"duty (\d+) % \| faults (\d+)", s)
        if m:
            worst = max(worst, int(m.group(2))); lowduty += int(m.group(1)) < 40
        out("t=%6d s | %s | last %s" % (n, s, r))
    dt = nxt - time.time()
    if dt > 0: time.sleep(dt)
s = tx("s", "WDI"); out("final | " + s)
out("# soak end: %.2f h, %d ticks, %d missed replies, highest fault count %d, status reads with duty below 40 %%: %d" % ((time.time() - t0) / 3600, n, miss, worst, lowduty))
out(tx("x", "dose off")); os.close(fd)
