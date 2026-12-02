#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Export a Tenchu 2 stage (GAME\\STAGE\\MAP<n>) to one textured GLB.

  python tools/assets/t2_stage.py list
  python tools/assets/t2_stage.py export MAP10 [--out file.glb] [--no-sky] [--no-objects]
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
- MAP.OSD (loader 0x8004C3D4): object placements (see read_osd) of MAPOBJ.ARC models (an ARC of
  MDLs; the stage folder may also hold the developers' enum of their names).
- Sky: MAPBG1.MDL (a dome, turning slowly) and MAPBGW.MDL (far scenery, tiny in the file) are
  drawn around the camera with no far clip; exported scaled to enclose the stage.
- Mission variants (--variant e / e2 / 2, --evening; --all-variants): other object sets and the
  evening backdrop, picked by mission number and an in-mission flag (VARIANTS, VARIANT_RULES).
Collision is t2_collision.py. Not covered yet: the OSD's third record list (trigger zones).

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
# Object sets the game picks per mission (0x8004C204 for the .OSD, 0x8004C438 for the .ARC; the
# two always pair up). See VARIANT_RULES for when each is used.
VARIANTS = {"": ("MAP.OSD", "MAPOBJ.ARC"), "e": ("MAP_E.OSD", "MAPOBJE.ARC"),
            "e2": ("MAP_E2.OSD", "MAPOBJE2.ARC"), "2": ("MAP2.OSD", "MAPOBJ2.ARC")}
VARIANT_RULES = {
    "e": "flag 0x8008CFAA set: stages 2, 4, 8, 11, 13, 15, 17, 18, stage 0 (other missions) and stage 5 "
         "(mission 120); flag clear: stage 23 missions 243, 245",
    "e2": "flag 0x8008CFAA set: stage 0 missions 17, 117; flag clear: stage 8 mission 128",
    "2": "flag clear: stage 23 missions 92, 94, 96; stage 8 missions 28, 30; any stage missions 47, 58, "
         "64, 72, 74, 79, 144",
    "": "everything else",
}
# The "evening" backdrop (mapBGe.arc, mapBG1e.mdl, mapfog2.tim; 0x8004729C, 0x800480F0,
# 0x80048260) for missions 16, 17, 26, 117, 186.
EVENING_MISSIONS = (16, 17, 26, 117, 186)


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
        elif "MAPOBJE2.ARC" in name.upper() and name.upper() != "MAPOBJE2.ARC":
            # its key collides with a sound bank name in the extractor's list; it is the ARC of
            # models when its first entry is an MDL
            d = p.read_bytes()
            first = 4 + struct.unpack_from("<I", d, 4)[0] if len(d) > 8 else 0
            if 0 < first < len(d) - 16 and struct.unpack_from("<H", d, first + 4)[0] & 0x7FFF == 0:
                name = "MAPOBJE2.ARC"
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


def load_vram(files: dict, evening: bool = False) -> tuple[bytearray, int]:
    vram, n = bytearray(1024 * 512 * 2), 0
    tex = [("MAPBGE.ARC" if (evening and t == "MAPBG.ARC") else t) for t in TEX_FILES]
    for name in tex:
        p = files.get(name)
        if not p:
            continue
        a = p.read_bytes()
        if name.endswith(".TIM"):
            F.tim_blit(vram, a, 0, clut_last=True)
            n += 1
            continue
        cnt = struct.unpack_from("<I", a, 0)[0]
        for k in range(min(cnt, 4096)):
            if 8 + 4 * k > len(a):
                break
            at = 4 + struct.unpack_from("<I", a, 4 + 4 * k)[0]      # offsets count from byte 4
            if at + 8 <= len(a) and struct.unpack_from("<I", a, at)[0] == 0x10:
                F.tim_blit(vram, a, at, clut_last=True)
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


def read_osd(d: bytes) -> dict:
    """MAP.OSD (loader 0x8004C3D4): 12-byte records. Record 0: u16 placed-object count n1,
    interactive-object count n2, n3, model count nm. Then nm model records (s16 x6, a collision
    box), n1 placements, n2 interactive objects, n3 trigger zones.
    Placement: s16 x, y, z (x10 = world units), u8 Y angle (x16 = 4096 per turn), u8 (a second
    angle-like byte), s16 flag (0 = the game gives it a random phase), u16 model index into
    MAPOBJ.ARC. Interactive: the same, but s16 type at +8 and the model at +10 (low byte for
    types < 4 and 5). Trigger (0x8004CF80): s16 x, y, z (x10), s16 a, s16 type, s16 b; collision
    boxes of kind 0x400 name one by their low byte, and type 19 switches the stage to its
    flagged object set (0x800511D0); a, b and the other types are not decoded."""
    n1, n2, n3, nm = struct.unpack_from("<4H", d, 0)

    def rec(k):
        return d[12 * k:12 * k + 12]
    models = [struct.unpack("<6h", rec(1 + i)) for i in range(nm)]
    place, inter = [], []
    for i in range(n1):
        x, y, z, a, b, flag, m = struct.unpack("<3hBBhH", rec(1 + nm + i))
        place.append({"pos": (x * 10, y * 10, z * 10), "rot": a << 4, "rot2": b << 4, "flag": flag,
                      "model": m & 0x7FFF})
    for i in range(n2):
        x, y, z, a, _b, typ, m = struct.unpack("<3hBBhH", rec(1 + nm + n1 + i))
        inter.append({"pos": (x * 10, y * 10, z * 10), "rot": a << 4, "type": typ,
                      "model": (m & 0xFF) if (typ < 4 or typ == 5) else m})
    trig = []
    for i in range(n3):
        x, y, z, pa, typ, pb = struct.unpack("<6h", rec(1 + nm + n1 + n2 + i))
        trig.append({"pos": (x * 10, y * 10, z * 10), "a": pa, "type": typ, "b": pb})
    return {"models": models, "placed": place, "interactive": inter, "triggers": trig, "n3": n3}


def arc_entries(d: bytes) -> list:
    n = struct.unpack_from("<I", d, 0)[0]
    offs = [4 + struct.unpack_from("<I", d, 4 + 4 * k)[0] for k in range(n)]
    ends = offs[1:] + [len(d)]
    return [d[a:b] for a, b in zip(offs, ends)]


def object_names(files: dict) -> list:
    """The developers' enum of MAPOBJ.ARC entries, when the stage folder has it (a text file)."""
    import re
    for p in files.values():
        if p.stat().st_size < 4096:
            t = p.read_bytes()
            if t.startswith(b"enum") and b"MAPOBJ_" in t:
                return [m.decode() for m in re.findall(rb"MAPOBJ_(\w+?)_MDL", t)]
    return []


def rot_y(a: int):
    """PS1 RotMatrixY (checked against the game's sky matrix: angle 413 -> 3301, 2425)."""
    import math
    t = a * 2 * math.pi / 4096
    c, s_ = math.cos(t), math.sin(t)
    return ((c, 0.0, s_), (0.0, 1.0, 0.0), (-s_, 0.0, c))


class Builder:
    """Triangles grouped by (texture page, palette) material, one glTF mesh per group set."""

    def __init__(self, vram: bytes):
        self.g, self.vram, self.mats = Glb(), vram, {}
        self.bad = 0

    def material(self, key) -> int:
        g = self.g
        if key not in self.mats:
            img = len(g.j["images"])
            g.j["images"].append({"bufferView": g.view(texture_png(self.vram, *key)), "mimeType": "image/png",
                                  "name": f"tsb{key[0]:04X}_cba{key[1]:04X}"})
            g.j["textures"].append({"source": img, "sampler": 0})
            g.j["materials"].append({"name": f"tex_{key[0]:04X}_{key[1]:04X}", "doubleSided": True,
                                     "alphaMode": "MASK", "alphaCutoff": 0.5,
                                     "pbrMetallicRoughness": {"baseColorTexture": {"index": img},
                                                              "metallicFactor": 0.0, "roughnessFactor": 1.0}})
            self.mats[key] = len(g.j["materials"]) - 1
        return self.mats[key]

    def add(self, groups: dict, d: bytes, place) -> int:
        """Add one MDL; place(x, y, z) -> world (x, y, z). Returns the triangles added."""
        parts, verts, owner, polys, _nv = read_mdl(d)
        glob = [None] * len(parts)

        def at(k, depth=0):
            if glob[k] is None:
                o = list(parts[k]["offset"])
                par = parts[k]["parent"]
                if 0 <= par < len(parts) and par != k and depth < len(parts):
                    po = at(par, depth + 1)
                    o = [o[j] + po[j] for j in range(3)]
                glob[k] = o
            return glob[k]
        tris = 0
        for p in polys:
            n = 3 if p["v"][3] == 0xFFFF else 4
            if any(p["v"][j] not in verts for j in range(n)):
                self.bad += 1
                continue
            grp = groups.setdefault(self.material((p["tsb"], p["cba"])), {"pos": [], "uv": [], "col": []})
            for tri in [(0, 1, 2)] + ([(1, 3, 2)] if n == 4 else []):
                tris += 1
                for t in tri:
                    off = p["v"][t]
                    po = at(owner[off])
                    x, y, z = verts[off]
                    X, Y, Z = place(x + po[0], y + po[1], z + po[2])
                    grp["pos"] += [X * SCALE, -Y * SCALE, -Z * SCALE]
                    u, v = p["uv"][t]
                    grp["uv"] += [(u + 0.5) / 256.0, (v + 0.5) / 256.0]
                    sh = min(1.0, (p["shade"][t] & 0xFF) / 128.0) if p["shade"][t] else 1.0
                    grp["col"] += [sh, sh, sh, 1.0]
        return tris

    def mesh_node(self, name: str, groups: dict, extras=None):
        g = self.g
        if not groups:
            return None
        prims = []
        for mi, grp in groups.items():
            nv = len(grp["pos"]) // 3
            prims.append({"attributes": {"POSITION": g.accessor(grp["pos"], 3, minmax=True),
                                         "TEXCOORD_0": g.accessor(grp["uv"], 2), "COLOR_0": g.accessor(grp["col"], 4)},
                          "indices": g.accessor(list(range(nv)), 1, 5125), "material": mi})
        g.j["meshes"].append({"name": name, "primitives": prims})
        node = {"name": name, "mesh": len(g.j["meshes"]) - 1}
        if extras:
            node["extras"] = extras
        g.j["nodes"].append(node)
        return len(g.j["nodes"]) - 1


def placed(pos, rot):
    m = rot_y(rot)

    def f(x, y, z):
        return (m[0][0] * x + m[0][1] * y + m[0][2] * z + pos[0],
                m[1][0] * x + m[1][1] * y + m[1][2] * z + pos[1],
                m[2][0] * x + m[2][1] * y + m[2][2] * z + pos[2])
    return f


def available_variants(files: dict) -> list:
    return [v for v, (o, a) in VARIANTS.items() if o in files and a in files]


def export(stage_name: str, out: Path, sky: bool = True, objects: bool = True, variant: str = "",
           evening: bool = False) -> dict:
    """variant: "" (MAP.OSD), "e", "e2" or "2" (see VARIANTS); evening: the evening backdrop."""
    stage = STAGE / stage_name.upper()
    msd, files, ps, missing = pieces(stage)
    if evening and "MAPBGE.ARC" not in files:
        raise ValueError(f"{stage_name} has no evening backdrop")
    vram, ntim = load_vram(files, evening)
    b = Builder(bytes(vram))
    info = {"stage": stage_name.upper(), "variant": variant, "evening": evening, "out": str(out),
            "origin": msd["origin"], "dims": msd["dims"], "pieces": len(ps), "missing_pieces": missing}
    nodes, tris = [], {}
    groups = {}
    tris["stage"] = sum(b.add(groups, d, lambda x, y, z, c=c: (x + c[0], y + c[1], z + c[2])) for _i, c, d in ps)
    nodes.append(b.mesh_node(stage_name.lower(), groups))
    osd_name, arc_name = VARIANTS[variant]
    if objects and osd_name in files and arc_name in files:
        osd = read_osd(files[osd_name].read_bytes())
        mdls = arc_entries(files[arc_name].read_bytes())
        info["object_files"] = [osd_name, arc_name]
        names = object_names(files)
        used, skipped = {}, 0
        for kind in ("placed", "interactive"):
            groups = {}
            n = 0
            for o in osd[kind]:
                if o["model"] >= len(mdls):
                    skipped += 1
                    continue
                n += b.add(groups, mdls[o["model"]], placed(o["pos"], o["rot"]))
                nm = names[o["model"]] if o["model"] < len(names) else f"obj{o['model']:02d}"
                used[nm] = used.get(nm, 0) + 1
            tris[kind] = n
            nodes.append(b.mesh_node(f"{stage_name.lower()}_{kind}_objects", groups))
        info.update({"placed": len(osd["placed"]), "interactive": len(osd["interactive"]),
                     "object_models": len(mdls), "objects_skipped": skipped, "object_use": used})
    if sky:
        # Both backdrops are drawn around the camera in game (no translation; MAPBG1 turns
        # slowly). Here they are centred on the stage and scaled to enclose it.
        nx, ny, nz = msd["dims"]
        x0, y0, z0 = msd["origin"]
        centre = ((x0 + 8 * nx) * 1000, (y0 - 8 * ny) * 1000, (z0 + 8 * nz) * 1000)
        radius = 8000 * max(nx, nz) * 1.5
        for name in ("MAPBG1E.MDL" if evening else "MAPBG1.MDL", "MAPBGW.MDL", "MAPBG.MDL"):
            if name not in files:
                continue
            d = files[name].read_bytes()
            _p, verts, *_ = read_mdl(d)
            ext = max(max(abs(v[0]), abs(v[2])) for v in verts.values()) or 1
            k = radius / ext
            groups = {}
            tris[name] = b.add(groups, d, lambda x, y, z, k=k: (centre[0] + x * k, centre[1] + y * k, centre[2] + z * k))
            nodes.append(b.mesh_node(f"{stage_name.lower()}_sky_{name.split('.')[0].lower()}", groups,
                                     {"camera_centred_in_game": True, "scale": k}))
    g = b.g
    g.j["scenes"][0]["nodes"] = [n for n in nodes if n is not None]
    out.parent.mkdir(parents=True, exist_ok=True)
    g.write(out)
    info.update({"triangles": tris, "bad_polygons": b.bad, "materials": len(b.mats), "tims": ntim})
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("export"); p.add_argument("stage", nargs="?"); p.add_argument("--out", type=Path)
    p.add_argument("--all", action="store_true")
    p.add_argument("--no-sky", action="store_true"); p.add_argument("--no-objects", action="store_true")
    p.add_argument("--variant", default="", choices=list(VARIANTS), help="mission object set (default MAP.OSD)")
    p.add_argument("--evening", action="store_true", help="evening backdrop (stages that have one)")
    p.add_argument("--all-variants", action="store_true",
                   help="with --all or a stage: also every object set and backdrop the stage has")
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
        files = stage_files(STAGE / n)
        jobs = [(a.variant, a.evening)]
        if a.all_variants:
            jobs = [(v, False) for v in available_variants(files)] + ([("", True)] if "MAPBGE.ARC" in files else [])
        for variant, evening in jobs:
            suffix = (f"_{variant}" if variant else "") + ("_evening" if evening else "")
            out = a.out if (a.out and not a.all and len(jobs) == 1) else OUT / f"{n.lower()}{suffix}.glb"
            try:
                print(json.dumps(export(n, out, sky=not a.no_sky, objects=not a.no_objects,
                                        variant=variant, evening=evening)))
            except Exception as e:  # noqa: BLE001  (report and go on with the other stages)
                print(json.dumps({"stage": n, "variant": variant, "error": repr(e)})); rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
