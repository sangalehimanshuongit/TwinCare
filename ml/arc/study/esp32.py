"""Size and latency feasibility for the final model (no locked-test data used). Runs on ARC.
Counts stored numbers and operations, times single-window prediction on one ARC CPU thread, and scales by a stated factor.
Usage: python -I esp32.py"""
import json, os, sys, time, pathlib
os.environ["OMP_NUM_THREADS"] = "1"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, tc

st = json.loads((tc.RUN / "state.json").read_text()); FIN = st["incumbent"]; cfg = json.loads((tc.RUN / "configs" / f"{FIN}.json").read_text())
leaves = cfg["members"] if cfg["family"] == "ens" else [FIN]; S, W = tc.load(("tune",)); idx = np.arange(200); out = dict(final=FIN, desc=tc.describe(cfg), members={})
for m in leaves:
    c = json.loads((tc.RUN / "configs" / f"{m}.json").read_text()); md = tc.RUN / "models" / m; r = dict(desc=tc.describe(c))
    if c["family"] in ("lgb", "hgb"):
        import lightgbm as lgb
        X, names = tc.tab(S, W, idx, c["feats"]); r["n_features"] = len(names)
        if c["family"] == "lgb":
            b = lgb.Booster(model_file=str(md / "seed0.txt")); d = b.dump_model(); trees = d["tree_info"]
            def walk(n, dep=0):
                if "left_child" not in n: return 1, 0, dep
                a = walk(n["left_child"], dep + 1); bb = walk(n["right_child"], dep + 1); return a[0] + bb[0], a[1] + bb[1] + 1, max(a[2], bb[2])
            st_ = [walk(t["tree_structure"]) for t in trees]; leaves_n = sum(s[0] for s in st_); splits = sum(s[1] for s in st_); depth = sum(s[2] for s in st_)
            r.update(trees=len(trees), split_nodes=splits, leaf_nodes=leaves_n, bytes_per_seed=splits * 10 + leaves_n * 4, worst_case_comparisons=depth)
            t0 = time.perf_counter(); [b.predict(X[i:i + 1], num_threads=1) for i in range(200)]; r["arc_sec_per_pred_per_seed"] = (time.perf_counter() - t0) / 200
        r["note"] = "bytes: 10 B per split (feature id 2, threshold 4, child offsets 4), 4 B per leaf value; a seed ensemble stores 3 copies"
    else:
        import torch; torch.set_num_threads(1); net = tc.build_net(c); net.load_state_dict(torch.load(md / "seed0.pt", map_location="cpu")); net.eval()
        T = tc.seq_tensors(S, "cpu"); b1, b2 = tc._bidx(S, W, idx, "cpu"); x1, x2 = tc.gather(T, b1, b2, c)
        r["params_per_seed"] = int(sum(p.numel() for p in net.parameters())); r["bytes_per_seed_float32"] = 4 * r["params_per_seed"]; r["bytes_per_seed_int8"] = r["params_per_seed"]
        macs = 0
        def hook(mod, inp, outp):
            global macs
            import torch.nn as nn
            if isinstance(mod, nn.Linear): macs += mod.in_features * mod.out_features * int(np.prod(inp[0].shape[:-1])) // inp[0].shape[0]
            if isinstance(mod, nn.Conv1d): macs += mod.in_channels * mod.out_channels * mod.kernel_size[0] * outp.shape[-1]
            if isinstance(mod, nn.GRU): macs += 3 * (mod.input_size + mod.hidden_size) * mod.hidden_size * inp[0].shape[1] * mod.num_layers
        hs = [m_.register_forward_hook(hook) for m_ in net.modules()]
        with torch.no_grad(): net(None if x1 is None else x1[:1], None if x2 is None else x2[:1])
        for h in hs: h.remove()
        r["macs_per_pred"] = int(macs)
        with torch.no_grad():
            t0 = time.perf_counter()
            for i in range(50): net(None if x1 is None else x1[i:i + 1], None if x2 is None else x2[i:i + 1])
        r["arc_sec_per_pred_per_seed"] = (time.perf_counter() - t0) / 50
        r["esp32_est_ms_per_seed"] = macs / 240e6 * 4 * 1e3
        r["note"] = "ESP32-S3 estimate: 4 cycles per float multiply-add at 240 MHz (no SIMD); measure on the board before relying on it"
    out["members"][m] = r
ESP = dict(board="ESP32-S3-WROOM-1 N8R8", sram_kb=512, flash_mb=8, mhz=240)
out["esp32"] = ESP
(tc.RUN / "final" / "esp32.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
