#!/bin/bash
#SBATCH --job-name=tc-prep
#SBATCH --partition=cpu2022-bf24,cpu2021-bf24
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=04:00:00
#SBATCH --output=/home/%u/twincare/study/run/logs/%x-%j.out
# Raw VitalDB tracks -> store, windows, frozen split. Then leakage checks.
cd ~/twincare/study/code
source ~/twincare/venv/bin/activate
python -I prep_study.py ~/twincare/data ~/twincare/study/prep ~/twincare/study/inputs/mac_cases.npz ~/twincare/study/inputs/a6_split.json && python -I checks.py
