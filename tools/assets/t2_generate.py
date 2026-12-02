#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Generate Tenchu 2's local 3D assets from the player's disc in one go (launcher: game page ->
"3D assets" -> Generate).

  python tools/assets/t2_generate.py [--skip-enhance]

1. Extract \\TENCHU2\\VOLUME.DAT (read-only on the dump) to local/assets/tenchu2/vol.
2. Export every character (rigged GLB), weapon and item: local/assets/tenchu2/models
   (t2_batch.py).
3. Pack "original" (round-trip of the extracted models: a check that replacement is exact).
4. Pack "enhanced-auto": every model through Blender's automated enhancement (weld,
   creases, subdivision), when Blender is installed (local/tools/blender-*).
5. Pack "mannequin-test": procedural mannequins (no game data) for Rikimaru and Ayame.
Each pack gets a Tenchu 2 section next to Tenchu 1's (SLM3). Prints @@progress lines for the
launcher. Everything written is derived from the player's disc (except the mannequin geometry)
and stays under local/; generated packs are marked not shareable.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import packs  # noqa: E402
from t1_generate import blender, progress, run, PY  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "local" / "assets" / "tenchu2" / "models"
GAME = "tenchu2"
MANNEQUINS = ("RIKIMARU", "AYAME")
HANDS = "part05,part11"           # Tenchu 2's hand bones (skin colour on the mannequin)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skip-enhance", action="store_true")
    a = ap.parse_args()
    tools = ROOT / "tools" / "assets"
    progress("extract", 5)
    print(run([PY, "-I", str(tools / "t2_vol.py"), "extract"]).strip().splitlines()[-1])
    progress("export", 20)
    print(run([PY, "-I", str(tools / "t2_batch.py")]).strip().splitlines()[-1])
    report = json.loads((MODELS / "report.json").read_text(encoding="utf-8"))
    chars = report["characters"]           # name -> {"file": "GAME/ACTOR/...", "glb": "...", ...}
    # characters, weapons and items: (target, glb relative to models/)
    models = [(c["file"], c["glb"]) for kind in ("characters", "weapons", "items") for c in report.get(kind, {}).values()]
    note = "Derived from your disc: do not share"
    progress("pack original", 45)
    res = {"original": packs.write_generated("original", "Original (round-trip check)", GAME, False,
                                             [(t, MODELS / g) for t, g in models], note)}
    b = blender()
    if b and not a.skip_enhance:
        progress("enhance (Blender)", 55)
        enh = MODELS / "enhanced"
        enh.mkdir(exist_ok=True)
        jobs = [[str(MODELS / g), str(enh / g)] for _t, g in models]
        for _s, o in jobs:
            Path(o).parent.mkdir(parents=True, exist_ok=True)
        (enh / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
        run([str(b), "-b", "--factory-startup", "-P", str(tools / "blender_enhance.py"), "--", str(enh / "jobs.json"), "1"])
        progress("pack enhanced", 85)
        res["enhanced-auto"] = packs.write_generated("enhanced-auto", "Enhanced (automatic)", GAME, False,
                                                     [(t, enh / g) for t, g in models], note)
        progress("mannequin", 92)
        man = MODELS / "mannequin"
        man.mkdir(exist_ok=True)
        for n in MANNEQUINS:
            if n in chars:
                run([str(b), "-b", "--factory-startup", "-P", str(tools / "blender_mannequin.py"), "--",
                     str(MODELS / f"{n.lower()}.glb"), str(man / f"{n.lower()}.glb"), HANDS])
        res["mannequin-test"] = packs.write_generated("mannequin-test", "Mannequin (test)", GAME, False,
                                                      [(chars[n]["file"], man / f"{n.lower()}.glb") for n in MANNEQUINS if n in chars],
                                                      "Procedural geometry; proportions from your disc's rig")
    elif not b:
        print("Blender not installed: enhanced and mannequin packs skipped")
    progress("done", 100)
    summary = {k: {"built": v["built"], "failed": len(v["failed"])} for k, v in res.items()}
    print("@@summary " + json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
