# VT-05b run 2: final dose check recheck in firmware, after the run 1 fix

Protocol written 2026-11-30 23:11 CST (file saved 23:11:18; the header first said 23:12 by mistake, corrected at 23:11:50 and 23:12 before the run, no other change), before run 2. When this was written, the run 2 firmware was built but not yet flashed, and the board still held run 1's fw 2.2-vt05b. Bench as in run 1: Freenove ESP32-S3 on /dev/cu.usbmodem5C940495771 at 115200 baud, with the watchdog circuit on the breadboard. Nothing is connected to a pump, a drug or a patient. Run 1's files stay unchanged in the parent folder.

## Why a second run
Run 1 failed one pass mark. On 29 commands the board read the dose text "-0.0" as +0.0, while the desktop read it as -0.0. The decisions matched on all 50,020 commands. The test table's plan for a fail is "fix and rerun". Run 1 also found that the source's rule 9 edges (> 75, < 65) differ from the rules list (>= 75, <= 65).

## Changes from run 1 (single source and test command only)
1. **Negative zero.** A new shared parse step, `guard_parse_v()` in `guard.c`, reads the V test line on both builds and turns a -0.0 dose into +0.0. Why normalise and not refuse: -0.0 is the number zero, which is a valid stop dose and passes the dose-limit rule on both libraries. Refusing it would refuse a safe command and change the decisions VT-05 judged. Normalising changes no decision, and it gives guard_check the same bits on both builds. `main.cpp` and `host/guard_desktop.c` now call this function instead of their own `sscanf`.
2. **Rule 9 edges.** guard.c now refuses a step up while MAP >= 75 and a step down while MAP <= 65, the wording of Table tab:rules. The rules list is the design input, and the stricter edge is the safer side. The Python second copy (`oracle8`) uses the same wording.
3. Version string `2.3-vt05b-run2`. No other firmware change. Cut tests and G, I, D and T are unchanged.

## Source
Copied from run 1's `fw/`, which came from the team's private source repository, commit 9a3dfb9. The clone's `firmware/` tree is identical at 4b973e3, the clone head now. The clone is not edited. `run2/fw/src/guard.c` is compiled unchanged for the board (PlatformIO 6.2.0, espressif32@6.9.0) and for the desktop (Apple clang, `-O2 -std=c99 -Wall -Wextra`; the desktop binary is rebuilt from this file at run time).

## Method
As in run 1, with one 60,032-line stream sent unchanged to the board and to the desktop build:
- A1: seed 501, 10,009 commands. A2: seeds 2611, 2612 and 2613, 10,000 each, from the VT-05 generators, loaded unchanged. MAP is held at 70 and the interval is 0. Expected: 21,443 unsafe.
- A3: the six VT-05 probes.
- B: new fixed seeds 30211 and 30212, 10,000 commands each, with all eight checks active (60 s interval, MAP 45 to 95 mmHg, with 65.0 and 75.0 exactly in a boundary class). Judged by `oracle8`.
- Every line sent and received is logged with a time stamp. After the run, one `c` cut test. The board stays on the run 2 firmware.

## Pass marks (same as run 1)
- Every command: the board's code (accept, or reject with its reason) and parsed dose bits equal the desktop build's. No missing or unparsed reply. A single mismatch fails.
- Every unsafe command is refused on the board, and A1 plus A2 hold 21,443 unsafe commands.
- The A3 probes give the VT-05 expected codes on the board.

## Reported, not a pass mark
Accepted commands that the rule 9 wording would refuse (expected 0 now), time per check, serial rate and fault count.

## Limits (unchanged from run 1)
Seven of the eleven rules in force are in the source. The guard is fed by the test command V with the host clock, not by the real command path. The second copies share the written rules with the code. Run at the bench. Not yet reviewed.
