#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Export a Tenchu 1 character from the player's extracted disc data to a rigged, animated GLB.

  python tools/assets/t1_character.py RIKIMARU [--clips 230,44,45] [--all-clips]
         [--tpd RIKIMARU.TPD] [--out file.glb]

Inputs (from tools/assets/t1_vol.py extract): HUMAN/<NAME>.MAD (parts: parent links, rest
offsets, one TMD each), texture packs (IMAGE/COMMON.TPD + HUMAN/<NAME>.TPD when present) and
motion packs (HUMAN/*.AMD). Output (glTF 2.0, Blender imports it as an armature):
- one skinned mesh, every vertex bound 100% to its part's joint (the PS1 parts are rigid);
- 15 (or N) joints with the rest offsets from the MAD file, identity rest rotation;
- textures rebuilt by uploading the TIM packs into a 1024x512 VRAM image, then decoded per
  primitive texture page + palette (tmd_extract.texture_png);
- one animation per clip: joint rotations from the motion keys (Euler Y*X*Z, 4096 per turn,
  verified exactly against the running game), root height = key y * rest height / 4096, root
  x/z left in place (the game moves the character object instead). Keys are sampled per game
  frame (30 Hz) with linear interpolation; the game uses a Hermite spline, so in-betweens can
  differ slightly (key frames match).
Units: 1 PS1 unit = 1 mm; axes PS1 (x, y down, z) -> glTF (x, -y, -z). Output is derived from
the player's disc: it stays under local/.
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
FPS = 30.0


def quat(m):
    """Unit quaternion (x, y, z, w) of a 3x3 rotation matrix."""
    t = m[0][0] + m[1][1] + m[2][2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = ((m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s, 0.25 * s)
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        s = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2
        q = (0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s, (m[2][1] - m[1][2]) / s)
    elif m[1][1] > m[2][2]:
        s = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2
        q = ((m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s, (m[0][2] - m[2][0]) / s)
    else:
        s = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2
        q = ((m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s, (m[1][0] - m[0][1]) / s)
    n = math.sqrt(sum(v * v for v in q))
    return tuple(v / n for v in q)


C = (1, -1, -1)


def to_gl_rot(m):
    return [[C[r] * m[r][c] * C[c] for c in range(3)] for r in range(3)]


def to_gl_pos(v):
    return [C[k] * v[k] * SCALE for k in range(3)]


def export(name: str, clip_ids: list[int], tpds: list[Path], out: Path, all_clips: bool) -> dict:
    buf, parts = F.read_mad((VOL / "HUMAN" / f"{name}.MAD").read_bytes())
    vram = bytearray(1024 * 512 * 2)
    for t in tpds:
        d = t.read_bytes()
        if t.suffix.upper() == ".TIM":
            if struct.unpack_from("<I", d, 0)[0] == 0x10:
                F.tim_blit(vram, d)
        else:
            F.tpd_blit(vram, d)
    # joints: index = part order in the file; parent via the parent/child ids
    by_child = {p["child"]: k for k, p in enumerate(parts)}
    parent = [by_child.get(p["parent"], -1) if p["parent"] >= 0 else -1 for p in parts]
    glob_off = []
    for k, p in enumerate(parts):
        o = list(p["offset"])
        if parent[k] >= 0:
            o = [o[j] + glob_off[parent[k]][j] for j in range(3)]
        glob_off.append(o)
    g = Glb()
    mats, groups = {}, {}
    stats = {"name": name, "parts": len(parts), "triangles": 0, "untextured": 0}
    for k, p in enumerate(parts):
        for obj in p["tmd"]:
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
                if key is not None and key not in mats:
                    img = len(g.j["images"])
                    g.j["images"].append({"bufferView": g.view(texture_png(bytes(vram), *key)), "mimeType": "image/png",
                                          "name": f"tsb{key[0]:04X}_cba{key[1]:04X}"})
                    g.j["textures"].append({"source": img, "sampler": 0})
                    g.j["materials"].append({"name": f"tex_{key[0]:04X}_{key[1]:04X}", "doubleSided": True,
                                             "alphaMode": "MASK", "alphaCutoff": 0.5,
                                             "pbrMetallicRoughness": {"baseColorTexture": {"index": img},
                                                                      "metallicFactor": 0.0, "roughnessFactor": 1.0}})
                    mats[key] = len(g.j["materials"]) - 1
                if key is None and "plain" not in mats:
                    g.j["materials"].append({"name": "vertex_colour", "doubleSided": True,
                                             "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 1.0}})
                    mats["plain"] = len(g.j["materials"]) - 1
                stats["untextured"] += key is None
                grp = groups.setdefault(mats[key] if key is not None else mats["plain"],
                                        {"pos": [], "uv": [], "col": [], "j": [], "w": []})
                for tri in [(0, 1, 2)] + ([(1, 3, 2)] if n == 4 else []):
                    for t in tri:
                        x, y, z = verts[vi[t]]
                        grp["pos"] += to_gl_pos((x + glob_off[k][0], y + glob_off[k][1], z + glob_off[k][2]))
                        u, v = uv[t] if uv else (0, 0)
                        grp["uv"] += [(u + 0.5) / 256.0, (v + 0.5) / 256.0]
                        r, gg, b = cols[t if len(cols) > 1 else 0]
                        grp["col"] += [min(1.0, r / 128.0), min(1.0, gg / 128.0), min(1.0, b / 128.0), 1.0]
                        grp["j"] += [k, 0, 0, 0]
                        grp["w"] += [1.0, 0.0, 0.0, 0.0]
                    stats["triangles"] += 1
    prims = []
    for mi, grp in groups.items():
        nv = len(grp["pos"]) // 3
        prims.append({"attributes": {"POSITION": g.accessor(grp["pos"], 3, minmax=True),
                                     "TEXCOORD_0": g.accessor(grp["uv"], 2), "COLOR_0": g.accessor(grp["col"], 4),
                                     "JOINTS_0": g.accessor(grp["j"], 4, 5123), "WEIGHTS_0": g.accessor(grp["w"], 4)},
                      "indices": g.accessor(list(range(nv)), 1, 5125), "material": mi})
    # joints
    jbase = len(g.j["nodes"])
    for k, p in enumerate(parts):
        g.j["nodes"].append({"name": f"part{k:02d}", "translation": to_gl_pos(p["offset"])})
    for k in range(len(parts)):
        if parent[k] >= 0:
            g.j["nodes"][jbase + parent[k]].setdefault("children", []).append(jbase + k)
    ibm = []
    for k in range(len(parts)):
        t = to_gl_pos(glob_off[k])
        ibm += [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -t[0], -t[1], -t[2], 1]
    roots = [jbase + k for k in range(len(parts)) if parent[k] < 0]
    g.j["skins"] = [{"joints": [jbase + k for k in range(len(parts))], "skeleton": roots[0],
                     "inverseBindMatrices": g.accessor(ibm, 16, minmax=False)}]
    g.j["meshes"].append({"name": name.lower(), "primitives": prims})
    mesh_node = len(g.j["nodes"])
    g.j["nodes"].append({"name": f"{name.lower()}_mesh", "mesh": 0, "skin": 0})
    arm = len(g.j["nodes"])
    g.j["nodes"].append({"name": name.lower(), "children": roots + [mesh_node]})
    g.j["scenes"][0]["nodes"] = [arm]
    # animations
    clips = {}
    for f in sorted((VOL / "HUMAN").glob("*.AMD")):
        for cid, c in F.read_amd(f.read_bytes()).items():
            clips.setdefault(cid, dict(c, pack=f.name))
    want = sorted(clips) if all_clips else clip_ids
    anims = []
    for cid in want:
        c = clips.get(cid)
        if not c or c["bones"] != len(parts):
            continue
        frames = list(range(0, c["last"] + 1))
        times = g.accessor([f / FPS for f in frames], 1, minmax=True)
        samplers, channels = [], []
        for b in range(len(parts)):
            q = []
            for f in frames:
                q += quat(to_gl_rot(F.euler_matrix(*F.sample(c["tracks"][b], f))))
            samplers.append({"input": times, "output": g.accessor(q, 4), "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": jbase + b, "path": "rotation"}})
        hy = parts[0]["offset"][1]
        tr = []
        for f in frames:
            _x, y, _z = F.sample(c["root"], f)
            tr += to_gl_pos((0, y * hy / 4096.0, parts[0]["offset"][2]))
        samplers.append({"input": times, "output": g.accessor(tr, 3), "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": jbase + 0, "path": "translation"}})
        anims.append({"name": f"clip{cid:03d}_{c['pack'].split('.')[0].lower()}", "samplers": samplers, "channels": channels})
    if anims:
        g.j["animations"] = anims
    stats.update(materials=len(g.j["materials"]), animations=len(anims))
    g.write(out)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--clips", default="230")
    ap.add_argument("--all-clips", action="store_true")
    ap.add_argument("--tpd", action="append", default=[])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    tpds = [VOL / "IMAGE" / "COMMON.TPD"] + [VOL / "HUMAN" / t for t in a.tpd]
    own = VOL / "HUMAN" / f"{a.name}.TPD"
    if own.is_file() and own not in tpds:
        tpds.append(own)
    out = a.out or (ROOT / "local" / "assets" / "tenchu1" / "models" / f"{a.name.lower()}.glb")
    out.parent.mkdir(parents=True, exist_ok=True)
    print(json.dumps({"out": str(out), **export(a.name, [int(c) for c in a.clips.split(",") if c], tpds, out,
                                                 a.all_clips)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
