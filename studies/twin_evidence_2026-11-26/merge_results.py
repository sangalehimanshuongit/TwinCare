"""Merge study1.json and study2.json into results.json, adding the MAP reading denominator for Study 1's artefact counts."""
import json, os, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
V = os.environ.get("VITALDB_EXTRACTED", "datasets/vitaldb/extracted")
s1 = json.load(open(f"{HERE}/study1.json")); s2 = json.load(open(f"{HERE}/study2.json"))
cases = pd.read_csv(f"{HERE}/study1_pairs.csv").caseid.unique()
s1["artefact_readings_removed"]["finite_map_readings_in_cases"] = int(sum(np.isfinite(pd.read_parquet(f"{V}/{c:04d}.parquet").ART_MBP).sum() for c in cases))
json.dump(dict(date="2026-11-26", study1_vitaldb=s1, study2_virtual=s2), open(f"{HERE}/results.json", "w"), indent=1)
print(s1["artefact_readings_removed"])
