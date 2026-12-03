#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Unit tests for the Tenchu 1 stage readers (tools/assets/t1_stage.py), on synthetic files."""
from __future__ import annotations

import math
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "assets"))
import t1_stage as S  # noqa: E402


class StageReaders(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_placements(self):
        def rec(kind, ref, name, x, y, z, rot):
            return struct.pack("<I12s4i", kind | (ref << 16), name.encode(), x, y, z, rot)
        data = (rec(0, 0, "STAGE", 0, 0, 0, 0) + rec(2, 0, "SAKURA", -20000, 0, -14500, 3818)
                + rec(2, 1, "", -20000, 0, -19000, 205) + rec(2, 0, "TORO", 100, -50, 200, 0)
                + rec(2, 3, "", 1, 2, 3, 1024) + rec(11, 0, "", 0, 0, 0, 0))
        (self.tmp / "STAGE.CON").write_bytes(data)
        names, places, other = S.read_placements(self.tmp / "STAGE.CON")
        self.assertEqual(names, ["SAKURA", "TORO"])
        self.assertEqual([p["type"] for p in places], [0, 0, 1, 1])
        self.assertEqual(places[1]["pos"], (-20000, 0, -19000))
        self.assertEqual(places[3]["rot"], 1024)
        self.assertEqual(other, {0: 1, 11: 1})

    def test_collision(self):
        rows = struct.pack("<hhihhhh", -100, 2, 64, 0, 0, 100, 100)           # plain list at 64
        rows += struct.pack("<hhihhhh", 0, -1, 48, 0, 0, 50, 50)              # subdivided: table at 48
        rows += bytes(16)                                                     # end of rows
        table = struct.pack("<i", 96) + bytes(32)                             # IndexArrayType: list at 96
        assert len(rows) == 48
        nodes = (struct.pack("<hhhhhhHh", -100, 0, 0, 0, 50, 100, 0x2001, -1)
                 + struct.pack("<hhhhhhHh", -120, 20, 50, 0, 100, 100, 0x4004, -1)
                 + struct.pack("<hhhhhhHh", 0, 0, 0, 0, 50, 50, 0x0008, -1))
        (self.tmp / "STAGE.ACM").write_bytes(rows + table[:16] + nodes)
        r, n = S.read_collision(self.tmp / "STAGE.ACM")
        self.assertEqual(len(r), 2)
        self.assertEqual(len(n), 3)
        self.assertEqual(n[1][6] & 0x4004, 0x4004)
        self.assertEqual(S.surface(n[0][6])[0], "ground")
        self.assertEqual(S.surface(n[1][6])[0], "water")
        self.assertEqual(S.surface(n[2][6])[0], "wood")

    def test_camera(self):
        g = S.Glb()
        S.camera_node(g, {"cam": [1000, -2000, 3000], "rot": [4096, 0, 0, 0, 4096, 0, 0, 0, 4096], "h": 300})
        node = g.j["nodes"][-1]
        self.assertEqual(node["translation"], [1.0, 2.0, -3.0])
        # identity view (PS1: looking along +z, y down) = glTF camera looking along -z: no rotation
        self.assertTrue(all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(node["rotation"], [0, 0, 0, 1])))
        self.assertTrue(math.isclose(g.j["cameras"][0]["perspective"]["yfov"], 2 * math.atan(120 / 300)))


if __name__ == "__main__":
    unittest.main()
