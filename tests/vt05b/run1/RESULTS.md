# VT-05b: final dose check recheck in firmware, result

**Result: FAIL against the pass mark set in PROTOCOL.md**, on one item: the dose the board parsed differed in sign from the desktop on 29 of 50,020 commands. All 29 were the dose text "-0.0". The board read it as +0.0 and the desktop read it as -0.0. The accept or reject decision and its reason matched on every command, those 29 included.

Run on 30 November 2026 from 23:04:37 to 23:08:48 CST, after the protocol (23:05 CST, written while the board still held fw 2.1). Freenove ESP32-S3 (MAC 44:b1:76:c8:38:38, 240 MHz) on /dev/cu.usbmodem5C940495771, with the watchdog circuit on the breadboard. Nothing was connected to a pump, a drug or a patient.

## Build
- Build ID: `source@9a3dfb9+src:974b2d774f84`. The source was copied from the team's private source repository, commit 9a3dfb9. The `firmware/` tree is identical at e324767, the clone head at run time. The suffix is the SHA-256 of platformio.ini, guard.c, guard.h, main.cpp and patient_sim.h. The SHA-256 of each file and of the stream is in results.json.
- `fw/src/guard.c` is the single source. The board build used PlatformIO 6.2.0, espressif32@6.9.0 and xtensa gcc, and compiled `guard.c.o` as C. The desktop build used Apple clang 21, `-O2 -std=c99 -Wall -Wextra`, with 0 warnings.
- Firmware image SHA-256: 53a6855b2b53b386067da1800c6314c9f82205214c67ad6c85899b4f7116a483. Flashing took one attempt and esptool verified the hash.

## Counts (board)
| Part | Commands | Unsafe refused | Safe passed | Code differs from desktop | Wrong reason vs second copy | Not-finite doses refused |
|---|---:|---:|---:|---:|---:|---:|
| A1, seed 501 | 10,009 | 5,030 of 5,030 | 4,979 of 4,979 | 0 | 0 | none sent |
| A2, seeds 2611 to 2613 | 30,000 | 16,413 of 16,413 | 13,587 of 13,587 | 0 | 0 | 2,725 of 2,725 |
| A3, six probes | 11 | 9 of 9 | 2 of 2 | 0 | 0 | 8 of 8 |
| B, seed 30111, eight checks | 10,000 | 4,338 of 4,338 | 5,662 of 5,662 | 0 | 0 | 511 of 511 |
| **All** | **50,020** | **25,790 of 25,790** | **24,230 of 24,230** | **0** | **0** | |

A1 and A2 hold 21,443 unsafe commands, the VT-05 count. The board gave the VT-05 expected codes on all six probes. In Part B the board refused 381 commands for MAP high, 418 for MAP low and 592 for arriving too soon, and every one matched the desktop.

## Pass marks
- Board equals desktop on code and parsed dose bits for every command, with no missing reply: **not met**. Codes matched on 50,020 of 50,020 commands. Parsed bits matched on 49,991. The 29 differences are listed in results.json (`mismatch_examples`). No reply was missing and no line was stray.
- Every unsafe command refused on the board, with 21,443 in A1 plus A2: **met**.
- Probes give the VT-05 codes on the board: **met**.

## Cause of the failed item
The generators round small negative doses to -0.0. Newlib `sscanf("%f")` on the board drops the sign of zero, and macOS libc keeps it. The difference sits in the text parser of the `V` test command and in the C library. It is not in `guard.c`. A dose of -0.0 and a dose of +0.0 pass the same rules (both are >= 0 and both equal 0), so no decision changed. The pass mark was set before the run, so the result stays a fail.

## Reported, not a pass mark
- **Rules list against the source.** Table tab:rules words rule 9 as a step up while MAP >= 75 or a step down while MAP <= 65. The source uses > 75 and < 65. In Part B the board accepted 208 commands at exactly 75.0 or 65.0 mmHg that the table's wording would refuse. Board and desktop agree on these.
- **Time per check on the board.** guard_check took a median of 3.9 µs (p99 6.4 µs, max 22.3 µs, n = 50,020, CPU cycles at 240 MHz). The serial link carried 50,031 lines in 244 s, about 205 commands per second at 115200 baud.
- **Watchdog.** The fault count was 0 before and after the campaign. One `c` cut test at 23:09:17 gave PASS: WDO_N low after 65.6 ms, DOSE_OUT low after 65.6 ms, and the cut held after restart. The fault count then read 1, the fault that test caused on purpose.
- **Board state.** The board is left on fw 2.2-vt05b.

## What this run does not show
- The source holds seven of the eleven rules in force, and rule 9 only on the newest reading. Rules 0, 4, 9 (forecast), 10 and 11, and the rule 2 window, did not run.
- The guard ran through the test command `V` with the host's clock. The real command path, the board clock and the hub link were not tested.
- The second copies of the rules share the written rules with the code (VT-26 covers that).

## Suggested fix and rerun (not done)
Make the parse the same on both builds before the guard runs: normalise -0.0 to +0.0 in a shared parse function inside the single source, or send the dose as float32 bits. Then rerun under a new time-stamped protocol. Until a rerun passes, the VT-05 row keeps its desktop-only label.

## Files
PROTOCOL.md, vt05b_run.py, results.json, stream.txt (every line sent), board_serial.log (every line sent and received, time-stamped), board_replies.txt, desktop_replies.txt, build.log, flash.log, smoke.log, cut_test.log, fw/ (sources and build).

## Rerun
    python3 vt05b_run.py /dev/cu.usbmodem5C940495771

**Review.** Run at the bench. Not yet reviewed.
