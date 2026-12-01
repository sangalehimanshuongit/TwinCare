# VT-05b: the guard on the board against the desktop build

VT-05b runs the same `guard.c` on the ESP32-S3 board and on a desktop build, sends both the same command stream over serial and compares every reply: the accept or refuse code and the parsed dose bits. Method and pass marks were written in each run's protocol before the run.

| Folder | Date | Commands | Unsafe let through on the board | Result |
|---|---|---|---|---|
| `run1/` | 30 Nov 2026 | 50,020 | 0 of 25,790 | Fail. 29 doses sent as "-0.0" were parsed with a different sign on the board and the desktop. Every decision matched. It also accepted 208 commands at the MAP band edge that the written rules refuse |
| `run2/` | 30 Nov 2026 | 60,020 | 0 of 30,586 | Pass. A shared parse step turns -0.0 into +0.0 and the band-edge rule follows the written rules |

Each run folder holds the harness (`vt05b_run.py` or `vt05b_run2.py`), the protocol, the results and the firmware it flashed (`fw/src/guard.c`, `guard.h`, `main.cpp`, `fw/platformio.ini`) with the desktop wrapper `fw/host/guard_desktop.c`. `patient_sim.h` is the same file as `firmware/board/src/patient_sim.h`.

Rerun: copy `firmware/board/src/patient_sim.h` into `fw/src/`, then `python3 vt05b_run.py PORT` (or `--desktop-only` for the desktop half). The harness reads its command generators from `tests/vt05/vt05_rerun.py`. The runs used the 26 Nov copy of that file.

Edited for publication: private repository names and local paths are replaced. Counts, code and results are unchanged.
