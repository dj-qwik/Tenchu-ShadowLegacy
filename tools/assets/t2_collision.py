#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Tenchu 2 stage collision (GAME\\STAGE\\MAP<n>\\MAP.MCD): read it, query it like the game, export it.

  python tools/assets/t2_collision.py info   MAP0
  python tools/assets/t2_collision.py height MAP0 X Y Z     # the game's floor query
  python tools/assets/t2_collision.py export MAP0 [--out file.glb] [--file MAP2.MCD]
  python tools/assets/t2_collision.py export --all [--all-variants]

Format (worked out 2026-12-02 from GAME.EXE, see docs/phase6/R6C_TENCHU2_DISCOVERY.md; our own
code). Units are 1/10 of world units. Loader 0x8002CF6C, floor query 0x8002CFDC.
- Header (16 bytes): u32 id, s16 x0, z0, s16 nx, nz, s16 cell size, s16 cell count (nx*nz).
- Cells (16 bytes each, row-major in z: index = iz * nx + ix): s16 ymin, ymax, s16 box count,
  s16 first box for each of 3 height bands, u32 offset of the cell's boxes (0 = empty).
- Boxes (16 bytes): s16 y, dy, s16 xmin, zmin, xmax, zmax, u16 flags, u16 mask. The surface is
  at y (PS1 y points down), plus dy * (x - xmin) / (xmax - xmin) when flags & 0xC000 = 0x8000
  (slope along x), dy * (z - zmin) / (zmax - zmin) when 0xC000 (slope along z). The mask
  switches the box on per 4x4 sub-square (bit (iz * 4 + ix)). flags & 0xF00 = 0x100 marks a box
  the query answers with "no floor" for.
- Query: the first box of the point's cell (in order, from the band the point's height falls
  in) that contains x, z, has the point's sub-square set and lies at or below the point.
  A flat box whose sub-square is clear ends the search.

Output stays under local/assets/tenchu2/collision/ (game-derived, never committed).
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tmd_extract import SCALE, Glb  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "local" / "assets" / "tenchu2" / "vol" / "GAME" / "STAGE"
OUT = ROOT / "local" / "assets" / "tenchu2" / "collision"
NONE = None
# Mission variants (0x8002CF24): missions 179 and 216 load MAP2.MCD, 245 loads MAP3.MCD.
VARIANT_FILES = ("MAP2.MCD", "MAP3.MCD")


def tdiv(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def read_mcd(d: bytes) -> dict:
    ident, x0, z0, nx, nz, cs, count = struct.unpack_from("<I6h", d, 0)
    cells = []
    for i in range(count):
        ymin, ymax, n, b1, b2, b3, off = struct.unpack_from("<6hI", d, 16 + 16 * i)
        boxes = []
        if off:
            for k in range(n):
                y, dy, xa, za, xb, zb, flags, mask = struct.unpack_from("<6h2H", d, off + 16 * k)
                boxes.append({"y": y, "dy": dy, "x": (xa, xb), "z": (za, zb), "flags": flags, "mask": mask})
        cells.append({"y": (ymin, ymax), "bands": (b1, b2, b3), "boxes": boxes, "empty": off == 0})
    return {"id": ident, "origin": (x0, z0), "dims": (nx, nz), "cell": cs, "cells": cells}


def surface(b: dict, x: int, z: int) -> int:
    """Height of a box's surface at (x, z), in 1/10 units, as the game computes it."""
    h, t = b["y"], b["flags"] & 0xC000
    if t == 0x8000:
        h += tdiv(s16(x - b["x"][0]) * b["dy"], s16(b["x"][1] - b["x"][0]))
    elif t == 0xC000:
        h += tdiv(s16(z - b["z"][0]) * b["dy"], s16(b["z"][1] - b["z"][0]))
    return h


def floor(m: dict, X: int, Y: int, Z: int):
    """The game's floor query (0x8002CFDC, no cached box): world units in, world units out
    (the floor's y), or None."""
    x, y, z = tdiv(X, 10), tdiv(Y, 10), tdiv(Z, 10)
    nx, _nz = m["dims"]
    cx, cz = tdiv(x - m["origin"][0], m["cell"]), tdiv(z - m["origin"][1], m["cell"])
    idx = cz * nx + cx
    if idx < 0 or idx >= len(m["cells"]) or cx < 0 or cx >= nx:
        return NONE
    c = m["cells"][idx]
    if c["empty"] or c["y"][1] < y:
        return NONE
    ymin, ymax = c["y"]
    rng, band = ymax - ymin, 3
    v = 3 * rng
    while band > 0 and y < ymin + tdiv(v, 4):
        band -= 1
        v -= rng
    start = c["bands"][band - 1] if band else 0
    for b in c["boxes"][start:]:
        if b["y"] + max(b["dy"], 0) < y:
            continue
        (xa, xb), (za, zb) = b["x"], b["z"]
        if not (xa <= x < xb and za <= z < zb):
            continue
        sub = tdiv((z - za) * 4, zb - za) * 4 + tdiv((x - xa) * 4, xb - xa)
        t = b["flags"] & 0xC000
        if not (b["mask"] >> sub) & 1:
            if t == 0:
                break
            continue
        h = surface(b, x, z)
        if h < y:
            continue
        if b["flags"] & 0xF00 == 0x100:
            return NONE
        return h * 10
    return NONE


def export(stage: str, out: Path, name: str = "MAP.MCD") -> dict:
    m = read_mcd((STAGE / stage / name).read_bytes())
    g = Glb()
    groups = {}
    nbox = 0
    for c in m["cells"]:
        for b in c["boxes"]:
            nbox += 1
            kind = {0: "flat", 0x4000: "flat", 0x8000: "slope_x", 0xC000: "slope_z"}[b["flags"] & 0xC000]
            if b["flags"] & 0xF00 == 0x100:
                kind = "no_floor"
            grp = groups.setdefault(kind, [])
            (xa, xb), (za, zb) = b["x"], b["z"]
            for j in range(4):
                for i in range(4):
                    if not (b["mask"] >> (j * 4 + i)) & 1:
                        continue
                    x0, x1 = xa + (xb - xa) * i / 4, xa + (xb - xa) * (i + 1) / 4
                    z0, z1 = za + (zb - za) * j / 4, za + (zb - za) * (j + 1) / 4

                    def p(x, z):
                        h = b["y"]
                        if b["flags"] & 0xC000 == 0x8000:
                            h += b["dy"] * (x - xa) / (xb - xa)
                        elif b["flags"] & 0xC000 == 0xC000:
                            h += b["dy"] * (z - za) / (zb - za)
                        return [x * 10 * SCALE, -h * 10 * SCALE, -z * 10 * SCALE]
                    a, b_, c_, d_ = p(x0, z0), p(x1, z0), p(x1, z1), p(x0, z1)
                    grp += a + b_ + c_ + a + c_ + d_
    colours = {"flat": (0.2, 0.7, 0.3, 1), "slope_x": (0.9, 0.6, 0.2, 1), "slope_z": (0.9, 0.3, 0.6, 1),
               "no_floor": (0.2, 0.4, 0.9, 1)}
    nodes = []
    for kind, pos in groups.items():
        g.j["materials"].append({"name": f"collision_{kind}", "doubleSided": True,
                                 "pbrMetallicRoughness": {"baseColorFactor": list(colours[kind]),
                                                          "metallicFactor": 0.0, "roughnessFactor": 1.0}})
        nv = len(pos) // 3
        g.j["meshes"].append({"name": f"collision_{kind}", "primitives": [
            {"attributes": {"POSITION": g.accessor(pos, 3, minmax=True)},
             "indices": g.accessor(list(range(nv)), 1, 5125), "material": len(g.j["materials"]) - 1}]})
        g.j["nodes"].append({"name": f"{stage.lower()}_collision_{kind}", "mesh": len(g.j["meshes"]) - 1})
        nodes.append(len(g.j["nodes"]) - 1)
    g.j["scenes"][0]["nodes"] = nodes
    del g.j["samplers"]
    out.parent.mkdir(parents=True, exist_ok=True)
    g.write(out)
    return {"stage": stage, "file": name, "out": str(out), "origin": m["origin"], "dims": m["dims"], "cell": m["cell"],
            "boxes": nbox, "quads": {k: len(v) // 18 for k, v in groups.items()}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("stage")
    p = sub.add_parser("height"); p.add_argument("stage"); p.add_argument("xyz", nargs=3, type=int)
    p = sub.add_parser("export"); p.add_argument("stage", nargs="?"); p.add_argument("--out", type=Path)
    p.add_argument("--all", action="store_true")
    p.add_argument("--file", default="MAP.MCD", help="MAP.MCD (default), MAP2.MCD or MAP3.MCD (mission variants)")
    p.add_argument("--all-variants", action="store_true", help="also MAP2.MCD / MAP3.MCD where present")
    a = ap.parse_args()
    if a.cmd == "info":
        m = read_mcd((STAGE / a.stage.upper() / "MAP.MCD").read_bytes())
        boxes = [b for c in m["cells"] for b in c["boxes"]]
        kinds = {}
        for b in boxes:
            kinds[hex(b["flags"] & 0xCF00)] = kinds.get(hex(b["flags"] & 0xCF00), 0) + 1
        print(json.dumps({"origin": m["origin"], "dims": m["dims"], "cell": m["cell"], "cells": len(m["cells"]),
                          "boxes": len(boxes), "flags": kinds}))
        return 0
    if a.cmd == "height":
        m = read_mcd((STAGE / a.stage.upper() / "MAP.MCD").read_bytes())
        print(json.dumps({"floor_y": floor(m, *a.xyz)}))
        return 0
    names = sorted((d.name for d in STAGE.iterdir() if (d / "MAP.MCD").is_file() and (d / "MAP.MCD").stat().st_size > 16),
                   key=lambda s: int(s[3:]))
    for n in (names if a.all else [a.stage.upper()]):
        files = [a.file] + ([f for f in VARIANT_FILES if (STAGE / n / f).is_file()] if a.all_variants else [])
        for fn in dict.fromkeys(files):
            if not (STAGE / n / fn).is_file():
                continue
            suffix = "" if fn == "MAP.MCD" else "_" + fn.split(".")[0].lower()
            out = a.out if (a.out and not a.all and len(files) == 1) else OUT / f"{n.lower()}{suffix}_collision.glb"
            print(json.dumps(export(n, out, fn)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
