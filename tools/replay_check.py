#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Deterministic replay regression harness (PSXRecomp player replays).

  python tools/replay_check.py record <game> <name> --inputs tests/inputs/X.json --frames N [--seconds S]
  python tools/replay_check.py play   [<game>] [<name>]        # all replays when omitted

Recording drives the game with a boot_gate input script while the runtime records P1 input
from power-on (PSX_REPLAY_RECORD_BOOT). Playback replays the exact input headless at full speed
and reads the runtime's JSON verdict (CPU cycles, RAM digests, endpoint RAM).

Replays live in local/replays/<game>/<name>.psxrpl: they embed memory-card images and are build
artefacts, so they are not committed. Re-record after intentional behaviour changes.
Results: local/reports/replays/<game>_<name>.json and a summary table on stdout.
Exit 0 = every replay in sync.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TITLES = {
    "tenchu1": ("Tenchu_Stealth_Assassins_Recompiled.exe", "Tenchu - Stealth Assassins (USA) (Rev 1).cue"),
    "tenchu2": ("tenchu_2_birth_of_the_stealth_assassins.exe", "Tenchu 2 - Birth of the Stealth Assassins (USA).cue"),
}
PY = sys.executable
EXIT_MEANING = {0: "in_sync", 3: "diverged", 4: "not_played_or_taken_over", 5: "not_recorded"}


def paths(game: str):
    """SHADOW_BUILD_SUFFIX selects a sibling build tree (e.g. "-pgxp" -> local/b/<game>-RelWithDebInfo-pgxp)."""
    exe, cue = TITLES[game]
    suffix = os.environ.get("SHADOW_BUILD_SUFFIX", "")
    return (ROOT / "local" / "b" / f"{game}-RelWithDebInfo{suffix}" / exe, ROOT / "games" / game / "game.toml",
            ROOT / "games" / game / "disc" / cue, ROOT / "scph1001.bin")


def env_base() -> dict:
    env = dict(os.environ)
    env["PATH"] = r"C:\msys64\mingw64\bin;" + env.get("PATH", "")
    env["PSX_INTERNAL_RESOLUTION"] = "2x"   # same host settings for record and play
    return env


def record(a) -> int:
    exe, toml, disc, bios = paths(a.game)
    card = ROOT / "local" / "saves" / f"replay-rec-{a.game}"
    shutil.rmtree(card, ignore_errors=True)
    card.mkdir(parents=True)
    env = env_base()
    env.update({"PSX_REPLAY_RECORD_BOOT": "1", "PSX_REPLAY_RECORD_FRAMES": str(a.frames), "PSX_REPLAY_EXIT_AT_END": "1"})
    out = ROOT / "local" / "reports" / "replays" / f"rec_{a.game}_{a.name}"
    cmd = [PY, "-I", str(ROOT / "tools" / "boot_gate.py"), "--exe", str(exe), "--game", str(toml), "--disc", str(disc),
           "--bios", str(bios), "--out", str(out), "--seconds", str(a.seconds), "--interval", "15",
           # hidden-window keeps real-time pacing, so wall-clock ("at") inputs land where intended
           "--window", "hidden", "--memcard-dir", str(card), "--inputs", str(a.inputs)]
    subprocess.run(cmd, env=env)
    recs = [p for p in (card / "replays").glob("*.psxrpl") if ".partial." not in p.name]
    if not recs:
        print("FAIL: no complete recording produced (raise --seconds?)")
        return 1
    dst = ROOT / "local" / "replays" / a.game / f"{a.name}.psxrpl"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(recs[0], dst)
    meta = {"game": a.game, "name": a.name, "inputs": str(a.inputs), "frames": a.frames,
            "recorded": time.strftime("%Y-%m-%dT%H:%M:%S")}
    dst.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"recorded {dst} ({dst.stat().st_size // 1024} KB)")
    return 0


def play_one(game: str, rpl: Path, toml_override: Path | None = None, tag: str = "") -> dict:
    exe, toml, disc, bios = paths(game)
    if toml_override:
        toml = toml_override.resolve()
    card = ROOT / "local" / "saves" / f"replay-play-{game}"
    card.mkdir(parents=True, exist_ok=True)
    rep = ROOT / "local" / "reports" / "replays"
    rep.mkdir(parents=True, exist_ok=True)
    verdict = rep / f"{game}_{rpl.stem}{tag}.json"
    verdict.unlink(missing_ok=True)
    env = env_base()
    env["PSX_REPLAY_EXIT_AT_END"] = "1"
    # The runtime also applies the player's mod selection beside the exe (mods/state.toml), which
    # the launcher writes on every Play: HD textures left on there change what a replay checks
    # (KNOWN_ISSUES KI-027). Say so, so a divergence is not blamed on the feature under test.
    st = exe.parent / "mods" / "state.toml"
    if st.is_file() and re.search(r'id = "hd-textures"\s*\nenabled = true', st.read_text(encoding="utf-8", errors="replace")):
        print(f"WARNING: {st} has HD textures enabled (the last launcher Play); "
              "Tenchu 2 replays then differ by 2 RAM pages (KI-027)", flush=True)
    t0 = time.time()
    with (rep / f"{game}_{rpl.stem}{tag}.log").open("wb") as lf:
        p = subprocess.run([str(exe), "--game", str(toml), "--disc", str(disc), "--bios", str(bios),
                            "--memcard-dir", str(card), "--no-launcher", "--headless-opengl", "--replay", str(rpl),
                            "--replay-verdict", str(verdict), "--replay-fast"],
                           cwd=str(exe.parent), env=env, stdout=lf, stderr=subprocess.STDOUT, timeout=3600)
    v = json.loads(verdict.read_text(encoding="utf-8")) if verdict.is_file() else {}
    return {"game": game, "replay": rpl.stem, "exit": p.returncode, "meaning": EXIT_MEANING.get(p.returncode, "error"),
            "result": v.get("result"), "frames": f"{v.get('frames_played')}/{v.get('frames_total')}",
            "ram_pages_diff": v.get("differing_ram_pages"), "digests": v.get("digests_checked"),
            "av_first_diff": v.get("first_divergence_frame") if "a" in str(v.get("divergence_parts", "")) else None,
            "seconds": round(time.time() - t0)}


def play(a) -> int:
    games = [a.game] if a.game else list(TITLES)
    rows = []
    for g in games:
        for rpl in sorted((ROOT / "local" / "replays" / g).glob("*.psxrpl")):
            if a.name and rpl.stem != a.name:
                continue
            toml = None
            if a.config_name:
                toml = ROOT / "games" / g / a.config_name
                if not toml.is_file():
                    print(f"missing {toml} (run tools/shadow_config.py)")
                    return 1
            elif a.toml_dir:
                toml = a.toml_dir / g / "game.toml"
                if not toml.is_file():
                    print(f"missing {toml}")
                    return 1
            rows.append(play_one(g, rpl, toml, a.tag))
            r = rows[-1]
            print(f"[{'PASS' if r['result'] == 'in_sync' else 'FAIL'}] {g}/{r['replay']}: {r['result']} frames={r['frames']} "
                  f"ram_diff={r['ram_pages_diff']} digests={r['digests']} av_first_diff={r['av_first_diff']} ({r['seconds']} s)")
    if not rows:
        print("no replays found under local/replays/")
        return 1
    (ROOT / "local" / "reports" / "replays" / "summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 0 if all(r["result"] == "in_sync" for r in rows) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("game", choices=TITLES); r.add_argument("name")
    r.add_argument("--inputs", type=Path, required=True); r.add_argument("--frames", type=int, required=True)
    r.add_argument("--seconds", type=float, default=0)
    p = sub.add_parser("play")
    p.add_argument("game", nargs="?", choices=TITLES); p.add_argument("name", nargs="?")
    p.add_argument("--toml-dir", type=Path,
                   help="play with <dir>/<game>/game.toml (e.g. local/cfg for the widescreen config)")
    p.add_argument("--config-name", help="play with games/<game>/<name> (e.g. shadow.game.pgxp.toml)")
    p.add_argument("--tag", default="", help="suffix for report/verdict file names")
    a = ap.parse_args()
    if a.cmd == "record":
        if not a.seconds:
            a.seconds = a.frames / 59.94 + 40
        return record(a)
    return play(a)


if __name__ == "__main__":
    sys.exit(main())
