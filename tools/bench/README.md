# Bench host scripts

These Python scripts ran the ESP32-S3 bench board from a laptop over a USB cable. They wrote the raw logs shown on the [bench record](https://sangalehimanshuongit.github.io/TwinCare/). Raw logs matter because anyone can check our charts against what the board actually reported. The scripts use only Python's built-in library, with no extra packages, so they run on macOS or Linux. They talk to the board's serial port at 115200 baud, a standard serial speed.

| Script | What it does | Log it wrote |
|---|---|---|
| `ser.py` | Sends commands to the board and logs every reply with a time stamp | `docs/data/cut50_2026-11-24.log` (50 forced freezes, 24 Nov 2026) |
| `soak.py` | Runs a soak test, a long run under normal conditions that looks for false cuts (cuts when nothing is wrong). It keeps the dose signal on for a set number of hours and logs the status line once a minute. A false cut shows as faults above 0 or duty (the share of time the dose signal is on) at 0 % | `docs/data/soak_2026-11-24.log` (10 h, 24 to 25 Nov 2026) |
| `cut300.py` | Freezes the software's "still running" pulse 300 times in a row. It logs the cut time of each and whether the cut held after restart. Pass mark, fixed before the run: every cut within 100 ms and held after restart | `docs/data/cut300_2026-11-30.log` (300 of 300 passed, 30 Nov 2026) |

Usage: `python3 ser.py PORT LOGFILE WAIT_S CMD [CMD ...]`, `python3 soak.py PORT LOGFILE HOURS`, `python3 cut300.py PORT LOGFILE N`. PORT is the board's serial device, for example `/dev/cu.usbmodem...` on a Mac.

Timing comes from the board's own clock. A separate instrument times the formal test in Winter 2027.
