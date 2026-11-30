#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Capture bursts of composed frames (real + Smooth-motion generated) during a replay.

  python tools/fg_shots.py <game> <replay> <config> <out_dir> <frame,frame,...> [--burst 8]

Writes <out_dir>/b<frame>_NN_{r|g}_f<flip>.png in composition order (r = real game frame,
g = generated in-between frame), via the runtime's present_shot burst
(PSX_PRESENT_SHOT_BURST). Render thread and frame generation are forced on (--off: generation
off, so the burst holds every present, flips and second VBlanks alike).
"""
from __future__ import annotations

import argparse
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
    ap.add_argument("out", type=Path); ap.add_argument("frames")
    ap.add_argument("--burst", type=int, default=8); ap.add_argument("--port", type=int, default=4379)
    ap.add_argument("--off", action="store_true", help="Smooth motion off (render thread still on): every present")
    a = ap.parse_args()
    out = a.out.resolve(); (out / "card").mkdir(parents=True, exist_ok=True)
    exe, _t, disc, bios = paths(a.game)
    env = dict(os.environ)
    env["PATH"] = r"C:\msys64\mingw64\bin;" + env.get("PATH", "")
    env.update({"PSX_INTERNAL_RESOLUTION": "2x", "PSX_REPLAY_EXIT_AT_END": "1", "PSX_RENDER_THREAD": "1",
                "PSX_FRAME_GEN": "0" if a.off else "1", "PSX_PRESENT_SHOT_BURST": str(a.burst)})
    args = [str(exe), "--game", str(a.config.resolve()), "--disc", str(disc), "--bios", str(bios),
            "--memcard-dir", str(out / "card"), "--no-launcher", "--hidden-window", "--debug-port", str(a.port),
            "--replay", str(a.replay.resolve()), "--replay-verdict", str(out / "verdict.json")]
    p = subprocess.Popen(args, cwd=str(exe.parent), env=env, stdout=(out / "runtime.log").open("wb"),
                         stderr=subprocess.STDOUT)
    d = Debug(a.port)
    try:
        if not d.connect(time.time() + 60):
            print("debug server did not answer"); return 1
        for t in sorted(int(f) for f in a.frames.split(",")):
            while p.poll() is None and d.call({"cmd": "frame"}).get("frame", -1) < t:
                time.sleep(0.02)
            print(t, d.call({"cmd": "present_shot", "path": str(out / f"b{t}.png")}))
            time.sleep(1.0)
    finally:
        try: d.call({"cmd": "quit"}, timeout=5)
        except Exception: pass
        try: p.wait(timeout=30)
        except subprocess.TimeoutExpired: p.kill()
    shots = sorted(x.name for x in out.glob("b*_*.png"))
    print(len(shots), "images:", " ".join(shots[:40]))
    return 0 if shots else 1


if __name__ == "__main__":
    sys.exit(main())
