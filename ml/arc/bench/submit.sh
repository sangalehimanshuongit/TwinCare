#!/bin/bash
# On ARC: prep, then bench and seq after prep succeeds. Prints job IDs for RESULTS.md.
cd ~/twincare/bench/arc
P=$(sbatch --parsable prep.sbatch)
Bj=$(sbatch --parsable --dependency=afterok:$P bench.sbatch)
S=$(sbatch --parsable --dependency=afterok:$P seq.sbatch)
echo "prep $P  bench $Bj  seq $S" | tee -a ~/twincare/bench/out/job_ids.txt
