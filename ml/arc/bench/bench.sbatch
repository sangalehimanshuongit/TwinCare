#!/bin/bash
#SBATCH --job-name=tc-bench
#SBATCH --partition=cpu2022-bf24
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=12:00:00
#SBATCH --array=0-4
#SBATCH --output=%x-%A_%a.out
# Classical models (alarm, trend, logistic, gradient boosting, 16-unit MLP) over 5 split seeds, 2000 bootstrap reps. No GPU.
cd ~/twincare/bench
source ~/twincare/venv/bin/activate
SEED=$((501 + SLURM_ARRAY_TASK_ID))
mkdir -p out/seed$SEED
SEED=$SEED B=2000 CLIN=~/twincare/bench/cases.csv python -I bench.py out/cases.npz out/seed$SEED
