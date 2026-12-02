# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Readers for Tenchu 1 data files (our own code, written from documented facts; see
docs/phase6/ASSET_PIPELINE_FEASIBILITY.md): TMD inside .MAD character archives, TIM / .TPD
texture packs, .AMD motion packs. All offsets are file-relative; nothing here touches the disc."""
from __future__ import annotations

import math
import struct

from tmd_extract import decode_prims, packet_words  # noqa: F401  (shared packet layout)


class Buf:
    """Little-endian reads at absolute offsets (same interface as tmd_extract.Ram)."""
    def __init__(self, data: bytes):
        self.d = data

    def w(self, a): return struct.unpack_from("<I", self.d, a)[0]
    def i(self, a): return struct.unpack_from("<i", self.d, a)[0]
    def h(self, a): return struct.unpack_from("<h", self.d, a)[0]
    def hu(self, a): return struct.unpack_from("<H", self.d, a)[0]
    def b(self, a): return self.d[a]


def read_tmd(buf: Buf, at: int):
    """A 0x41-prefixed TMD at `at`: list of objects (verts, prim list) with file offsets."""
    if buf.w(at) != 0x41:
        raise ValueError(f"no TMD at 0x{at:X} (id 0x{buf.w(at):X})")
    flags, nobj = buf.w(at + 4), buf.w(at + 8)
    tab = at + 12
    rel = (lambda v: tab + v) if not (flags & 1) else (lambda v: v)
    objs = []
    for k in range(nobj):
        o = tab + 0x1C * k
        vtop, nv, _nt, _nn, ptop, npr, _sc = (buf.w(o + 4 * j) for j in range(7))
        verts = [(buf.h(rel(vtop) + 8 * j), buf.h(rel(vtop) + 8 * j + 2), buf.h(rel(vtop) + 8 * j + 4)) for j in range(nv)]
        objs.append({"verts": verts, "prims": decode_prims(buf, rel(ptop), npr)})
    return objs


def read_mad(data: bytes):
    """Character archive: parts [{parent, child, offset (dx,dy,dz), tmd objects}]."""
    buf = Buf(data)
    n = buf.h(4)
    parts = []
    for k in range(n):
        r = 8 + 16 * k
        parent, child, dx, dy, dz = (buf.h(r + 2 * j) for j in range(5))
        tmd_at = 8 + buf.w(r + 12)
        parts.append({"parent": parent, "child": child, "offset": (dx, dy, dz), "tmd": read_tmd(buf, tmd_at)})
    return buf, parts


def tim_blit(vram: bytearray, data: bytes, at: int = 0, clut_last: bool = False) -> int:
    """Upload one TIM (CLUT and pixels) into a 1024x512 16-bit VRAM image; returns its size.
    clut_last: write the pixels first, then the CLUT (Tenchu 2's sky TIM puts a 1-line image
    on top of its own CLUT, and the game ends up with the CLUT there)."""
    if struct.unpack_from("<I", data, at)[0] != 0x10:
        raise ValueError(f"no TIM at 0x{at:X}")
    flags = struct.unpack_from("<I", data, at + 4)[0]
    p = at + 8
    blocks = []
    for _ in ([True] if flags & 8 else []) + [False]:
        blocks.append(p)
        p += struct.unpack_from("<I", data, p)[0]
    for b in (blocks[::-1] if clut_last else blocks):
        _bnum, dx, dy, w, h = struct.unpack_from("<IHHHH", data, b)
        for row in range(h):
            src = b + 12 + row * w * 2
            o = ((dy + row) % 512) * 2048 + (dx % 1024) * 2
            vram[o:o + w * 2] = data[src:src + w * 2]
    return p - at


def tpd_blit(vram: bytearray, data: bytes) -> int:
    n = struct.unpack_from("<I", data, 4)[0]
    done = 0
    for k in range(n):
        at = 8 + struct.unpack_from("<I", data, 8 + 4 * k)[0]
        if at + 8 <= len(data) and struct.unpack_from("<I", data, at)[0] == 0x10:
            tim_blit(vram, data, at)
            done += 1
    return done


def read_amd(data: bytes):
    """Motion pack: {clip id: {bones, sweep, last, root [(x,y,z,f)], tracks [[(x,y,z,f)...] per bone]}}."""
    buf = Buf(data)
    n = buf.i(0)
    clips = {}
    for k in range(n):
        c = buf.w(4 + 4 * k)
        if c == 0 or c >= len(data):
            continue
        bones, sweep = data[c], struct.unpack_from("<b", data, c + 1)[0]
        last, cid = buf.h(c + 4), buf.h(c + 6)

        def track(off):
            keys, a = [], c + off
            while a + 8 <= len(data):
                x, y, z, f = (buf.h(a + 2 * j) for j in range(4))
                keys.append((x, y, z, f))
                a += 8
                if f >= last:
                    break
            return keys
        root = track(buf.w(c + 8))
        tracks = [track(buf.w(c + 12 + 4 * b)) for b in range(bones)]
        clips[cid] = {"index": k, "bones": bones, "sweep": sweep, "last": last, "root": root, "tracks": tracks}
    return clips


def sample(keys, f: float):
    """Value of a key track at frame f. Linear between keys (the game uses a Hermite spline; at
    key frames both agree exactly)."""
    if not keys:
        return (0, 0, 0)
    if f <= keys[0][3]:
        return keys[0][:3]
    for a, b in zip(keys, keys[1:]):
        if a[3] <= f <= b[3]:
            t = 0.0 if b[3] == a[3] else (f - a[3]) / (b[3] - a[3])
            return tuple(a[j] + (b[j] - a[j]) * t for j in range(3))
    return keys[-1][:3]


def rot(axis: str, ang: float):
    c, s = math.cos(ang), math.sin(ang)
    return {"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
            "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis]


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def euler_matrix(x: float, y: float, z: float, order: str = "yxz"):
    """PS1 angles (4096 per turn). order 'yxz' = libgte RotMatrixYXZ (M = Ry * Rx * Rz)."""
    t = {"x": x, "y": y, "z": z}
    m = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    for ax in order:
        m = mul(m, rot(ax, t[ax] * 2 * math.pi / 4096.0))
    return m
