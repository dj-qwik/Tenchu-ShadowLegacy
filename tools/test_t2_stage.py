#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Unit tests for tools/assets/t2_stage.py on synthetic data (no disc or game files needed).

  python tools/test_t2_stage.py
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "assets"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import t1_formats as F  # noqa: E402
import t2_stage as T  # noqa: E402


class Stage(unittest.TestCase):
    def test_cell_index_order_matches_the_game(self):
        # Training Course grid; the game's own table puts the object at (-47750, -4000, -12750)
        # in cell 40 (RAM, 2026-12-02).
        msd = T.read_msd(struct.pack("<6h", -64, 16, -80, 9, 3, 9) + b"\0" * 4 * 243)
        x, y, z = -47750, -4000, -12750
        ix, iy, iz = (x // 1000 + 64) >> 4, (16 - y // 1000) >> 4, (z // 1000 + 80) >> 4
        idx = (ix * 9 + iz) * 3 + iy
        self.assertEqual(idx, 40)
        cx, cy, cz = T.cell_centre(msd, idx)
        self.assertTrue(abs(x - cx) <= 8000 and abs(y - cy) <= 8000 and abs(z - cz) <= 8000)

    def test_read_osd(self):
        recs = [struct.pack("<4H4x", 1, 1, 0, 2),
                struct.pack("<6h", 0, -500, 0, -500, 500, 500), struct.pack("<6h", 0, 0, 0, -1, 0, 0),
                struct.pack("<3hBBhH", -4775, -400, -1275, 64, 0, 1, 1),
                struct.pack("<3hBBhH", 6300, 200, -2600, 0, 0, 3, 0x0501)]
        osd = T.read_osd(b"".join(recs))
        self.assertEqual(len(osd["models"]), 2)
        self.assertEqual(osd["placed"][0]["pos"], (-47750, -4000, -12750))
        self.assertEqual(osd["placed"][0]["rot"], 1024)
        self.assertEqual(osd["placed"][0]["model"], 1)
        self.assertEqual(osd["interactive"][0]["model"], 1)       # type < 4: low byte only

    def test_rot_y_matches_the_game_matrix(self):
        m = T.rot_y(413)                                          # game: 3301, 0, 2425 / -2425, 0, 3301
        self.assertEqual(round(m[0][0] * 4096), 3301)
        self.assertEqual(round(m[0][2] * 4096), 2425)
        self.assertEqual(round(m[2][0] * 4096), -2425)

    def test_arc_entries(self):
        a, b = b"AAAA", b"BBBBBBBB"
        arc = struct.pack("<3I", 2, 8, 12) + a + b
        self.assertEqual(T.arc_entries(arc), [a, b])

    def test_tim_clut_last(self):
        # A 4-bit TIM whose 1-line image sits on top of its own CLUT row.
        clut = struct.pack("<IHHHH", 12 + 32, 0, 10, 16, 1) + struct.pack("<16H", *range(1, 17))
        img = struct.pack("<IHHHH", 12 + 4, 0, 10, 2, 1) + b"\0" * 4
        tim = struct.pack("<II", 0x10, 8) + clut + img
        v1, v2 = bytearray(1024 * 512 * 2), bytearray(1024 * 512 * 2)
        F.tim_blit(v1, tim)
        F.tim_blit(v2, tim, clut_last=True)
        row = 10 * 2048
        self.assertEqual(struct.unpack_from("<H", v1, row)[0], 0)      # image wrote over the CLUT
        self.assertEqual(struct.unpack_from("<H", v2, row)[0], 1)      # CLUT kept


class Collision(unittest.TestCase):
    def mcd(self, boxes):
        import t2_collision  # noqa: F401
        head = struct.pack("<I6h", 0, 0, 0, 1, 1, 1600, 1)
        cell = struct.pack("<6hI", -100, 1000, len(boxes), 0, 0, 0, 32)
        body = b"".join(struct.pack("<6h2H", *b) for b in boxes)
        return head + cell + body

    def test_flat_slope_and_mask(self):
        import t2_collision as C
        m = C.read_mcd(self.mcd([
            (300, 0, 0, 0, 800, 800, 0x0000, 0xFFFF),          # flat at 300 over 0..800
            (500, 200, 800, 0, 1600, 800, 0x8000, 0xFFFF),     # slope along x: 500 -> 700
            (100, 0, 0, 800, 800, 1600, 0x4000, 0x0001),       # only sub-square (0, 0) on
        ]))
        self.assertEqual(C.floor(m, 4000, 0, 4000), 3000)                 # flat, x10 back to world
        self.assertEqual(C.floor(m, 12000, 0, 4000), 6000)                # half way up the slope
        self.assertEqual(C.floor(m, 500, 0, 8500), 1000)                  # mask bit 0 set
        self.assertIsNone(C.floor(m, 7000, 0, 15000))                     # mask bit clear
        self.assertIsNone(C.floor(m, 4000, 3500, 4000))                   # below the only floor


if __name__ == "__main__":
    unittest.main()
