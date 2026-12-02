#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Convert a rigged glTF/GLB (joints part00..partNN, e.g. from tmd_extract/t1_character or a
Blender-enhanced or hand-made replacement) into an SLM file the in-game hook draws per part.

  python tools/assets/gltf_to_slm.py <in.glb> <out.slm>

Each triangle goes to the joint most of its vertices are weighted to and is stored in that
joint's local space (inverse bind matrix), converted back to PS1 units and axes (mm, y down,
z forward). Textured materials named tex_<TSB>_<CBA> (the extractor's convention) keep the
game's texture page and palette, with UVs in page texels; other materials draw untextured with
their vertex colour (or grey).

SLM v1 (little-endian): "SLM1", u32 parts; per part: u32 count, then count x 32-byte triangles:
3 x (s16 x, y, z, u8 u, u8 v), u16 tsb, u16 cba, u8 r, g, b, flags (bit 0 textured).
"""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

SCALE = 0.001
CT = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load_glb(p: Path):
    d = p.read_bytes()
    jl = struct.unpack_from("<I", d, 12)[0]
    j = json.loads(d[20:20 + jl])
    b0 = 20 + jl + 8
    return j, d[b0:]


def acc(j, binary, i):
    a = j["accessors"][i]
    bv = j["bufferViews"][a["bufferView"]]
    fmt, n = CT[a["componentType"]], NC[a["type"]]
    size = struct.calcsize(fmt)
    stride = bv.get("byteStride", size * n)
    off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    out = []
    for k in range(a["count"]):
        v = struct.unpack_from(f"<{n}{fmt}", binary, off + k * stride)
        if a.get("normalized"):
            v = tuple(x / {5121: 255.0, 5123: 65535.0, 5120: 127.0, 5122: 32767.0}.get(a["componentType"], 1.0) for x in v)
        out.append(v)
    return out


def mat_apply(m, v):     # column-major 4x4
    return tuple(m[0 + r] * v[0] + m[4 + r] * v[1] + m[8 + r] * v[2] + m[12 + r] for r in range(3))


def convert(src: Path, dst: Path) -> dict:
    j, binary = load_glb(src)
    skin = j["skins"][0]
    jnames = [j["nodes"][n].get("name", "") for n in skin["joints"]]
    part_of = [int(m.group(1)) if (m := re.match(r"part(\d+)", nm)) else k for k, nm in enumerate(jnames)]
    ibm = [m for m in acc(j, binary, skin["inverseBindMatrices"])]
    nparts = max(part_of) + 1
    tris = [[] for _ in range(nparts)]
    for mesh_node in [n for n in j["nodes"] if "mesh" in n and "skin" in n]:
        for prim in j["meshes"][mesh_node["mesh"]]["primitives"]:
            at = prim["attributes"]
            pos = acc(j, binary, at["POSITION"])
            uvs = acc(j, binary, at["TEXCOORD_0"]) if "TEXCOORD_0" in at else None
            col = acc(j, binary, at["COLOR_0"]) if "COLOR_0" in at else None
            jo, we = acc(j, binary, at["JOINTS_0"]), acc(j, binary, at["WEIGHTS_0"])
            idx = [i[0] for i in acc(j, binary, prim["indices"])] if "indices" in prim else list(range(len(pos)))
            mname = j["materials"][prim["material"]].get("name", "") if "material" in prim else ""
            m = re.match(r"tex_([0-9A-Fa-f]{4})_([0-9A-Fa-f]{4})", mname)
            tsb, cba, textured = (int(m.group(1), 16), int(m.group(2), 16), 1) if m else (0, 0, 0)
            base = (j["materials"][prim["material"]].get("pbrMetallicRoughness", {}).get("baseColorFactor", [0.5, 0.5, 0.5, 1])
                    if "material" in prim else [0.5, 0.5, 0.5, 1])
            if col is None and not textured:     # untextured material: its base colour (linear -> sRGB)
                col = [tuple(min(1.0, c ** (1 / 2.2)) for c in base[:3]) + (1.0,)] * len(pos)
            for t in range(0, len(idx) - 2, 3):
                vs = idx[t:t + 3]
                dom = [max(range(4), key=lambda q: we[v][q]) for v in vs]
                jl = [jo[v][dom[k]] for k, v in enumerate(vs)]
                ji = max(set(jl), key=jl.count)
                rec = []
                for v in vs:
                    x, y, z = mat_apply(ibm[ji], pos[v])
                    px, py, pz = round(x / SCALE), round(-y / SCALE), round(-z / SCALE)
                    u, w = uvs[v] if uvs else (0.0, 0.0)
                    rec.append((px, py, pz, max(0, min(255, round(u * 256 - 0.5))), max(0, min(255, round(w * 256 - 0.5)))))
                c = col[vs[0]] if col else (0.5, 0.5, 0.5, 1)
                rgb = (128, 128, 128) if textured else tuple(max(0, min(255, round(c[k] * 128))) for k in range(3))
                tris[part_of[ji]].append((rec, tsb, cba, rgb, textured))
    out = bytearray(b"SLM1" + struct.pack("<I", nparts))
    for pl in tris:
        out += struct.pack("<I", len(pl))
        for rec, tsb, cba, rgb, tex in pl:
            for px, py, pz, u, w in rec:
                out += struct.pack("<hhhBB", px, py, pz, u, w)
            out += struct.pack("<HHBBBB", tsb, cba, *rgb, tex)
    dst.write_bytes(bytes(out))
    return {"parts": nparts, "triangles": sum(len(p) for p in tris), "per_part": [len(p) for p in tris], "bytes": len(out)}


if __name__ == "__main__":
    print(json.dumps(convert(Path(sys.argv[1]), Path(sys.argv[2]))))
