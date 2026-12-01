"""Recover the A6 test subjects (seed 501, 60/20/20 by subject over the 700 loaded cases) so the new benchmark can hold them out.
Same load and split code as the earlier A6 forecaster analysis. Writes out/a6_split.json.
Usage: python -I a6_test_ids.py <VitalDB folder with clinical_data.csv and extracted/*.parquet>"""
import glob, json, os, pathlib
import numpy as np, pandas as pd

import sys
D = pathlib.Path(sys.argv[1]).expanduser()
HERE = pathlib.Path(__file__).resolve().parent
subj = pd.read_csv(D / "clinical_data.csv").set_index("caseid")["subjectid"]
cases = []
for f in sorted(glob.glob(str(D / "extracted/*.parquet"))):
    cid = int(os.path.basename(f)[:4]); d = pd.read_parquet(f)
    if "ART_MBP" not in d: continue
    m = d["ART_MBP"].where((d["ART_MBP"] > 20) & (d["ART_MBP"] < 200)); mm = m.groupby(d["t_s"] // 60).median()
    if np.isfinite(mm.to_numpy(float)).sum() >= 30: cases.append(cid)
sid = {c: int(subj[c]) for c in cases}
r = np.random.default_rng(501); u = np.array(sorted(set(sid.values()))); r.shuffle(u)
a, b = int(.6 * len(u)), int(.8 * len(u))
out = dict(cases=cases, train_subjects=u[:a].tolist(), select_subjects=u[a:b].tolist(), test_subjects=u[b:].tolist(),
           test_cases=[c for c in cases if sid[c] in set(u[b:].tolist())])
(HERE / "out/a6_split.json").write_text(json.dumps(out, default=int))
print(len(cases), len(set(sid.values())), len(out["test_subjects"]), len(out["test_cases"]))
