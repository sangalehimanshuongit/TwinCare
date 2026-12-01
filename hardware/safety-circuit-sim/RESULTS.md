# TwinCare v1.1 safety circuit: simulation results (17 Nov 2026)

**Verdict: the design works as drawn.** All 27 functional checks pass at the typ, min and max timing corners. One design limit (check 8) and three document errors are listed below. The live bench fault is a build fault, not a design fault.

Method: behavioural time-stepped model (5 us step), `sim.py`, run with `.venv/bin/python sim.py`. Raw numbers in `results.json`, waveforms in `waves.png`. ngspice was not needed: every node is a logic level or a static DC level. This is a logic and timing model. It does not model breadboard parasitics, supply noise or ESD damage.

## 1. Netlist check (guide.tex tables vs bb.tex vs datasheets)

| Item | guide.tex | bb.tex | Datasheet | Result |
|---|---|---|---|---|
| U2 MAX6746 pins | 1 MR, 2 SWT, 3 SRT, 4 GND, 5 WDS, 6 WDI, 7 RESET, 8 VCC | cols 8-11, pin 1 lower left | same (19-2530 pin configuration) | match |
| U2 output type | push-pull, no pull-up | none fitted | MAX6746 = push-pull (selector guide) | match |
| U2 MR, WDS | MR to 3V3, WDS to GND | same | MR has 20 k internal pull-up, WDS low = normal mode | match |
| U3 74HC74 half 1 | 1 CLR = WDO_N, 2 D = 3V3, 3 CLK = ARM + R6, 4 PRE = 3V3, 5 Q | same | 1 CLR, 2 D, 3 CLK, 4 PRE, 5 Q, 7 GND, 14 VCC | match |
| U3 unused half | 10, 13 to +; 11, 12 to - | same | 10 2PRE, 11 2CLK, 12 2D, 13 2CLR | all tied, no float |
| U4 74HC08 | 1 = Q, 2 = PWM + R1, 3-4 link, 5 = OVR_N + R3, 6 = DOSE_OUT | same | 1A 1B 1Y 2A 2B 2Y | match |
| U4 unused gates | 9, 10, 12, 13 to - | same | 3A 3B 4A 4B | all tied, no float |
| Pulls | R1, R2, R6 100 k to GND; R3 10 k to 3V3 | same | - | no missing pull |
| LEDs | D1: pin 6, R4, anode, cathode GND. D2: 3V3, R5, anode, cathode WDO_N | same | - | match |
| S1 | middle = OVR_N, col 45 = GND | same | - | match |
| Firmware pins | GPIO4 PWM, 5 WDI, 6 ARM, 7 DOSE_OUT, 15 OVR_N, 16 WDO_N | same | main.cpp | match |

No wrong pin, floating input, missing pull or wrong rail in the design.

## 2. MAX6746 timing

Formula (datasheet): **t_WD = 5.06e6 x C_SWT**, **t_RP = 5.06e6 x C_SRT** (seconds, farads). Datasheet table at 1.5 nF: 5.692 / 7.590 / 9.487 ms, so the chip spread is -25 % / +25 %. Capacitors add +/-10 %.

| | Formula | Typ | Chip spread | With +/-10 % caps |
|---|---|---|---|---|
| t_WD (C1 = 13.2 nF) | 5.06 x 13.2 | **66.8 ms** | 50.1 to 83.5 ms | **45.1 to 91.8 ms** |
| t_RP (C2 = 10 nF) | 5.06 x 10 | **50.6 ms** | 38.0 to 63.3 ms | **34.2 to 69.6 ms** |

- 20 ms WDI period: margin 25.1 ms at the shortest wait. One missed pulse (40 ms gap) is tolerated, two are not. Margin over the 40.4 ms flash-write gap: 4.7 ms.
- 100 ms cut limit: worst case 91.8 ms, margin 8.2 ms. Holds while measured C1 <= 15.8 nF (100 / (5.06 x 1.25)).
- WDI pulse 20 us vs 300 ns minimum: pass. Falling edge clears the timer, as the firmware assumes.

## 3. Scenarios (expected vs simulated)

| # | Scenario | Expected | Simulated (typ / min / max) | Result |
|---|---|---|---|---|
| 1 | Power-up, worst case (latch wakes set, PWM stuck high) | DOSE_OUT high 0 us | 0 us / 0 us / 0 us. U2 holds CLR low 50.6 ms, then repeats until WDI starts | PASS |
| 2a | Dose on, not armed | duty 0 % | 0.0 % | PASS |
| 2b | Arm + dose on | duty 50 %, 1 kHz | 50.0 % | PASS |
| 3 | Dose off | duty 0 % | 0.0 % | PASS |
| 4a | WDI frozen: cut time from last WDI falling edge | <= 100 ms | 66.9 / 45.2 / 91.9 ms | PASS |
| 4b | WDI resumes, no re-arm | 0 % for 500 ms, WDO_N = 1 | 0.0 %, WDO_N high | PASS |
| 4c | Re-arm | duty 50 % | 50.0 % | PASS |
| 5 | S1 closed | duty 0 %, OVR_N 0 V | 0.0 %, 0.00 V (0.33 mA in R3) | PASS |
| 6 | S1 open | OVR_N 3.3 V, dose returns without re-arm | 3.29 V, 50.0 % | PASS |
| 7 | No false trip, WDI every 20 ms | 0 faults | 0 faults | PASS |
| 8 | ARM edge between reset pulses, WDI still frozen | cut holds | dose passes up to 91.3 ms per ARM edge | DESIGN LIMIT |

LED states:

| LED | On when | Current | Off when |
|---|---|---|---|
| D1 amber | DOSE_OUT high: armed AND dose on AND S1 open. Half brightness at 50 % duty | 3.6 mA typ (2.4 mA worst) | boot, not armed, dose off, S1 override, after a watchdog cut |
| D2 red | WDO_N low: flashes 50.6 ms on / 66.8 ms off from power-on until the first WDI pulse, and while WDI is frozen | 1.3 mA | WDI running |

Levels: DOSE_OUT high under the D1 load is 3.09 V typ, 2.69 V worst, above the ESP32 input minimum of 2.48 V. D2 draws 1.3 mA against the U2 low-level test current of 1.2 mA: WDO_N low stays near 0.3 V, well under the 74HC74 low threshold of about 1.0 V.

## 4. Defects and fixes

| # | Defect | Severity | Fix |
|---|---|---|---|
| D1 | guide.tex uses 4.94e6 for t_WD and t_RP. The datasheet says 5.06e6. Typ values read 65.2 and 49.4 ms and should read 66.8 and 50.6 ms. The stated limits (45.1 to 91.8, 34.2 to 69.6 ms) are already right | Document | Change the constant in "Why the timing works" and in the capacitor step ("t_WD in ms = 5.06 x C1 in nF") |
| D2 | Latch can be re-armed while WDI is still frozen. Each ARM edge after a reset pulse passes the dose for up to t_WD (91.8 ms). ARM comes from the same firmware the watchdog distrusts | Design limit | For v2: take ARM from a clinician push-button, or gate ARM so it needs a healthy WDI. For v1: state it as a known limit. The `o` test already relies on it |
| D3 | Cut-time margin is 8.2 ms at the worst corner | Watch | Record measured C1. Reject C1 above 15.8 nF |
| D4 | bb.tex comment labels U4 col 33 as 4A and col 34 as 4B. They are 4B (pin 13) and 4A (pin 12) | Cosmetic | Swap the comment. Wiring is unaffected |
| D5 | MB-102 rails often split at the centre. R3 (col 35), U4 GND (col 38), S1 (col 45) and D1 (col 52) all sit on the right half, and the rail links are at col 1 only. The guide warns of this in one sentence | Build risk | Make the centre links a checked step in the inspect box |

## 5. Bench fault diagnosis

Observed: S1 open, dose off, OVR_N reads 0, DOSE_OUT 41 % duty, WDO_N 1, faults 0, U4 pin 5 and GPIO15 at millivolts, amber LED on.

What the readings prove:
- U2 and U3 work (WDO_N 1, faults 0). Everything wrong sits on U4, S1, R3 and D1, all right of column 31.
- A powered 74HC08 with pin 5 low cannot drive pin 6 high. So D1 is not lit by the gate, or U4 has no valid supply.
- 41 % with the dose off is not the 1 kHz PWM. It is a pin read at an undefined level: a node near 1.8 V, or mains hum on a floating node.

Ranked causes:

| Rank | Cause | Fits | Does not fit |
|---|---|---|---|
| 1 | Column slip at U4 cols 36/37: the R3 pull-up feeds the DOSE_OUT net (orange, R4, D1) and the white OVR_N wire sits on pin 6. Simulated: R3 drives D1 at 0.15 mA (dim but lit), TP1 sits at 1.80 V inside the ESP32 undefined band (0.83 to 2.48 V), and pin 6 (low) holds GPIO15 at 0 V | LED on, 41 %, OVR_N 0, GPIO15 mV | "pin 5 mV" only if the probe was on the leg with the white wire |
| 2 | Right-half rails open (MB-102 centre split): R3 has no 3V3, so OVR_N floats and a meter reads mV. U4 pin 7, S1 and the D1 cathode have no ground, so U4 output is undefined | OVR_N 0, mV readings, left half healthy | LED on is not predicted by ideal logic |
| 3 | S1 really closed: black wire on col 43 instead of col 45, or slider sense reversed | OVR_N 0, mV readings | LED on, 41 % |
| 4 | Wrong or damaged chip in U4 (74HC00 or 74HC74 from the same bin), or pin 3 to 4 link missing with a floating input | LED on, toggling output | needs a second fault for OVR_N |

**Single separating measurement:** meter on DC volts, black probe on the Freenove GND header pin itself (not a rail), red probe on TP1. Then touch U4 pin 7 and pin 14 on the chip legs with the same reference.

| TP1 | U4 pin 7 / pin 14 | Conclusion |
|---|---|---|
| steady 1.7 to 1.9 V | 0 V / 3.3 V | Cause 1. Move R3 and the white wire to col 36, orange to col 37 |
| any | pin 7 above 0.1 V or pin 14 below 3.2 V | Cause 2. Link the rail halves |
| 0 V or 3 V, changing | 0 V / 3.3 V | Cause 4. Read the chip marking, check the 34-35 link |
| 0 V | 0 V / 3.3 V, and S1 col 44 to col 45 beeps | Cause 3 |

Unplug USB before moving any wire.

## Files

- `sim.py`: model and checks (exit code 0 = all functional checks pass)
- `results.json`: every number above
- `waves.png`: six stacked logic traces against time in ms (WDI, WDO_N, ARM, DOSE_EN, OVR_N, DOSE_OUT), typ corner. It shows the reset pulses at power-up, the dose following ARM, the override gap, the watchdog cut after WDI freezes and the cut holding until the second ARM pulse
- `datasheet/MAX6746-MAX6753.pdf`: source for pinout, output type and formulas
