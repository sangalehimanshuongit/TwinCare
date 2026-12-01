#!/bin/bash
# waits for the venv, then downloads on the data transfer node
mkdir -p /scratch/$USER/twincare && ln -sfn /scratch/$USER/twincare ~/scratch_link
until [ -f ~/twincare/venv/bin/activate ] && ~/twincare/venv/bin/python -c "import vitaldb,pyarrow" 2>/dev/null; do sleep 60; done
source ~/twincare/venv/bin/activate
python ~/twincare/dl_vitaldb.py > ~/twincare/dl.log 2>&1
