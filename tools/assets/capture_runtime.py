#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Capture a running game's RAM and VRAM at a quick-start point, for asset extraction.

  python tools/assets/capture_runtime.py <tenchu1|tenchu2> <point> [--wait 3] [--port 4900]

Writes local/assets/<game>/captures/<point>/: ram.bin (2 MiB main RAM), vram.bin (1024x512
16-bit little-endian), meta.json (character objects the part-draw hook saw, frame, build).
Everything written is derived from the player's disc: it stays under local/ (ignored, never
committed). Tenchu 1 uses the R5a research hook (SHADOW_MODEL_SPIKE=survey) to list the drawn
character objects.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import quickstart  # noqa: E402
import shadow  # noqa: E402

OUT = ROOT / "local" / "assets"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game", choices=shadow.GAMES)
    ap.add_argument("point")
    ap.add_argument("--wait", type=float, default=3.0)
    ap.add_argument("--port", type=int, default=4900)
    a = ap.parse_args()
    cfg = dict(shadow.DEFAULT_CONFIG, bios="x", graphics_mode="enhanced", fullscreen="off")
    args, env, _ = shadow.launch_args(cfg, a.game)
    env.pop("PSX_GAME_MODE", None)
    env["SHADOW_MODEL_SPIKE"] = "survey"
    out = OUT / a.game / "captures" / a.point
    out.mkdir(parents=True, exist_ok=True)
    p, d = quickstart.start(a.game, a.point, a.port, env, hidden=True,
                            config=Path(args[args.index("--game") + 1]).name)
    try:
        time.sleep(a.wait)
        c = d.call({"cmd": "mod_counters"})
        rows = c.get("counters", []) if isinstance(c, dict) else []
        objs = [r["count"] for r in rows if str(r.get("name", "")).startswith("shadow.model.obj")]
        frame = d.call({"cmd": "frame"}).get("frame")
        rr = d.call({"cmd": "read_ram", "addr": "0x80000000", "len": 0x200000}, timeout=60)
        ram = bytes.fromhex(rr.get("data") or rr.get("hex") or "")
        vram = bytearray()
        for y in range(0, 512, 128):
            rows_px = [bytearray() for _ in range(128)]
            for x in range(0, 1024, 128):
                r = d.call({"cmd": "vram_peek", "x": x, "y": y, "w": 128, "h": 128})
                h = r["hex"]
                for row in range(128):
                    seg = h[row * 512:(row + 1) * 512]
                    rows_px[row] += b"".join(int(seg[i:i + 4], 16).to_bytes(2, "little") for i in range(0, 512, 4))
            for row in rows_px:
                vram += row
    finally:
        try: d.call({"cmd": "quit"}, timeout=5)
        except Exception: pass
        try: p.wait(timeout=30)
        except Exception: p.kill()
    if len(ram) != 0x200000 or len(vram) != 1024 * 512 * 2:
        print(f"capture incomplete: ram {len(ram)} vram {len(vram)}"); return 1
    (out / "ram.bin").write_bytes(ram)
    (out / "vram.bin").write_bytes(bytes(vram))
    meta = {"game": a.game, "point": a.point, "frame": frame, "objects": [f"0x{o:08X}" for o in objs],
            "exe_sha256": quickstart._exe_sha(a.game), "captured": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
