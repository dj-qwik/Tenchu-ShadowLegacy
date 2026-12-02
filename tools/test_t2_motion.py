#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Unit tests for tools/assets/t2_motion.py on synthetic data (no disc or game files needed).

  python tools/test_t2_motion.py
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "assets"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import t2_motion as M  # noqa: E402

# A cubic Hermite basis at t = k/32 (x4096): stands in for the game's table, which is read
# from the disc in real use. Exact values only matter for frame-exact checks against the game.
M._hermite = [(round((2 * t**3 - 3 * t**2 + 1) * 4096), round((-2 * t**3 + 3 * t**2) * 4096),
               round((t**3 - 2 * t**2 + t) * 4096), round((t**3 - t**2) * 4096))
              for t in (k / 32 for k in range(33))]


def mot_bytes(clips) -> bytes:
    """A .MOT with the given clips: (id, last, blend, root keys, [track keys])."""
    head = 4 * (len(clips) + 1)
    body, offs = b"", []
    for cid, last, blend, root, tracks in clips:
        off = head + len(body)
        n = len(tracks)
        hdr = 12 + 4 * (n + 1)
        keys, ptrs = b"", []
        for ks in [root] + tracks:
            ptrs.append(off + hdr + len(keys))
            keys += b"".join(struct.pack("<4h", *k) for k in ks)
        body += struct.pack("<4hI", cid, last, n, blend, 0) + struct.pack("<%dI" % (n + 1), *ptrs) + keys
        offs.append(off)
    return struct.pack("<%dI" % (len(clips) + 1), *offs, 0) + body


class Motion(unittest.TestCase):
    def test_tdiv_truncates_like_mips(self):
        self.assertEqual(M.tdiv(-7, 2), -3)
        self.assertEqual(M.tdiv(7, -2), -3)
        self.assertEqual(M.tdiv(7, 2), 3)

    def test_keys_are_hit_exactly(self):
        ks = [(0, 100, -50, 0), (400, -200, 50, 10), (800, 0, 0, 30)]
        for x, y, z, f in ks:
            self.assertEqual(M.evaluate(ks, 30, f), [x, y, z])
        self.assertIsNone(M.evaluate(ks, 30, 31))          # past the end: the game writes nothing

    def test_between_keys_stays_between_on_a_straight_line(self):
        ks = [(0, 0, 0, 0), (320, 0, 0, 10), (640, 0, 0, 20)]
        vals = [M.evaluate(ks, 20, f)[0] for f in range(21)]
        self.assertEqual(vals, sorted(vals))
        self.assertEqual(vals[5], 160)

    def test_wrap_angle(self):
        self.assertEqual(M.wrap_angle(3000), -1096)
        self.assertEqual(M.wrap_angle(-3000), 1096)
        self.assertEqual(M.wrap_angle(2048), 2048)
        self.assertEqual(M.wrap_angle(-100), -100)

    def test_blend_lands_on_first_key(self):
        clip = {"blend": 4, "root": [(0, 2048, 0, 0)], "tracks": [[(1000, -400, 8, 0)], [(0, 0, 0, 0)]]}
        out = M.blend_frames([[0, 0, 0], [100, -100, 3000]], clip, [0, -100, 0], -1000)
        self.assertEqual(len(out), 4)
        self.assertEqual(out[0]["rot"][0], [250, -100, 2])              # (key0 - pose) / 4
        self.assertEqual(out[-1]["rot"], [[1000, -400, 8], [0, 0, 0]])  # last tick = key0
        self.assertEqual(out[-1]["root_t"], [0, -500, 0])               # y = key * hip >> 12
        self.assertEqual(out[0]["rot"][1][2], -1096 + (0 + 1096) // 4)  # wrapped before blending

    def test_read_mot_round_trip(self):
        root = [(0, 4096, 0, 0), (0, 4096, 0, 8)]
        t1 = [(10, 20, 30, 0), (40, 50, 60, 8)]
        t2 = [(-1, -2, -3, 0), (4, 5, 6, 4), (7, 8, 9, 8)]
        clips = M.read_mot(mot_bytes([(61, 8, 5, root, [t1, t2]), (3, 8, 0, root, [t2, t1])]))
        self.assertEqual([c["id"] for c in clips], [61, 3])
        self.assertEqual(clips[0]["blend"], 5)
        self.assertEqual(clips[0]["tracks"], [t1, t2])
        self.assertEqual(clips[1]["root"], root)
        frames = M.clip_frames(clips[0])
        self.assertEqual(len(frames), 9)
        self.assertEqual(frames[8]["rot"], [[40, 50, 60], [7, 8, 9]])

    def test_cab_offsets_count_from_byte_4(self):
        payload = b"ABCDEFGH"
        cab = struct.pack("<I3I", 1, 12, 0x593A6987, 0x11E7A18C) + b"\0" * 0 + payload
        e = M.cab_entries(cab)[0]
        self.assertEqual(cab[e["offset"]:e["offset"] + e["size"]], payload)


if __name__ == "__main__":
    unittest.main()
