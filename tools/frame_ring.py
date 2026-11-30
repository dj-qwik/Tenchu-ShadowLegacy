#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Dump every presented frame of a replay window from the runtime's present-image ring, so two
configurations can be compared frame by frame (e.g. a transient gap in one frame).

  python tools/frame_ring.py <game> <replay> <config> <out_dir> <first_frame> <last_frame>
         [--env KEY=VALUE ...] [--port 4382]

Writes <out_dir>/f<frame>.png for each guest frame the ring still holds once the replay
reaches last_frame (the ring is short: keep windows to a few dozen frames).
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
    ap.add_argument("out", type=Path); ap.add_argument("first", type=int); ap.add_argument("last", type=int)
    ap.add_argument("--env", action="append", default=[]); ap.add_argument("--port", type=int, default=4382)
    a = ap.parse_args()
    out = a.out.resolve(); (out / "card").mkdir(parents=True, exist_ok=True)
    exe, _t, disc, bios = paths(a.game)
    env = dict(os.environ)
    env["PATH"] = r"C:\msys64\mingw64\bin;" + env.get("PATH", "")
    env.update({"PSX_INTERNAL_RESOLUTION": "2x", "PSX_REPLAY_EXIT_AT_END": "1"})
    for kv in a.env:
        k, _, v = kv.partition("=")
        env[k] = v
    args = [str(exe), "--game", str(a.config.resolve()), "--disc", str(disc), "--bios", str(bios),
            "--memcard-dir", str(out / "card"), "--no-launcher", "--hidden-window", "--debug-port", str(a.port),
            "--replay", str(a.replay.resolve()), "--replay-verdict", str(out / "verdict.json")]
    p = subprocess.Popen(args, cwd=str(exe.parent), env=env, stdout=(out / "runtime.log").open("wb"),
                         stderr=subprocess.STDOUT)
    d = Debug(a.port)
    got = 0
    try:
        if not d.connect(time.time() + 60):
            print("debug server did not answer"); return 1
        while p.poll() is None and d.call({"cmd": "frame"}).get("frame", -1) < a.last:
            time.sleep(0.01)
        d.call({"cmd": "capture_mark"})  # freezes the ring (if supported)
        st = d.call({"cmd": "present_image_ring_stats"})
        print("ring:", st)
        for f in range(a.first, a.last + 1):
            r = d.call({"cmd": "present_image_ring_get", "frame": f, "path": str(out / f"f{f}.png")}, timeout=30)
            if r.get("ok"):
                got += 1
    finally:
        try: d.call({"cmd": "quit"}, timeout=5)
        except Exception: pass
        try: p.wait(timeout=30)
        except subprocess.TimeoutExpired: p.kill()
    print(f"saved {got} frames -> {out}")
    return 0 if got else 1


if __name__ == "__main__":
    sys.exit(main())
