#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Export a Tenchu 1 stage (terrain, placed props, collision) to one GLB (Phase 6 R6f,
docs/phase6/R6F_TENCHU1_STAGES.md).

  python tools/assets/t1_stage.py AKINDO [--out file.glb] [--no-collision]
  python tools/assets/t1_stage.py --all

Inputs (tools/assets/t1_vol.py extract), STAGE/<name>/:
- MAP.MAD   terrain: a TMD archive (magic 0x96102900, count, 16-byte entries: s16 -400, index,
            x, y, z, -1, u32 TMD offset - 8). A block's world position is 10 x (x, y, z); its
            vertices are world units around it (checked against the running game's camera:
            projected edges sit on the drawn wall seams at 10x, not at 9x or 11x).
- OBJECTS.MAD  prop meshes (same archive, no positions), one per prop type, in type order.
- STAGE.CON placements: 32-byte records, u32 kind (low half; 2 = prop, high half = the index of
            the record that names its type), char name[12] on type records, then s32 x, y, z
            (world units) and s32 rotation about y (4096 per turn). Type records are placements
            too. STAGE.POS is the readable source of the same list. Other kinds (0 stage, 6
            textures, 11 effects) are listed in the report, not placed.
- STAGE.ACM collision ("area map", field layout from the decompilation's notes, read for facts):
            rows of 16 bytes (s16 y, s16 n, s32 node-list offset, s16 x1, z1, x2, z2) until an
            all-zero row; n < 0: the offset points at a subdivision table whose first word is the
            node-list offset, |n| nodes. Nodes: 16 bytes (s16 y, dy, x1, z1, x2, z2, u16 attribute,
            s16 division). Units 10 x world, like the terrain. Attribute bits: 0x0004 water, 0x0008
            wood, 0x0100 damage, 0x0200 death, 0x4000 / 0x8000 slope along x / z (dy).
- TIM.TPD (stage) and IMAGE/COMMON.TPD textures, uploaded into a VRAM image as the game does.
Output units: 1 PS1 unit = 1 mm; axes PS1 (x, y down, z) -> glTF (x, -y, -z). The collision is a
separate node ("collision") of translucent floor quads coloured by surface. Output is derived from
the player's disc: it stays under local/ (never committed).
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t1_formats as F  # noqa: E402
from tmd_extract import SCALE, Glb, texture_png  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
VOL = ROOT / "local" / "assets" / "tenchu1" / "vol" / "K" / "WORK" / "CDIMAGE"
OUT = ROOT / "local" / "assets" / "tenchu1" / "stages"
MAP_SCALE = 10            # MAP.MAD block positions and STAGE.ACM coordinates, to world units
SURFACES = [              # (attribute bit, name, RGBA) in priority order
    (0x0200, "death", (0.05, 0.05, 0.05, 0.6)),
    (0x0100, "damage", (0.9, 0.1, 0.1, 0.5)),
    (0x0004, "water", (0.1, 0.45, 1.0, 0.45)),
    (0x0008, "wood", (0.75, 0.45, 0.15, 0.45)),
    (0x0002, "material2", (0.7, 0.2, 0.9, 0.45)),   # base material 2 (decompilation: buoyant; roofs on AKINDO)
    (0x0000, "ground", (0.15, 0.9, 0.25, 0.35)),
]


def gl(p):
    return [p[0] * SCALE, -p[1] * SCALE, -p[2] * SCALE]


def read_archive(path: Path):
    """[(entry fields (6 x s16), tmd objects)] and the buffer."""
    d = path.read_bytes()
    b = F.Buf(d)
    if b.w(0) != 0x96102900:
        raise ValueError(f"{path.name}: unexpected magic 0x{b.w(0):08X}")
    out = []
    for k in range(b.w(4)):
        f = struct.unpack_from("<6hI", d, 8 + 16 * k)
        out.append((f[:6], F.read_tmd(b, 8 + f[6])))
    return b, out


def read_placements(path: Path):
    d = path.read_bytes()
    types, places, other = [], [], {}
    for k in range(len(d) // 32):
        o = 32 * k
        w = struct.unpack_from("<I", d, o)[0]
        kind, ref = w & 0xFFFF, w >> 16
        name = d[o + 4:o + 16].split(b"\0")[0].decode("latin1")
        if kind != 2:
            other[kind] = other.get(kind, 0) + 1
            continue
        x, y, z, rot = struct.unpack_from("<4i", d, o + 16)
        if name:
            types.append((k, name))
            ref = k
        places.append({"type_record": ref, "pos": (x, y, z), "rot": rot})
    tindex = {rec: i for i, (rec, _n) in enumerate(types)}
    for p in places:
        p["type"] = tindex.get(p["type_record"], -1)
    return [n for _r, n in types], places, other


def read_collision(path: Path):
    d = path.read_bytes()
    rows, o = [], 0
    while o + 16 <= len(d):
        r = struct.unpack_from("<hhihhhh", d, o)
        o += 16
        if not any(r):
            break
        rows.append(r)
    nodes = []
    for (_y, n, idx, *_b) in rows:
        at = idx if n >= 0 else struct.unpack_from("<i", d, idx)[0]
        for k in range(abs(n)):
            nodes.append(struct.unpack_from("<hhhhhhHh", d, at + 16 * k))
    return rows, nodes


def surface(attr: int):
    for bit, name, rgba in SURFACES:
        if bit == 0 or attr & bit:
            return name, rgba
    return SURFACES[-1][1], SURFACES[-1][2]


class MeshBuilder:
    """Triangles grouped by material (game texture page + palette, or untextured)."""
    def __init__(self, g: Glb, vram: bytes, mats: dict):
        self.g, self.vram, self.mats, self.groups, self.tris = g, vram, mats, {}, 0

    def material(self, key):
        if key in self.mats:
            return self.mats[key]
        g = self.g
        if key is None:
            g.j["materials"].append({"name": "vertex_colour", "doubleSided": True,
                                     "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 1.0}})
        else:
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

    def add_tmd(self, buf, objs, origin=(0, 0, 0)):
        for obj in objs:
            verts = obj["verts"]
            for mode, flag, a, (n, tme, ncol, lit, iip, words) in obj["prims"]:
                uv, key = [], None
                if tme:
                    uv = [(buf.b(a + 4 * j), buf.b(a + 4 * j + 1)) for j in range(n)]
                    key = (buf.hu(a + 6), buf.hu(a + 2))
                c0 = a + 4 * (n if tme else 0)
                cols = [(buf.b(c0 + 4 * j), buf.b(c0 + 4 * j + 1), buf.b(c0 + 4 * j + 2)) for j in range(ncol)] or [(128, 128, 128)]
                if tme and (mode & 1):
                    cols = [(128, 128, 128)]
                ia = c0 + 4 * ncol
                idx = [buf.hu(ia + 2 * j) for j in range(2 * n if (lit and iip) else (n + 1 if lit else n))]
                vi = idx[1::2] if (lit and iip) else (idx[1:] if lit else idx)
                grp = self.groups.setdefault(self.material(key), {"pos": [], "uv": [], "col": []})
                for tri in [(0, 1, 2)] + ([(1, 3, 2)] if n == 4 else []):
                    for t in tri:
                        x, y, z = verts[vi[t]]
                        grp["pos"] += gl((x + origin[0], y + origin[1], z + origin[2]))
                        u, v = uv[t] if uv else (0, 0)
                        grp["uv"] += [(u + 0.5) / 256.0, (v + 0.5) / 256.0]
                        r, gg, b = cols[t if len(cols) > 1 else 0]
                        grp["col"] += [min(1.0, r / 128.0), min(1.0, gg / 128.0), min(1.0, b / 128.0), 1.0]
                    self.tris += 1

    def mesh(self, name: str) -> int | None:
        g = self.g
        prims = []
        for mi, grp in self.groups.items():
            nv = len(grp["pos"]) // 3
            if not nv:
                continue
            prims.append({"attributes": {"POSITION": g.accessor(grp["pos"], 3, minmax=True),
                                         "TEXCOORD_0": g.accessor(grp["uv"], 2), "COLOR_0": g.accessor(grp["col"], 4)},
                          "indices": g.accessor(list(range(nv)), 1, 5125), "material": mi})
        if not prims:
            return None
        g.j["meshes"].append({"name": name, "primitives": prims})
        return len(g.j["meshes"]) - 1


def camera_node(g: Glb, cap: dict) -> int:
    """A glTF camera matching the game's view: position cam (world), rotation rot (3x3, 4096 = 1,
    view = R (p - cam), y down, z forward) and projection distance H on a 320 x 240 screen."""
    R = [[cap["rot"][3 * r + c] / 4096.0 for c in range(3)] for r in range(3)]
    Cd = (1.0, -1.0, -1.0)
    M = [[Cd[r] * R[c][r] * Cd[c] for c in range(3)] for r in range(3)]     # C R^T C
    t = M[0][0] + M[1][1] + M[2][2]
    if t > 0:
        k = math.sqrt(t + 1.0) * 2
        q = [(M[2][1] - M[1][2]) / k, (M[0][2] - M[2][0]) / k, (M[1][0] - M[0][1]) / k, 0.25 * k]
    else:
        i = max(range(3), key=lambda j: M[j][j]); j, kk = (i + 1) % 3, (i + 2) % 3
        k = math.sqrt(1.0 + M[i][i] - M[j][j] - M[kk][kk]) * 2
        q = [0.0, 0.0, 0.0, (M[kk][j] - M[j][kk]) / k]
        q[i] = 0.25 * k; q[j] = (M[j][i] + M[i][j]) / k; q[kk] = (M[kk][i] + M[i][kk]) / k
    n = math.sqrt(sum(v * v for v in q)); q = [v / n for v in q]
    h = cap.get("h", 300)
    g.j.setdefault("cameras", []).append({"type": "perspective", "name": "game_camera",
                                          "perspective": {"yfov": 2.0 * math.atan(120.0 / h), "aspectRatio": 4.0 / 3.0,
                                                          "znear": 0.05, "zfar": 500.0}})
    g.j["nodes"].append({"name": "game_camera", "camera": len(g.j["cameras"]) - 1,
                         "translation": gl(cap["cam"]), "rotation": q})
    return len(g.j["nodes"]) - 1


def export(stage: str, out: Path, collision: bool = True, cam: dict | None = None) -> dict:
    sd = VOL / "STAGE" / stage
    vram = bytearray(1024 * 512 * 2)
    for t in (VOL / "IMAGE" / "COMMON.TPD", sd / "TIM.TPD"):
        if t.is_file():
            F.tpd_blit(vram, t.read_bytes())
    vram = bytes(vram)
    g = Glb()
    mats: dict = {}
    rep = {"stage": stage}
    scene = []
    # terrain
    mb = MeshBuilder(g, vram, mats)
    tb, blocks = read_archive(sd / "MAP.MAD")
    for (f, objs) in blocks:
        mb.add_tmd(tb, objs, (f[2] * MAP_SCALE, f[3] * MAP_SCALE, f[4] * MAP_SCALE))
    m = mb.mesh("terrain")
    g.j["nodes"].append({"name": "terrain", "mesh": m})
    scene.append(len(g.j["nodes"]) - 1)
    rep.update(blocks=len(blocks), terrain_triangles=mb.tris)
    # props
    names, places, other = ([], [], {})
    if (sd / "STAGE.CON").is_file() and (sd / "OBJECTS.MAD").is_file():
        names, places, other = read_placements(sd / "STAGE.CON")
        ob, objs = read_archive(sd / "OBJECTS.MAD")
        meshes = []
        for i, (_f, tmd) in enumerate(objs):
            pb = MeshBuilder(g, vram, mats)
            pb.add_tmd(ob, tmd)
            meshes.append(pb.mesh(f"prop_{names[i].lower() if i < len(names) else i}"))
        group = {"name": "props", "children": []}
        placed = 0
        for p in places:
            mi = meshes[p["type"]] if 0 <= p["type"] < len(meshes) else None
            if mi is None:
                continue
            a = -p["rot"] * 2.0 * math.pi / 4096.0          # PS1 rotation about y -> glTF (axes x, -y, -z)
            g.j["nodes"].append({"name": f"{names[p['type']].lower()}_{placed:03d}", "mesh": mi,
                                 "translation": gl(p["pos"]),
                                 "rotation": [0.0, math.sin(a / 2.0), 0.0, math.cos(a / 2.0)]})
            group["children"].append(len(g.j["nodes"]) - 1)
            placed += 1
        g.j["nodes"].append(group)
        scene.append(len(g.j["nodes"]) - 1)
        rep.update(prop_types=len(objs), named_types=len(names), placements=placed, other_records=other)
    # collision
    if collision and (sd / "STAGE.ACM").is_file():
        rows, nodes = read_collision(sd / "STAGE.ACM")
        by = {}
        for (y, dy, x1, z1, x2, z2, attr, _div) in nodes:
            name, rgba = surface(attr)
            grp = by.setdefault(name, {"pos": [], "rgba": rgba})
            S = MAP_SCALE
            def h(x, z):
                if attr & 0x4000 and x2 != x1:
                    return (y + dy * (x - x1) / (x2 - x1)) * S
                if attr & 0x8000 and z2 != z1:
                    return (y + dy * (z - z1) / (z2 - z1)) * S
                return y * S
            c = [(x1, z1), (x2, z1), (x2, z2), (x1, z2)]
            for tri in ((0, 1, 2), (0, 2, 3)):
                for t in tri:
                    x, z = c[t]
                    grp["pos"] += gl((x * S, h(x, z), z * S))
        prims = []
        for name, grp in by.items():
            g.j["materials"].append({"name": f"collision_{name}", "doubleSided": True, "alphaMode": "BLEND",
                                     "pbrMetallicRoughness": {"baseColorFactor": list(grp["rgba"]),
                                                              "metallicFactor": 0.0, "roughnessFactor": 1.0}})
            nv = len(grp["pos"]) // 3
            prims.append({"attributes": {"POSITION": g.accessor(grp["pos"], 3, minmax=True)},
                          "indices": g.accessor(list(range(nv)), 1, 5125), "material": len(g.j["materials"]) - 1})
        g.j["meshes"].append({"name": "collision", "primitives": prims})
        g.j["nodes"].append({"name": "collision", "mesh": len(g.j["meshes"]) - 1})
        scene.append(len(g.j["nodes"]) - 1)
        rep.update(collision_rows=len(rows), collision_nodes=len(nodes),
                   surfaces={k: len(v["pos"]) // 18 for k, v in by.items()})
    if cam:
        scene.append(camera_node(g, cam))
    g.j["scenes"][0]["nodes"] = scene
    out.parent.mkdir(parents=True, exist_ok=True)
    g.write(out)
    rep.update(materials=len(g.j["materials"]), out=str(out))
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", nargs="?")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--no-collision", action="store_true")
    ap.add_argument("--camera", type=Path, help="JSON {cam: [x, y, z], rot: [9 x 4096-scaled], h}: the game's view, as a glTF camera")
    a = ap.parse_args()
    stages = sorted(p.name for p in (VOL / "STAGE").iterdir() if (p / "MAP.MAD").is_file()) if a.all else [a.stage]
    reps = []
    for s in stages:
        try:
            cam = json.loads(a.camera.read_text(encoding="utf-8")) if a.camera else None
            reps.append(export(s, a.out if (a.out and not a.all) else OUT / f"{s.lower()}.glb", not a.no_collision, cam))
        except Exception as e:  # noqa: BLE001
            reps.append({"stage": s, "error": str(e)})
    print(json.dumps(reps, indent=1))
    return 0 if all("error" not in r for r in reps) else 1


if __name__ == "__main__":
    sys.exit(main())
