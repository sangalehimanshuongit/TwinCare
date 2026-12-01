# Bench host scripts

Python scripts that drove the ESP32-S3 bench board over USB serial and wrote the raw logs on the bench record page. They use only the standard library (raw termios at 115200 baud, no pyserial), so they run on macOS or Linux.

| Script | What it does | Log it wrote |
|---|---|---|
| `ser.py` | Sends commands to the board and logs every reply with a time stamp | `docs/data/cut50_2026-11-24.log` (50 forced stops, 24 Nov 2026) |
| `soak.py` | Runs the board for a set number of hours with the dose line on and logs the status line once a minute. A false cut shows as faults above 0 or duty 0 % | `docs/data/soak_2026-11-24.log` (10 h, 24 to 25 Nov 2026) |
| `cut300.py` | Forces 300 firmware stops in a row and logs the cut time of each and whether the cut held after restart | `docs/data/cut300_2026-11-30.log` (300 of 300 passed, 30 Nov 2026) |

Usage: `python3 ser.py PORT LOGFILE WAIT_S CMD [CMD ...]`, `python3 soak.py PORT LOGFILE HOURS`, `python3 cut300.py PORT LOGFILE N`. PORT is the board's serial device, for example `/dev/cu.usbmodem...` on a Mac.

Timing comes from the board's own clock. A separate instrument times the formal test in Winter 2027.
