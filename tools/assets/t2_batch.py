#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Export Tenchu 2's characters, weapons and items (.MDL, named or by key) to GLB.

  python tools/assets/t2_batch.py

- characters: GAME\\ACTOR models with 8+ parts (rigged); named actors use their own .ARC.
- weapons: GAME\\WEAPON (single part), textures from WEAPON.ARC and NINJA.ARC.
- items: GAME\\ITEM (single part), textures from ITEM.ARC.
Models known only by key that have no archive get the game's texture page / palette names
over blank images (in-game replacement draws with the game's own VRAM, so packs still work).
Writes local/assets/tenchu2/models/<name>.glb (weapons/ and items/ subfolders) and
report.json (fingerprints, failures, fingerprint collisions: files with the same per-part
vertex counts and UV layout, which the game hook cannot tell apart). Everything comes from the
player's disc and stays under local/.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gltf_to_slm  # noqa: E402
import t2_character as T  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "local" / "assets" / "tenchu2" / "models"
GAME_DIR = T.ACTOR.parent
MIN_PARTS = 8
KINDS = {  # report key: (folder, output subfolder, minimum parts, shared archives)
    "characters": ("ACTOR", "", MIN_PARTS, []),
    "weapons": ("WEAPON", "weapons", 1, ["WEAPON.ARC", "NINJA.ARC"]),
    "items": ("ITEM", "items", 1, ["ITEM.ARC"]),
}


def export_kind(kind: str, fps: dict) -> tuple[dict, dict]:
    folder, sub, min_parts, shared = KINDS[kind]
    src = GAME_DIR / folder
    out_dir = MODELS / sub if sub else MODELS
    out_dir.mkdir(parents=True, exist_ok=True)
    done, failed = {}, {}
    for mdl in sorted(src.iterdir()) if src.is_dir() else []:
        if not mdl.is_file() or mdl.suffix.upper() not in (".MDL", ".BIN"):
            continue
        d = mdl.read_bytes()
        if not T.is_mdl(d) or int.from_bytes(d[6:8], "little") < min_parts:
            continue
        arcs = [mdl.with_suffix(".ARC")] + [src / a for a in shared]
        try:
            st = T.export_file(mdl, arcs, out_dir / f"{mdl.stem.lower()}.glb")
            orig = gltf_to_slm.t2_original(mdl)
            fp = gltf_to_slm.fingerprint_t2(mdl)
            st.update({"file": f"GAME/{folder}/{mdl.name}", "named": mdl.suffix.upper() == ".MDL",
                       "fingerprint": fp, "glb": str((out_dir / f"{mdl.stem.lower()}.glb").relative_to(MODELS))})
            done[mdl.stem.upper()] = st
            fps[(tuple(fp), orig["npolys"], orig["uvhash"])].append(f"{folder}/{mdl.name}")
        except Exception as e:  # noqa: BLE001
            failed[f"{folder}/{mdl.name}"] = str(e)
    return done, failed


def main() -> int:
    if not T.ACTOR.is_dir():
        raise SystemExit("extract the disc first (t2_vol.py extract)")
    rep, fps, failed = {}, collections.defaultdict(list), {}
    for kind in KINDS:
        rep[kind], f = export_kind(kind, fps)
        failed.update(f)
    rep["failed"] = failed
    rep["fingerprint_collisions"] = [v for v in fps.values() if len(v) > 1]
    (MODELS / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({**{k: len(rep[k]) for k in KINDS},
                      "named": sum(1 for k in KINDS for c in rep[k].values() if c["named"]),
                      "failed": len(failed), "collisions": len(rep["fingerprint_collisions"]),
                      "bad_polygons": sum(c["bad_polygons"] for k in KINDS for c in rep[k].values())}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
