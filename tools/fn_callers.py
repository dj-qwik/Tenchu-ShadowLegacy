#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Record callers (ra) and args of one guest function at several replay frames.
Usage: tools/fn_callers.py <game> <replay> <config> <out> <func_hex> <frames,comma>
Run it alone: it uses debug port 4376 and a real-time replay window."""
import collections, json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from boot_gate import Debug
from replay_check import paths

game, rpl, cfg, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]).resolve()
func = int(sys.argv[5], 16); frames = [int(f) for f in sys.argv[6].split(",")]
port = 4376
out.mkdir(parents=True, exist_ok=True); (out / "card").mkdir(exist_ok=True)
exe, _t, disc, bios = paths(game)
env = dict(os.environ); env["PATH"] = r"C:\msys64\mingw64\bin;" + env["PATH"]
env["PSX_INTERNAL_RESOLUTION"] = "2x"; env["PSX_REPLAY_EXIT_AT_END"] = "1"
args = [str(exe), "--game", str(cfg.resolve()), "--disc", str(disc), "--bios", str(bios), "--memcard-dir", str(out / "card"),
        "--no-launcher", "--hidden-window", "--debug-port", str(port), "--replay", str(rpl.resolve()),
        "--replay-verdict", str(out / "verdict.json")]
p = subprocess.Popen(args, cwd=str(exe.parent), env=env, stdout=(out / "runtime.log").open("wb"), stderr=subprocess.STDOUT)
d = Debug(port); res = {}
try:
    assert d.connect(time.time() + 60)
    for t in frames:
        while p.poll() is None and d.call({"cmd": "frame"}).get("frame", -1) < t:
            time.sleep(0.02)
        d.call({"cmd": "fn_clear"})
        d.call({"cmd": "fn_filter", "lo": f"0x{func:08X}", "hi": f"0x{func + 4:08X}"})
        time.sleep(0.12)
        tail = d.call({"cmd": "fn_entry_tail", "count": 256}, timeout=30)
        d.call({"cmd": "fn_disable"})
        ents = [e for e in tail.get("entries", []) if int(e["func"], 16) == func]
        shot = d.call({"cmd": "screenshot_wide_hires", "path": str(out / f"shot_{t}.png")})
        if not shot.get("ok"):
            d.call({"cmd": "screenshot", "path": str(out / f"shot_{t}.png")})
        c = collections.Counter(e["ra"] for e in ents)
        res[t] = {"n": len(ents), "frames": sorted({e["frame"] for e in ents}), "ra": c.most_common(),
                  "sample": ents[:60]}
        print(t, len(ents), c.most_common())
finally:
    try: d.call({"cmd": "quit"}, timeout=5)
    except Exception: pass
    try: p.wait(timeout=30)
    except subprocess.TimeoutExpired: p.kill()
(out / "callers.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
