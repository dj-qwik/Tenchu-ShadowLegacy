#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Extract a character from a runtime capture (capture_runtime.py) into glTF 2.0 (GLB).

  python tools/assets/tmd_extract.py <capture dir> [--object 0x8012A4FC] [--out file.glb]

Tenchu 1 draws characters with Sony's PS1 graphics library structures (found 2026-12-01, see
docs/phase6/ASSET_PIPELINE_FEASIBILITY.md): a character object lists its parts (+0x64 count,
+0x68 pointer list); each part starts with a GsCOORDINATE2 (local rotation Q12 at +4, translation
at +0x18, parent pointer at +0x48) and holds a GsDOBJ at +0x64 whose +8 points to a TMD object
table (vertices, normals, primitives, all resolved to RAM addresses). Primitives come in runs:
the run's first header carries mode/flag and the run length in its low 16 bits, the following
primitives have ordinary TMD headers (olen, ilen, flag, mode). Packet layouts follow the public
TMD format and every packet length is checked against ilen.

Output: one node per part (parent links and the captured pose as node transforms), one mesh per
part (triangles, UVs, vertex colours as COLOR_0 = PS1 modulation / 128), one material per
texture page + palette, textures decoded from the captured VRAM (palette index 0 colour 0x0000 =
transparent). Units: 1 PS1 unit = 1 mm. Axes: PS1 (x right, y down, z forward) -> glTF (x, -y, -z).
The result is derived from the player's disc: keep it local.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import struct
import sys
from pathlib import Path

from PIL import Image

SCALE = 0.001


class Ram:
    def __init__(self, data: bytes):
        self.d = data

    def w(self, a): return struct.unpack_from("<I", self.d, a & 0x1FFFFF)[0]
    def i(self, a): return struct.unpack_from("<i", self.d, a & 0x1FFFFF)[0]
    def h(self, a): return struct.unpack_from("<h", self.d, a & 0x1FFFFF)[0]
    def hu(self, a): return struct.unpack_from("<H", self.d, a & 0x1FFFFF)[0]
    def b(self, a): return self.d[a & 0x1FFFFF]


def packet_words(mode: int, flag: int):
    """Packet layout (without header) for a TMD polygon: (n verts, has UV, n colours, lit, gouraud, words)."""
    opt = mode & 0x1F
    tme, quad, iip = bool(opt & 4), bool(opt & 8), bool(opt & 16)
    lgt_off, grd = bool(flag & 1), bool(flag & 4)
    n = 4 if quad else 3
    ncol = (n if (iip or grd) else 1) if lgt_off else (0 if tme else (n if grd else 1))
    nidx = n if lgt_off else (2 * n if iip else n + 1)
    words = (n if tme else 0) + ncol + (nidx * 2 + 3) // 4
    return n, tme, ncol, not lgt_off, iip, words


def decode_prims(ram: Ram, top: int, count: int):
    """Yield (mode, flag, packet address, layout) for every polygon; raises on a layout mismatch.
    Handles both forms: files (every primitive has a standard header whose ilen = packet words)
    and the game's in-RAM form after loading (a run's first header holds the run length in its
    low 16 bits; the rest of the run keeps standard headers)."""
    a, left, out = top, count, []
    while left > 0:
        hdr = ram.w(a)
        mode, flag, run = hdr >> 24, (hdr >> 16) & 0xFF, hdr & 0xFFFF
        if mode >> 5 != 1:
            raise ValueError(f"non-polygon primitive mode 0x{mode:02X} at 0x{a:08X}")
        lay = packet_words(mode, flag)
        if ((hdr >> 8) & 0xFF) == lay[5]:
            run = 1                                   # a standard single primitive header
        a += 4
        for k in range(max(1, min(run, left))):
            if k:
                h2 = ram.w(a)
                if h2 >> 16 != hdr >> 16 or ((h2 >> 8) & 0xFF) != lay[5]:
                    raise ValueError(f"header 0x{h2:08X} at 0x{a:08X} does not match run 0x{hdr:08X} "
                                     f"(ilen expected {lay[5]})")
                a += 4
            out.append((mode, flag, a, lay))
            a += 4 * lay[5]
            left -= 1
    return out


def bgr555(v: int):
    r, g, b = v & 31, (v >> 5) & 31, (v >> 10) & 31
    return (r * 255 + 15) // 31, (g * 255 + 15) // 31, (b * 255 + 15) // 31


def texture_png(vram: bytes, tsb: int, cba: int) -> bytes:
    px = lambda x, y: struct.unpack_from("<H", vram, ((y & 511) * 1024 + (x & 1023)) * 2)[0]
    bx, by, depth = (tsb & 0xF) * 64, ((tsb >> 4) & 1) * 256, (tsb >> 7) & 3
    cx, cy = (cba & 0x3F) * 16, (cba >> 6) & 0x1FF
    im = Image.new("RGBA", (256, 256))
    put = im.load()
    for y in range(256):
        for x in range(256):
            if depth == 0:
                v = px(cx + ((px(bx + x // 4, by + y) >> (4 * (x & 3))) & 15), cy)
            elif depth == 1:
                v = px(cx + ((px(bx + x // 2, by + y) >> (8 * (x & 1))) & 255), cy)
            else:
                v = px(bx + x, by + y)
            put[x, y] = (*bgr555(v), 0 if v == 0 else 255)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def mat_q12(ram: Ram, a: int):
    m = [[ram.h(a + 2 * (3 * r + c)) / 4096.0 for c in range(3)] for r in range(3)]
    t = [ram.i(a + 0x14 + 4 * k) for k in range(3)]
    return m, t


def to_gltf_matrix(m, t):
    C = (1, -1, -1)
    R = [[C[r] * m[r][c] * C[c] for c in range(3)] for r in range(3)]
    T = [C[k] * t[k] * SCALE for k in range(3)]
    return [R[0][0], R[1][0], R[2][0], 0.0, R[0][1], R[1][1], R[2][1], 0.0,
            R[0][2], R[1][2], R[2][2], 0.0, T[0], T[1], T[2], 1.0]


class Glb:
    def __init__(self):
        self.bin = bytearray()
        self.j = {"asset": {"version": "2.0", "generator": "Shadow Legacy tmd_extract.py"},
                  "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [],
                  "textures": [], "images": [], "samplers": [{"magFilter": 9728, "minFilter": 9728}],
                  "accessors": [], "bufferViews": [], "buffers": []}

    def view(self, data: bytes, target=None) -> int:
        while len(self.bin) % 4:
            self.bin.append(0)
        v = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.bin += data
        self.j["bufferViews"].append(v)
        return len(self.j["bufferViews"]) - 1

    def accessor(self, vals, comps: int, ctype=5126, minmax=False) -> int:
        fmt = {5126: "f", 5123: "H", 5125: "I"}[ctype]
        data = struct.pack(f"<{len(vals)}{fmt}", *vals)
        acc = {"bufferView": self.view(data, 34963 if ctype != 5126 else 34962), "componentType": ctype,
               "count": len(vals) // comps, "type": {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}[comps]}
        if minmax:
            acc["min"] = [min(vals[k::comps]) for k in range(comps)]
            acc["max"] = [max(vals[k::comps]) for k in range(comps)]
        self.j["accessors"].append(acc)
        return len(self.j["accessors"]) - 1

    def write(self, path: Path):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.j["buffers"] = [{"byteLength": len(self.bin)}]
        js = json.dumps(self.j, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        path.write_bytes(struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(js), 0x4E4F534A) + js
                         + struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin))


def extract(cap: Path, obj: int, out: Path) -> dict:
    ram = Ram((cap / "ram.bin").read_bytes())
    vram = (cap / "vram.bin").read_bytes()
    nparts, lst = ram.h(obj + 0x64), ram.w(obj + 0x68)
    parts = [ram.w(lst + 4 * k) for k in range(nparts)]
    g = Glb()
    mats: dict[tuple, int] = {}
    stats = {"parts": nparts, "triangles": 0, "vertices": 0, "runs": 0, "materials": 0, "untextured": 0}
    node_of = {}
    for pi, p in enumerate(parts):
        m, t = mat_q12(ram, p + 4)
        tmd = ram.w(p + 0x64 + 8)
        vtop, nv, ptop, npr = ram.w(tmd), ram.w(tmd + 4), ram.w(tmd + 16), ram.w(tmd + 20)
        verts = [(ram.h(vtop + 8 * k), ram.h(vtop + 8 * k + 2), ram.h(vtop + 8 * k + 4)) for k in range(nv)]
        stats["vertices"] += nv
        groups: dict[int, dict] = {}
        for mode, flag, a, (n, tme, ncol, lit, iip, words) in decode_prims(ram, ptop, npr):
            uv, key = [], None
            if tme:
                for k in range(n):
                    uv.append((ram.b(a + 4 * k), ram.b(a + 4 * k + 1)))
                key = (ram.hu(a + 6), ram.hu(a + 2))          # (TSB, CBA)
            c0 = a + 4 * (n if tme else 0)
            cols = [(ram.b(c0 + 4 * k), ram.b(c0 + 4 * k + 1), ram.b(c0 + 4 * k + 2)) for k in range(ncol)] or [(128, 128, 128)]
            if tme and (mode & 1):                    # TGE: texture shown as is (no colour modulation)
                cols = [(128, 128, 128)]
            ia = c0 + 4 * ncol
            idx = [ram.hu(ia + 2 * k) for k in range(2 * n if (lit and iip) else (n + 1 if lit else n))]
            vi = idx[1::2] if (lit and iip) else (idx[1:] if lit else idx)
            if any(v >= nv for v in vi):
                raise ValueError(f"part {pi}: vertex index out of range at 0x{a:08X}")
            if key is not None and key not in mats:
                img = len(g.j["images"])
                g.j["images"].append({"bufferView": g.view(texture_png(vram, *key)), "mimeType": "image/png",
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
            mi = mats[key] if key is not None else mats["plain"]
            stats["untextured"] += key is None
            grp = groups.setdefault(mi, {"pos": [], "uv": [], "col": []})
            tris = [(0, 1, 2)] + ([(1, 3, 2)] if n == 4 else [])
            for tri in tris:
                for k in tri:
                    x, y, z = verts[vi[k]]
                    grp["pos"] += [x * SCALE, -y * SCALE, -z * SCALE]
                    u, v = uv[k] if uv else (0, 0)
                    grp["uv"] += [(u + 0.5) / 256.0, (v + 0.5) / 256.0]
                    r, gg, b = cols[k if len(cols) > 1 else 0]
                    grp["col"] += [min(1.0, r / 128.0), min(1.0, gg / 128.0), min(1.0, b / 128.0), 1.0]
                stats["triangles"] += 1
        prims = []
        for mi, grp in groups.items():
            nvtx = len(grp["pos"]) // 3
            prims.append({"attributes": {"POSITION": g.accessor(grp["pos"], 3, minmax=True),
                                         "TEXCOORD_0": g.accessor(grp["uv"], 2),
                                         "COLOR_0": g.accessor(grp["col"], 4)},
                          "indices": g.accessor(list(range(nvtx)), 1, 5125), "material": mi})
        g.j["meshes"].append({"name": f"part{pi:02d}", "primitives": prims})
        g.j["nodes"].append({"name": f"part{pi:02d}", "mesh": len(g.j["meshes"]) - 1,
                             "matrix": to_gltf_matrix(m, t)})
        node_of[p] = len(g.j["nodes"]) - 1
    root = len(g.j["nodes"])
    g.j["nodes"].append({"name": f"character_{obj:08X}", "children": []})
    for pi, p in enumerate(parts):
        parent = node_of.get(ram.w(p + 0x48), root)
        g.j["nodes"][parent].setdefault("children", []).append(node_of[p])
    g.j["scenes"][0]["nodes"] = [root]
    stats["materials"] = len(g.j["materials"])
    g.write(out)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capture", type=Path)
    ap.add_argument("--object", default=None, help="character object address (default: first in meta.json)")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    meta = json.loads((a.capture / "meta.json").read_text(encoding="utf-8"))
    obj = int(a.object or meta["objects"][0], 16)
    out = a.out or (a.capture / f"character_{obj:08X}.glb")
    stats = extract(a.capture, obj, out)
    print(json.dumps({"out": str(out), **stats}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
