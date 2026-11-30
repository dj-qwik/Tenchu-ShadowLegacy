#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Play one replay with per-checkpoint digest-part logging, or diff two such logs.

  python tools/replay_parts.py play <exe> <game> <replay.psxrpl> <out.log> [game.toml]
  python tools/replay_parts.py diff <a.log> <b.log>

`play` sets PSX_REPLAY_DIGEST_PARTS=1 so the runtime prints cpu/clock_irq/timers/ram/dirty
partition digests every 60 frames. `diff` reports the first checkpoint where each partition
differs between two builds playing the same replay — localising a determinism break.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CUES = {"tenchu1": "Tenchu - Stealth Assassins (USA) (Rev 1).cue",
        "tenchu2": "Tenchu 2 - Birth of the Stealth Assassins (USA).cue"}
PART = re.compile(r"replay_digest_parts: cpu=(\w+) clock_irq=(\w+) timers=(\w+) ram=(\w+) dirty=(\w+) pc=(\w+)")


def play(exe: str, game: str, rpl: str, out: str, toml: str | None = None) -> int:
    exe, rpl = str(Path(exe).resolve()), str(Path(rpl).resolve())  # the runtime runs from its own dir
    env = dict(os.environ)
    env.update({"PATH": r"C:\msys64\mingw64\bin;" + env.get("PATH", ""), "PSX_INTERNAL_RESOLUTION": "2x",
                "PSX_REPLAY_EXIT_AT_END": "1", "PSX_REPLAY_DIGEST_PARTS": "1"})
    card = ROOT / "local" / "saves" / f"replay-parts-{game}"
    card.mkdir(parents=True, exist_ok=True)
    g = ROOT / "games" / game
    with open(out, "wb") as f:
        cfg = str(Path(toml).resolve()) if toml else str(g / "game.toml")
        p = subprocess.run([exe, "--game", cfg, "--disc", str(g / "disc" / CUES[game]),
                            "--bios", str(ROOT / "scph1001.bin"), "--memcard-dir", str(card), "--no-launcher",
                            "--headless-opengl", "--replay", rpl, "--replay-fast", "--debug-port", "4391"],
                           cwd=str(Path(exe).parent), env=env, stdout=f, stderr=subprocess.STDOUT)
    print(f"exit={p.returncode}")
    return 0


def parts(path: str) -> list[tuple]:
    return [m.groups() for m in PART.finditer(Path(path).read_text(encoding="utf-8", errors="replace"))]


def diff(a: str, b: str) -> int:
    pa, pb = parts(a), parts(b)
    names = ["cpu", "clock_irq", "timers", "ram", "dirty", "pc"]
    print(f"checkpoints: {len(pa)} vs {len(pb)}")
    first = {}
    for i, (x, y) in enumerate(zip(pa, pb)):
        for k, n in enumerate(names):
            if x[k] != y[k] and n not in first:
                first[n] = (i, x[k], y[k])
    for n in names:
        if n in first:
            i, x, y = first[n]
            print(f"  {n:<10} first differs at checkpoint {i} (frame ~{i * 60}): {x} vs {y}")
        else:
            print(f"  {n:<10} identical at every checkpoint")
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "play" and len(sys.argv) in (6, 7):
        sys.exit(play(*sys.argv[2:]))
    if len(sys.argv) == 4 and sys.argv[1] == "diff":
        sys.exit(diff(sys.argv[2], sys.argv[3]))
    print(__doc__)
    sys.exit(2)
