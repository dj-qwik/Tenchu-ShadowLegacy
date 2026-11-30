#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Frame-matched A/B (widescreen, PGXP): replay a recorded route at real-time pace and capture
native-wide screenshots at given guest frames, optionally forcing the cull margin.
SHADOW_BUILD_SUFFIX=-pgxp runs a sibling build tree; --geom records PGXP coverage counters.

  python tools/ws_ab.py <game> <replay.psxrpl> --config <game.toml> --frames 12000,12100,...
         --out local/reports/<game>/ab_<tag> [--margin 0] [--port 4371]

Run twice (e.g. --margin 0 = vanilla 4:3 culling inside a wide frame, and no --margin = our
widened culls) and compare the PNGs pair by pair. The game is driven only by the replay, so the
same frame shows the same camera in both runs. Captures land within a frame or two of the
target (the runtime cannot pause); the frame actually captured is recorded in result.json.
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
    ap.add_argument("game")
    ap.add_argument("replay", type=Path)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--frames", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--margin", type=int)
    ap.add_argument("--port", type=int, default=4371)
    ap.add_argument("--ram", action="store_true", help="dump 2 MiB guest RAM at each frame instead of a screenshot")
    ap.add_argument("--geom", action="store_true", help="record PGXP/geometry-correction counters at each shot")
    ap.add_argument("--shot", default="screenshot_wide_hires",
                    help="capture command (screenshot_hires for 4:3 runs)")
    a = ap.parse_args()
    exe, _toml, disc, bios = paths(a.game)
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    card = out / "card"
    card.mkdir(exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = r"C:\msys64\mingw64\bin;" + env.get("PATH", "")
    env["PSX_INTERNAL_RESOLUTION"] = "2x"
    env["PSX_REPLAY_EXIT_AT_END"] = "1"
    args = [str(exe), "--game", str(a.config.resolve()), "--disc", str(disc), "--bios", str(bios),
            "--memcard-dir", str(card), "--no-launcher", "--hidden-window", "--debug-port", str(a.port),
            "--replay", str(a.replay.resolve()), "--replay-verdict", str(out / "verdict.json")]
    targets = sorted(int(f) for f in a.frames.split(","))
    log = (out / "runtime.log").open("wb")
    p = subprocess.Popen(args, cwd=str(exe.parent), env=env, stdout=log, stderr=subprocess.STDOUT)
    dbg = Debug(a.port)
    shots = []
    try:
        if not dbg.connect(time.time() + 60):
            print("debug server did not answer")
            return 1
        if a.margin is not None:
            shots.append({"ws_margin": dbg.call({"cmd": "ws_margin", "value": a.margin})})
        for t in targets:
            while p.poll() is None:
                fr = dbg.call({"cmd": "frame"}).get("frame", -1)
                if fr >= t:
                    break
                time.sleep(0.004 if t - fr < 6 else 0.05)
            if p.poll() is not None:
                break
            if a.ram:
                rep = dbg.call({"cmd": "read_ram", "addr": "0x80000000", "len": 2 * 1024 * 1024}, timeout=60)
                hexs = rep.get("data") or rep.get("hex") or ""
                (out / f"ram_{t:06d}.bin").write_bytes(bytes.fromhex(hexs))
                shots.append({"target": t, "frame": dbg.call({"cmd": "frame"}).get("frame"),
                              "reply": {"ok": bool(hexs), "bytes": len(hexs) // 2}})
                continue
            path = out / f"f{t:06d}.png"
            rep = dbg.call({"cmd": a.shot, "path": str(path)})
            gs = dbg.call({"cmd": "gpu_state"})
            shot = {"target": t, "frame": dbg.call({"cmd": "frame"}).get("frame"), "t": round(time.time(), 3),
                    "reply": rep,
                    "gp0_draw": gs.get("gp0_draw"), "x_margin": (gs.get("ws") or {}).get("x_margin")}
            if a.geom:   # PGXP coverage counters (free-running totals; diff consecutive shots)
                shot["geom"] = dbg.call({"cmd": "geom_correction"})
            shots.append(shot)
        if a.margin is not None:
            shots.append({"state": dbg.call({"cmd": "gpu_state"}).get("ws")})
    finally:
        try:
            dbg.call({"cmd": "quit"}, timeout=5)
        except Exception:
            pass
        try:
            p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            p.kill()
        log.close()
    (out / "result.json").write_text(json.dumps(shots, indent=2), encoding="utf-8")
    ok = sum(1 for s in shots if s.get("reply", {}).get("ok"))
    print(f"captured {ok}/{len(targets)} -> {out}")
    return 0 if ok == len(targets) else 1


if __name__ == "__main__":
    sys.exit(main())
