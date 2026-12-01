#!/bin/bash
#SBATCH --job-name=tc-prep
#SBATCH --partition=cpu2022-bf24
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=03:00:00
#SBATCH --output=%x-%j.out
# Build out/cases.npz from the arc-dtn download (one parquet per case, 2 s grid). No GPU.
cd ~/twincare/bench
source ~/twincare/venv/bin/activate
TRKS=~/twincare/bench/trks.csv python -I prep.py ~/twincare/data/vitaldb_2s out/cases.npz
