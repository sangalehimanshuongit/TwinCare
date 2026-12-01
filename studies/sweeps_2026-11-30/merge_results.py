"""Merge the four study outputs into results.json."""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
out = dict(label="desktop simulation on a software model; verification on a model, not clinical validation",
           protocol="PROTOCOL.md, written 2026-11-30 22:50 CST before any run")
for k, f in (("row8_step_size", "row8.json"), ("vt02_recorded_steps", "vt02.json"), ("vt18_delay_sweep", "vt18.json"), ("vt20_proxy", "vt20_proxy.json")):
    out[k] = json.load(open(os.path.join(HERE, f)))
out["vt20_status"] = ("not run as specified: no proportional stepping rule (0.03 and 0.016 per 5 mmHg), no gain-error copy, "
                      "no clinician model with and without the display in the code; proxy with existing bench rules reported")
json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
print("ok")
