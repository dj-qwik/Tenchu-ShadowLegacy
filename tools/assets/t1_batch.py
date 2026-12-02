#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Batch-export every Tenchu 1 character model (.MAD) and weapon (.TMD) to GLB.

  python tools/assets/t1_batch.py [--only NAME] [--out local/assets/tenchu1/models]

Needs the extracted volume (t1_vol.py extract). Per character:
- textures: COMMON.TPD plus the texture sources (any .TPD or .TIM on the disc) that best cover
  the VRAM rectangles its primitives use (palette rows and texture-page areas), chosen greedily;
  the coverage reached is reported (100% = every textured primitive has its pixels);
- animations: the character's own .AMD (if any) and COMMON.AMD clips with a matching bone count
  (all 1,692 clips stay available through t1_character.py --clips);
- rig: 15-part humans get humanoid bone names in node extras (t1_rig.json).
Writes <name>.glb and report.json (counts, coverage, failures). Outputs are derived from the
player's disc: they stay under local/.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t1_character as C  # noqa: E402
import t1_formats as F  # noqa: E402
from tmd_extract import SCALE, Glb, texture_png  # noqa: E402

VOL = C.VOL
ROOT = C.ROOT


def tim_rects(data: bytes, at: int = 0):
    """[(kind, x, y, w, h)] of one TIM ('clut' / 'pix'; w in 16-bit VRAM units)."""
    flags = struct.unpack_from("<I", data, at + 4)[0]
    p, out = at + 8, []
    for kind in (["clut"] if flags & 8 else []) + ["pix"]:
        bnum, dx, dy, w, h = struct.unpack_from("<IHHHH", data, p)
        out.append((kind, dx, dy, w, h))
        p += bnum
    return out


_RECTS: dict[Path, list] = {}


def source_rects(path: Path):
    """VRAM rectangles a texture source uploads; [] for files that are not TIM / TIM packs
    (some '.TIM' names on the disc hold other data)."""
    if path in _RECTS:
        return _RECTS[path]
    d = path.read_bytes()
    rects = []
    try:
        if path.suffix.upper() == ".TIM":
            if struct.unpack_from("<I", d, 0)[0] == 0x10:
                rects = tim_rects(d)
        else:
            n = struct.unpack_from("<I", d, 4)[0]
            for k in range(min(n, 4096)):
                at = 8 + struct.unpack_from("<I", d, 8 + 4 * k)[0]
                if struct.unpack_from("<I", d, at)[0] == 0x10:
                    rects += tim_rects(d, at)
    except struct.error:
        rects = []
    _RECTS[path] = rects
    return rects


def needs(parts, buf):
    """Texture needs of a model: {(tsb, cba): (u0, v0, u1, v1)}."""
    need = {}
    for p in parts:
        for obj in p["tmd"]:
            for mode, flag, a, (n, tme, *_r) in obj["prims"]:
                if not tme:
                    continue
                key = (buf.hu(a + 6), buf.hu(a + 2))
                us = [buf.b(a + 4 * j) for j in range(n)]
                vs = [buf.b(a + 4 * j + 1) for j in range(n)]
                b = need.get(key, (255, 255, 0, 0))
                need[key] = (min(b[0], *us), min(b[1], *vs), max(b[2], *us), max(b[3], *vs))
    return need


def covered(key, box, rects) -> bool:
    tsb, cba = key
    depth = (tsb >> 7) & 3
    cx, cy = (cba & 0x3F) * 16, (cba >> 6) & 0x1FF
    cw = 16 if depth == 0 else 256
    bx, by = (tsb & 0xF) * 64, ((tsb >> 4) & 1) * 256
    div = 4 if depth == 0 else 2 if depth == 1 else 1
    px0, px1 = bx + box[0] // div, bx + box[2] // div
    py0, py1 = by + box[1], by + box[3]
    inside = lambda r, x0, y0, x1, y1: r[1] <= x0 and x1 <= r[1] + r[3] - 1 and r[2] <= y0 and y1 <= r[2] + r[4] - 1
    clut_ok = depth == 2 or any(r[0] == "clut" and inside(r, cx, cy, cx + cw - 1, cy) for r in rects)
    pix_ok = any(r[0] == "pix" and inside(r, px0, py0, px1, py1) for r in rects)
    return clut_ok and pix_ok


def pick_sources(need, candidates):
    chosen = [VOL / "IMAGE" / "COMMON.TPD"]
    rects = source_rects(chosen[0])
    left = {k for k, b in need.items() if not covered(k, b, rects)}
    while left:
        best, best_cov = None, set()
        for c in candidates:
            if c in chosen:
                continue
            r = source_rects(c)
            cov = {k for k in left if covered(k, need[k], rects + r)}
            if len(cov) > len(best_cov):
                best, best_cov = c, cov
        if not best:
            break
        chosen.append(best)
        rects += source_rects(best)
        left -= best_cov
    total = len(need) or 1
    return chosen, round(100.0 * (total - len(left)) / total, 1)


def export_weapon(path: Path, out: Path, sources) -> dict:
    buf = F.Buf(path.read_bytes())
    objs = F.read_tmd(buf, 0)
    vram = bytearray(1024 * 512 * 2)
    for s in sources:
        (F.tpd_blit if s.suffix.upper() == ".TPD" else F.tim_blit)(vram, s.read_bytes())
    g, mats, tris = Glb(), {}, 0
    prims = []
    groups = {}
    for obj in objs:
        verts = obj["verts"]
        for mode, flag, a, (n, tme, ncol, lit, iip, words) in obj["prims"]:
            uv, key = [], None
            if tme:
                uv = [(buf.b(a + 4 * j), buf.b(a + 4 * j + 1)) for j in range(n)]
                key = (buf.hu(a + 6), buf.hu(a + 2))
            c0 = a + 4 * (n if tme else 0)
            ia = c0 + 4 * ncol
            idx = [buf.hu(ia + 2 * j) for j in range(2 * n if (lit and iip) else (n + 1 if lit else n))]
            vi = idx[1::2] if (lit and iip) else (idx[1:] if lit else idx)
            mk = key if key is not None else "plain"
            if mk not in mats:
                m = {"name": "vertex_colour" if key is None else f"tex_{key[0]:04X}_{key[1]:04X}", "doubleSided": True,
                     "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 1.0}}
                if key is not None:
                    img = len(g.j["images"])
                    g.j["images"].append({"bufferView": g.view(texture_png(bytes(vram), *key)), "mimeType": "image/png"})
                    g.j["textures"].append({"source": img, "sampler": 0})
                    m["pbrMetallicRoughness"]["baseColorTexture"] = {"index": img}
                    m.update(alphaMode="MASK", alphaCutoff=0.5)
                g.j["materials"].append(m)
                mats[mk] = len(g.j["materials"]) - 1
            grp = groups.setdefault(mats[mk], {"pos": [], "uv": []})
            for tri in [(0, 1, 2)] + ([(1, 3, 2)] if n == 4 else []):
                for t in tri:
                    x, y, z = verts[vi[t]]
                    grp["pos"] += [x * SCALE, -y * SCALE, -z * SCALE]
                    u, v = uv[t] if uv else (0, 0)
                    grp["uv"] += [(u + 0.5) / 256.0, (v + 0.5) / 256.0]
                tris += 1
    for mi, grp in groups.items():
        nv = len(grp["pos"]) // 3
        prims.append({"attributes": {"POSITION": g.accessor(grp["pos"], 3, minmax=True), "TEXCOORD_0": g.accessor(grp["uv"], 2)},
                      "indices": g.accessor(list(range(nv)), 1, 5125), "material": mi})
    g.j["meshes"].append({"name": path.stem.lower(), "primitives": prims})
    g.j["nodes"].append({"name": path.stem.lower(), "mesh": 0})
    g.j["scenes"][0]["nodes"] = [0]
    g.write(out)
    return {"triangles": tris, "materials": len(g.j["materials"])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="")
    ap.add_argument("--out", type=Path, default=ROOT / "local" / "assets" / "tenchu1" / "models")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    cands = sorted(VOL.rglob("*.TPD")) + sorted(VOL.rglob("*.TIM"))
    cands = [c for c in cands if c.name.upper() != "COMMON.TPD" or c.parent.name != "IMAGE"]
    amd = {p.stem.upper(): p for p in (VOL / "HUMAN").glob("*.AMD")}
    common_clips = F.read_amd(amd["COMMON"].read_bytes())
    report = {"characters": {}, "weapons": {}, "failed": {}}
    for mad in sorted((VOL / "HUMAN").glob("*.MAD")):
        name = mad.stem.upper()
        if a.only and a.only.upper() not in name:
            continue
        try:
            buf, parts = F.read_mad(mad.read_bytes())
            sources, cov = pick_sources(needs(parts, buf), cands)
            clips = [cid for cid, c in common_clips.items() if c["bones"] == len(parts)]
            if name in amd:
                clips += [cid for cid, c in F.read_amd(amd[name].read_bytes()).items() if c["bones"] == len(parts)]
            st = C.export(name, sorted(set(clips)), sources, a.out / f"{name.lower()}.glb", False)
            st.update(texture_coverage_pct=cov, texture_sources=[str(s.relative_to(VOL)) for s in sources],
                      fingerprint=[len(p["tmd"][0]["verts"]) if p["tmd"] else 0 for p in parts])
            report["characters"][name] = st
            print(f"{name:10s} parts {st['parts']:2d} tris {st['triangles']:4d} anims {st['animations']:3d} tex {cov:5.1f}%")
        except Exception as e:  # noqa: BLE001 - report and continue
            report["failed"][name] = f"{type(e).__name__}: {e}"
            print(f"{name:10s} FAILED {e}")
    wdir = VOL / "HUMAN" / "WEAPON"
    for t in sorted(wdir.glob("*.TMD")) if wdir.is_dir() and not a.only else []:
        try:
            objs = F.read_tmd(F.Buf(t.read_bytes()), 0)
            sources, cov = pick_sources(needs([{"tmd": objs}], F.Buf(t.read_bytes())), cands)
            st = export_weapon(t, a.out / f"weapon_{t.stem.lower()}.glb", sources)
            st["texture_coverage_pct"] = cov
            report["weapons"][t.stem.upper()] = st
        except Exception as e:  # noqa: BLE001
            report["failed"]["WEAPON/" + t.stem.upper()] = f"{type(e).__name__}: {e}"
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"characters {len(report['characters'])}, weapons {len(report['weapons'])}, failed {len(report['failed'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
