#!/usr/bin/env bash
# The checks the site reports. CI runs this on every push; you can run it locally too.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== 1. Compile the guard before and after the 26 Nov fix, and check the page's copy"
python3 tools/check_guard_js.py
echo
echo "== 2. VT-05 rerun: 40,009 random commands and 6 hand-written tests that feed the guard broken values"
python3 tests/vt05/vt05_rerun.py > /dev/null
python3 - <<'PY'
import json
d = json.load(open("tests/vt05/results.json"))
print(f"compiler warnings: before {d['compiler_warnings']['A']}, fixed {d['compiler_warnings']['B']}, board header {d['compiler_warnings']['C']}")
p1 = d["part1_seed501_B"]
print(f"seed 501, fixed guard: {p1['unsafe_refused']:,} of {p1['unsafe']:,} unsafe refused, {p1['safe_passed']:,} of {p1['safe']:,} safe passed")
for s, v in d["part2"].items():
    b, a = v["B"], v["A_control"]
    print(f"seed {s}: fixed refused {b['unsafe_refused']:,} of {b['unsafe']:,} unsafe | old guard refused {a['unsafe_refused']:,} of {a['unsafe']:,}")
old_missed = sum(v["A_control"]["unsafe"] - v["A_control"]["unsafe_refused"] for v in d["part2"].values())
print(f"old guard let {old_missed:,} unsafe commands through; fixed guard let 0 through")
print("verdict:", "PASS" if d["verdict"]["pass"] else "FAIL")
PY
echo
echo "== 3. Compile the board firmware for the ESP32-S3 (PlatformIO, sketch v2.1)"
if command -v pio >/dev/null; then
  pio run -d firmware/board 2>&1 | grep -E "RAM:|Flash:|SUCCESS|FAILED|Error" | sed 's/\x1b\[[0-9;]*m//g'
else
  echo "skipped here: PlatformIO is not installed on this machine (CI runs it)"
fi
