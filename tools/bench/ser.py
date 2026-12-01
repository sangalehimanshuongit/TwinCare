"""Minimal serial helper for the Freenove S3 bench (no pyserial): open the port raw at 115200, send lines, log replies.
Usage: ser.py PORT LOGFILE WAIT_S CMD [CMD ...]   Each CMD is sent, then replies are read for WAIT_S seconds."""
import os, sys, termios, time, select
port, logf, wait = sys.argv[1], sys.argv[2], float(sys.argv[3]); cmds = sys.argv[4:]
fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
a = termios.tcgetattr(fd)
a[0] = 0; a[1] = 0; a[3] = 0
a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
a[4] = a[5] = termios.B115200
a[6][termios.VMIN] = 0; a[6][termios.VTIME] = 0
termios.tcsetattr(fd, termios.TCSANOW, a)
def read_for(sec):
    buf = b""; t0 = time.time()
    while time.time() - t0 < sec:
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            try: buf += os.read(fd, 4096)
            except BlockingIOError: pass
    return buf.decode(errors="replace")
log = open(logf, "a")
def out(s):
    for l in s.replace("\r", "").split("\n"):
        if l.strip():
            line = time.strftime("%Y-%m-%dT%H:%M:%S") + " " + l
            print(line); log.write(line + "\n")
    log.flush()
out("# open " + port); out(read_for(2.0))
for c in cmds:
    out("> " + c); os.write(fd, (c + "\n").encode()); out(read_for(wait))
os.close(fd)
