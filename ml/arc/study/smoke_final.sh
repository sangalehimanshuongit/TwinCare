#!/bin/bash
#SBATCH --job-name=tc-smoke-final
#SBATCH --partition=cpu2022-bf24,cpu2021-bf24
#SBATCH --cpus-per-task=16
#SBATCH --mem=96G
#SBATCH --time=03:00:00
#SBATCH --output=/home/%u/twincare/study/run/logs/%x-%j.out
# Re-test final.py, figs.py and esp32.py on the smoke copy (no real locked-test rows).
set -e
source ~/twincare/venv/bin/activate; cd ~/twincare/study/code
export TC_ROOT=~/twincare/study_smoke TC_SMOKE=1
rm -f $TC_ROOT/run/FINAL_LOCK
TC_FINAL=1 python -I final.py
TC_FINAL=1 python -I final.py && echo "SECOND RUN WAS ALLOWED (BAD)" || echo "second run refused (good)"
python -I figs.py && python -I esp32.py
echo SMOKE_FINAL_DONE
