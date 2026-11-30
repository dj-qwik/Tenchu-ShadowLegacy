#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Replay a route at real-time pace; at given frames record a GPU primitive census (+screenshot).
Usage: tools/gpu_census.py <game> <replay> <config> <out_dir> <frame,frame,...> [port]"""
import json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from boot_gate import Debug
from replay_check import paths

game, rpl, cfg, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]).resolve()
frames = [int(f) for f in sys.argv[5].split(",")]
port = int(sys.argv[6]) if len(sys.argv) > 6 else 4374
out.mkdir(parents=True, exist_ok=True)
exe, _t, disc, bios = paths(game)
env = dict(os.environ); env["PATH"] = r"C:\msys64\mingw64\bin;" + env["PATH"]
env["PSX_INTERNAL_RESOLUTION"] = "2x"; env["PSX_REPLAY_EXIT_AT_END"] = "1"
args = [str(exe), "--game", str(cfg.resolve()), "--disc", str(disc), "--bios", str(bios), "--memcard-dir", str(out / "card"),
        "--no-launcher", "--hidden-window", "--debug-port", str(port), "--replay", str(rpl.resolve()),
        "--replay-verdict", str(out / "verdict.json")]
(out / "card").mkdir(exist_ok=True)
p = subprocess.Popen(args, cwd=str(exe.parent), env=env, stdout=(out / "runtime.log").open("wb"), stderr=subprocess.STDOUT)
d = Debug(port); res = []
try:
    assert d.connect(time.time() + 60)
    for t in frames:
        while p.poll() is None and d.call({"cmd": "frame"}).get("frame", -1) < t - 2:
            time.sleep(0.02)
        d.call({"cmd": "ws_census", "action": "on"})
        f0 = d.call({"cmd": "frame"}).get("frame")
        time.sleep(0.07)
        f1 = d.call({"cmd": "frame"}).get("frame")
        d.call({"cmd": "ws_census", "action": "off"})
        r = d.call({"cmd": "ws_census", "start": f0, "end": f1, "out": str(out / f"census_{t}.csv")})
        s = d.call({"cmd": "screenshot_wide_hires", "path": str(out / f"shot_{t}.png")})
        res.append({"t": t, "f0": f0, "f1": f1, "census": r, "shot": s.get("ok"), "ws": d.call({"cmd": "gpu_state"}).get("ws"),
                    "func_override": d.call({"cmd": "func_override"}), "mod_counters": d.call({"cmd": "mod_counters"})})
        print(json.dumps(res[-1]["func_override"])[:600]); print(json.dumps(res[-1]["mod_counters"])[:600])
finally:
    try: d.call({"cmd": "quit"}, timeout=5)
    except Exception: pass
    try: p.wait(timeout=30)
    except subprocess.TimeoutExpired: p.kill()
(out / "result.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
for r in res:
    print(r["t"], r["f0"], r["f1"], r["census"].get("rows"), r["shot"])
