#!/bin/bash
#SBATCH --job-name=tc-seq
#SBATCH --partition=cpu2022-bf24
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=06:00:00
#SBATCH --array=0-79%20
#SBATCH --output=%x-%A_%a.out
# GRU and 1D-CNN sweep: H {10,5} x arch {gru,cnn} x hidden {16,64} x lr {1e-3,3e-3} x 5 seeds = 80 runs.
# Small models on 10-step inputs: CPU is enough (0 GPU-hours). For a GPU run use: --partition=gpu-l40 --gres=gpu:1 --time=01:00:00
# (80 runs x <= 1 h = <= 80 GPU-hours, under the 200 GPU-hour cap).
cd ~/twincare/bench
source ~/twincare/venv/bin/activate
B=500 CLIN=~/twincare/bench/cases.csv python -I seq.py out/cases.npz out
