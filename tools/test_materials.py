#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Unit tests for the R6e material generator (tools/assets/materials.py), on synthetic pages."""
from __future__ import annotations

import io
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent / "assets"))
import materials as M  # noqa: E402


def page(fn) -> Image.Image:
    im = Image.new("RGBA", (256, 256))
    im.putdata([fn(x, y) for y in range(256) for x in range(256)])
    return im


def px(im, x, y):
    return im.getpixel((x, y))


class MaterialMapTest(unittest.TestCase):
    rect = (16, 16, 32, 32)

    def test_flat_texture_is_flat(self):
        m, s = M.material_map(page(lambda x, y: (90, 90, 90, 255)), self.rect, 1.0, {})
        self.assertEqual(s, 4)
        self.assertEqual(m.size, (128, 128))
        r, g, b, a = px(m, 64, 64)
        self.assertEqual((r, g), (128, 128))
        self.assertGreater(b, 180)                    # grey cloth: rough
        self.assertEqual(a, 0)                        # not metal

    def test_slope_follows_brightness(self):
        ramp_x = page(lambda x, y: (x, x, x, 255))
        ramp_y = page(lambda x, y: (y, y, y, 255))
        mx, _ = M.material_map(ramp_x, self.rect, 1.0, {})
        my, _ = M.material_map(ramp_y, self.rect, 1.0, {})
        self.assertGreater(px(mx, 64, 64)[0], 129)    # rising along u (a gentle ramp: a gentle slope)
        self.assertLess(abs(px(mx, 64, 64)[1] - 128), 3)
        self.assertGreater(px(my, 64, 64)[1], 129)    # rising along v (down the page)
        self.assertLess(abs(px(my, 64, 64)[0] - 128), 3)
        weak, _ = M.material_map(ramp_x, self.rect, 1.0, {"normal": 0.5})
        self.assertLess(px(weak, 64, 64)[0], px(mx, 64, 64)[0])
        flat, _ = M.material_map(ramp_x, self.rect, 1.0, {"normal": 0})
        self.assertEqual(px(flat, 64, 64)[:2], (128, 128))

    def test_transparent_texels_are_flat(self):
        holes = page(lambda x, y: (200, 200, 200, 255) if (x // 4 + y // 4) % 2 else (0, 0, 0, 0))
        m, _ = M.material_map(holes, self.rect, 1.0, {})
        self.assertEqual(px(m, 2 * 4 + 1, 2 * 4 + 1)[:2], (128, 128))   # inside a transparent cell

    def test_metal_and_skin(self):
        steel, _ = M.material_map(page(lambda x, y: (240, 240, 240, 255)), self.rect, 1.0, {})
        skin, _ = M.material_map(page(lambda x, y: (220, 160, 120, 255)), self.rect, 1.0, {})
        cloth, _ = M.material_map(page(lambda x, y: (60, 70, 50, 255)), self.rect, 1.0, {})
        self.assertGreater(px(steel, 64, 64)[3], 100)
        self.assertLess(px(steel, 64, 64)[2], px(cloth, 64, 64)[2])
        self.assertLess(px(skin, 64, 64)[2], px(cloth, 64, 64)[2])
        self.assertEqual(px(skin, 64, 64)[3], 0)
        # brightness counts relative to the whole model: the same grey is not metal next to brighter textures
        dim, _ = M.material_map(page(lambda x, y: (240, 240, 240, 255)), self.rect, 4.0, {})
        self.assertEqual(px(dim, 64, 64)[3], 0)

    def test_overrides(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            flat_n = Image.new("RGB", (64, 64), (128, 128, 255))
            tilt = Image.new("RGB", (64, 64), (180, 128, 230))     # leaning towards +x
            flat_n.save(tmp / "flat.png"); tilt.save(tmp / "tilt.png")
            Image.new("RGB", (16, 16), (51, 0, 0)).save(tmp / "rough.png")
            base = page(lambda x, y: (x, x, x, 255))
            m, _ = M.material_map(base, self.rect, 1.0, {"normal_map": "flat.png"}, tmp)
            self.assertLess(abs(px(m, 64, 64)[0] - 128), 2)
            self.assertLess(abs(px(m, 64, 64)[1] - 128), 2)
            m, _ = M.material_map(base, self.rect, 1.0, {"normal_map": "tilt.png", "roughness_map": "rough.png",
                                                         "metallic": 0.5}, tmp)
            self.assertLess(px(m, 64, 64)[0], 110)                  # normal towards +u = surface falling along u
            self.assertEqual(px(m, 64, 64)[2], 51)
            self.assertEqual(px(m, 64, 64)[3], 128)
            m, _ = M.material_map(base, self.rect, 1.0, {"roughness": 0.2})
            self.assertEqual(px(m, 10, 10)[2], 51)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_override_lookup(self):
        ovr = {"*": {"normal": 2.0, "roughness": 0.9},
               "tenchu2": {"GAME/ACTOR/RIKIMARU.MDL": {"*": {"roughness": 0.5}, "tex_0015_75D8": {"metallic": 1.0}}}}
        o = M.overrides_for(ovr, "tenchu2", "GAME/ACTOR/RIKIMARU.MDL", "tex_0015_75D8")
        self.assertEqual(o, {"normal": 2.0, "roughness": 0.5, "metallic": 1.0})
        self.assertEqual(M.overrides_for(ovr, "tenchu1", "HUMAN/RIKIMARU.MAD", "tex_0000_0000"),
                         {"normal": 2.0, "roughness": 0.9})

    def test_slmat_layout(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            img = Image.new("RGBA", (8, 12), (128, 128, 200, 10))
            n = M.write_slmat(tmp / "x.slmat", [{"tsb": 0x15, "cba": 0x7618, "rect": (1, 2, 2, 3), "image": img}])
            b = (tmp / "x.slmat").read_bytes()
            self.assertEqual(len(b), n)
            self.assertEqual(b[:4], b"SLMT")
            self.assertEqual(struct.unpack_from("<II", b, 4), (1, 1))
            tsb, cba, x0, y0, w, h = struct.unpack_from("<6H", b, 12)
            self.assertEqual((tsb, cba, x0, y0, w, h), (0x15, 0x7618, 1, 2, 2, 3))
            self.assertEqual(struct.unpack_from("<4f", b, 24), (1.0, 1.0, 1.0, 0.0))
            ln = struct.unpack_from("<I", b, 40)[0]
            self.assertEqual(44 + ln, len(b))
            back = Image.open(io.BytesIO(b[44:]))
            self.assertEqual((back.mode, back.size, back.getpixel((3, 3))), ("RGBA", (8, 12), (128, 128, 200, 10)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
