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

  python tools/assets/gltf_to_slm.py <in.glb> <out.slm> [--mad <original .MAD>]

Joint names: part00..partNN, or the humanoid names of tools/assets/t1_rig.json (so a rig
renamed for retargeting still maps).

SLM v1 (little-endian): "SLM1", u32 parts; per part: u32 count, then count x 32-byte triangles:
3 x (s16 x, y, z, u8 u, u8 v), u16 tsb, u16 cba, u8 r, g, b, flags (bit 0 textured).
SLM v2 (--mad): "SLM2", u32 parts, u16 fingerprint[parts] (per-part vertex counts of the original
mesh, padded to 4 bytes), then the parts as in v1. The in-game hook (model_replace.c) loads v2
and replaces every character whose meshes have that fingerprint.
SLM v3 (--mdl, Tenchu 2's continuous meshes): "SLM3", u32 parts, u16 fingerprint[parts] (padded),
u32 original polygon count, u32 original UV-layout hash (0 = any), u32 materials (<= 32), then per
material u16 tsb, u16 cba, u16 first original polygon using it, u16 0; u32 count, then count x
56-byte triangles: 3 x (s16 x, y, z in the vertex's joint space, u8 u, v, u8 part, u8 shade (the
game's lighting-table index), u8 r, g, b tint (0x80 = as is), u8 flags (bit 0: use the game's
lighting), u16 0), u16 tsb, u16 cba, u8 flags (bit 0 textured, bit 1 semi-transparent), u8
material (0xFF = none: draw with tsb / cba as stored), 2 pad.
"""
from __future__ import annotations

import json
import os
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


def mat_dir(m, v):       # the 3x3 part only (directions, e.g. normals), renormalised
    d = tuple(m[0 + r] * v[0] + m[4 + r] * v[1] + m[8 + r] * v[2] for r in range(3))
    n = sum(c * c for c in d) ** 0.5
    return tuple(c / n for c in d) if n > 1e-12 else (0.0, 0.0, 0.0)


def smooth_normals(prims) -> dict:
    """Area-weighted normals per rounded bind-space position over every primitive (so they stay
    smooth across material seams): {position key: (x, y, z)}."""
    acc_n: dict = {}
    for pos, idx in prims:
        for t in range(0, len(idx) - 2, 3):
            a, b, c = (pos[i] for i in idx[t:t + 3])
            u = [b[k] - a[k] for k in range(3)]
            w = [c[k] - a[k] for k in range(3)]
            n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            for v in (a, b, c):
                key = tuple(round(x, 5) for x in v)
                o = acc_n.setdefault(key, [0.0, 0.0, 0.0])
                for k in range(3):
                    o[k] += n[k]
    out = {}
    for key, n in acc_n.items():
        m = sum(x * x for x in n) ** 0.5
        out[key] = tuple(x / m for x in n) if m > 1e-12 else (0.0, 0.0, 0.0)
    return out


RIG = json.loads((Path(__file__).resolve().parent / "t1_rig.json").read_text(encoding="utf-8"))
HUMANOID_TO_PART = {v: int(k[4:]) for k, v in RIG["humanoid"].items()}


def joint_part(name: str, k: int) -> int:
    """Joint name -> part index: 'partNN', or a humanoid name from t1_rig.json (a retargeted or
    hand-made rig), else the joint's position in the skin."""
    if (m := re.match(r"part(\d+)", name)):
        return int(m.group(1))
    return HUMANOID_TO_PART.get(name, HUMANOID_TO_PART.get(name.split(":")[-1].split("|")[-1], k))


def fingerprint(mad: Path) -> list[int]:
    """Per-part mesh vertex counts of the original character (what the in-game hook matches)."""
    import t1_formats as F
    _buf, parts = F.read_mad(mad.read_bytes())
    return [len(p["tmd"][0]["verts"]) if p["tmd"] else 0 for p in parts]


def fingerprint_t2(mdl: Path) -> list[int]:
    """Tenchu 2: per-part vertex counts from the .MDL part records (what the in-game hook matches)."""
    d = mdl.read_bytes()
    n = struct.unpack_from("<H", d, 6)[0]
    return [struct.unpack_from("<I", d, 0x10 + 16 * k + 8)[0] for k in range(n)]


DEFAULT_SHADE = 96     # Tenchu 2 lighting-table index for vertices with no colour (mid tone)


def t2_original(mdl: Path) -> dict:
    """What the Tenchu 2 hook needs from the original model besides the fingerprint: its
    polygon count, a shape hash (UV layout, then every vertex position: tells costume variants
    and left / right pieces with equal vertex counts apart) and, per texture page / palette pair,
    the first polygon using it (the hook reads that polygon's live pair from RAM, so relocated
    textures and palette swaps stay right). RAM holds the same bytes as the file (checked)."""
    d = mdl.read_bytes()
    nparts = struct.unpack_from("<H", d, 6)[0]
    npolys, poff = struct.unpack_from("<HI", d, 10)

    def mix(h, w):
        return ((h ^ w) * 16777619) & 0xFFFFFFFF
    h, first = 2166136261, {}
    for i in range(npolys):
        o = poff + 28 * i
        for w in struct.unpack_from("<2I", d, o + 4):
            h = mix(h, w)
        cba, tsb = struct.unpack_from("<HH", d, o)
        first.setdefault((tsb, cba), i)
    for k in range(nparts):
        cnt, voff = struct.unpack_from("<2I", d, 0x10 + 16 * k + 8)
        for i in range(cnt):
            w0, w1 = struct.unpack_from("<2I", d, voff + 8 * i)
            h = mix(mix(h, w0), w1 & 0xFFFF)
    return {"npolys": npolys, "uvhash": h, "materials": first}


def convert_v3(src: Path, dst: Path, fp: list[int], orig: dict | None = None) -> dict:
    """SLM3 (Tenchu 2): one continuous mesh, every vertex in its own joint's space with its part
    index, a lighting-table index (from the extractor's _SHADE attribute, else from COLOR_0 as
    shade / 128) and a tint (0x80 = texture as is; the material colour for untextured ones)."""
    j, binary = load_glb(src)
    skin = j["skins"][0]
    jnames = [j["nodes"][n].get("name", "") for n in skin["joints"]]
    part_of = [joint_part(nm, k) for k, nm in enumerate(jnames)]
    ibm = [m for m in acc(j, binary, skin["inverseBindMatrices"])]
    nparts = max(part_of) + 1
    if len(fp) != nparts:
        raise SystemExit(f"model has {nparts} parts, the original {len(fp)}: cannot replace it")
    out_tris = []
    mesh_prims = [prim for mesh_node in [n for n in j["nodes"] if "mesh" in n and "skin" in n]
                  for prim in j["meshes"][mesh_node["mesh"]]["primitives"]]
    # Normals for the host scene layer (trailing NRM3 chunk): the model's own where it has them,
    # else smooth ones from the bind-pose positions (consistent across parts, unlike part space).
    # Smooth by default: the enhanced (Blender) exports carry flat per-face normals, which the
    # host layer's lighting showed as facets. SLM_MODEL_NORMALS=1 keeps a model's own normals.
    use_model = os.environ.get("SLM_MODEL_NORMALS") == "1"
    smooth = None
    if not use_model or any("NORMAL" not in prim["attributes"] for prim in mesh_prims):
        smooth = smooth_normals([(acc(j, binary, prim["attributes"]["POSITION"]),
                                  [i[0] for i in acc(j, binary, prim["indices"])] if "indices" in prim
                                  else list(range(len(acc(j, binary, prim["attributes"]["POSITION"])))))
                                 for prim in mesh_prims])
    out_nrm = []
    for mesh_node in [n for n in j["nodes"] if "mesh" in n and "skin" in n]:
        for prim in j["meshes"][mesh_node["mesh"]]["primitives"]:
            at = prim["attributes"]
            pos = acc(j, binary, at["POSITION"])
            nrm = acc(j, binary, at["NORMAL"]) if ("NORMAL" in at and use_model) else None
            uvs = acc(j, binary, at["TEXCOORD_0"]) if "TEXCOORD_0" in at else None
            col = acc(j, binary, at["COLOR_0"]) if "COLOR_0" in at else None
            shade = acc(j, binary, at["_SHADE"]) if "_SHADE" in at else None
            jo, we = acc(j, binary, at["JOINTS_0"]), acc(j, binary, at["WEIGHTS_0"])
            idx = [i[0] for i in acc(j, binary, prim["indices"])] if "indices" in prim else list(range(len(pos)))
            mat = j["materials"][prim["material"]] if "material" in prim else {}
            m = re.match(r"tex_([0-9A-Fa-f]{4})_([0-9A-Fa-f]{4})", mat.get("name", ""))
            tsb, cba, textured = (int(m.group(1), 16), int(m.group(2), 16), 1) if m else (0, 0, 0)
            semi = 2 if textured and tsb & 0x60 else 0     # the game draws these semi-transparent
            base = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [0.5, 0.5, 0.5, 1])
            tint = (128, 128, 128) if textured else tuple(max(0, min(255, round(min(1.0, c ** (1 / 2.2)) * 255)))
                                                          for c in base[:3])
            for t in range(0, len(idx) - 2, 3):
                vrec = []
                for v in idx[t:t + 3]:
                    q = max(range(4), key=lambda i: we[v][i])
                    ji = jo[v][q]
                    x, y, z = mat_apply(ibm[ji], pos[v])
                    gn = nrm[v] if nrm is not None else smooth.get(tuple(round(c, 5) for c in pos[v]), (0.0, 0.0, 0.0))
                    nx, ny, nz = mat_dir(ibm[ji], gn)
                    out_nrm.append((round(nx * 127), round(-ny * 127), round(-nz * 127)))
                    u, w = uvs[v] if uvs else (0.0, 0.0)
                    if shade is not None:
                        s = int(round(shade[v][0]))
                    elif col is not None:
                        s = round(sum(col[v][:3]) / 3 * 128)
                    else:
                        s = DEFAULT_SHADE
                    vrec.append((round(x / SCALE), round(-y / SCALE), round(-z / SCALE),
                                 max(0, min(255, round(u * 256 - 0.5))), max(0, min(255, round(w * 256 - 0.5))),
                                 part_of[ji], max(0, min(255, s)), tint))
                out_tris.append((vrec, tsb, cba, textured | semi))
    mats = list((orig or {}).get("materials", {}).items())[:32]
    mat_index = {k: i for i, (k, _p) in enumerate(mats)}
    out = bytearray(b"SLM3" + struct.pack("<I", nparts) + struct.pack(f"<{nparts}H", *fp))
    if nparts & 1:
        out += b"\0\0"
    out += struct.pack("<III", (orig or {}).get("npolys", 0), (orig or {}).get("uvhash", 0), len(mats))
    for (tsb, cba), poly in mats:
        out += struct.pack("<HHHH", tsb, cba, poly, 0)
    out += struct.pack("<I", len(out_tris))
    for vrec, tsb, cba, flags in out_tris:
        for px, py, pz, u, w, part, s, (r, g, b) in vrec:
            out += struct.pack("<hhhBBBBBBBBH", px, py, pz, u, w, part, s, r, g, b, 1, 0)
        out += struct.pack("<HHBB2x", tsb, cba, flags, mat_index.get((tsb, cba), 0xFF))
    # Trailing chunk (readers before R6d stop after the triangles): one normal per vertex, in the
    # vertex's part space with the game's axes, x127.
    out += b"NRM3" + struct.pack("<I", len(out_nrm))
    for n in out_nrm:
        out += struct.pack("<bbbx", *(max(-127, min(127, c)) for c in n))
    dst.write_bytes(bytes(out))
    return {"parts": nparts, "triangles": len(out_tris), "bytes": len(out), "normals": "model" if smooth is None else "smooth"}


def convert(src: Path, dst: Path, fp: list[int] | None = None) -> dict:
    j, binary = load_glb(src)
    skin = j["skins"][0]
    jnames = [j["nodes"][n].get("name", "") for n in skin["joints"]]
    part_of = [joint_part(nm, k) for k, nm in enumerate(jnames)]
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
                # PS1 modulation: 128 = texture as is; the extractor stores colour / 128 in COLOR_0
                rgb = tuple(max(0, min(255, round(sum(col[v][k] for v in vs) / 3 * 128))) for k in range(3)) \
                    if col else (128, 128, 128)
                tris[part_of[ji]].append((rec, tsb, cba, rgb, textured))
    if fp is not None:
        if len(fp) != nparts:
            raise SystemExit(f"model has {nparts} parts, the original {len(fp)}: cannot replace it")
        out = bytearray(b"SLM2" + struct.pack("<I", nparts) + struct.pack(f"<{nparts}H", *fp))
        if nparts & 1:
            out += b"\0\0"
    else:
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
    import argparse
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--mad", type=Path, help="original .MAD (extracted): writes SLM2 with its fingerprint")
    ap.add_argument("--mdl", type=Path, help="original Tenchu 2 .MDL (extracted): writes SLM3 with its fingerprint")
    a = ap.parse_args()
    if a.mdl:
        print(json.dumps(convert_v3(a.src, a.dst, fingerprint_t2(a.mdl), t2_original(a.mdl))))
    else:
        print(json.dumps(convert(a.src, a.dst, fingerprint(a.mad) if a.mad else None)))
