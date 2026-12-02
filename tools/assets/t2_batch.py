#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Export every Tenchu 2 character model (GAME\\ACTOR, rigged .MDL with 8+ parts) to GLB.

  python tools/assets/t2_batch.py

Named actors use their .ARC textures; actors known only by key (most enemies) are exported
with the game's texture page / palette names over blank images (in-game replacement draws
with the game's own VRAM, so packs still work). Writes local/assets/tenchu2/models/<name>.glb
and report.json (fingerprints, part counts, failures). Fingerprint collisions (two files with
the same per-part vertex counts, which the game hook cannot tell apart) are listed.
Everything comes from the player's disc and stays under local/.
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
MIN_PARTS = 8


def main() -> int:
    if not T.ACTOR.is_dir():
        raise SystemExit("extract the disc first (t2_vol.py extract)")
    MODELS.mkdir(parents=True, exist_ok=True)
    chars, failed, fps = {}, {}, collections.defaultdict(list)
    for mdl in sorted(T.ACTOR.iterdir()):
        if not mdl.is_file() or mdl.suffix.upper() not in (".MDL", ".BIN"):
            continue
        d = mdl.read_bytes()
        if not T.is_mdl(d) or int.from_bytes(d[6:8], "little") < MIN_PARTS:
            continue
        try:
            st = T.export_file(mdl, mdl.with_suffix(".ARC"), MODELS / f"{mdl.stem.lower()}.glb")
            fp = gltf_to_slm.fingerprint_t2(mdl)
            st.update({"file": f"GAME/ACTOR/{mdl.name}", "named": mdl.suffix.upper() == ".MDL", "fingerprint": fp})
            chars[mdl.stem.upper()] = st
            fps[tuple(fp)].append(mdl.name)
        except Exception as e:  # noqa: BLE001
            failed[mdl.name] = str(e)
    rep = {"characters": chars, "failed": failed,
           "fingerprint_collisions": [v for v in fps.values() if len(v) > 1]}
    (MODELS / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({"characters": len(chars), "named": sum(1 for c in chars.values() if c["named"]),
                      "failed": len(failed), "collisions": len(rep["fingerprint_collisions"]),
                      "bad_polygons": sum(c["bad_polygons"] for c in chars.values())}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
