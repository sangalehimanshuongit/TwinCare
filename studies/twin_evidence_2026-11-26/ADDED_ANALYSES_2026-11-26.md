# Twin forecast design studies: analyses added after the run

**Date:** 26 November 2026. **Study:** Study 1, 117 isolated norepinephrine changes in VitalDB (PROTOCOL_1.md, RESULTS.md).

**Status.** These three analyses were not in the protocol. They were added after the results were seen, to put intervals on figures the protocol declared as descriptive. They are descriptive and support no pass or fail.

**Method.** Input is `study1_pairs.csv`, the pair file written by `study1_vitaldb.py`. Each interval is a 95 % percentile bootstrap that resamples cases, 2,000 resamples, seed 20261126, as in the protocol.

## 1. Signed error after dose increases (`boot_signed.py`)

262 forecast pairs after 69 increases, in 42 cases.

| Forecast | Mean signed error (mmHg) | 95 % interval |
|---|---|---|
| No change | -5.27 | -7.86 to -3.02 |
| Dose term alone (slope off) | -2.28 | -5.21 to 0.25 |
| Twin as specified (with slope) | -8.58 | -12.01 to -5.51 |

## 2. Size of the miss after increases, dose term alone against no change

Mean difference in absolute error, dose term alone minus no change, over the same 262 pairs: -0.27 mmHg (-0.90 to 0.43). The interval includes zero.

## 3. Settled lead at the moment of a change (`boot_lead.py`)

113 pairs with the forecast made at the change (origin 0 s), in 50 cases. The study has 117 changes in 51 cases. Four changes have no pair at this origin, because the pressure average at the change or 5 min later is missing, and the protocol drops such pairs. The settled forecast counts the whole step. By the 5 min horizon 63 % of it has arrived.

| Quantity | Value |
|---|---|
| Mean size of the lead, 37 % of the dose term | 1.12 mmHg |
| Mean absolute error, dose term in full | 7.83 mmHg |
| Mean absolute error, dose term scaled to 63 % | 7.90 mmHg |
| Mean absolute error, no change | 8.47 mmHg |
| Difference, scaled minus full | 0.08 mmHg (-0.29 to 0.40) |

**Reading.** The dose term moves the mean forecast toward the outcome after increases. These data do not show that it shrinks the miss. The settled lead accounts for at most 0.4 mmHg of the miss, the upper end of the interval. All of these analyses are exploratory.

**Review.** Not yet reviewed.
