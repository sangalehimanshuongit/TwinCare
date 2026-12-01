# Small ML models

This folder holds small machine learning (ML) models that test the path around the blood pressure forecaster. The forecaster warns before blood pressure falls too low. That gives the clinician time to act before the drug's delay catches up. Design input DI-03 (a requirement we set) asks for a warning at least 10 minutes before MAP falls below 65 mmHg (millimetres of mercury). MAP (mean arterial pressure) is the average blood pressure over one heartbeat. These models test two things: the scoring code, and the path from Python to the board.

| Model | Date | Data | What it tests | Result |
|---|---|---|---|---|
| [Forecaster dry run](#forecaster-dry-run): logistic regression | 14 Oct 2026 | 450 runs of our simulated patient | The DI-03 scoring code | Warned 10 min ahead of 30 % of drops, with 1.8 false alerts per hour. A plain alarm warned 10 min ahead of none |
| [ONNX check](#onnx-conversion-check): logistic regression | 30 Oct 2026 | VitalDB, 120 surgeries | Same predictions after conversion to ONNX | 31 numbers, 625 bytes, largest difference 0.00000009 |
| [ONNX check](#onnx-conversion-check): small neural network | 30 Oct 2026 | VitalDB, 120 surgeries | Same predictions after conversion to ONNX | 213 numbers, 2.1 KB, largest difference 0.0000003 |

The larger cluster study is in [arc/](arc/README.md). It compared 59 models on 3,507 VitalDB operations. It was a design study, used to choose the design rather than as the formal test.

A logistic regression is a weighted sum of recent readings, turned into a probability. A neural network stacks several weighted sums with simple bends between them, so it can learn curved patterns.

## Forecaster dry run

A dry run is a practice run on our own simulated patients. It checks that the scoring code counts warnings correctly before any real records are used.

[forecaster_dryrun_v2.py](forecaster_dryrun_v2.py) builds 450 one-hour runs of the simulated patient. Each run has a random fall in pressure and a random patient response. It trains on 300 runs and tests on the other 150. Each minute the model reads six numbers:

- the current MAP
- its trend over the last 5 minutes and over the last 2 minutes
- the current dose, and the dose change over the last 3 minutes
- a straight-line projection of MAP 10 minutes ahead

It gives the chance that MAP falls below 65 mmHg in the next 10 minutes.

Scoring rules:

- A drop counts only if it starts at minute 16 or later, so a 10-minute warning was possible.
- An alert needs 2 minutes in a row. An alert that stays on counts again every 10 minutes.
- Every alert threshold is chosen on the training runs only, then applied once to the test runs. This keeps the test fair.

A false alert is a warning with no drop after it. The test results below set the threshold to allow up to 2 false alerts per hour on the training runs.

| Method | Drops warned 10 min ahead | Median warning | False alerts per hour |
|---|---|---|---|
| Logistic regression (threshold 0.49) | 24 of 79 (30 %) | 7 min | 1.8 |
| Plain alarm (sounds below 67.75 mmHg) | 0 of 79 | 2 min | 1.6 |

The dry run uses data from our own simulated patient, so it checks the scoring code, not real patients. The team then trained the forecaster on VitalDB records in the [cluster study](arc/README.md) and scored it against DI-03. Full results: [forecaster_results_v2.json](forecaster_results_v2.json).

## ONNX conversion check

ONNX (Open Neural Network Exchange) is an open file format for trained models. We train a model once in Python and save it as one `.onnx` file. That same file runs on the laptop, the board and the database. This matters because the model on the board must give the same answers as the one we tested.

![How one trained model reaches the laptop, the board and the database](img/fig_onnx.png)

[onnx_check.py](onnx_check.py) uses VitalDB, a free database of surgical patient records (CC BY 4.0 licence, free to reuse with credit). Each model reads the last 10 minutes of MAP, as one-minute medians. It gives the chance of MAP below 65 mmHg in the next 10 minutes. The script cuts 120 surgeries into 25,930 windows (10-minute stretches of readings). It trains on 90 surgeries. It tests on 5,983 windows from the other 30, which the models never saw. Both models are converted to ONNX with skl2onnx and run with ONNX Runtime, the standard program for ONNX files.

| Model | Numbers inside | File | Largest difference after conversion |
|---|---|---|---|
| Logistic regression | 31 | [logreg.onnx](logreg.onnx), 625 bytes | 0.00000009 in predicted probability |
| Neural network, 16 hidden units | 213 | [mlp16.onnx](mlp16.onnx), 2.1 KB | 0.0000003 in predicted probability |

What this means for the board:

- **Speed:** even the neural network needs only a few hundred multiplications per prediction, once a second.
- **Logistic regression:** we copy its 31 numbers straight into the board's C code.
- **Neural network:** ESP-DL, the chip maker's ML tool, runs ONNX models on the ESP32-S3. The free onnx2c tool turns them into plain C. ONNX on the board pays off once the forecaster grows into a neural network.

Full results: [onnx_check.json](onnx_check.json).

## Run

```bash
python3 forecaster_dryrun_v2.py
python3 onnx_check.py <folder of VitalDB .parquet files> <output folder>
```

The dry run needs numpy and scikit-learn, and imports the simulated patient from `reference/`. The ONNX check also needs pandas, skl2onnx and onnxruntime. VitalDB data is not in this repository: download it from [vitaldb.net](https://vitaldb.net).
