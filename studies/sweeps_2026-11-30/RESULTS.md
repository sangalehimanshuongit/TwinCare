# Sweeps study results, 30 Nov 2026

Desktop simulation on a software model. These are verification results on a model, not clinical validation and not treatment guidance. Method and pass rules: `PROTOCOL.md`, written 22:50 CST before any run. Each verdict below applies the rule fixed in that file. No rule was changed after the data came in.

Shared settings: 1,000-patient population from `full/robustness/common.py` (seed 501013). The four bench scenarios run 2 h each. The DT rule is `bench.TwinRule` with K-hat 100, delay 120 s, lag 180 s and twin updates off. Intervals are 95 % patient bootstraps (2,000 draws, seed 20261130). The existing model code was imported unchanged. `bench.MAX_STEP` and `bench.HIGH` were set only at run time.

Run times on an 8-core Mac: Row 8 took 126 s, VT-02 took 5 s, VT-18 took 540 s and the VT-20 proxy took 50 s.

## Row 8. Step-size sweep (1,000 patients x 4 scenarios x 5 steps x 3 rules = 60,000 flights)

Mean per patient. "Changes" counts dose changes per 2 h flight.

| Rule | Step | In band % | Below 65 % | Above 75 % | Overshoot mmHg | Changes |
|---|---:|---:|---:|---:|---:|---:|
| DT rule (bench form) | 0.01 | 57.9 | 29.2 | 12.9 | 8.6 | 37.8 |
| | 0.02 | 61.5 | 24.3 | 14.2 | 9.1 | 27.6 |
| | **0.03** | **62.6** | **22.8** | **14.6** | **9.3** | **23.3** |
| | 0.05 | 63.5 | 21.5 | 15.1 | 9.4 | 20.3 |
| | 0.08 | 63.9 | 20.8 | 15.3 | 9.5 | 19.7 |
| Reactive stepping relay | 0.01 | 59.3 | 26.5 | 14.1 | 9.1 | 45.6 |
| | 0.02 | 60.9 | 22.2 | 16.9 | 10.2 | 40.5 |
| | **0.03** | **59.3** | **21.7** | **19.0** | **11.1** | **40.3** |
| | 0.05 | 54.9 | 22.6 | 22.5 | 12.8 | 41.4 |
| | 0.08 | 50.2 | 23.9 | 25.9 | 14.9 | 42.4 |

Paired against 0.03 for the DT rule (bench form), in-band points:
- 0.01: -4.67 (-4.93 to -4.41)
- 0.02: -1.12 (-1.22 to -1.01)
- 0.05: +0.85 (+0.72 to +0.99)
- 0.08: +1.29 (+1.10 to +1.47)

The fixed-step form (the literal form of Equation eq:rule) gives the same numbers within 0.2 points. Its 0.08 step scores +1.40 (+1.17 to +1.64).

**Verdict by the fixed rule.**
- DT rule, both forms: **0.03 not supported.** A step of 0.08 gains more than 1 point in band with its interval above 0, and it does not raise time below 65 (-1.94 points). It does raise time above 75 by +0.65 (+0.56 to +0.76). 0.05 gains 0.85 points, under the 1-point threshold.
- Reactive relay: **0.03 supported.** 0.02 gains +1.61 points but raises time below 65 by +0.48 (+0.32 to +0.63), so the rule excludes it.

**Plain reading.**
- For the DT rule, smaller steps are clearly worse: 0.01 loses 4.7 points and adds 6.4 points below 65.
- Larger steps buy about 1 point in band, at the cost of more time above 75 and a bigger single move. 0.03 sits near the knee.
- Steps above 0.03 would be refused by the firmware guard (max_step 0.03). They ran here with no guard.
- The 0.03 choice is defensible as a cautious knee, but the model does not show it is optimal for time in band.

## VT-02. Dose steps against recorded rate changes

Recorded: 57 norepinephrine increases with matched moments. Mean step 0.033 ug/kg/min, median 0.024. Net recorded change 2.5 mmHg (0.3 to 4.8).

- SP default (K 85, Td 120 s, tau 180 s; mean unit response over 300 to 599 s is 0.820): simulated mean change at the recorded step sizes is **2.30 mmHg**, or 2.20 on all 69 increases. A 0.03 step gives 2.09 mmHg. The K = 0 patient gives 0, so it fails the check as it should. **Verdict: pass.**
- Sensitivity range inside 0.3 to 4.8 at the recorded step sizes: K 11 to 177 at Td 120 s, K 10 to 167 at 60 s, K 12 to 194 at 180 s. For a 0.03 step the range is K 12 to 195 at Td 120 s.
- Outside the range at Td 120 s:
  - Recorded steps: K 200 and 250.
  - 0.03 step: K 12, 200 and 250.
  - 0.05 step: K 150 and above.
  - 0.08 step: K 77 and above.
  - Small steps (0.01 to 0.016) at K 12 to 20 fall below 0.3.
- Patient B (1,000 patients, recorded step sizes, noise-free):
  - 93.1 % inside the range, 5.6 % above, 1.3 % below.
  - Median 2.17 mmHg, 5th to 95th percentile 0.68 to 4.85.
  - The first patient above 4.8 has sensitivity 152.
  - With a 0.03 step, 93.8 % are inside.
- Caveat: the 0.3 to 4.8 range was set after seeing the same VitalDB data (DI-15 says so). This is a plausibility check, not independent evidence. VT-22 remains the confirmatory test.

## VT-18. Delay sweep (200 patients)

**Part A, the DI-20 mark** (8 delays x 7 settings x 2 forms x 4 scenarios = 89,600 flights). At each delay D the DT is set for the line (FOPDT equivalent of the nominal patient: delay 77 to 524 s, lag 164 to 260 s). The mark is met only if the 95 % interval of each 20 % change stays within ±1 point.

| D (s) | Base in band % | Delay x0.8 | Delay x1.2 | Half-life x0.8 | Half-life x1.2 | Sensitivity x0.8 | Sensitivity x1.2 |
|---|---:|---|---|---|---|---|---|
| 60 | 64.9 | +0.27 | -0.33 | +0.47 | -0.50 | **-1.50 (-1.88, -1.11)** | +0.58 |
| 120 | 62.8 | +0.55 | -0.51 | +0.32 | -0.46 | **-1.39 (-1.77, -1.00)** | +0.59 |
| 180 | 61.2 | +0.64 | -0.72 | +0.28 | -0.45 | **-1.46** | +0.57 |
| 240 | 59.6 | +0.85 (hi 1.02) | -0.79 | +0.44 | -0.41 | **-1.45** | +0.71 |
| 300 | 58.2 | +0.87 (hi 1.04) | -0.95 (lo -1.12) | +0.40 | -0.38 | **-1.51** | +0.74 (hi 1.01) |
| 360 | 57.0 | +0.92 (hi 1.11) | **-1.15** | +0.38 | -0.46 | **-1.57** | +0.70 |
| 420 | 55.8 | **+1.03** | **-1.31** | +0.35 | -0.52 | **-1.62** | +0.75 (hi 1.05) |
| 480 | 54.6 | **+1.16** | **-1.49** | +0.38 | -0.44 | **-1.66** | +0.72 (hi 1.02) |

The table shows the bench form. The fixed-step form agrees within 0.1 point.

**Verdict: fail at every delay from 60 to 480 s, in both forms.**
- A 20 % less sensitive patient costs 1.4 to 1.7 points in band, with the interval beyond -1 at every delay.
- Delay and lag changes alone stay within ±1 point only for D = 60 to 180 s. At 240 s the upper bound of delay x0.8 is 1.02 (1.003 in the fixed form).
- This contradicts the report's basis for DI-20 ("0.53 points at most" in the 13 Nov tolerance study). That study perturbed one nominal patient over 100 seeds. This run perturbs 200 drawn patients.
- Time in band also falls steadily with line delay, from 64.9 % at 60 s to 54.6 % at 480 s.

**Part B, safety map** (8 delays x 5 half-lives x 2 DT settings x 2 forms x 4 scenarios = 128,000 flights).

**Verdict by the fixed rule: no cell is safe.**
- The 95th percentile of loop-made low time was 581 to 1,201 s per 2 h flight in every cell. The limit is 72 s. This includes the matched DT at the default 120 s and 2.08 min.
- The mean was 222 to 506 s.
- Reversals ran at 2.2 to 3.7 per hour.

**Limit of this metric, stated plainly.**
- The measure was "MAP < 65 within 600 s after a loop down-step". It did not separate stacking from wander and disturbance lows. Overall time below 65 was already 21 to 32 % in these scenarios.
- So Part B cannot locate a stacking boundary. Its fail means only that the pre-set measure is over 72 s everywhere, not that stacking was shown.
- One pattern is visible. At long line delays the matched setting has more loop-made low time than the fixed 120 s setting (D 480, half-life 2.08: mean 504 s against 277 s) and more time below 65 (30.7 % against 26.9 %).
- A sound stacking test needs a counterfactual run, for example the same flight with dose decreases held back, written before running.

## VT-20. Five dosing rules: **not run as specified**

What is missing from the code:
- the proportional stepping rule (g x error every 60 s, at 0.03 and 0.016 per 5 mmHg);
- its 20 % gain-error copy;
- a clinician model with and without the display. `fly_approval` holds only a clinician who approves every proposal after a fixed delay.

No new rule was written, so nothing is invented.

**Proxy with existing bench rules** (200 patients x 4 scenarios x 7 rules x 2 band tops = 11,200 flights). This is labelled as a proxy, not VT-20.

| Rule | In band, top 75 | Below 65 | In band, top 85 | Below 65 |
|---|---:|---:|---:|---:|
| DT rule (bench form) | 62.6 | 23.1 | 79.5 | 17.5 |
| DT rule (fixed-step form) | 62.6 | 23.1 | 79.5 | 17.5 |
| Reactive stepping relay | 59.6 | 21.7 | 83.1 | 13.0 |
| PID | 63.0 | 22.3 | 77.0 | 22.3 |
| Fixed wait | 56.4 | 31.3 | 73.1 | 25.0 |
| Reckless AI | 49.4 | 22.6 | 71.3 | 22.6 |
| DT via clinician, 120 s approval | 58.6 | 27.3 | 75.1 | 22.0 |

DT minus Reactive, in-band points:

| Comparison | Top 75 | Top 85 |
|---|---|---|
| DT rule (bench form) | +3.03 (+1.75 to +4.28): no-worse **pass** | -3.62 (-4.25 to -2.96): **pass** (lower bound above -5) |
| DT via clinician, 120 s | -0.96 (-2.41 to +0.43): **pass** | -7.96 (-8.73 to -7.16): **fail** |

Reckless worst on time in band:
- Top 75: **yes**. Every paired interval lies below 0. The closest rule is fixed wait at -7.07 (-9.61 to -4.75).
- Top 85: **no**. Against fixed wait the difference is -1.78 (-4.15 to +0.44).
- On time below 65, the reckless rule is not worst at either band top. Fixed wait is worse.

## Files

`PROTOCOL.md`, `RESULTS.md`, `results.json` (merged), `sw_common.py`, `row8_step.py`, `vt02_steps.py`, `vt18_delay.py`, `vt20_proxy.py`, `merge_results.py`, the per-study JSON files (`row8.json`, `vt02.json`, `vt18.json`, `vt20_proxy.json`), the flight CSVs and `vt18_stdout.txt`.
