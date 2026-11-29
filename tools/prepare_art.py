#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Prepare launcher artwork into launcher/art/ and write launcher/art/manifest.json.

  python tools/prepare_art.py \
      --home <img> [--home <img> ...] [--rotate] \
      --page settings=<img> --page saves=<img> --page diagnostics=<img> --page about=<img> \
      --page game:tenchu1=<img> --page game:tenchu2=<img> \
      --card tenchu1=<img>[@focus_x] --card tenchu2=<img>[@focus_x] \
      --logo <img> --studio <img>

Scenes -> 1920x1080 JPEG (cover crop).   Cards -> 1280x824 JPEG (cover crop, optional focus).
--logo: calligraphy on a light/checkerboard background -> transparent PNG (ink un-blended, trimmed).
--studio: logo on black -> transparent PNG (alpha from brightness, trimmed).
Requires Pillow (MSYS2: pacman -S mingw-w64-x86_64-python-pillow).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "launcher" / "art"


def cover(img: Image.Image, w: int, h: int, fx: float = 0.5, fy: float = 0.5) -> Image.Image:
    img = img.convert("RGB")
    sc = max(w / img.width, h / img.height)
    r = img.resize((max(w, round(img.width * sc)), max(h, round(img.height * sc))), Image.LANCZOS)
    x = round((r.width - w) * fx)
    y = round((r.height - h) * fy)
    return r.crop((x, y, x + w, y + h))


def save_jpg(img: Image.Image, name: str) -> str:
    img.save(OUT / name, "JPEG", quality=90, optimize=True, progressive=True)
    return name


def key_light_background(img: Image.Image, bg=(236, 236, 236), ink=None) -> Image.Image:
    """Ink on light paper/checkerboard -> RGBA. Alpha from how far a pixel is from the paper.
    ink=(r,g,b) recolours the neutral (black) strokes, keeping red accents, for dark backdrops."""
    src = img.convert("RGB")
    px = src.load()
    out = Image.new("RGBA", src.size)
    po = out.load()
    for y in range(src.height):
        for x in range(src.width):
            r, g, b = px[x, y]
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
            red = max(0.0, (r - max(g, b)) / 255.0)
            a = max(min(1.0, (1.0 - lum - 0.10) * 1.7), min(1.0, red * 2.2))
            a = max(0.0, min(1.0, a))
            if a < 0.04:
                po[x, y] = (0, 0, 0, 0)
                continue
            # un-blend from the paper colour so edges carry no light fringe
            cr = [int(max(0, min(255, (c - (1 - a) * k) / a))) for c, k in zip((r, g, b), bg)]
            if ink is not None:
                sat = (max(cr) - min(cr)) / 255.0  # 0 = neutral black/grey stroke, high = red ink
                t = max(0.0, min(1.0, (sat - 0.18) / 0.25))
                # neutral strokes -> ink colour (keeping a little texture from the original darkness)
                shade = 0.82 + 0.18 * (sum(cr) / 765.0)
                neutral = [int(v * shade) for v in ink]
                cr = [int(n * (1 - t) + c * t) for n, c in zip(neutral, cr)]
            po[x, y] = (cr[0], cr[1], cr[2], int(a * 255))
    return out


def key_black_background(img: Image.Image) -> Image.Image:
    src = img.convert("RGB")
    px = src.load()
    out = Image.new("RGBA", src.size)
    po = out.load()
    for y in range(src.height):
        for x in range(src.width):
            r, g, b = px[x, y]
            m = max(r, g, b) / 255.0
            a = max(0.0, min(1.0, (m - 0.04) * 1.35))
            if a < 0.03:
                po[x, y] = (0, 0, 0, 0)
                continue
            po[x, y] = (int(min(255, r / a)), int(min(255, g / a)), int(min(255, b / a)), int(a * 255))
    return out


def trim(img: Image.Image, max_w: int) -> Image.Image:
    bbox = img.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox:
        pad = 8
        img = img.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                        min(img.width, bbox[2] + pad), min(img.height, bbox[3] + pad)))
    if img.width > max_w:
        img = img.resize((max_w, round(img.height * max_w / img.width)), Image.LANCZOS)
    return img


def split_focus(spec: str) -> tuple[str, float]:
    if "@" in spec:
        p, f = spec.rsplit("@", 1)
        return p, float(f)
    return spec, 0.5


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", action="append", default=[])
    ap.add_argument("--rotate", action="store_true")
    ap.add_argument("--page", action="append", default=[])
    ap.add_argument("--card", action="append", default=[])
    ap.add_argument("--logo")
    ap.add_argument("--logo-ink", default="244,238,228",
                    help="recolour black calligraphy strokes (r,g,b) or 'none' to keep them black")
    ap.add_argument("--studio")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    man: dict = {"version": 1, "backgrounds": [], "pages": {}, "cards": {}, "focus_x": {}, "rotate": a.rotate}
    for i, h in enumerate(a.home):
        p, f = split_focus(h)
        man["backgrounds"].append(save_jpg(cover(Image.open(p), 1920, 1080, f), f"bg_home_{i + 1}.jpg"))
    for spec in a.page:
        key, val = spec.split("=", 1)
        p, f = split_focus(val)
        man["pages"][key] = save_jpg(cover(Image.open(p), 1920, 1080, f), f"bg_{key.replace(':', '_')}.jpg")
    for spec in a.card:
        key, val = spec.split("=", 1)
        p, f = split_focus(val)
        man["cards"][key] = save_jpg(cover(Image.open(p), 1280, 824, f), f"card_{key}.jpg")
    if a.logo:
        ink = None if a.logo_ink == "none" else tuple(int(v) for v in a.logo_ink.split(","))
        trim(key_light_background(Image.open(a.logo), ink=ink), 1200).save(OUT / "logo_tenchu.png", optimize=True)
        man["logo"] = "logo_tenchu.png"
    if a.studio:
        trim(key_black_background(Image.open(a.studio)), 900).save(OUT / "studio_logo.png", optimize=True)
        man["studio"] = "studio_logo.png"
    old = OUT / "manifest.json"
    if old.is_file():  # keep slots not given this time
        prev = json.loads(old.read_text(encoding="utf-8"))
        for k in ("logo", "studio"):
            man.setdefault(k, prev.get(k))
        for k in ("pages", "cards", "focus_x"):
            man[k] = {**prev.get(k, {}), **man[k]}
        if not man["backgrounds"]:
            man["backgrounds"] = prev.get("backgrounds", [])
    man = {k: v for k, v in man.items() if v not in (None, {}, [])}
    (OUT / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(man, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
