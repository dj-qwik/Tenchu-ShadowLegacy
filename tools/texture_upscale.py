#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Upscale a game's dumped textures into its HD texture pack (Phase 6 R4).

  python tools/texture_upscale.py <tenchu1|tenchu2> [--model realesrgan-x4plus] [--force]
                                  [--keep 0.7] [--only NAME_SUBSTRING] [--limit N]

Reads   local/texture-packs/<serial>/dumps/**.png   (the player's own dumps; retail-derived, local)
Writes  local/texture-packs/<serial>/replacements/  (same relative names, 4x size)

Each texture goes through the local Real-ESRGAN ncnn tool (local/tools/realesrgan, downloaded
by the maintainer; BSD-3-Clause) on the NVIDIA GPU when there is one, with three steps around it
so PS1 textures survive the AI upscale:
  * wrap: the texture is tiled 3x3 and only the centre is kept, so repeating floor/wall tiles stay
    seamless at their edges;
  * bleed: fully transparent pixels get the colour of their nearest opaque neighbours first, so
    cut-out edges do not pick up dark halos from the (black) transparent area;
  * alpha: transparency is scaled separately (bilinear, then cut at 50%), keeping the PS1's
    on/off transparency crisp. Fully opaque textures stay fully opaque.
Existing replacements are kept unless --force. Textures the game writes piece by piece (the same
upload collected with different sub-rectangles, e.g. Tenchu 2's letter-by-letter text) are
skipped and their old replacements moved to replacements-dynamic/: an HD copy of one stage goes
stale when the game writes the next (garbled text). Nothing here is ever committed (local/ is ignored).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shadow  # noqa: E402

SCALE = 4
GRAIN_RADIUS = SCALE  # grain is measured at the size of one original texel
DETAIL_KEEP = 0.7   # fine detail kept vs a bicubic upscale before grain is restored (see restore_detail)
MODELS = ("realesrgan-x4plus", "realesrgan-x4plus-anime")


def pick_gpu(exe: Path) -> str | None:
    """Vulkan device index of an NVIDIA/AMD discrete GPU (the tool defaults to device 0, which is
    the integrated GPU on hybrid laptops); None = let the tool choose."""
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "p.png", Path(td) / "q.png"
        Image.new("RGB", (4, 4)).save(src)
        r = subprocess.run([str(exe), "-i", str(src), "-o", str(dst), "-n", MODELS[0], "-m",
                            str(exe.parent / "models"), "-v"], capture_output=True, text=True,
                           errors="replace", timeout=120)
    for line in (r.stderr or "").splitlines():
        if line.startswith("[") and "Direct3D12" not in line and ("NVIDIA" in line or "AMD" in line or "Radeon" in line):
            return line[1:].split(" ", 1)[0]
    return None


def bleed(im: Image.Image, steps: int = 6) -> Image.Image:
    """RGB of fully transparent pixels from their opaque neighbours (repeated 3x3 spreads)."""
    a = im.getchannel("A").point(lambda v: 255 if v > 0 else 0)
    if a.getextrema()[0] == 255:
        return im.convert("RGB")
    rgb = Image.composite(im.convert("RGB"), Image.new("RGB", im.size), a)
    known = a
    for _ in range(steps):
        # average of known neighbours = blur(rgb*known) / blur(known)
        num = [ImageChops.multiply(c, known).filter(ImageFilter.BoxBlur(1)) for c in rgb.split()]
        den = known.filter(ImageFilter.BoxBlur(1))
        dv = den.tobytes()
        spread = Image.merge("RGB", [Image.frombytes("L", n.size, bytes(
            min(255, (x * 255) // max(y, 1)) for x, y in zip(n.tobytes(), dv))) for n in num])
        newly = ImageChops.subtract(den.point(lambda v: 255 if v > 0 else 0), known)
        rgb = Image.composite(spread, rgb, newly)
        known = ImageChops.lighter(known, newly)
        if known.getextrema()[0] == 255:
            break
    return rgb


def tile3(im: Image.Image) -> Image.Image:
    w, h = im.size
    big = Image.new(im.mode, (w * 3, h * 3))
    for y in range(3):
        for x in range(3):
            big.paste(im, (x * w, y * h))
    return big


def _hf(im: Image.Image) -> float:
    y = im.convert("L")
    return ImageStat.Stat(ImageChops.difference(y, y.filter(ImageFilter.GaussianBlur(GRAIN_RADIUS)))).mean[0]


def restore_detail(ai: Image.Image, src_rgb: Image.Image, keep: float = DETAIL_KEEP) -> tuple[Image.Image, float]:
    """Real-ESRGAN denoises: on low-contrast noisy textures (dirt, gravel) it can wipe out the
    grain that is the texture. When the result keeps less than `keep` of the fine detail of a
    plain bicubic upscale, add that much of the bicubic image's fine detail back. Returns the
    image and the gain used (0 = untouched)."""
    bic = tile3(src_rgb).resize((src_rgb.width * 3 * SCALE, src_rgb.height * 3 * SCALE), Image.BICUBIC).crop(
        (src_rgb.width * SCALE, src_rgb.height * SCALE, 2 * src_rgb.width * SCALE, 2 * src_rgb.height * SCALE))
    ref, got = _hf(bic), _hf(ai)
    if ref < 0.5 or got >= keep * ref:
        return ai, 0.0
    hp0 = ImageChops.subtract(bic, bic.filter(ImageFilter.GaussianBlur(GRAIN_RADIUS)), scale=1.0, offset=128)

    def mix(g: float) -> Image.Image:
        hp = hp0.point(lambda v: max(0, min(255, round(128 + (v - 128) * g))))
        return ImageChops.add(ai, hp, scale=1.0, offset=-128)

    # The added grain partly overlaps what the AI kept, so search the gain (capped at 1.5).
    lo, hi = 0.0, 1.5
    if _hf(mix(hi)) < keep * ref:
        return mix(hi), hi
    for _ in range(8):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _hf(mix(mid)) < keep * ref else (lo, mid)
    return mix(hi), hi


def upscale_alpha(a: Image.Image) -> Image.Image:
    lo, _ = a.getextrema()
    w, h = a.size
    if lo == 255:
        return Image.new("L", (w * SCALE, h * SCALE), 255)
    big = tile3(a).resize((w * 3 * SCALE, h * 3 * SCALE), Image.BILINEAR)
    big = big.crop((w * SCALE, h * SCALE, 2 * w * SCALE, 2 * h * SCALE))
    return big.point(lambda v: 255 if v >= 128 else 0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game", choices=shadow.GAMES)
    ap.add_argument("--model", choices=MODELS, default=MODELS[0])
    ap.add_argument("--force", action="store_true", help="redo textures that already have a replacement")
    ap.add_argument("--only", default="", help="only dumps whose name contains this text")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", type=Path, help="write here instead of the pack's replacements (comparisons)")
    ap.add_argument("--keep", type=float, default=DETAIL_KEEP,
                    help=f"least share of the original grain to keep, 0..1 (default {DETAIL_KEEP}; higher = grainier)")
    a = ap.parse_args()
    exe = shadow.REALESRGAN
    if not exe.is_file():
        print(f"Real-ESRGAN not found at {exe} (see docs/phase6/HD_TEXTURES.md)")
        return 2
    pack = shadow.texture_pack_dir(a.game)
    dumps, repl = pack / "dumps", a.out or (pack / "replacements")
    dyn = shadow.dynamic_textures(dumps)     # written piece by piece: an HD copy would go stale
    if not a.out:
        moved = shadow.prune_dynamic_textures(a.game)
        if moved:
            print(f"{moved} replacements of dynamic textures moved to replacements-dynamic/")
    todo = [p for p in sorted(dumps.rglob("*.png")) if a.only in p.name and p.relative_to(dumps) not in dyn
            and (a.force or not (repl / p.relative_to(dumps)).is_file())]
    if a.limit:
        todo = todo[: a.limit]
    if not todo:
        print("nothing to do"); return 0
    gpu = pick_gpu(exe)
    t0 = time.time()
    with tempfile.TemporaryDirectory() as td:
        tin, tout = Path(td) / "in", Path(td) / "out"
        tin.mkdir(); tout.mkdir()
        for i, p in enumerate(todo):
            im = Image.open(p).convert("RGBA")
            tile3(bleed(im)).save(tin / f"{i:05d}.png")
        cmd = [str(exe), "-i", str(tin), "-o", str(tout), "-n", a.model, "-s", str(SCALE),
               "-m", str(exe.parent / "models"), "-f", "png"]
        if gpu is not None:
            cmd += ["-g", gpu]
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if r.returncode != 0:
            print("upscaler failed:", (r.stderr or "")[-600:]); return 1
        done = restored = 0
        for i, p in enumerate(todo):
            res = tout / f"{i:05d}.png"
            if not res.is_file():
                print("missing output for", p.name); continue
            im = Image.open(p).convert("RGBA")
            w, h = im.size
            big = Image.open(res).convert("RGB").crop((w * SCALE, h * SCALE, 2 * w * SCALE, 2 * h * SCALE))
            big, g = restore_detail(big, bleed(im), a.keep)
            restored += g > 0
            big.putalpha(upscale_alpha(im.getchannel("A")))
            dst = repl / p.relative_to(dumps)
            dst.parent.mkdir(parents=True, exist_ok=True)
            big.save(dst)
            done += 1
    print(f"{done} textures upscaled x{SCALE} with {a.model} (gpu {gpu if gpu is not None else 'auto'}) "
          f"in {time.time() - t0:.1f} s, grain restored on {restored} -> {repl}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
