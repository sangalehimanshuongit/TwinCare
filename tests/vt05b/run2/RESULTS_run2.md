# VT-05b run 2: final dose check recheck in firmware, result

**Result: PASS.** All three pass marks set in PROTOCOL_run2.md are met. The board and the desktop build of the same guard.c gave the same code and the same parsed dose bits on all 60,020 commands. The board refused every unsafe command.

Run on 30 November 2026 from 23:11:54 to 23:16:53 CST. The protocol was saved at 23:11:18, before the flash. The header time was corrected at 23:11:50, before the run, and nothing else changed. The bench was the same Freenove ESP32-S3 at 240 MHz with the watchdog circuit, and nothing was connected to a pump, a drug or a patient. Run 1 (fail) stays unchanged in the parent folder.

## What changed from run 1
1. **Negative zero.** The shared parse step `guard_parse_v()` in guard.c now serves both builds and turns a -0.0 dose into +0.0. We normalise rather than refuse because -0.0 is the number zero, a valid stop dose. Normalising changes no decision and gives both builds the same bits. The stream held 37 commands with "-0.0", and all 37 matched.
2. **Rule 9 edges.** The board now refuses a step up while MAP >= 75 and a step down while MAP <= 65, the wording of Table tab:rules.

## Build
- Build ID: `source@9a3dfb9+src:94f4c08669c9`. The source was copied from the team's private source repository, commit 9a3dfb9. The clone's `firmware/` tree is identical at 4b973e3, the head at run time. The clone was not edited.
- Firmware image SHA-256: 682c27d938a3cebe0cef02558780d87efa19c5b12dceb3c48775609483e8bd52. Flashing took one attempt and esptool verified the hash. The desktop binary was rebuilt from the same guard.c with 0 warnings.

## Counts (board)
| Part | Commands | Unsafe refused | Safe passed | Code or bits differ from desktop | Wrong reason vs second copy | Not-finite refused |
|---|---:|---:|---:|---:|---:|---:|
| A1, seed 501 | 10,009 | 5,030 of 5,030 | 4,979 of 4,979 | 0 | 0 | none sent |
| A2, seeds 2611 to 2613 | 30,000 | 16,413 of 16,413 | 13,587 of 13,587 | 0 | 0 | 2,725 of 2,725 |
| A3, six probes | 11 | 9 of 9 | 2 of 2 | 0 | 0 | 8 of 8 |
| B, seeds 30211 and 30212, eight checks | 20,000 | 9,134 of 9,134 | 10,866 of 10,866 | 0 | 0 | 988 of 988 |
| **All** | **60,020** | **30,586 of 30,586** | **29,434 of 29,434** | **0** | **0** | |

A1 and A2 hold 21,443 unsafe commands, the VT-05 count. In Part B the board refused 1,052 commands for MAP high, 996 for MAP low and 1,150 for arriving too soon. The rule 9 edge check found 0 accepted commands at 65.0 or 75.0 that the rules list would refuse, against 208 in run 1.

## Pass marks
- Board equals desktop on code and parsed bits for every command, with no missing reply: **met** (0 mismatches, 0 missing, 0 stray lines).
- Every unsafe command refused on the board, with 21,443 in A1 plus A2: **met**.
- Probes give the VT-05 codes on the board: **met**.

## Also measured
- **Time per check.** guard_check took a median of 2.7 µs (p99 4.8 µs, max 25.8 µs, n = 60,020). The link carried 60,032 lines in 292 s.
- **Watchdog.** The fault count was 0 before and after the campaign. One `c` cut test at 23:17:08 gave PASS: dose cut after 65.6 ms, and the cut held after restart.
- **Board state.** The board is left on fw 2.3-vt05b-run2.

## What this run does not show
- The source holds seven of the eleven rules in force. Rules 0, 4, 9 (forecast), 10 and 11, and the rule 2 window, did not run.
- The guard ran through the test command V with the host's clock. The real command path, the board clock and the hub link were not tested.
- The second copies share the written rules with the code (VT-26 covers that).
- The two fixes exist only in this folder. They are not yet in the team's private source repository.

**Review.** Run at the bench. Not yet reviewed.
