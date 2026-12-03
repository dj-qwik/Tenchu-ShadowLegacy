#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Generated materials for host-drawn characters (Phase 6 R6e, docs/phase6/R6E_MATERIALS.md).

  python tools/assets/materials.py build <pack id> [<game>]       (re)write the pack's .slmat files
  python tools/assets/materials.py preview <glb> <out dir>         channel images of one model

For each textured material of a pack model (glTF material tex_<TSB>_<CBA> with its texture page
image, as the extractors and gltf_to_slm use them) this makes one map over the material's UV
footprint, at up to 4x the game texture's resolution:
  R, G  surface slope along u and v (128 = flat, +-127 = slope +-2; a height derivative map, so
        the shader can scale it at run time and needs no tangents)
  B     roughness (0..1)
  A     metalness (0..1)
Heuristics (no artist input): height is the texture's luminance (per-material contrast stretch,
softened, plus a coarser layer for folds and seams); roughness and metalness from colour: skin
tones smoother than cloth, bright unsaturated texels (relative to the whole model) metallic.
Texel 0 (transparent) reads as flat.

Per-asset overrides: <pack>/materials.json (optional)
  {"format": 1,
   "*": {"normal": 1.0},                                  pack-wide defaults
   "tenchu2": {"GAME/ACTOR/RIKIMARU.MDL": {"*": {...}, "tex_0015_75D8": {...}}},
   "tenchu1": {"HUMAN/RIKIMARU.MAD": {...}}}
  per material (or "*" for every material of that model), all optional:
    "normal": strength (1 = default, 0 = flat), "roughness": 0..1, "metallic": 0..1 (fixed values
    instead of the heuristics), "skip": true (no map: the shader's plain material),
    "normal_map" / "roughness_map" / "metallic_map": images (paths inside the pack) covering the
    material's whole 256 x 256 texture page at any resolution; normal maps tangent space, OpenGL
    convention (green = up), roughness / metalness from the red channel.

SLMT v1 (little-endian), written next to each built .slm as <name>.slmat: "SLMT", u32 1, u32
count; per map: u16 tsb, u16 cba (the pack's own, as in the SLM's triangles), u16 x0, y0, w, h
(the covered texels of the page), f32 normal strength, roughness scale, metalness scale, 0; u32
png bytes, then a PNG (RGBA, as above). The game (model_replace.c) loads it with the SLM.
"""
from __future__ import annotations

import io
import json
import re
import struct
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageMath, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gltf_to_slm  # noqa: E402

MAX_SCALE = 4          # map texels per game texel
MAX_SIDE = 1024
MARGIN = 2             # game texels around the UV footprint
SLOPE_RANGE = 2.0      # stored slope +-2
DEPTH = 1.3            # slope of a full-contrast step one texel wide (before softening)
MAT_RE = re.compile(r"tex_([0-9A-Fa-f]{4})_([0-9A-Fa-f]{4})")


def _image(j, binary, tex_index):
    t = j["textures"][tex_index]
    im = j["images"][t["source"]]
    bv = j["bufferViews"][im["bufferView"]]
    off = bv.get("byteOffset", 0)
    return Image.open(io.BytesIO(binary[off:off + bv["byteLength"]])).convert("RGBA")


def glb_materials(glb: Path) -> dict:
    """{material name: {"tsb", "cba", "image" (page RGBA or None), "rect" [u0, v0, u1, v1]}} for
    the textured materials of a GLB (UV bounds in page texels, inclusive)."""
    j, b = gltf_to_slm.load_glb(glb)
    out = {}
    mats = j.get("materials", [])
    for me in j.get("meshes", []):
        for pr in me.get("primitives", []):
            if "material" not in pr or "TEXCOORD_0" not in pr.get("attributes", {}):
                continue
            mat = mats[pr["material"]]
            m = MAT_RE.fullmatch(mat.get("name", "")) or MAT_RE.match(mat.get("name", ""))
            if not m:
                continue
            name = f"tex_{m.group(1).upper()}_{m.group(2).upper()}"
            e = out.get(name)
            if e is None:
                ti = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture", {}).get("index")
                img = _image(j, b, ti) if ti is not None else None
                e = out[name] = {"tsb": int(m.group(1), 16), "cba": int(m.group(2), 16), "image": img,
                                 "rect": [255, 255, 0, 0]}
            r = e["rect"]
            for u, v in gltf_to_slm.acc(j, b, pr["attributes"]["TEXCOORD_0"]):
                tu = min(255, max(0, int(u * 256.0)))
                tv = min(255, max(0, int(v * 256.0)))
                r[0], r[1], r[2], r[3] = min(r[0], tu), min(r[1], tv), max(r[2], tu), max(r[3], tv)
    return {k: e for k, e in out.items() if e["rect"][2] >= e["rect"][0]}


def _blank(img) -> bool:
    if img is None:
        return True
    ex = img.getextrema()
    return ex[3][1] == 0 or all(lo == hi for lo, hi in ex[:3])


def _pad_edge(im, p):
    """Grow by p pixels on every side, repeating the edge (filters copy their border pixels)."""
    w, h = im.size
    out = Image.new(im.mode, (w + 2 * p, h + 2 * p))
    out.paste(im, (p, p))
    out.paste(im.crop((0, 0, w, 1)).resize((w, p)), (p, 0))
    out.paste(im.crop((0, h - 1, w, h)).resize((w, p)), (p, h + p))
    left = out.crop((p, 0, p + 1, h + 2 * p)).resize((p, h + 2 * p))
    right = out.crop((w + p - 1, 0, w + p, h + 2 * p)).resize((p, h + 2 * p))
    out.paste(left, (0, 0))
    out.paste(right, (w + p, 0))
    return out


def _lut(fn):
    return [max(0, min(255, int(round(fn(i / 255.0) * 255.0)))) for i in range(256)]


def _ramp(lo, hi):
    def f(x):
        t = min(1.0, max(0.0, (x - lo) / (hi - lo)))
        return t * t * (3.0 - 2.0 * t)
    return f


def _page_channel(path: Path, rect, size, mode):
    """An override image (covering the whole page) cut to the map's rectangle and size."""
    im = Image.open(path).convert(mode)
    sx, sy = im.size[0] / 256.0, im.size[1] / 256.0
    box = (rect[0] * sx, rect[1] * sy, (rect[0] + rect[2]) * sx, (rect[1] + rect[3]) * sy)
    return im.resize(size, Image.BICUBIC, box=box)


def material_map(page: Image.Image, rect, model_v: float, ov: dict, pack_dir: Path | None = None):
    """The RGBA map for one material: rect = (x0, y0, w, h) in page texels."""
    x0, y0, w, h = rect
    s = max(1, min(MAX_SCALE, MAX_SIDE // max(w, h)))
    size = (w * s, h * s)
    crop = page.crop((x0, y0, x0 + w, y0 + h))
    alpha = crop.getchannel("A")
    lum = crop.convert("RGB").convert("L")
    # Transparent texels: the mean of the opaque ones (no false edges along cut-outs).
    hist = lum.histogram(mask=alpha.point(lambda a: 255 if a else 0))
    n = sum(hist)
    mean = int(round(sum(i * c for i, c in enumerate(hist)) / n)) if n else 128
    lum.paste(mean, mask=alpha.point(lambda a: 0 if a else 255))
    # Height: luminance stretched to the material's own range, upscaled smoothly.
    p = 2
    hgt = ImageOps.autocontrast(_pad_edge(lum, p), cutoff=1)
    hgt = hgt.resize(((w + 2 * p) * s, (h + 2 * p) * s), Image.BICUBIC)
    fine = hgt.filter(ImageFilter.GaussianBlur(0.6 * s))
    coarse = hgt.filter(ImageFilter.GaussianBlur(2.0 * s))
    hgt = Image.blend(fine, coarse, 0.4)
    strength = float(ov.get("normal", 1.0))
    # Sobel sum = 8 x the per-pixel derivative; slope per game texel = that x s / 255 x DEPTH;
    # stored 128 + slope x 127 / SLOPE_RANGE.
    k = 8.0 * 255.0 * SLOPE_RANGE / (s * DEPTH * max(strength, 1e-3) * 127.0)
    if strength <= 0.0:
        sx = sy = Image.new("L", hgt.size, 128)
    else:
        sx = hgt.filter(ImageFilter.Kernel((3, 3), [-1, 0, 1, -2, 0, 2, -1, 0, 1], scale=k, offset=128))
        sy = hgt.filter(ImageFilter.Kernel((3, 3), [1, 2, 1, 0, 0, 0, -1, -2, -1], scale=k, offset=128))
    box = (p * s, p * s, p * s + size[0], p * s + size[1])
    sx, sy = sx.crop(box), sy.crop(box)
    flat = alpha.resize(size, Image.BILINEAR).point(lambda a: 255 if a < 128 else 0)
    sx.paste(128, mask=flat)
    sy.paste(128, mask=flat)
    if ov.get("normal_map") and pack_dir is not None:     # tangent-space normal map (OpenGL)
        nm = _page_channel(pack_dir / ov["normal_map"], rect, size, "RGB")
        r, g, bch = nm.split()
        sc = 127.0 / SLOPE_RANGE
        # slope = -n.x / n.z along u, +n.y / n.z along v (v runs down the page, green up)
        sx = ImageMath.lambda_eval(lambda a: a["convert"](a["min"](a["max"](128.0 - sc * (a["r"] * 2.0 - 255.0) / a["max"](a["b"] * 2.0 - 255.0, 25.0), 0.0), 255.0), "L"),
                                   r=r.convert("F"), b=bch.convert("F"))
        sy = ImageMath.lambda_eval(lambda a: a["convert"](a["min"](a["max"](128.0 + sc * (a["g"] * 2.0 - 255.0) / a["max"](a["b"] * 2.0 - 255.0, 25.0), 0.0), 255.0), "L"),
                                   g=g.convert("F"), b=bch.convert("F"))
    # Roughness / metalness from colour (absolute hue and saturation; brightness relative to the
    # whole model, since the games keep their textures dark and brighten them with lighting).
    up = crop.convert("RGB").resize(size, Image.BICUBIC)
    hh, ss, vv = up.convert("HSV").split()
    vrel = vv.point(_lut(lambda v: min(1.0, v / max(model_v, 1e-3))))
    skin = ImageChops.multiply(hh.point(_lut(lambda x: _ramp(0.0, 0.03)(x) * (1.0 - _ramp(0.11, 0.14)(x)))),
                               ss.point(_lut(lambda x: _ramp(0.18, 0.28)(x) * (1.0 - _ramp(0.6, 0.75)(x)))))
    skin = ImageChops.multiply(skin, vrel.point(_lut(_ramp(0.25, 0.45)))).filter(ImageFilter.GaussianBlur(1.0 * s))
    # Metal: only near-white, colourless texels, and weakly (grey hair and white cloth look the
    # same to this; overrides set real values).
    metal = ImageChops.multiply(ss.point(_lut(lambda x: 1.0 - _ramp(0.04, 0.12)(x))), vrel.point(_lut(_ramp(0.8, 0.95))))
    metal = metal.filter(ImageFilter.GaussianBlur(0.5 * s)).point(_lut(lambda x: 0.6 * x))
    rough = ImageMath.lambda_eval(lambda a: a["convert"](a["min"](a["max"](0.85 * 255 - 0.3 * a["k"] - 0.55 * a["m"], 0), 255), "L"),
                                  k=skin.convert("F"), m=metal.convert("F"))
    if "roughness" in ov:
        rough = Image.new("L", size, int(round(255 * float(ov["roughness"]))))
    if "metallic" in ov:
        metal = Image.new("L", size, int(round(255 * float(ov["metallic"]))))
    if ov.get("roughness_map") and pack_dir is not None:
        rough = _page_channel(pack_dir / ov["roughness_map"], rect, size, "RGB").getchannel("R")
    if ov.get("metallic_map") and pack_dir is not None:
        metal = _page_channel(pack_dir / ov["metallic_map"], rect, size, "RGB").getchannel("R")
    return Image.merge("RGBA", (sx, sy, rough, metal)), s


def overrides_for(ovr: dict, game: str, target: str, name: str) -> dict:
    o = dict(ovr.get("*", {}))
    model = ovr.get(game, {}).get(target, {})
    o.update(model.get("*", {}))
    o.update(model.get(name, {}))
    return o


def model_maps(glb: Path, ovr: dict, game: str, target: str, pack_dir: Path | None = None) -> list[dict]:
    mats = glb_materials(glb)
    vs = []
    for e in mats.values():
        if not _blank(e["image"]):
            x0, y0, x1, y1 = e["rect"]
            c = e["image"].crop((x0, y0, x1 + 1, y1 + 1))
            hist = c.convert("HSV").getchannel("V").histogram(mask=c.getchannel("A"))
            n, acc = sum(hist), 0
            for i in range(255, -1, -1):       # the model's 98th percentile brightness
                acc += hist[i]
                if n and acc >= 0.02 * n:
                    vs.append(i / 255.0)
                    break
    model_v = max(vs) if vs else 1.0
    out = []
    for name, e in sorted(mats.items()):
        ov = overrides_for(ovr, game, target, name)
        if ov.get("skip") or _blank(e["image"]):
            continue
        x0, y0, x1, y1 = e["rect"]
        x0, y0 = max(0, x0 - MARGIN), max(0, y0 - MARGIN)
        x1, y1 = min(255, x1 + MARGIN), min(255, y1 + MARGIN)
        rect = (x0, y0, x1 - x0 + 1, y1 - y0 + 1)
        img, s = material_map(e["image"], rect, model_v, ov, pack_dir)
        out.append({"name": name, "tsb": e["tsb"], "cba": e["cba"], "rect": rect, "scale": s, "image": img})
    return out


def write_slmat(path: Path, maps: list[dict]) -> int:
    buf = bytearray(b"SLMT" + struct.pack("<II", 1, len(maps)))
    for m in maps:
        png = io.BytesIO()
        m["image"].save(png, "PNG", optimize=False, compress_level=6)
        data = png.getvalue()
        buf += struct.pack("<HH4H4fI", m["tsb"], m["cba"], *m["rect"], 1.0, 1.0, 1.0, 0.0, len(data))
        buf += data
    path.write_bytes(bytes(buf))
    return len(buf)


def load_overrides(pack_dir: Path) -> dict:
    f = pack_dir / "materials.json"
    if not f.is_file():
        return {}
    o = json.loads(f.read_text(encoding="utf-8"))
    if o.get("format") != 1:
        raise SystemExit(f"{f}: format 1 required")
    return o


def build_model(glb: Path, slm: Path, game: str, target: str, pack_dir: Path, ovr: dict) -> dict:
    """Write <slm>.slmat beside a built SLM (nothing when the model has no usable textures)."""
    dst = slm.with_suffix(".slmat")
    maps = model_maps(glb, ovr, game, target, pack_dir)
    if not maps:
        if dst.is_file():
            dst.unlink()
        return {"maps": 0, "bytes": 0}
    return {"maps": len(maps), "bytes": write_slmat(dst, maps)}


def build(pid: str, only: str | None = None) -> dict:
    import packs
    m = packs.read(pid)
    d = packs.PACKS / pid
    ovr = load_overrides(d)
    res = {"pack": pid, "models": 0, "maps": 0, "bytes": 0, "failed": {}}
    for game, models in packs.games(m).items():
        if only and game != only:
            continue
        for e in models:
            slm = d / game / packs.slm_name(game, e["target"])
            if not slm.is_file():
                continue
            try:
                st = build_model(d / e["file"], slm, game, e["target"], d, ovr)
            except Exception as ex:  # noqa: BLE001
                res["failed"][f"{game}:{e['target']}"] = str(ex)
                continue
            res["models"] += st["maps"] > 0
            res["maps"] += st["maps"]
            res["bytes"] += st["bytes"]
    return res


def preview(glb: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for m in model_maps(glb, {}, "", ""):
        r, g, b, a = m["image"].split()
        Image.merge("RGB", (r, g, Image.new("L", r.size, 255))).save(out / f"{m['name']}_slope.png")
        b.save(out / f"{m['name']}_rough.png")
        a.save(out / f"{m['name']}_metal.png")
        print(m["name"], m["rect"], m["scale"], m["image"].size)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "build":
        print(json.dumps(build(a[1], a[2] if len(a) > 2 else None), indent=1))
    elif len(a) == 3 and a[0] == "preview":
        preview(Path(a[1]), Path(a[2]))
    else:
        print(__doc__)
