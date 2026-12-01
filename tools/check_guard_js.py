"""Check that docs/guard.js gives the same result as the compiled C guard.

Builds tests/vt05/src_before/guard.c and src_fixed/guard.c, sends both the 40,009
VT-05 commands, then runs the same commands through docs/guard.js with node.
Exit code 0 only if every result matches.
"""
import json, pathlib, subprocess, sys, tempfile, runpy, math
ROOT = pathlib.Path(__file__).resolve().parents[1]
VT = ROOT / "tests" / "vt05"

src = (VT / "vt05_rerun.py").read_text()
gen = src.split("N, T = 10_000, 20_000")[0]          # generators and oracle only
ns = {"__file__": str(VT / "vt05_rerun.py")}
exec(compile(gen, "vt05_generators", "exec"), ns)
sets = [ns["seed501"]()] + [ns["new_seed"](s) for s in (2611, 2612, 2613)]
cmds = [c for s in sets for c in s]

tmp = pathlib.Path(tempfile.mkdtemp())
def build(name, path):
    out = tmp / name
    r = subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-o", str(out), str(path)], capture_output=True, text=True)
    print(f"cc -O2 -Wall -Wextra {path.relative_to(ROOT)}: {'ok' if r.returncode == 0 else 'FAILED'}, warnings {r.stderr.count('warning')}")
    assert r.returncode == 0, r.stderr
    return out

def c_run(binary, s):
    p = subprocess.run([str(binary)], input="\n".join(",".join(str(x) for x in c) for c in s) + "\n", capture_output=True, text=True, check=True)
    return [int(x) for x in p.stdout.split()]

js = f"""
const G = require({json.dumps(str(ROOT / 'docs' / 'guard.js'))});
const sets = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const out = {{}};
for (const fixed of [false, true]) {{
  out[fixed ? 'fixed' : 'before'] = sets.map(s => {{ const g = G.newGuard(); return s.map(c => G.check(g, {{id: c[0], session: c[1], dose: c[2], issued_ms: c[3]}}, c[4], fixed)); }});
}}
console.log(JSON.stringify(out));
"""
payload = json.dumps([[[c[0], c[1], (str(c[2]) if not math.isfinite(c[2]) else c[2]), c[3], c[4]] for c in s] for s in sets])
payload = payload.replace('"nan"', '"NaN"').replace('"inf"', '"Infinity"').replace('"-inf"', '"-Infinity"')
js = js.replace("JSON.parse(require('fs').readFileSync(0, 'utf8'))",
                "JSON.parse(require('fs').readFileSync(0, 'utf8')).map(s => s.map(c => [c[0], c[1], Number(c[2]), c[3], c[4]]))")
(tmp / "run.js").write_text(js)
p = subprocess.run(["node", str(tmp / "run.js")], input=payload, capture_output=True, text=True, check=True)
jsres = json.loads(p.stdout)

bins = {"before": build("guard_before", VT / "src_before" / "guard.c"), "fixed": build("guard_fixed", VT / "src_fixed" / "guard.c")}
ok = True
for k in ("before", "fixed"):
    same = sum(a == b for s, jr in zip(sets, jsres[k]) for a, b in zip(c_run(bins[k], s), jr))
    print(f"{k:6s} guard: JavaScript copy matches compiled C on {same:,} of {len(cmds):,} commands")
    ok &= same == len(cmds)
sys.exit(0 if ok else 1)
