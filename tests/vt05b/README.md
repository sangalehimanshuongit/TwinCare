# VT-05b: the guard on the board against the laptop build

VT-05b (verification test 5b) checks that the dose guard behaves the same on the ESP32-S3 board as on a laptop. This matters because the laptop tests in VT-05 only count if the board runs the guard the same way. The test runs the same `guard.c` on both. A harness (a test program) sends both the same command stream over a serial cable and compares every reply. It compares the accept or refuse code, and the dose value as each one read it, bit for bit. The method and pass marks were written in each run's protocol before the run.

| Folder | Date | Commands | Unsafe let through on the board | Result |
|---|---|---|---|---|
| `run1/` | 30 Nov 2026 | 50,020 | 0 of 25,790 | Fail. For 29 doses sent as "-0.0" (negative zero), the board and the laptop read the sign differently. Every decision still matched. It also accepted 208 dose changes with blood pressure exactly on the edge of the target range, which the written rules refuse |
| `run2/` | 30 Nov 2026 | 60,020 | 0 of 30,586 | Pass. A shared reading step now turns -0.0 into +0.0, and the range-edge rule follows the written rules |

Each run folder holds the harness (`vt05b_run.py` or `vt05b_run2.py`), the protocol, the results and the firmware it loaded onto the board (`fw/src/guard.c`, `guard.h`, `main.cpp`, `fw/platformio.ini`). It also holds the laptop wrapper `fw/host/guard_desktop.c`. `patient_sim.h` is the same file as `firmware/board/src/patient_sim.h`.

Rerun: copy `firmware/board/src/patient_sim.h` into `fw/src/`, then run `python3 vt05b_run.py PORT`, where PORT is the board's serial device. Add `--desktop-only` to run only the laptop half. The harness reads its command generators from `tests/vt05/vt05_rerun.py`. The runs used the 26 Nov copy of that file.

Edited for publication: private repository names and local paths are replaced. Counts, code and results are unchanged.
