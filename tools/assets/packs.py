#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Replacement model packs (Phase 6 R6b/R6c): list and build.

  python tools/assets/packs.py list
  python tools/assets/packs.py build <pack id> [<game>]

A pack is a folder local/packs/<id>/ with pack.json and glTF/GLB models. One pack can carry
models for both games:

  {"format": 2, "id": "my-pack", "name": "My pack", "author": "...", "licence": "CC-BY-4.0",
   "shareable": true,
   "games": {"tenchu1": [{"target": "HUMAN/RIKIMARU.MAD", "file": "models-tenchu1/rikimaru.glb"}],
             "tenchu2": [{"target": "GAME/ACTOR/RIKIMARU.MDL", "file": "models-tenchu2/rikimaru.glb"}]}}

(format 1, still read: "game": "<game>", "models": [...] for a single game.)
- target: the original character file the model replaces: Tenchu 1, a path inside DATA.VOL's
  CDIMAGE (HUMAN/RIKIMARU.MAD); Tenchu 2, a path inside VOLUME.DAT (GAME/ACTOR/RIKIMARU.MDL).
  Characters are recognised in game by that file's per-part vertex counts (Tenchu 2: also its
  UV layout), read from the player's own extracted disc at build time, so packs never carry
  game data for matching.
- models: rigged GLB with joints part00..partNN or the humanoid names of t1_rig.json, the same
  part count as the target (Tenchu 1: rigid parts, t1_character.py exports a reference rig;
  Tenchu 2: one skinned mesh, each vertex follows its strongest joint, t2_character.py).
- shareable: false for packs generated from the disc (they contain the game's own textures
  and shapes); only packs made entirely of original content may be shared.
Build writes local/packs/<id>/<game>/<name>.slm (SLM2 for Tenchu 1, SLM3 for Tenchu 2), which
the game loads when the launcher option points at the pack (SHADOW_MODEL_PACK), and beside it
<name>.slmat, the model's generated material maps (R6e, materials.py; per-asset overrides in
the pack's materials.json).
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gltf_to_slm  # noqa: E402
import materials  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PACKS = ROOT / "local" / "packs"
CDIMAGE = {"tenchu1": ROOT / "local" / "assets" / "tenchu1" / "vol" / "K" / "WORK" / "CDIMAGE",
           "tenchu2": ROOT / "local" / "assets" / "tenchu2" / "vol"}


def read(pid: str) -> dict:
    m = json.loads((PACKS / pid / "pack.json").read_text(encoding="utf-8"))
    if m.get("format") not in (1, 2) or m.get("id") != pid:
        raise SystemExit(f"{pid}: pack.json format 1 or 2 with a matching id required")
    return m


def games(m: dict) -> dict:
    """{game: [model entries]} for either format."""
    if m.get("format") == 2:
        return dict(m.get("games", {}))
    return {m.get("game", "tenchu1"): m.get("models", [])}


def slm_name(game: str, target: str) -> str:
    """Built file name: Tenchu 1 by file stem (rikimaru.slm); Tenchu 2 with its folder, since
    actor, weapon and item folders reuse names (actor_rikimaru.slm, weapon_boron.slm)."""
    t = Path(target)
    return (f"{t.parent.name.lower()}_{t.stem.lower()}.slm" if game == "tenchu2" else f"{t.stem.lower()}.slm")


def listing() -> list[dict]:
    out = []
    for d in sorted(PACKS.glob("*/pack.json")) if PACKS.is_dir() else []:
        try:
            m = read(d.parent.name)
        except Exception as e:  # noqa: BLE001
            out.append({"id": d.parent.name, "error": str(e)}); continue
        for game, models in games(m).items():
            built = d.parent / game
            out.append({"id": m["id"], "name": m.get("name", m["id"]), "game": game, "models": len(models),
                        "shareable": bool(m.get("shareable")),
                        "built": len(list(built.glob("*.slm"))) if built.is_dir() else 0})
    return out


def build(pid: str, only: str | None = None) -> dict:
    m = read(pid)
    res = {"pack": pid, "built": 0, "failed": {}, "models": [], "dir": str(PACKS / pid)}
    for game, models in games(m).items():
        if only and game != only:
            continue
        if game not in CDIMAGE or not CDIMAGE[game].is_dir():
            raise SystemExit(f"{game}: extract the disc first (shadow.py assets generate {game})")
        out = PACKS / pid / game
        out.mkdir(parents=True, exist_ok=True)
        for old in [*out.glob("*.slm"), *out.glob("*.slmat")]:
            old.unlink()
        ovr = materials.load_overrides(PACKS / pid)
        for e in models:
            src = PACKS / pid / e["file"]
            orig = CDIMAGE[game] / e["target"]
            dst = out / slm_name(game, e["target"])
            try:
                st = (gltf_to_slm.convert_v3(src, dst, gltf_to_slm.fingerprint_t2(orig), gltf_to_slm.t2_original(orig))
                      if game == "tenchu2"
                      else gltf_to_slm.convert(src, dst, gltf_to_slm.fingerprint(orig)))
                # R6e: its generated material maps (<name>.slmat), from the model's own textures
                ms = materials.build_model(src, dst, game, e["target"], PACKS / pid, ovr)
                res["models"].append({"game": game, "target": e["target"], "triangles": st["triangles"],
                                      "material_maps": ms["maps"]})
                res["built"] += 1
            except BaseException as ex:  # noqa: BLE001 - SystemExit from part-count mismatches too
                res["failed"][f"{game}:{e['target']}"] = str(ex)
    return res


def write_generated(pid: str, name: str, game: str, shareable: bool, models: list[tuple[str, Path]],
                    note: str) -> dict:
    """(Re)write one game's section of a generated pack, keeping the other game's, and build it."""
    d = PACKS / pid
    d.mkdir(parents=True, exist_ok=True)
    sections = {}
    if (d / "pack.json").is_file():
        try:
            old = read(pid)
            for g, ms in games(old).items():
                if g != game:
                    sections[g] = ms          # the other game's models stay (format 1 files at the root)
        except SystemExit:
            pass
    kept = {e["file"] for ms in sections.values() for e in ms}
    for f in d.glob("*.glb"):                 # this game's format-1 leftovers
        if f.name not in kept:
            f.unlink()
    src = d / f"models-{game}"
    if src.is_dir():
        shutil.rmtree(src)
    src.mkdir()
    entries = []
    for target, glb in models:
        if glb.is_file():
            name = Path(slm_name(game, target)).with_suffix(".glb").name    # unique across folders
            shutil.copyfile(glb, src / name)
            entries.append({"target": target, "file": f"models-{game}/{name}"})
    sections[game] = entries
    (d / "pack.json").write_text(json.dumps({"format": 2, "id": pid, "name": name, "author": "Shadow Legacy generator",
                                             "licence": note, "shareable": shareable, "games": sections}, indent=1),
                                 encoding="utf-8")
    return build(pid, game)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "list":
        print(json.dumps(listing(), indent=1))
    elif len(sys.argv) >= 3 and sys.argv[1] == "build":
        print(json.dumps(build(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None), indent=1))
    else:
        print(__doc__)
