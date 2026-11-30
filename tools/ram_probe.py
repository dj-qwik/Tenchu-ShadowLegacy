#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Sample guest RAM words during a real-time replay; optionally overwrite one and take shots.

  python tools/ram_probe.py <game> <replay> <config> <out_dir> <addr,addr,...>
         [--every 30] [--set ADDR=VALUE@FRAME,...] [--shots FRAME,...] [--port 4377]

Prints one line per change of any watched word (frame, values). `--set` writes a 32-bit word
at a frame (experiments only: the replay then no longer matches its recording). `--shots`
saves wide hi-res screenshots. Output stays under local/ (ignored).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from boot_gate import Debug  # noqa: E402
from replay_check import paths  # noqa: E402


def rd(d: Debug, addr: int) -> int:
    r = d.call({"cmd": "read_ram", "addr": f"0x{addr:08X}", "len": 4})
    return int.from_bytes(bytes.fromhex(r.get("hex", "00000000")), "little")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game"); ap.add_argument("replay", type=Path); ap.add_argument("config", type=Path)
    ap.add_argument("out", type=Path); ap.add_argument("addrs")
    ap.add_argument("--every", type=int, default=30)
    ap.add_argument("--set", default="")
    ap.add_argument("--shots", default="")
    ap.add_argument("--port", type=int, default=4377)
    ap.add_argument("--wtrace", default="", help="LO-HI: record guest stores to this range; dumped at FRAME_HI")
    ap.add_argument("--wtrace-until", type=int, default=0, help="frame at which to dump the write trace")
    ap.add_argument("--dump", default="", help="frame(s), comma-separated, at which to save all 2 MB of RAM "
                                                "(ram_<frame>.bin)")
    a = ap.parse_args()
    out = a.out.resolve(); (out / "card").mkdir(parents=True, exist_ok=True)
    addrs = [int(x, 16) for x in a.addrs.split(",")]
    sets = []
    for s in filter(None, a.set.split(",")):
        lhs, fr = s.split("@"); ad, val = lhs.split("=")
        sets.append((int(fr), int(ad, 16), int(val, 0)))
    shots = sorted(int(x) for x in filter(None, a.shots.split(",")))
    dumps = sorted(int(x) for x in filter(None, a.dump.split(",")))
    exe, _t, disc, bios = paths(a.game)
    env = dict(os.environ); env["PATH"] = r"C:\msys64\mingw64\bin;" + env.get("PATH", "")
    env.setdefault("PSX_INTERNAL_RESOLUTION", "2x"); env["PSX_REPLAY_EXIT_AT_END"] = "1"
    args = [str(exe), "--game", str(a.config.resolve()), "--disc", str(disc), "--bios", str(bios),
            "--memcard-dir", str(out / "card"), "--no-launcher", "--hidden-window", "--debug-port", str(a.port),
            "--replay", str(a.replay.resolve()), "--replay-verdict", str(out / "verdict.json")]
    p = subprocess.Popen(args, cwd=str(exe.parent), env=env, stdout=(out / "runtime.log").open("wb"),
                         stderr=subprocess.STDOUT)
    d = Debug(a.port); log = []; last = None
    try:
        if not d.connect(time.time() + 60):
            print("no debug connection"); return 1
        if a.wtrace:
            lo, hi = a.wtrace.split("-")
            print(json.dumps(d.call({"cmd": "wtrace_add", "lo": lo, "hi": hi})))
        dumped = not a.wtrace
        while p.poll() is None:
            try:
                f = d.call({"cmd": "frame"}).get("frame", -1)
                if not dumped and f >= a.wtrace_until:
                    w = d.call({"cmd": "wtrace_dump", "count": 4096, "addr_lo": lo, "addr_hi": hi}, timeout=60)
                    (out / "wtrace.json").write_text(json.dumps(w, indent=1), encoding="utf-8")
                    ents = w.get("entries", [])
                    print(f"wtrace: {len(ents)} entries")
                    for e in ents[-60:]:
                        print(json.dumps(e))
                    dumped = True
                for fr, ad, val in list(sets):
                    if f >= fr:
                        for k, b in enumerate(val.to_bytes(4, "little")):
                            d.call({"cmd": "write_ram", "addr": f"0x{ad + k:08X}", "val": f"0x{b:02X}"})
                        print(f"set {ad:08X}={val} at frame {f}"); sets.remove((fr, ad, val))
                while dumps and f >= dumps[0]:
                    t = dumps.pop(0)
                    d.call({"cmd": "pause"})
                    rep = d.call({"cmd": "read_ram", "addr": "0x80000000", "len": 2 * 1024 * 1024}, timeout=60)
                    (out / f"ram_{t}.bin").write_bytes(bytes.fromhex(rep.get("hex", "")))
                    print(f"dump at frame {d.call({'cmd': 'frame'}).get('frame')}")
                    d.call({"cmd": "continue"})
                while shots and f >= shots[0]:
                    t = shots.pop(0)
                    s = d.call({"cmd": "screenshot_wide_hires", "path": str(out / f"shot_{t}.png")})
                    if not s.get("ok"):
                        d.call({"cmd": "screenshot", "path": str(out / f"shot_{t}.png")})
                vals = tuple(rd(d, x) for x in addrs)
            except Exception:
                break
            if vals != last:
                line = {"frame": f, **{f"{x:08X}": v for x, v in zip(addrs, vals)}}
                log.append(line); print(json.dumps(line)); last = vals
            time.sleep(a.every / 60.0)
    finally:
        try: d.call({"cmd": "quit"}, timeout=5)
        except Exception: pass
        try: p.wait(timeout=30)
        except subprocess.TimeoutExpired: p.kill()
    (out / "samples.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
