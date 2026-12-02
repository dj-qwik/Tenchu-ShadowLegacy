#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Replacement model packs (Phase 6 R6b): list and build.

  python tools/assets/packs.py list
  python tools/assets/packs.py build <pack id>

A pack is a folder local/packs/<id>/ with pack.json and glTF/GLB models:

  {"format": 1, "id": "my-pack", "name": "My pack", "game": "tenchu1",
   "author": "...", "licence": "CC-BY-4.0", "shareable": true,
   "models": [{"target": "HUMAN/RIKIMARU.MAD", "file": "rikimaru.glb"}]}

- target: the original character file the model replaces (path inside DATA.VOL's CDIMAGE).
  Characters are recognised in game by that file's per-part vertex counts, read from the
  player's own extracted disc at build time, so packs never carry game data for matching.
- models: rigged GLB with joints part00..partNN or the humanoid names of t1_rig.json, the same
  part count as the target (rigid parts; tools/assets/t1_character.py exports a reference rig).
- shareable: false for packs generated from the disc (they contain the game's own textures
  and shapes); only packs made entirely of original content may be shared.
Build writes local/packs/<id>/tenchu1/<name>.slm (SLM2), which the game loads when the launcher
option points at the pack (SHADOW_MODEL_PACK).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gltf_to_slm  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PACKS = ROOT / "local" / "packs"
CDIMAGE = {"tenchu1": ROOT / "local" / "assets" / "tenchu1" / "vol" / "K" / "WORK" / "CDIMAGE"}


def read(pid: str) -> dict:
    m = json.loads((PACKS / pid / "pack.json").read_text(encoding="utf-8"))
    if m.get("format") != 1 or m.get("id") != pid:
        raise SystemExit(f"{pid}: pack.json format 1 with a matching id required")
    return m


def listing() -> list[dict]:
    out = []
    for d in sorted(PACKS.glob("*/pack.json")) if PACKS.is_dir() else []:
        try:
            m = read(d.parent.name)
        except Exception as e:  # noqa: BLE001
            out.append({"id": d.parent.name, "error": str(e)}); continue
        built = d.parent / m.get("game", "tenchu1")
        out.append({"id": m["id"], "name": m.get("name", m["id"]), "game": m.get("game"),
                    "models": len(m.get("models", [])), "shareable": bool(m.get("shareable")),
                    "built": len(list(built.glob("*.slm"))) if built.is_dir() else 0})
    return out


def build(pid: str) -> dict:
    m = read(pid)
    game = m.get("game", "tenchu1")
    if game not in CDIMAGE or not CDIMAGE[game].is_dir():
        raise SystemExit(f"{game}: extract the disc first (shadow.py assets generate {game})")
    out = PACKS / pid / game
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.slm"):
        old.unlink()
    done, failed = [], {}
    for e in m.get("models", []):
        src = PACKS / pid / e["file"]
        mad = CDIMAGE[game] / e["target"]
        try:
            st = gltf_to_slm.convert(src, out / (Path(e["target"]).stem.lower() + ".slm"),
                                     gltf_to_slm.fingerprint(mad))
            done.append({"target": e["target"], "triangles": st["triangles"]})
        except BaseException as ex:  # noqa: BLE001 - SystemExit from part-count mismatches too
            failed[e["target"]] = str(ex)
    return {"pack": pid, "built": len(done), "failed": failed, "models": done, "dir": str(out)}


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "list":
        print(json.dumps(listing(), indent=1))
    elif len(sys.argv) >= 3 and sys.argv[1] == "build":
        print(json.dumps(build(sys.argv[2]), indent=1))
    else:
        print(__doc__)
