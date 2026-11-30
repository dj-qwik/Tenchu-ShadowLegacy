#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Smooth-motion (frame generation) probe: replay a route at real-time pace with the render
thread on and sample the runtime's `frame_gen` counters over a window of guest frames.

  python tools/fg_probe.py <game> <replay> <config> <out_dir> <start_frame> <end_frame>
         [--off] [--interval 2.0] [--window shown|hidden] [--port 4377]

Reports game flips per second (the game's own frame rate), real and generated presents per
second, and the generator's verdict / rejection reasons. --off runs with generation off (same
render thread) as the baseline.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boot_gate import Debug  # noqa: E402
from replay_check import paths  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game"); ap.add_argument("replay", type=Path); ap.add_argument("config", type=Path)
    ap.add_argument("out", type=Path); ap.add_argument("start", type=int); ap.add_argument("end", type=int)
    ap.add_argument("--off", action="store_true"); ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--window", choices=["shown", "hidden"], default="hidden")
    ap.add_argument("--port", type=int, default=4377)
    a = ap.parse_args()
    out = a.out.resolve(); (out / "card").mkdir(parents=True, exist_ok=True)
    exe, _t, disc, bios = paths(a.game)
    env = dict(os.environ)
    env["PATH"] = r"C:\msys64\mingw64\bin;" + env.get("PATH", "")
    env.update({"PSX_INTERNAL_RESOLUTION": "2x", "PSX_REPLAY_EXIT_AT_END": "1",
                "PSX_RENDER_THREAD": "1", "PSX_FRAME_GEN": "0" if a.off else "1"})
    args = [str(exe), "--game", str(a.config.resolve()), "--disc", str(disc), "--bios", str(bios),
            "--memcard-dir", str(out / "card"), "--no-launcher", "--debug-port", str(a.port),
            "--replay", str(a.replay.resolve()), "--replay-verdict", str(out / "verdict.json")]
    if a.window == "hidden":
        args.append("--hidden-window")
    p = subprocess.Popen(args, cwd=str(exe.parent), env=env, stdout=(out / "runtime.log").open("wb"),
                         stderr=subprocess.STDOUT)
    d = Debug(a.port)
    samples = []
    try:
        if not d.connect(time.time() + 60):
            print("debug server did not answer"); return 1
        while p.poll() is None and d.call({"cmd": "frame"}).get("frame", -1) < a.start:
            time.sleep(0.05)
        while p.poll() is None:
            fr = d.call({"cmd": "frame"}).get("frame", -1)
            samples.append({"t": round(time.time(), 3), "frame": fr, "fg": d.call({"cmd": "frame_gen"}),
                            "rt": d.call({"cmd": "render_thread"})})
            if fr >= a.end:
                break
            time.sleep(a.interval)
    finally:
        try: d.call({"cmd": "quit"}, timeout=5)
        except Exception: pass
        try: p.wait(timeout=30)
        except subprocess.TimeoutExpired: p.kill()
    (out / "samples.json").write_text(json.dumps(samples, indent=1), encoding="utf-8")
    if len(samples) < 2:
        print("not enough samples"); return 1
    s0, s1 = samples[0], samples[-1]
    dt = s1["t"] - s0["t"]

    def rate(key):
        v0, v1 = s0["fg"].get(key), s1["fg"].get(key)
        return (v1 - v0) / dt if isinstance(v0, (int, float)) and isinstance(v1, (int, float)) else None

    keys = [k for k, v in s1["fg"].items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    print(f"window frames {s0['frame']}..{s1['frame']} over {dt:.1f} s = {(s1['frame'] - s0['frame']) / dt:.2f} guest fps")
    for k in keys:
        r = rate(k)
        if r:
            print(f"  {k}: {r:.2f}/s")
    print("last:", json.dumps({k: v for k, v in s1["fg"].items() if not isinstance(v, (int, float)) or isinstance(v, bool)})[:800])
    r0, r1 = s0.get("rt", {}), s1.get("rt", {})
    print("render thread:", json.dumps({k: (r1[k] - r0[k]) / dt if isinstance(r1.get(k), (int, float))
                                        and isinstance(r0.get(k), (int, float)) and not isinstance(r1[k], bool)
                                        else r1[k] for k in r1 if k not in ("id", "ok")})[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
