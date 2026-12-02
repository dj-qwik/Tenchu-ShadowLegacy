#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Capture a Tenchu 2 character's animation from the running game (a replay route).

  python tools/assets/t2_motion_capture.py RIKIMARU <replay> <from frame> <to frame> [--port 5130]

The .MOT clips themselves are decoded by t2_motion.py; this records the ground truth that
decoder is checked against (`t2_motion.py verify <capture>`), where the game puts the pose: the character's draw object (found by its
loaded model: a zero half-word (bit 15 aside) then the actor's part/vertex/polygon counts, then the pointer to
it) holds one coordinate record per part (0x58 bytes from +0x5C): rotation angles at +0x50
(Y*X*Z, 4096 per turn, checked exactly against the matrices the game builds), translation at
+0x18. The replay is deterministic, so the same route always yields the same motion. Writes
local/assets/tenchu2/motion/<name>_<replay>_<from>-<to>.json (one pose per game frame).
"""
from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from boot_gate import Debug  # noqa: E402
from replay_check import paths  # noqa: E402
import shadow  # noqa: E402
from t2_character import ACTOR, read_mdl  # noqa: E402


def rd(d, addr, n):
    r = d.call({"cmd": "read_ram", "addr": f"0x{addr:08X}", "len": n}, timeout=30)
    return bytes.fromhex(r.get("data") or r.get("hex") or "")


def find_drawobj(d, nparts, nverts, npolys):
    ram = rd(d, 0x80000000, 0x200000)
    mdl = None
    for k in range(0, len(ram) - 16, 4):
        # +4: 0 on the disc, the game sets bit 15 at run time
        if ram[k + 4] == 0 and ram[k + 5] & 0x7F == 0 and struct.unpack_from("<HHH", ram, k + 6) == (nparts, nverts, npolys):
            mdl = 0x80000000 + k
            break
    if mdl is None:
        return None, None
    ptr = struct.pack("<I", mdl)
    j = ram.find(ptr)
    while j >= 0:
        obj = 0x80000000 + j
        # a draw object: first record's parent pointer is 0/obj-ish and part 1's parent is record 0
        rec0 = j + 0x5C
        if rec0 + 2 * 0x58 <= len(ram):
            sup1 = struct.unpack_from("<I", ram, rec0 + 0x58 + 0x48)[0]
            if sup1 == 0x80000000 + rec0:
                return mdl, obj
        j = ram.find(ptr, j + 4)
    return mdl, None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name"); ap.add_argument("replay"); ap.add_argument("start", type=int); ap.add_argument("end", type=int)
    ap.add_argument("--port", type=int, default=5130)
    a = ap.parse_args()
    parts, _v, _o, polys, nverts = read_mdl((ACTOR / f"{a.name.upper()}.MDL").read_bytes())
    exe, _t, disc, bios = paths("tenchu2")
    out = ROOT / "local" / "assets" / "tenchu2" / "motion"
    out.mkdir(parents=True, exist_ok=True)
    work = out / "_run"
    (work / "card").mkdir(parents=True, exist_ok=True)
    env = shadow.launch_args(dict(shadow.DEFAULT_CONFIG, bios="x", graphics_mode="enhanced", fullscreen="off"), "tenchu2")[1]
    env.pop("PSX_GAME_MODE", None)
    rpl = ROOT / "local" / "replays" / "tenchu2" / f"{a.replay}.psxrpl"
    p = subprocess.Popen([str(exe), "--game", str(ROOT / "games" / "tenchu2" / "game.toml"), "--disc", str(disc),
                          "--bios", str(bios), "--memcard-dir", str(work / "card"), "--no-launcher",
                          "--debug-port", str(a.port), "--replay", str(rpl)],
                         cwd=str(exe.parent), env=env, stdout=(work / "runtime.log").open("wb"), stderr=subprocess.STDOUT)
    d = Debug(a.port)
    frames, mdl, obj = {}, None, None
    try:
        d.connect(time.time() + 60)
        while p.poll() is None and d.call({"cmd": "frame"}).get("frame", -1) < a.start:
            time.sleep(0.05)
        mdl, obj = find_drawobj(d, len(parts), nverts, len(polys))
        if obj is None:
            print(json.dumps({"ok": False, "error": "character not found in RAM", "mdl": mdl and hex(mdl)}))
            return 1
        base, n = obj + 0x5C, len(parts)
        # Starting pose read directly, then every later change from the RAM-write trace (each
        # entry carries its frame): polling over TCP cannot keep up with real-time play.
        blob = rd(d, base, 0x58 * n)
        start_frame = d.call({"cmd": "frame"}).get("frame", a.start)
        cur = [{"rot": list(struct.unpack_from("<3h", blob, 0x58 * k + 0x50)),
                "t": list(struct.unpack_from("<3i", blob, 0x58 * k + 0x18))} for k in range(n)]
        d.call({"cmd": "wtrace_clear"})
        d.call({"cmd": "wtrace_range", "lo": f"0x{base:08X}", "hi": f"0x{base + 0x58 * n:08X}"})
        while p.poll() is None and d.call({"cmd": "frame"}).get("frame", -1) < a.end:
            time.sleep(0.05)
        writes = []
        for k in range(n):
            spans = [(0x50, 0x56)] + ([(0x18, 0x24)] if k == 0 else [])
            for lo, hi in spans:
                r = d.call({"cmd": "wtrace_dump", "addr_lo": f"0x{base + 0x58 * k + lo:08X}",
                            "addr_hi": f"0x{base + 0x58 * k + hi:08X}", "count": 2048, "newest": 1})
                for e in r.get("entries", []):
                    writes.append((int(e["frame"]), int(e["seq"]), (int(e["addr"], 16) | 0x80000000) - base,
                                   int(str(e["new"]), 16) if isinstance(e["new"], str) else int(e["new"]),
                                   int(e.get("w", 2))))
        writes.sort()
        oldest = min((w[0] for w in writes), default=start_frame)
        first = max(start_frame, oldest)          # frames before the ring's reach are not reliable
        wi = 0
        for f in range(start_frame, a.end + 1):
            while wi < len(writes) and writes[wi][0] <= f:
                _fr, _s, off, val, width = writes[wi]
                k, o = divmod(off, 0x58)
                if 0x50 <= o < 0x56:
                    j = (o - 0x50) // 2
                    if width >= 4 and j < 2:
                        cur[k]["rot"][j] = struct.unpack("<h", struct.pack("<H", val & 0xFFFF))[0]
                        cur[k]["rot"][j + 1] = struct.unpack("<h", struct.pack("<H", (val >> 16) & 0xFFFF))[0]
                    else:
                        cur[k]["rot"][j] = struct.unpack("<h", struct.pack("<H", val & 0xFFFF))[0]
                elif 0x18 <= o < 0x24:
                    cur[k]["t"][(o - 0x18) // 4] = struct.unpack("<i", struct.pack("<I", val & 0xFFFFFFFF))[0]
                wi += 1
            if f >= first:
                frames[f] = json.loads(json.dumps(cur))
    finally:
        try: d.call({"cmd": "quit"}, timeout=5)
        except Exception: pass
        try: p.wait(timeout=30)
        except Exception: p.kill()
    keys = sorted(frames)
    dst = out / f"{a.name.lower()}_{a.replay}_{a.start}-{a.end}.json"
    dst.write_text(json.dumps({"name": a.name.upper(), "replay": a.replay, "drawobj": hex(obj), "model": hex(mdl),
                               "frames": [{"frame": f, "pose": frames[f]} for f in keys]}), encoding="utf-8")
    missing = (keys[-1] - keys[0] + 1 - len(keys)) if keys else 0
    print(json.dumps({"ok": True, "out": str(dst), "frames": len(keys), "missed_frames": missing,
                      "drawobj": hex(obj), "model": hex(mdl)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
