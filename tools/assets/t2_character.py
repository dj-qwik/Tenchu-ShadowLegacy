#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Export a Tenchu 2 actor (GAME\\ACTOR\\<NAME>.MDL + <NAME>.ARC) to a rigged GLB.

  python tools/assets/t2_character.py RIKIMARU [--out file.glb] [--anim capture.json ...]

Formats (worked out 2026-12-01 from the player's disc; our own reader, see
docs/phase6/R6C_TENCHU2_DISCOVERY.md):
- .MDL: u32 id (differs per file), u16 0, u16 parts, u16 vertices, u16 polygons, u32 polygon offset;
  per part (16 bytes from 0x10): s16 x, y, z rest offset, s16 parent (-1 root), u32 vertex count,
  u32 vertex offset (8-byte vertices x, y, z, pad, in the part's space). Polygons (28 bytes):
  u16 palette (CBA), u16 texture page (TSB), 4 x (u8 u, u8 v), 4 x u16 shade, 4 x u16 vertex
  byte offset from the first vertex block (0xFFFF = triangle). A polygon may join vertices of
  different parts: the mesh is continuous and each vertex follows its own part.
- .ARC: u32 count, u32 offsets[count] (from byte 4) -> TIM images (uploaded to their own VRAM rectangles).
Output: one skinned mesh (each vertex 100% on its part's joint), joints part00.. with the rest
offsets, textures decoded per page + palette. Units mm, axes PS1 -> glTF (x, -y, -z). The result
comes from the player's disc: it stays under local/.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t1_formats as F  # noqa: E402  (TIM upload helper)
from tmd_extract import SCALE, Glb, texture_png  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ACTOR = ROOT / "local" / "assets" / "tenchu2" / "vol" / "GAME" / "ACTOR"


def is_mdl(d: bytes) -> bool:
    """Structure check (the first word differs per file: 0xA0516350, 0x99C02320, ...)."""
    if len(d) < 16:
        return False
    _m, z, nparts, _nv, npolys, poff = struct.unpack_from("<IHHHHI", d, 0)
    return z == 0 and 1 <= nparts <= 32 and poff >= 0x10 + 16 * nparts and poff + 28 * npolys == len(d)


def read_mdl(d: bytes):
    magic, _z, nparts, nverts, npolys, poff = struct.unpack_from("<IHHHHI", d, 0)
    if not is_mdl(d):
        raise ValueError(f"not a Tenchu 2 MDL (header {d[:16].hex()})")
    parts, vbase = [], None
    for k in range(nparts):
        x, y, z, par, cnt, off = struct.unpack_from("<4h2I", d, 0x10 + 16 * k)
        parts.append({"offset": (x, y, z), "parent": par, "count": cnt, "at": off})
        vbase = off if vbase is None else min(vbase, off)
    owner = {}
    verts = {}
    for k, p in enumerate(parts):
        for i in range(p["count"]):
            o = p["at"] + 8 * i
            verts[o - vbase] = struct.unpack_from("<3h", d, o)
            owner[o - vbase] = k
    polys = []
    for i in range(npolys):
        o = poff + 28 * i
        cba, tsb = struct.unpack_from("<HH", d, o)
        uv = [(d[o + 4 + 2 * j], d[o + 5 + 2 * j]) for j in range(4)]
        shade = struct.unpack_from("<4H", d, o + 12)
        vi = struct.unpack_from("<4H", d, o + 20)
        polys.append({"cba": cba, "tsb": tsb, "uv": uv, "shade": shade, "v": vi})
    return parts, verts, owner, polys, nverts


def add_captured_animation(g: Glb, jb: int, nparts: int, cap: dict) -> str:
    """A glTF animation from t2_motion_capture.py output (one pose per game frame, 60 Hz)."""
    import t1_character as C
    frames = cap["frames"]
    f0 = frames[0]["frame"]
    times = g.accessor([(f["frame"] - f0) / 60.0 for f in frames], 1, minmax=True)
    samplers, channels = [], []
    for k in range(nparts):
        q = []
        for f in frames:
            q += C.quat(C.to_gl_rot(F.euler_matrix(*f["pose"][k]["rot"])))
        samplers.append({"input": times, "output": g.accessor(q, 4), "interpolation": "STEP"})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": jb + k, "path": "rotation"}})
    tr = []
    for f in frames:
        y = f["pose"][0]["t"][1]
        tr += [0.0, -y * SCALE, 0.0]          # height only (body bob); the game moves the character itself
    samplers.append({"input": times, "output": g.accessor(tr, 3), "interpolation": "STEP"})
    channels.append({"sampler": len(samplers) - 1, "target": {"node": jb, "path": "translation"}})
    name = f"captured_{cap['replay']}_{frames[0]['frame']}-{frames[-1]['frame']}"
    g.j.setdefault("animations", []).append({"name": name, "samplers": samplers, "channels": channels})
    return name


def add_clip_animation(g: Glb, jb: int, parts: list, name: str, frames: list, fps: int = 30) -> str:
    """A glTF animation from a decoded .MOT clip (t2_motion.clip_frames: the game's exact pose
    at every clip frame; the game shows one clip frame per two 60 Hz frames). The root track's
    height is a fraction (x4096) of part 0's rest height, as the game scales it."""
    import t1_character as C
    n = min(len(parts), len(frames[0]["rot"]))
    times = g.accessor([f / fps for f in range(len(frames))], 1, minmax=True)
    samplers, channels = [], []
    for k in range(n):
        q = []
        for f in frames:
            q += C.quat(C.to_gl_rot(F.euler_matrix(*f["rot"][k])))
        samplers.append({"input": times, "output": g.accessor(q, 4), "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": jb + k, "path": "rotation"}})
    hip = parts[0]["offset"][1]
    tr = []
    for f in frames:
        x, y, z = f["root"]
        tr += [x * SCALE, -((y * hip) >> 12) * SCALE, -z * SCALE]
    samplers.append({"input": times, "output": g.accessor(tr, 3), "interpolation": "LINEAR"})
    channels.append({"sampler": len(samplers) - 1, "target": {"node": jb, "path": "translation"}})
    g.j.setdefault("animations", []).append({"name": name, "samplers": samplers, "channels": channels})
    return name


def export(name: str, out: Path, captures: list[Path] = (), motions: list = ()) -> dict:
    return export_file(ACTOR / f"{name}.MDL", ACTOR / f"{name}.ARC", out, captures, motions)


def export_file(mdl: Path, arc, out: Path, captures: list[Path] = (), motions: list = ()) -> dict:
    """motions: (animation name, t2_motion.clip_frames list) pairs."""
    """Any MDL (named or by key) with its texture archive(s) when known (a path or a list,
    uploaded in order); without one the materials keep the game's texture page / palette names
    over blank images (enough for in-game replacement, which draws with the game's own VRAM)."""
    name = mdl.stem.upper()
    d = mdl.read_bytes()
    parts, verts, owner, polys, nverts = read_mdl(d)
    vram = bytearray(1024 * 512 * 2)
    ntim = 0
    for arc_path in ([arc] if isinstance(arc, Path) else list(arc or [])):
        if not arc_path.is_file():
            continue
        a = arc_path.read_bytes()
        n = struct.unpack_from("<I", a, 0)[0]
        for k in range(min(n, 4096)):
            if 8 + 4 * k > len(a):
                break
            at = 4 + struct.unpack_from("<I", a, 4 + 4 * k)[0]      # offsets count from byte 4
            if at + 8 <= len(a) and struct.unpack_from("<I", a, at)[0] == 0x10:
                F.tim_blit(vram, a, at)
                ntim += 1
    glob: list = [None] * len(parts)            # rest positions; a parent may come after its child

    def place(k, depth=0):
        if glob[k] is None:
            p, o = parts[k], list(parts[k]["offset"])
            if 0 <= p["parent"] < len(parts) and p["parent"] != k and depth < len(parts):
                po = place(p["parent"], depth + 1)
                o = [o[j] + po[j] for j in range(3)]
            glob[k] = o
        return glob[k]
    for k in range(len(parts)):
        place(k)
    g, mats, groups = Glb(), {}, {}
    bad = 0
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
        grp = groups.setdefault(mats[key], {"pos": [], "uv": [], "col": [], "sh": [], "j": [], "w": []})
        for tri in [(0, 1, 2)] + ([(1, 3, 2)] if n == 4 else []):
            for t in tri:
                off = p["v"][t]
                k = owner[off]
                x, y, z = verts[off]
                grp["pos"] += [(x + glob[k][0]) * SCALE, -(y + glob[k][1]) * SCALE, -(z + glob[k][2]) * SCALE]
                u, v = p["uv"][t]
                grp["uv"] += [(u + 0.5) / 256.0, (v + 0.5) / 256.0]
                # shade = index into the game's lighting table (a ramp, ~index / 128 at neutral light)
                s = min(1.0, (p["shade"][t] & 0xFF) / 128.0) if p["shade"][t] else 1.0
                grp["col"] += [s, s, s, 1.0]
                grp["sh"].append(float(p["shade"][t] & 0xFF))
                grp["j"] += [k, 0, 0, 0]
                grp["w"] += [1.0, 0.0, 0.0, 0.0]
    prims = []
    for mi, grp in groups.items():
        nv = len(grp["pos"]) // 3
        prims.append({"attributes": {"POSITION": g.accessor(grp["pos"], 3, minmax=True),
                                     "TEXCOORD_0": g.accessor(grp["uv"], 2), "COLOR_0": g.accessor(grp["col"], 4),
                                     "_SHADE": g.accessor(grp["sh"], 1),
                                     "JOINTS_0": g.accessor(grp["j"], 4, 5123), "WEIGHTS_0": g.accessor(grp["w"], 4)},
                      "indices": g.accessor(list(range(nv)), 1, 5125), "material": mi})
    jb = len(g.j["nodes"])
    for k, p in enumerate(parts):
        x, y, z = p["offset"]
        g.j["nodes"].append({"name": f"part{k:02d}", "translation": [x * SCALE, -y * SCALE, -z * SCALE]})
    for k, p in enumerate(parts):
        if p["parent"] >= 0:
            g.j["nodes"][jb + p["parent"]].setdefault("children", []).append(jb + k)
    ibm = []
    for k in range(len(parts)):
        t = glob[k]
        ibm += [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -t[0] * SCALE, t[1] * SCALE, t[2] * SCALE, 1]
    roots = [jb + k for k, p in enumerate(parts) if p["parent"] < 0]
    g.j["skins"] = [{"joints": [jb + k for k in range(len(parts))], "skeleton": roots[0],
                     "inverseBindMatrices": g.accessor(ibm, 16)}]
    g.j["meshes"].append({"name": name.lower(), "primitives": prims})
    mesh_node = len(g.j["nodes"])
    g.j["nodes"].append({"name": f"{name.lower()}_mesh", "mesh": 0, "skin": 0})
    root = len(g.j["nodes"])
    g.j["nodes"].append({"name": name.lower(), "children": roots + [mesh_node]})
    g.j["scenes"][0]["nodes"] = [root]
    anims = [add_captured_animation(g, jb, len(parts), json.loads(c.read_text(encoding="utf-8"))) for c in captures]
    anims += [add_clip_animation(g, jb, parts, nm, frames) for nm, frames in motions]
    g.write(out)
    return {"name": name, "parts": len(parts), "vertices": nverts, "polygons": len(polys), "bad_polygons": bad,
            "materials": len(g.j["materials"]), "tims": ntim, "animations": anims}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--anim", type=Path, action="append", default=[],
                    help="motion captured with t2_motion_capture.py (repeatable)")
    ap.add_argument("--motion", help="decoded motion file, e.g. R_10 (t2_motion.py): adds its clips")
    ap.add_argument("--clips", help="comma-separated clip ids from --motion (default: all)")
    a = ap.parse_args()
    out = a.out or (ROOT / "local" / "assets" / "tenchu2" / "models" / f"{a.name.lower()}.glb")
    out.parent.mkdir(parents=True, exist_ok=True)
    motions = []
    if a.motion:
        import t2_motion as M
        body = next((b for n, _f, b in M.mot_files(a.motion[0].upper()) if n == a.motion.upper()), None)
        if body is None:
            raise SystemExit(f"motion {a.motion} not found (extract the volume with t2_vol.py first)")
        want = {int(x) for x in a.clips.split(",")} if a.clips else None
        motions = [(f"{a.motion.upper()}_{c['id']:03d}", M.clip_frames(c)) for c in M.read_mot(body)
                   if want is None or c["id"] in want]
    print(json.dumps({"out": str(out), **export(a.name.upper(), out, a.anim, motions)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
