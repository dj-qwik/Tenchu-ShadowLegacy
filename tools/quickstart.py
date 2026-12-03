#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Quick start: jump straight to a mission for testing, from a saved state (no menus, no movies).

    python tools/quickstart.py list
    python tools/quickstart.py make <game> <point>     # build the start point once (scripted menus)
    python tools/quickstart.py run  <game> <point> [--hidden] [--port N]   # play / test from it
    python tools/quickstart.py make-all <game>

Points
  tenchu1: m1 .. m10 (Rikimaru), a1 .. a10 (Ayame). Built through the game's own menus: on
           the Select Stage screen the US version's stage-unlock code (hold R2, then Left,
           Left, Down, Down, Square, Square, Triangle, Square; verified 2026-12-01) opens every
           stage, then Down picks the mission. Nothing in the game's memory is written.
  tenchu2: training (story, Training Course), editor (Mission Editor, Shiunsai's First Test),
           toda (story, Lord Toda's War Camp, via the game's own all-missions code).

A point is a copy of a session folder: memory cards + the runtime's save state (slot 1). It
holds the game's RAM, so it is retail-derived and stays under local/states/ (ignored, never
committed). States are tied to the build that made them; after a rebuild that changes the
game executable, `make` again if a load is refused. `run` copies the point to a scratch
folder first, so the library stays as made.

As a library (test scripts): `start(game, point, port, env=None, hidden=True)` returns
(process, Debug) with the state loaded and the game running.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from boot_gate import Debug  # noqa: E402
from replay_check import paths  # noqa: E402

STATES = ROOT / "local" / "states"
SLOT = 1
T1_MISSIONS = 10


def points(game: str) -> dict:
    if game == "tenchu1":
        out = {}
        for ch, pre in ((0, "m"), (1, "a")):
            for n in range(1, T1_MISSIONS + 1):
                out[f"{pre}{n}"] = {"route": "t1_select", "mission": n, "ayame": bool(ch), "ready": "t1"}
        return out
    if game == "tenchu2":
        # Gameplay times from the replay/ws timelines (docs/phase5/WIDESCREEN_TENCHU.md): the
        # briefing fly-overs also use the camera, so readiness is the known gameplay time.
        return {"training": {"inputs": "tenchu2_story_start.json", "stop_at": 250, "ready_at": 264},
                "editor": {"inputs": "tenchu2_mission_editor.json", "stop_at_frame": 12860, "ready_frame": 13400},
                # Story mission 3 through the US all-missions code on the mission screen (hold
                # Select + Square + Circle, then Right x3, Up, Left, Down, R2): rain, bonfires.
                "toda": {"inputs": "tenchu2_mission_toda.json", "stop_at": 236, "ready_at": 246}}
    raise SystemExit(f"unknown game {game}")


def _launch(game: str, card: Path, port: int, env: dict | None, hidden: bool, config: str | None = None):
    exe, _t, disc, bios = paths(game)
    cfg = ROOT / "games" / game / (config or "shadow.game.toml")
    if not cfg.is_file():
        cfg = ROOT / "games" / game / "game.toml"
    e = dict(os.environ if env is None else env)
    e["PATH"] = r"C:\msys64\mingw64\bin;" + e.get("PATH", "")
    e.setdefault("PSX_INTERNAL_RESOLUTION", "2x")
    args = [str(exe), "--game", str(cfg), "--disc", str(disc), "--bios", str(bios), "--memcard-dir", str(card),
            "--no-launcher", "--debug-port", str(port)]
    if hidden:
        args.append("--hidden-window")
    log = (card / "runtime.log").open("wb")
    p = subprocess.Popen(args, cwd=str(exe.parent), env=e, stdout=log, stderr=subprocess.STDOUT)
    d = Debug(port)
    if not d.connect(time.time() + 60):
        p.kill()
        raise SystemExit("debug server did not answer")
    return p, d


def _rd(d: Debug, addr: int, n: int = 4) -> bytes:
    r = d.call({"cmd": "read_ram", "addr": f"0x{addr:08X}", "len": n})
    return bytes.fromhex(r.get("data") or r.get("hex") or "")


def _wb(d: Debug, addr: int, val: int) -> None:
    d.call({"cmd": "write_ram", "addr": f"0x{addr:08X}", "val": f"0x{val & 0xFF:02X}"})


# Pad bits (active-low): Up 4, Right 5, Down 6, Left 7, R2 9, Triangle 12, Cross 14, Square 15, Start 3.
_BIT = {"start": 3, "up": 4, "right": 5, "down": 6, "left": 7, "r2": 9, "triangle": 12, "cross": 14, "square": 15}


def _mask(*names: str) -> str:
    m = 0xFFFF
    for n in names:
        m &= ~(1 << _BIT[n])
    return hex(m)


def _press(d: Debug, name: str, wait: float = 1.2) -> None:
    d.call({"cmd": "press", "buttons": int(_mask(name), 16), "frames": 8})
    time.sleep(wait)


def _t1_select_route(d: Debug, t0: float, mission: int, ayame: bool) -> None:
    """Tenchu 1 menus by wall clock (timings from tests/inputs/tenchu1_mission1_start.json and a
    screenshot map of the flow, 2026-12-01): intro skip, title, character select, Select Stage
    with the unlock code, mission intro skip, items, start."""
    def at(sec: float):
        while time.time() - t0 < sec:
            time.sleep(0.05)
    at(95); _press(d, "start")          # skip the intro movie
    at(105); _press(d, "start")         # title -> START
    at(115); _press(d, "cross")         # START -> character select (~120 s)
    at(122)
    if ayame:
        _press(d, "right")
    at(125); _press(d, "cross")         # character -> Select Stage (~131 s)
    at(132)
    d.call({"cmd": "set_input", "buttons": _mask("r2")}); time.sleep(0.4)
    for b in ("left", "left", "down", "down", "square", "square", "triangle", "square"):
        d.call({"cmd": "set_input", "buttons": _mask("r2", b)}); time.sleep(0.15)
        d.call({"cmd": "set_input", "buttons": _mask("r2")}); time.sleep(0.15)
    time.sleep(0.3); d.call({"cmd": "clear_input"}); time.sleep(1.0)
    for _ in range(mission - 1):
        _press(d, "down")
    d.call({"cmd": "screenshot_hires", "path": str(STATES / "_last_stage_select.png")})
    _press(d, "cross", 20.0)            # stage chosen -> mission intro; skip it after it starts
    _press(d, "cross", 10.0)            # intro -> items screen
    _press(d, "start", 1.0)             # begin the mission


def _t1_hud_visible(d: Debug, png: Path) -> bool:
    """Tenchu 1's red health bar (bottom left) is on screen: gameplay, not a cut-scene.
    Measured 2026-12-01: 0.33 of the probe box is bar-red in play, 0.0 in opening cut-scenes."""
    from PIL import Image
    d.call({"cmd": "screenshot_hires", "path": str(png)})
    time.sleep(0.3)
    try:
        im = Image.open(png).convert("RGB")
    except OSError:
        return False
    w, h = im.size
    box = im.crop((int(w * 0.14), int(h * 0.865), int(w * 0.28), int(h * 0.885)))
    px = box.load()
    bw, bh = box.size
    red = sum(1 for x in range(bw) for y in range(bh) if px[x, y][0] > 120 and px[x, y][1] < 70 and px[x, y][2] < 70)
    return red / float(bw * bh) > 0.15


def _ready(d: Debug, kind: str) -> bool:
    if kind == "t1":   # MAIN.EXE in a mission: player state "standing" (gp 0x80095340 + 0x824)
        st = int.from_bytes(_rd(d, 0x80095340 + 0x824, 2), "little")
        return st == 0x501
    return True


def _exe_sha(game: str) -> str:
    exe = paths(game)[0]
    h = hashlib.sha256()
    with open(exe, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make(game: str, point: str, port: int = 4450) -> Path:
    spec = points(game).get(point)
    if not spec:
        raise SystemExit(f"unknown point {point!r} for {game} (see: quickstart.py list)")
    out = STATES / game / point
    work = STATES / game / f".{point}.work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    p, d = _launch(game, work, port, None, hidden=True)
    t0 = time.time()
    try:
        if spec.get("route") == "t1_select":
            _t1_select_route(d, t0, spec["mission"], spec["ayame"])
            script = []
        else:
            script = json.loads((ROOT / "tests" / "inputs" / spec["inputs"]).read_text(encoding="utf-8"))
        for s in script:
            if "at" in s:
                if spec.get("stop_at") is not None and s["at"] > spec["stop_at"]:
                    break
                while time.time() - t0 < s["at"]:
                    time.sleep(0.1)
            else:
                if spec.get("stop_at_frame") is not None and s["at_frame"] > spec["stop_at_frame"]:
                    break
                while d.call({"cmd": "frame"}).get("frame", -1) < s["at_frame"]:
                    time.sleep(0.02)
            d.call(s["cmd"])
        while spec.get("ready_at") and time.time() - t0 < spec["ready_at"]:
            time.sleep(0.2)
        while spec.get("ready_frame") and d.call({"cmd": "frame"}).get("frame", -1) < spec["ready_frame"]:
            time.sleep(0.1)
        deadline = time.time() + 240
        while not _ready(d, spec.get("ready", "")):
            if time.time() > deadline:
                raise SystemExit("gameplay not reached (timeout)")
            time.sleep(0.2)
        if spec.get("ready") == "t1":   # some missions open with a cut-scene: wait for the HUD
            deadline = time.time() + 120
            while not _t1_hud_visible(d, work / "hud_probe.png"):
                if time.time() > deadline:
                    raise SystemExit("HUD never appeared (cut-scene did not end?)")
                time.sleep(2.0)
        time.sleep(2.0)
        d.call({"cmd": "screenshot_hires", "path": str(work / "point.png")})
        if not d.call({"cmd": "savestate", "op": "save", "slot": SLOT}).get("ok"):
            raise SystemExit("savestate refused")
        for _ in range(80):
            st = d.call({"cmd": "savestate_status"})
            if st.get("last_op") == "save" and not st.get("pending"):
                break
            time.sleep(0.25)
        if not st.get("last_ok"):
            raise SystemExit(f"save failed: {st}")
    finally:
        try:
            d.call({"cmd": "quit"}, timeout=5)
        except Exception:
            pass
        try:
            p.wait(20)
        except Exception:
            p.kill()
    (work / "point.json").write_text(json.dumps({"game": game, "point": point, "made": time.strftime("%Y-%m-%d %H:%M:%S"),
                                                 "exe_sha256": _exe_sha(game), "seconds": round(time.time() - t0, 1)},
                                                indent=1), encoding="utf-8")
    shutil.rmtree(out, ignore_errors=True)
    work.rename(out)
    return out


def start(game: str, point: str, port: int = 4460, env: dict | None = None, hidden: bool = True,
          config: str | None = None):
    """config: a derived config name next to game.toml (e.g. shadow.game.pgxp.toml)."""
    src = STATES / game / point
    if not (src / "point.json").is_file():
        raise SystemExit(f"no start point {game}/{point}: run `quickstart.py make {game} {point}` first")
    meta = json.loads((src / "point.json").read_text(encoding="utf-8"))
    if meta.get("exe_sha256") != _exe_sha(game):
        print(f"note: {game}/{point} was made by another build; the load may be refused (make it again)")
    run = STATES / "_run" / f"{game}_{point}_{port}"
    shutil.rmtree(run, ignore_errors=True)
    shutil.copytree(src, run, ignore=shutil.ignore_patterns("runtime.log", "*.png"))
    p, d = _launch(game, run, port, env, hidden, config)
    try:
        # The state replaces everything; load as soon as the runtime accepts requests.
        deadline = time.time() + 60
        while True:
            r = d.call({"cmd": "savestate", "op": "load", "slot": SLOT})
            if r.get("ok"):
                break
            if time.time() > deadline:
                raise SystemExit(f"load refused: {r}")
            time.sleep(0.5)
        for _ in range(80):
            st = d.call({"cmd": "savestate_status"})
            if st.get("last_op") == "load" and not st.get("pending"):
                break
            time.sleep(0.25)
        if not st.get("last_ok"):
            raise SystemExit(f"load failed: {st}")
    except BaseException:
        p.kill()            # never leave a half-started game behind (it locks the exe for rebuilds)
        raise
    return p, d


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    m = sub.add_parser("make"); m.add_argument("game"); m.add_argument("point", nargs="+"); m.add_argument("--port", type=int, default=4450)
    ma = sub.add_parser("make-all"); ma.add_argument("game"); ma.add_argument("--port", type=int, default=4450)
    r = sub.add_parser("run"); r.add_argument("game"); r.add_argument("point")
    r.add_argument("--port", type=int, default=4460); r.add_argument("--hidden", action="store_true")
    a = ap.parse_args()
    if a.cmd == "list":
        for game in ("tenchu1", "tenchu2"):
            for pt in points(game):
                f = STATES / game / pt / "point.json"
                made = json.loads(f.read_text(encoding="utf-8"))["made"] if f.is_file() else "-"
                print(f"{game:8} {pt:9} {made}")
        return 0
    if a.cmd == "make":
        for i, pt in enumerate(a.point):
            t = time.time()
            print(f"made {make(a.game, pt, a.port + i)} in {time.time() - t:.0f} s", flush=True)
        return 0
    if a.cmd == "make-all":
        for i, pt in enumerate(points(a.game)):
            t = time.time()
            print(f"made {make(a.game, pt, a.port + i)} in {time.time() - t:.0f} s", flush=True)
        return 0
    t = time.time()
    p, d = start(a.game, a.point, a.port, hidden=a.hidden)
    print(f"{a.game}/{a.point} loaded in {time.time() - t:.1f} s (debug port {a.port}); close the window to end")
    p.wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
