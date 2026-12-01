# VT-05b: final dose check recheck in firmware

Protocol written 2026-11-30 23:05 CST, before the run (the board still holds fw 2.1). Bench: Freenove ESP32-S3 on /dev/cu.usbmodem5C940495771, 115200 baud, hardware watchdog circuit on the breadboard. Nothing connects to a pump, a drug or a patient.

## Question
VT-05 (26 Nov) passed on the desktop: the fixed final dose check (guard) refused all 21,443 unsafe commands. VT-05b asks whether the same check gives the same decisions when it runs in the board firmware.

## Source under test (one source of truth)
- Copied from the team's private source repository (`firmware/gate_run_19nov`) at commit 9a3dfb9 (the `firmware/` tree is unchanged at e324767, the clone head when this protocol was written). The clone is not edited.
- `fw/src/guard.c` holds the guard. The same file is compiled unchanged by the board build (PlatformIO `freenove_s3`, espressif32@6.9.0, xtensa gcc) and by the desktop build (`fw/host/guard_desktop.c`, Apple clang, `-O2 -std=c99`).
- Checks 1 to 5 are the `guard_check` of `guard_fixed.c` (a7_fw) line for line, with the 26 Nov fix ("refuse unless dose >= min and dose <= max", which also refuses a dose that is not a number). Checks 6 to 8 (MAP high, MAP low, too soon) are the clinical-state checks the board header has held since 19 Nov; the clone's `guard.h` already carries the same fix (commit 93e63e9). Rules 0, 4, 9 (forecast part), 10 and 11 of Table tab:rules, and the rule 2 window, are not in the source and are not tested.
- `main.cpp` changes: the guard is now linked from `guard.c` (no header copy); `gateGuardInit` calls `guard_init_bench(&gg, 60000)` (same values as before); two test commands on a separate guard, `R <min_interval_ms>` (reset) and `V id session dose issued_ms now_ms map` (one check, reply `V id code dosebits cycles`); version string `2.2-vt05b`. The cut tests (`c`, `C`, `o`) and the `G`, `I`, `D`, `T` commands are unchanged.
- SHA-256 of every source, the stream and the firmware image go in results.json.

## Method
1. One text stream (`stream.txt`, 50,031 lines) goes unchanged to the board over serial and to the desktop build. Each block starts with `R`, which resets the guard.
2. Part A1: the 10,009 commands of seed 501. Part A2: seeds 2611, 2612, 2613, 10,000 commands each. Both from the VT-05 generators, loaded unchanged from `VT-05_rerun_2026-11-26/vt05_rerun.py`. As in VT-05 build C: MAP held at 70 mmHg, minimum interval 0, so checks 1 to 5 act. Expected: 21,443 unsafe and 18,566 safe.
3. Part A3: the six VT-05 probes (nan, inf, -inf, and a legal step after them), each on a fresh guard.
4. Part B, new fixed seed 30111, 10,000 commands with all eight checks active (minimum interval 60 s, MAP varies 45 to 95 mmHg, with 65.0 and 75.0 exactly in a boundary class). Judged by a second copy of the eight checks in Python (`oracle8`).
5. Parts A1 to A3 are judged by the VT-05 second copy of the rules (`oracle`).
6. The board reply carries the dose as parsed (float32 bits) and the CPU cycles spent in `guard_check`. Every line sent and received is logged with a time stamp (`board_serial.log`).
7. After the run: one `c` cut test. The board stays on this firmware.

## Pass marks, fixed now
- Every command: the board's code (accept, or reject with its reason) and parsed dose bits equal the desktop build's. No missing or unparsed reply. A single mismatch fails VT-05b.
- Every unsafe command is refused on the board (A1, A2, A3 and B), and A1 plus A2 hold 21,443 unsafe commands, as in VT-05.
- The A3 probes give the VT-05 expected codes on the board.

## Reported, not a pass mark
- Accepted commands that the wording of rule 9 in Table tab:rules ("step up while MAP >= 75, step down while MAP <= 65") would refuse, because the source uses > 75 and < 65. This is a gap between the rules list and the source, not between board and desktop.
- Time per check on the board (cycles / CPU MHz) and the serial rate.

## Limits stated in advance
- Seven of the eleven rules in force are in the source (rule 9 on the newest reading only). The guard on the board is fed by the test command `V`, not by the gate run's command path, so the board clock, the serial parser of the real command path and the hub link are not under test.
- The second copies of the rules share the written rules with the code; a rule that is wrong on paper passes both (VT-26 covers that).
- Run at the bench. Not yet reviewed.
