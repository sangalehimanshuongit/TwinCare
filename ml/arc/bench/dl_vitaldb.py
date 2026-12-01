# Download 1-min-resampled MAP, HR and vasopressor tracks for every VitalDB case with an arterial line.
import os, sys, time, vitaldb, numpy as np, pandas as pd
out = os.path.expanduser('~/scratch_link/vitaldb_1s'); os.makedirs(out, exist_ok=True)
TR = ['Solar8000/ART_MBP','Solar8000/HR','Orchestra/NEPI_RATE','Orchestra/PHEN_RATE','Orchestra/EPI_RATE']
cases = vitaldb.find_cases(['Solar8000/ART_MBP'])
print('cases with ART_MBP:', len(cases), flush=True)
for i, c in enumerate(cases):
    f = f'{out}/{c:04d}.parquet'
    if os.path.exists(f): continue
    for k in range(3):
        try:
            v = vitaldb.load_case(c, TR, 2)  # 2 s interval
            pd.DataFrame(v, columns=['map','hr','nepi','phen','epi']).astype('float32').to_parquet(f)
            break
        except Exception as e:
            print('retry', c, e, flush=True); time.sleep(5)
    if i % 100 == 0: print(i, c, flush=True)
print('done', flush=True)
