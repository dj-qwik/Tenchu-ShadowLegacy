#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Build modern (Remastered) Tenchu 1 characters with MPFB in Blender (Phase 6 R6g,
docs/phase6/R6G_MODERN_CHARACTERS.md).

  python tools/assets/t1_modern.py RIKIMARU [--pack modern] [--preview]
  python tools/assets/t1_modern.py --all [--pack modern]

For each character in tools/assets/modern_characters.json: reads the game's skeleton (joint pivots
from the character's .MAD, its height) and fingerprint from the player's extracted disc, runs
tools/assets/blender_modern.py in the project's Blender (MPFB installed), and writes
local/packs/<pack>/tenchu1/<name>.slm (SLM4: host renderer only) with the pack's pack.json.
Output is the player's own build: MPFB's assets are CC0, the skeleton numbers come from the disc.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t1_formats as F  # noqa: E402
import gltf_to_slm  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
VOL = ROOT / "local" / "assets" / "tenchu1" / "vol" / "K" / "WORK" / "CDIMAGE"
PACKS = ROOT / "local" / "packs"
BLENDER = ROOT / "local" / "tools" / "blender-4.5.9-windows-x64" / "blender.exe"


def rig(mad: Path) -> dict:
    _buf, parts = F.read_mad(mad.read_bytes())
    by_child = {p["child"]: k for k, p in enumerate(parts)}
    parent = [by_child.get(p["parent"], -1) if p["parent"] >= 0 else -1 for p in parts]
    glob = []
    for k, p in enumerate(parts):
        o = list(p["offset"])
        if parent[k] >= 0:
            o = [o[j] + glob[parent[k]][j] for j in range(3)]
        glob.append(o)
    ys = [v[1] + glob[k][1] for k, p in enumerate(parts) for o in p["tmd"] for v in o["verts"]]
    return {"parts": [{"pivot": glob[k], "parent": parent[k]} for k in range(len(parts))],
            "height": max(ys) - min(ys)}


def build(target: str, ch: dict, pack: str, preview: bool) -> dict:
    mad = VOL / target
    name = Path(target).stem.lower()
    out = PACKS / pack / "tenchu1" / f"{name}.slm"
    out.parent.mkdir(parents=True, exist_ok=True)
    job = {"rig": rig(mad), "fingerprint": gltf_to_slm.fingerprint(mad), "out": str(out), "character": ch}
    if preview:
        job["preview"] = str(ROOT / "local" / "reports" / "r6g" / f"modern_{name}")
    jf = PACKS / pack / f"job_{name}.json"
    jf.write_text(json.dumps(job), encoding="utf-8")
    if out.exists():
        out.unlink()                         # a failed run must not leave the old model looking built
    r = subprocess.run([str(BLENDER), "-b", "-P", str(Path(__file__).resolve().parent / "blender_modern.py"), "--", str(jf)],
                       capture_output=True, text=True, errors="replace")
    res = {"target": target, "out": str(out), "ok": r.returncode == 0 and out.is_file() and "MODERN_STATS " in r.stdout}
    for line in r.stdout.splitlines():
        if line.startswith(("MODERN_STATS ", "FIT_MM ", "OUTFIT ")):
            k, v = line.split(" ", 1)
            res[k.lower()] = json.loads(v)
    if not res["ok"]:
        res["log"] = (r.stdout + r.stderr)[-3000:]
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", nargs="?")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--pack", default="modern")
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((Path(__file__).resolve().parent / "modern_characters.json").read_text(encoding="utf-8"))["tenchu1"]
    targets = list(cfg) if a.all else [t for t in cfg if Path(t).stem.upper() == (a.name or "").upper()]
    if not targets:
        raise SystemExit("no such character in modern_characters.json")
    res = [build(t, cfg[t], a.pack, a.preview) for t in targets]
    d = PACKS / a.pack
    (d / "pack.json").write_text(json.dumps({"format": 2, "id": a.pack, "name": "Modern (MPFB)", "author": "Shadow Legacy generator",
                                             "licence": "; ".join(["MPFB CC0 assets"] + sorted({c["clothes_credit"] for c in cfg.values() if c.get("clothes_credit")})
                                                                  + ["skeleton from your disc: do not share"]),
                                             "shareable": False, "modern": True,
                                             "games": {"tenchu1": [{"target": t, "file": f"tenchu1/{Path(t).stem.lower()}.slm"} for t in cfg]}},
                                            indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0 if all(r["ok"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
