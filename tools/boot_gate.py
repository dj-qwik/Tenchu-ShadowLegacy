#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Automated boot gate for a PSXRecomp-built title.

Launches the runtime with its TCP debug server, keeps the process alive for a fixed
wall-clock budget, takes PNG screenshots at intervals through the `screenshot` command,
optionally injects a scripted input sequence, and records an evidence report.

A run PASSES when: the process starts and stays alive for the whole budget, the debug
server answers, at least one screenshot is non-blank, and screenshots change over time
(the game is presenting new frames). It is evidence of *automated runtime success*, not
of gameplay correctness.

Usage:
  python tools/boot_gate.py --exe <psx-runtime.exe> --game <game.toml> --disc <cue> --bios <bin>
         --out local/reports/tenchu1/boot [--seconds 90] [--interval 5] [--port 4370]
         [--window hidden|headless-opengl|visible] [--inputs script.json]

inputs script: [{"at": 30.0, "cmd": {"cmd": "press", ...}}, ...]  (seconds after launch)
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path


def png_stats(path: Path) -> dict:
    """Decode an 8-bit non-interlaced RGB/RGBA PNG; return size, unique-colour count, digest."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return {"error": "not a PNG"}
    pos, idat, w, h = 8, bytearray(), 0, 0
    ctype = bitdepth = interlace = None
    while pos < len(data):
        ln, typ = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h, bitdepth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif typ == b"IDAT":
            idat += body
        pos += 12 + ln
    if bitdepth != 8 or ctype not in (2, 6) or interlace:
        return {"width": w, "height": h, "error": f"unsupported PNG ctype={ctype} depth={bitdepth}"}
    bpp = 3 if ctype == 2 else 4
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    prev = bytearray(stride)
    colours: set[bytes] = set()
    pix = bytearray()
    i = 0
    for _ in range(h):
        f = raw[i]; i += 1
        line = bytearray(raw[i:i + stride]); i += stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1: line[x] = (line[x] + a) & 0xFF
            elif f == 2: line[x] = (line[x] + b) & 0xFF
            elif f == 3: line[x] = (line[x] + ((a + b) >> 1)) & 0xFF
            elif f == 4:
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 0xFF
        for x in range(0, stride, bpp * 4):  # sample every 4th pixel for the colour count
            colours.add(bytes(line[x:x + 3]))
        pix += line
        prev = line
    return {"width": w, "height": h, "unique_colours_sampled": len(colours),
            "digest": f"{zlib.crc32(bytes(pix)) & 0xffffffff:08x}"}


class Debug:
    def __init__(self, port: int):
        self.port = port
        self.sock: socket.socket | None = None

    def connect(self, deadline: float) -> bool:
        while time.time() < deadline:
            try:
                self.sock = socket.create_connection(("127.0.0.1", self.port), timeout=5)
                return True
            except OSError:
                time.sleep(0.5)
        return False

    def call(self, cmd: dict, timeout: float = 20.0) -> dict:
        # One connection per command: the server may drop idle connections.
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = socket.create_connection(("127.0.0.1", self.port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.sock.sendall((json.dumps(cmd) + "\n").encode())
        buf = b""
        dec = json.JSONDecoder()
        while True:
            chunk = self.sock.recv(1 << 16)
            if not chunk:
                raise ConnectionError("debug server closed the connection")
            buf += chunk
            text = buf.decode("utf-8", "replace").lstrip()
            try:
                obj, _ = dec.raw_decode(text)
                return obj
            except json.JSONDecodeError:
                continue


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", required=True, type=Path)
    ap.add_argument("--game", required=True, type=Path)
    ap.add_argument("--disc", required=True, type=Path)
    ap.add_argument("--bios", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--interval", type=float, default=5)
    ap.add_argument("--port", type=int, default=4370)
    ap.add_argument("--window", choices=["hidden", "headless-opengl", "visible"], default="hidden")
    ap.add_argument("--inputs", type=Path)
    ap.add_argument("--memcard-dir", type=Path)
    ap.add_argument("--probe", action="append", default=[],
                    help="debug command (JSON object or bare name) recorded with every screenshot")
    ap.add_argument("--final", action="append", default=[],
                    help="debug command (JSON) sent once at the end of the budget; may use {out}")
    ap.add_argument("--dll-dir", type=Path, default=Path(r"C:\msys64\mingw64\bin"),
                    help="prepended to the child's PATH (MinGW runtime DLLs for dev builds)")
    a = ap.parse_args()
    import os
    env = dict(os.environ)
    if a.dll_dir and a.dll_dir.is_dir():
        env["PATH"] = f"{a.dll_dir};{env.get('PATH', '')}"

    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    args = [str(a.exe.resolve()), "--game", str(a.game.resolve()), "--disc", str(a.disc.resolve()),
            "--bios", str(a.bios.resolve()), "--debug-port", str(a.port), "--no-launcher"]
    if a.window == "hidden":
        args.append("--hidden-window")
    elif a.window == "headless-opengl":
        args.append("--headless-opengl")
    if a.memcard_dir:
        args += ["--memcard-dir", str(a.memcard_dir.resolve())]
    inputs = json.loads(a.inputs.read_text(encoding="utf-8-sig")) if a.inputs else []
    probes = [json.loads(p) if p.lstrip().startswith("{") else {"cmd": p} for p in a.probe]

    report: dict = {"argv": args, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "shots": [],
                    "events": [], "verdict": "FAIL", "reasons": []}
    log = (out / "runtime_stdout.log").open("wb")
    t0 = time.time()
    proc = subprocess.Popen(args, cwd=str(a.exe.resolve().parent), stdout=log, stderr=subprocess.STDOUT, env=env)
    dbg = Debug(a.port)
    if not dbg.connect(t0 + 30):
        report["reasons"].append("debug server never accepted a connection within 30 s")
    else:
        try:
            report["events"].append({"t": round(time.time() - t0, 2), "ping": dbg.call({"cmd": "ping"})})
            # Events fire at wall-clock seconds ("at") or at a guest frame ("at_frame").
            # Guest-frame timing is reproducible across runs; wall-clock drifts by ~1-2 s.
            pending = [e for e in inputs if "at" in e]
            pending.sort(key=lambda e: e["at"])
            pending_f = sorted([e for e in inputs if "at_frame" in e], key=lambda e: e["at_frame"])
            next_shot = t0 + a.interval
            next_fpoll = 0.0
            n = 0
            while time.time() - t0 < a.seconds:
                if proc.poll() is not None:
                    report["reasons"].append(f"runtime exited early with code {proc.returncode} "
                                             f"after {time.time() - t0:.1f} s")
                    break
                now = time.time()
                while pending and now - t0 >= pending[0]["at"]:
                    ev = pending.pop(0)
                    report["events"].append({"t": round(now - t0, 2), "sent": ev["cmd"],
                                             "reply": dbg.call(ev["cmd"])})
                if pending_f and now >= next_fpoll:
                    next_fpoll = now + 0.05
                    fr = dbg.call({"cmd": "frame"}).get("frame", -1)
                    while pending_f and fr >= pending_f[0]["at_frame"]:
                        ev = pending_f.pop(0)
                        report["events"].append({"t": round(time.time() - t0, 2), "frame": fr,
                                                 "sent": ev["cmd"], "reply": dbg.call(ev["cmd"])})
                if now >= next_shot:
                    n += 1
                    p = out / f"shot_{n:03d}_{int(now - t0):04d}s.png"
                    rep = dbg.call({"cmd": "screenshot", "path": str(p)})
                    entry = {"t": round(now - t0, 2), "file": p.name, "reply": rep,
                             "frame": dbg.call({"cmd": "frame"}).get("frame")}
                    if p.is_file():
                        entry.update(png_stats(p))
                    for pr in probes:
                        try:
                            entry.setdefault("probes", {})[pr["cmd"]] = dbg.call(pr)
                        except Exception as e:
                            entry.setdefault("probes", {})[pr["cmd"]] = {"error": str(e)}
                    report["shots"].append(entry)
                    next_shot += a.interval
                time.sleep(0.1)
            if proc.poll() is None:
                for fc in a.final:
                    cmd = json.loads(fc.replace("{out}", out.as_posix()))
                    try:
                        report["events"].append({"t": round(time.time() - t0, 2), "final": cmd,
                                                 "reply": dbg.call(cmd, timeout=60)})
                    except Exception as e:
                        report["events"].append({"final": cmd, "error": str(e)})
                try:
                    report["events"].append({"t": round(time.time() - t0, 2), "frame": dbg.call({"cmd": "frame"})})
                except Exception as e:  # informative only
                    report["events"].append({"frame_error": str(e)})
        except Exception as e:
            report["reasons"].append(f"debug session error: {e!r}")
    alive = proc.poll() is None
    report["alive_at_end"] = alive
    if alive:
        try:
            dbg.call({"cmd": "quit"}, timeout=5)
        except Exception:
            pass
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
    report["exit_code"] = proc.returncode
    log.close()

    good = [s for s in report["shots"] if s.get("unique_colours_sampled", 0) > 1]
    digests = {s.get("digest") for s in good}
    report["summary"] = {"shots": len(report["shots"]), "non_blank": len(good), "distinct_frames": len(digests)}
    if not alive:
        report["reasons"].append("process not alive at end of budget")
    if not good:
        report["reasons"].append("no non-blank screenshot")
    if len(digests) < 2:
        report["reasons"].append("screen never changed between screenshots")
    if not report["reasons"]:
        report["verdict"] = "PASS"
    (out / "boot_gate.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[{report['verdict']}] {report['summary']} alive_at_end={alive}")
    for r in report["reasons"]:
        print("  -", r)
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
