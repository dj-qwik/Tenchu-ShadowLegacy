#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Export a Tenchu 2 stage (GAME\\STAGE\\MAP<n>) to one textured GLB.

  python tools/assets/t2_stage.py list
  python tools/assets/t2_stage.py export MAP10 [--out file.glb]
  python tools/assets/t2_stage.py export --all

Format (worked out 2026-12-02 from GAME.EXE, see docs/phase6/R6C_TENCHU2_DISCOVERY.md; our own
code). A stage is streamed in 16 m cells:
- MAP.MSD (loader 0x80047868): s16 x0, y0, z0 (cell origin, in 1000s of units), s16 nx, ny, nz,
  then nx*ny*nz u32 cell words (non-zero = the cell has geometry). The game finds a position's
  cell as ix = (X/1000 - x0) >> 4, iy = (y0 - Y/1000) >> 4, iz = (Z/1000 - z0) >> 4 (PS1 y points
  down); cell index = (ix * nz + iz) * ny + iy (found by matching the pieces' shared edges:
  3,692 shared boundary points on MAP10 against at most 1,645 for any other order).
- MAP%04d.MDL: one piece per filled cell, named by its index; an ordinary single-part MDL
  (first word 0xA0615A11) whose vertices are relative to the cell centre (+-8000).
- Textures: MAPTEX.ARC (and MAP.TIM, MAPOBJ.ARC, MAPBG.ARC) hold TIMs with their own VRAM
  rectangles; polygons name their page / palette like actors do.
Not covered yet: MAP.OSD / MAP.MCD (objects and collision), the sky model MAPBG*.MDL, stage
objects from the bundles.

Output stays under local/assets/tenchu2/stages/ (game-derived, never committed).
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import t1_formats as F  # noqa: E402  (TIM upload helper)
import t2_vol  # noqa: E402
from t2_character import read_mdl  # noqa: E402
from tmd_extract import SCALE, Glb, texture_png  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "local" / "assets" / "tenchu2" / "vol" / "GAME" / "STAGE"
OUT = ROOT / "local" / "assets" / "tenchu2" / "stages"
CELL = 16000
TEX_FILES = ("MAPTEX.ARC", "MAP.TIM", "MAPOBJ.ARC", "MAPOBJ2.ARC", "MAPBG.ARC")


def stage_files(stage: Path) -> dict:
    """{name: path} with hashed file names resolved (MAP%04d.MDL, MAP.MSD, MAP.OSD, ...)."""
    want = {t2_vol.t2hash(f"MAP{n:04d}.MDL"): f"MAP{n:04d}.MDL" for n in range(10000)}
    for n in ("MAP.MSD", "MAP.OSD", "MAP2.OSD", "MAP_E.OSD", "MAP_E2.OSD"):
        want[t2_vol.t2hash(n)] = n
    out = {}
    for p in stage.iterdir():
        name = p.name
        if p.suffix.lower() == ".bin" and len(p.stem) == 8:
            name = want.get(int(p.stem, 16), name)
        out[name.upper()] = p
    return out


def read_msd(d: bytes) -> dict:
    x0, y0, z0, nx, ny, nz = struct.unpack_from("<6h", d, 0)
    cells = struct.unpack_from("<%dI" % (nx * ny * nz), d, 12)
    return {"origin": (x0, y0, z0), "dims": (nx, ny, nz), "cells": cells}


def cell_centre(msd: dict, index: int):
    nx, ny, nz = msd["dims"]
    ix, rest = divmod(index, nz * ny)
    iz, iy = divmod(rest, ny)
    x0, y0, z0 = msd["origin"]
    return ((x0 + 16 * ix) * 1000 + CELL // 2, (y0 - 16 * iy) * 1000 - CELL // 2, (z0 + 16 * iz) * 1000 + CELL // 2)


def load_vram(files: dict) -> tuple[bytearray, int]:
    vram, n = bytearray(1024 * 512 * 2), 0
    for name in TEX_FILES:
        p = files.get(name)
        if not p:
            continue
        a = p.read_bytes()
        if name.endswith(".TIM"):
            F.tim_blit(vram, a, 0)
            n += 1
            continue
        cnt = struct.unpack_from("<I", a, 0)[0]
        for k in range(min(cnt, 4096)):
            if 8 + 4 * k > len(a):
                break
            at = 4 + struct.unpack_from("<I", a, 4 + 4 * k)[0]      # offsets count from byte 4
            if at + 8 <= len(a) and struct.unpack_from("<I", a, at)[0] == 0x10:
                F.tim_blit(vram, a, at)
                n += 1
    return vram, n


def pieces(stage: Path):
    """[(index, centre, mdl bytes)] for every filled cell, plus the MSD."""
    files = stage_files(stage)
    msd = read_msd(files["MAP.MSD"].read_bytes())
    out, missing = [], []
    for i, w in enumerate(msd["cells"]):
        if not w:
            continue
        p = files.get(f"MAP{i:04d}.MDL")
        if p is None:
            missing.append(i)
            continue
        out.append((i, cell_centre(msd, i), p.read_bytes()))
    return msd, files, out, missing


def export(stage_name: str, out: Path) -> dict:
    stage = STAGE / stage_name.upper()
    msd, files, ps, missing = pieces(stage)
    vram, ntim = load_vram(files)
    g, mats, groups, bad, tris = Glb(), {}, {}, 0, 0
    for idx, (cx, cy, cz), d in ps:
        parts, verts, owner, polys, _nv = read_mdl(d)
        po = parts[0]["offset"]
        for p in polys:
            n = 3 if p["v"][3] == 0xFFFF else 4
            if any(p["v"][j] not in verts for j in range(n)):
                bad += 1
                continue
            key = (p["tsb"], p["cba"])
            if key not in mats:
                img = len(g.j["images"])
                g.j["images"].append({"bufferView": g.view(texture_png(bytes(vram), *key)), "mimeType": "image/png",
                                      "name": f"tsb{key[0]:04X}_cba{key[1]:04X}"})
                g.j["textures"].append({"source": img, "sampler": 0})
                g.j["materials"].append({"name": f"tex_{key[0]:04X}_{key[1]:04X}", "doubleSided": True,
                                         "alphaMode": "MASK", "alphaCutoff": 0.5,
                                         "pbrMetallicRoughness": {"baseColorTexture": {"index": img},
                                                                  "metallicFactor": 0.0, "roughnessFactor": 1.0}})
                mats[key] = len(g.j["materials"]) - 1
            grp = groups.setdefault(mats[key], {"pos": [], "uv": [], "col": []})
            for tri in [(0, 1, 2)] + ([(1, 3, 2)] if n == 4 else []):
                tris += 1
                for t in tri:
                    x, y, z = verts[p["v"][t]]
                    X, Y, Z = x + po[0] + cx, y + po[1] + cy, z + po[2] + cz
                    grp["pos"] += [X * SCALE, -Y * SCALE, -Z * SCALE]
                    u, v = p["uv"][t]
                    grp["uv"] += [(u + 0.5) / 256.0, (v + 0.5) / 256.0]
                    s = min(1.0, (p["shade"][t] & 0xFF) / 128.0) if p["shade"][t] else 1.0
                    grp["col"] += [s, s, s, 1.0]
    prims = []
    for mi, grp in groups.items():
        nv = len(grp["pos"]) // 3
        prims.append({"attributes": {"POSITION": g.accessor(grp["pos"], 3, minmax=True),
                                     "TEXCOORD_0": g.accessor(grp["uv"], 2), "COLOR_0": g.accessor(grp["col"], 4)},
                      "indices": g.accessor(list(range(nv)), 1, 5125), "material": mi})
    g.j["meshes"].append({"name": stage_name.lower(), "primitives": prims})
    g.j["nodes"].append({"name": stage_name.lower(), "mesh": 0})
    g.j["scenes"][0]["nodes"] = [0]
    out.parent.mkdir(parents=True, exist_ok=True)
    g.write(out)
    return {"stage": stage_name.upper(), "out": str(out), "origin": msd["origin"], "dims": msd["dims"],
            "pieces": len(ps), "missing_pieces": missing, "triangles": tris, "bad_polygons": bad,
            "materials": len(mats), "tims": ntim}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("export"); p.add_argument("stage", nargs="?"); p.add_argument("--out", type=Path)
    p.add_argument("--all", action="store_true")
    a = ap.parse_args()
    names = sorted((d.name for d in STAGE.iterdir() if d.is_dir() and d.name.startswith("MAP")),
                   key=lambda s: int(s[3:]))
    if a.cmd == "list":
        for n in names:
            f = stage_files(STAGE / n)
            if "MAP.MSD" not in f:
                print(f"{n}: no MAP.MSD"); continue
            msd = read_msd(f["MAP.MSD"].read_bytes())
            print(f"{n}: origin {msd['origin']} cells {msd['dims']} filled {sum(1 for c in msd['cells'] if c)} "
                  f"pieces {sum(1 for k in f if k.startswith('MAP0') or k[3:7].isdigit())}")
        return 0
    todo = names if a.all else [a.stage.upper()]
    rc = 0
    for n in todo:
        if "MAP.MSD" not in stage_files(STAGE / n):
            print(json.dumps({"stage": n, "skipped": "no MAP.MSD"})); continue
        out = a.out if (a.out and not a.all) else OUT / f"{n.lower()}.glb"
        try:
            print(json.dumps(export(n, out)))
        except Exception as e:  # noqa: BLE001  (report and go on with the other stages)
            print(json.dumps({"stage": n, "error": repr(e)})); rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
