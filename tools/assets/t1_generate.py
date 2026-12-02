#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Generate Tenchu 1's local 3D assets from the player's disc in one go (launcher: game page ->
"3D assets" -> Generate).

  python tools/assets/t1_generate.py [--skip-enhance]

1. Extract \\TENCHU\\DATA.VOL (read-only on the dump) to local/assets/tenchu1/vol.
2. Export every character (rigged, animated GLB) and weapon (GLB): local/assets/tenchu1/models.
3. Pack "original" (round-trip of the extracted models: a check that replacement is exact).
4. Pack "enhanced-auto": every skinned character through Blender's automated enhancement
   (weld, creases, subdivision), when Blender is installed (local/tools/blender-*).
5. Pack "mannequin-test": procedural mannequins (no game data) for Rikimaru and Ayame.
Each pack is built for the game (SLM2). Prints @@progress lines for the launcher.
Everything written is derived from the player's disc (except the mannequin geometry) and stays
under local/; generated packs are marked not shareable.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import packs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
MODELS = ROOT / "local" / "assets" / "tenchu1" / "models"


def blender() -> Path | None:
    for d in sorted((ROOT / "local" / "tools").glob("blender-*"), reverse=True):
        if (d / "blender.exe").is_file():
            return d / "blender.exe"
    return None


def progress(stage: str, pct: int):
    print(f"@@progress {stage} {pct}", flush=True)


def run(args, **kw):
    r = subprocess.run(args, capture_output=True, text=True, errors="replace", **kw)
    if r.returncode != 0:
        raise SystemExit(f"{Path(args[1] if args[0] == PY else args[0]).name} failed: {(r.stdout + r.stderr)[-800:]}")
    return r.stdout


def make_pack(pid: str, name: str, shareable: bool, models: list[tuple[str, Path]], note: str):
    d = packs.PACKS / pid
    if d.is_dir():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    entries = []
    for target, glb in models:
        if glb.is_file():
            shutil.copyfile(glb, d / glb.name)
            entries.append({"target": target, "file": glb.name})
    (d / "pack.json").write_text(json.dumps({"format": 1, "id": pid, "name": name, "game": "tenchu1",
                                             "author": "Shadow Legacy generator", "licence": note,
                                             "shareable": shareable, "models": entries}, indent=1),
                                 encoding="utf-8")
    return packs.build(pid)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skip-enhance", action="store_true")
    a = ap.parse_args()
    tools = ROOT / "tools" / "assets"
    progress("extract", 5)
    print(run([PY, "-I", str(tools / "t1_vol.py"), "extract"]).strip().splitlines()[-1])
    progress("export", 20)
    print(run([PY, "-I", str(tools / "t1_batch.py")]).strip().splitlines()[-1])
    report = json.loads((MODELS / "report.json").read_text(encoding="utf-8"))
    chars = {n: s for n, s in report["characters"].items() if s.get("parts", 0) > 1}
    progress("pack original", 45)
    res = {"original": make_pack("original", "Original (round-trip check)", False,
                                 [(f"HUMAN/{n}.MAD", MODELS / f"{n.lower()}.glb") for n in chars],
                                 "Derived from your disc: do not share")}
    b = blender()
    if b and not a.skip_enhance:
        progress("enhance (Blender)", 55)
        enh = MODELS / "enhanced"
        enh.mkdir(exist_ok=True)
        jobs = [[str(MODELS / f"{n.lower()}.glb"), str(enh / f"{n.lower()}.glb")] for n in chars]
        (enh / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
        run([str(b), "-b", "--factory-startup", "-P", str(tools / "blender_enhance.py"), "--", str(enh / "jobs.json"), "1"])
        progress("pack enhanced", 85)
        res["enhanced-auto"] = make_pack("enhanced-auto", "Enhanced (automatic)", False,
                                         [(f"HUMAN/{n}.MAD", enh / f"{n.lower()}.glb") for n in chars],
                                         "Derived from your disc: do not share")
        progress("mannequin", 92)
        man = MODELS / "mannequin"
        man.mkdir(exist_ok=True)
        for n in ("RIKIMARU", "AYAME"):
            if n in chars:
                run([str(b), "-b", "--factory-startup", "-P", str(tools / "blender_mannequin.py"), "--",
                     str(MODELS / f"{n.lower()}.glb"), str(man / f"{n.lower()}.glb")])
        res["mannequin-test"] = make_pack("mannequin-test", "Mannequin (test)", False,
                                          [(f"HUMAN/{n}.MAD", man / f"{n.lower()}.glb") for n in ("RIKIMARU", "AYAME")],
                                          "Procedural geometry; proportions from your disc's rig")
    elif not b:
        print("Blender not installed: enhanced and mannequin packs skipped")
    progress("done", 100)
    summary = {k: {"built": v["built"], "failed": len(v["failed"])} for k, v in res.items()}
    print("@@summary " + json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
