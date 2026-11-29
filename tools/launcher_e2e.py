#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""End-to-end launcher test: launcher -> shadow.py -> game, then end the session.

  python tools/launcher_e2e.py <game> --end quit|kill [--wait 35] [--out DIR]

Starts ShadowLegacy.exe --auto play:<game> --exit-after-task, waits for the game process,
captures one frame through the game's debug server (port 4370), then ends the game either
cleanly ("quit" debug command) or abruptly ("kill", simulating a crash). PASS requires:
game process appeared, frame captured, launcher exited and reported the expected outcome
(clean exit -> ok:true; kill -> ok:false with a crash_report file that exists).
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXES = {"tenchu1": "Tenchu_Stealth_Assassins_Recompiled.exe", "tenchu2": "tenchu_2_birth_of_the_stealth_assassins.exe"}


def dbg(cmd: dict, timeout=10.0) -> dict:
    with socket.create_connection(("127.0.0.1", 4370), timeout=timeout) as s:
        s.sendall((json.dumps(cmd) + "\n").encode())
        buf = b""
        dec = json.JSONDecoder()
        while True:
            chunk = s.recv(65536)
            if not chunk:
                raise ConnectionError("closed")
            buf += chunk
            try:
                return dec.raw_decode(buf.decode("utf-8", "replace").lstrip())[0]
            except json.JSONDecodeError:
                continue


def pids(image: str) -> list[int]:
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}", "/FO", "CSV", "/NH"],
                         capture_output=True, encoding="utf-8", errors="replace").stdout
    return [int(l.split('","')[1]) for l in out.splitlines() if l.startswith('"')]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("game", choices=EXES)
    ap.add_argument("--end", choices=["quit", "kill"], default="quit")
    ap.add_argument("--wait", type=float, default=35)
    ap.add_argument("--out", type=Path, default=ROOT / "local" / "reports" / "launcher" / "e2e")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = r"C:\msys64\mingw64\bin;" + env.get("PATH", "")
    launcher = ROOT / "local" / "b" / "launcher" / "ShadowLegacy.exe"
    rep = {"game": a.game, "end": a.end, "reasons": []}
    lp = subprocess.Popen([str(launcher), "--auto", f"play:{a.game}", "--exit-after-task"],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, encoding="utf-8", errors="replace")
    t0 = time.time()
    gp: list[int] = []
    while time.time() - t0 < 30 and not gp:
        gp = pids(EXES[a.game])
        time.sleep(0.5)
    rep["game_started_s"] = round(time.time() - t0, 1) if gp else None
    if not gp:
        rep["reasons"].append("game process never appeared")
    else:
        time.sleep(a.wait)
        shot = a.out / f"{a.game}_from_launcher.png"
        try:
            rep["screenshot"] = dbg({"cmd": "screenshot", "path": str(shot)})
            rep["frame"] = dbg({"cmd": "frame"}).get("frame")
        except Exception as e:
            rep["reasons"].append(f"debug server: {e!r}")
        if a.end == "quit":
            try:
                dbg({"cmd": "quit"}, timeout=5)
            except Exception:
                pass
        else:
            subprocess.run(["taskkill", "/F", "/PID", str(gp[0])], capture_output=True)
    try:
        out, _ = lp.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        lp.kill()
        out = ""
        rep["reasons"].append("launcher did not exit after the game ended")
    line = next((l for l in out.splitlines() if l.startswith("task result: ")), "")
    rep["launcher_output"] = out.strip()[-2000:]
    res = {}
    try:
        res = json.loads(line[len("task result: "):]) if line else {}
    except json.JSONDecodeError:
        rep["reasons"].append("unparseable task result")
    rep["task_result"] = res
    if a.end == "quit" and res.get("ok") is not True:
        rep["reasons"].append("expected a clean exit (ok: true)")
    if a.end == "kill":
        cr = res.get("crash_report")
        if res.get("ok") is not False or not cr or not Path(cr).is_file():
            rep["reasons"].append("expected ok:false with an existing crash_report")
    rep["verdict"] = "FAIL" if rep["reasons"] else "PASS"
    (a.out / f"{a.game}_{a.end}.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(f"[{rep['verdict']}] {a.game} end={a.end} started_in={rep['game_started_s']}s frame={rep.get('frame')} "
          f"result={json.dumps(res)}")
    for r in rep["reasons"]:
        print("  -", r)
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
