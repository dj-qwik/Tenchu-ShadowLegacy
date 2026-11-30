#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Read-only MIPS (R3000A) scanner for PS-X EXEs on the player's disc.

Reads an executable straight from the BIN/CUE in memory (nothing is extracted to disk) and
prints disassembly windows around candidate widescreen cull sites: immediate compares against
screen-edge constants, GTE screen-XY reads, NCLIP, and packed-SXY sign folds.

  python tools/mips_scan.py <cue> <EXE path on disc> [--imm 0x140,0x141,...] [--window 8]
                            [--dis 0x80012345:40]   # plain disassembly of N instructions

Output is facts about the user's own disc for local analysis; keep it under local/ (ignored).
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_inputs import Image, iso_dir, parse_cue  # noqa: E402

R = ["zero", "at", "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7",
     "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "t8", "t9", "k0", "k1", "gp", "sp", "fp", "ra"]
GTE_CMD = {0x01: "RTPS", 0x06: "NCLIP", 0x0C: "OP", 0x10: "DPCS", 0x11: "INTPL", 0x12: "MVMVA",
           0x13: "NCDS", 0x14: "CDP", 0x16: "NCDT", 0x1B: "NCCS", 0x1C: "CC", 0x1E: "NCS",
           0x20: "NCT", 0x28: "SQR", 0x29: "DCPL", 0x2A: "DPCT", 0x2D: "AVSZ3", 0x2E: "AVSZ4",
           0x30: "RTPT", 0x3D: "GPF", 0x3E: "GPL", 0x3F: "NCCT"}


def find_file(img, lba, size, want, prefix=""):
    for name, (ext, sz, is_dir) in iso_dir(img, lba, size).items():
        path = f"{prefix}{name}"
        if is_dir:
            r = find_file(img, ext, sz, want, path + "/")
            if r:
                return r
        elif path.split(";")[0].upper() == want.upper():
            return ext, sz
    return None


def load_exe(cue: Path, name: str):
    files = parse_cue(cue)
    img = Image(cue.parent / files[0]["file"])
    pvd = img.data(16)
    root = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
    hit = find_file(img, *root, name)
    if not hit:
        raise SystemExit(f"{name} not found on disc")
    body = img.read_extent(*hit)
    if body[:8] != b"PS-X EXE":
        raise SystemExit(f"{name} is not a PS-X EXE")
    t_addr, t_size = struct.unpack_from("<II", body, 0x18)
    return t_addr, body[0x800:0x800 + t_size]


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def dis(w, pc):
    op, rs, rt, rd = w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
    sa, fn, imm = (w >> 6) & 31, w & 63, w & 0xFFFF
    si = s16(imm)
    tgt = lambda: f"0x{(pc + 4 + (si << 2)) & 0xFFFFFFFF:08X}"
    if w == 0:
        return "nop"
    if op == 0:
        names = {0x00: "sll", 0x02: "srl", 0x03: "sra"}
        if fn in names:
            return f"{names[fn]} {R[rd]},{R[rt]},{sa}"
        if fn in (0x04, 0x06, 0x07):
            return f"{ {4: 'sllv', 6: 'srlv', 7: 'srav'}[fn]} {R[rd]},{R[rt]},{R[rs]}"
        if fn == 0x08:
            return f"jr {R[rs]}"
        if fn == 0x09:
            return f"jalr {R[rd]},{R[rs]}"
        if fn in (0x10, 0x12):
            return f"{'mfhi' if fn == 0x10 else 'mflo'} {R[rd]}"
        if fn in (0x18, 0x19, 0x1A, 0x1B):
            return f"{ {0x18: 'mult', 0x19: 'multu', 0x1A: 'div', 0x1B: 'divu'}[fn]} {R[rs]},{R[rt]}"
        a = {0x20: "add", 0x21: "addu", 0x22: "sub", 0x23: "subu", 0x24: "and", 0x25: "or",
             0x26: "xor", 0x27: "nor", 0x2A: "slt", 0x2B: "sltu"}
        if fn in a:
            return f"{a[fn]} {R[rd]},{R[rs]},{R[rt]}"
        return f"special.{fn:#x}"
    if op == 1:
        n = {0: "bltz", 1: "bgez", 16: "bltzal", 17: "bgezal"}.get(rt, f"regimm{rt}")
        return f"{n} {R[rs]},{tgt()}"
    if op in (2, 3):
        return f"{'j' if op == 2 else 'jal'} 0x{(pc & 0xF0000000) | ((w & 0x3FFFFFF) << 2):08X}"
    if op in (4, 5):
        return f"{'beq' if op == 4 else 'bne'} {R[rs]},{R[rt]},{tgt()}"
    if op in (6, 7):
        return f"{'blez' if op == 6 else 'bgtz'} {R[rs]},{tgt()}"
    if op in (8, 9, 10, 11):
        n = {8: "addi", 9: "addiu", 10: "slti", 11: "sltiu"}[op]
        return f"{n} {R[rt]},{R[rs]},{si} (0x{imm:X})"
    if op in (12, 13, 14):
        return f"{ {12: 'andi', 13: 'ori', 14: 'xori'}[op]} {R[rt]},{R[rs]},0x{imm:X}"
    if op == 15:
        return f"lui {R[rt]},0x{imm:X}"
    if op == 18:
        if rs & 0x10:
            return f"cop2 {GTE_CMD.get(w & 63, hex(w & 0x1FFFFFF))}"
        n = {0: "mfc2", 2: "cfc2", 4: "mtc2", 6: "ctc2"}.get(rs, f"cop2.{rs}")
        return f"{n} {R[rt]},${rd}"
    if op == 16:
        return f"cop0 {R[rt]},${rd} ({rs})"
    mem = {32: "lb", 33: "lh", 34: "lwl", 35: "lw", 36: "lbu", 37: "lhu", 38: "lwr",
           40: "sb", 41: "sh", 42: "swl", 43: "sw", 46: "swr", 50: "lwc2", 58: "swc2"}
    if op in mem:
        rn = f"${rt}" if op in (50, 58) else R[rt]
        return f"{mem[op]} {rn},{si}({R[rs]})"
    return f"op{op:#x} 0x{w:08X}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue", type=Path)
    ap.add_argument("exe")
    ap.add_argument("--imm", default="0x140,0x141,0x13F,0xA0,0xA1,0x9F,-0xA0,-0xA1")
    ap.add_argument("--window", type=int, default=6)
    ap.add_argument("--dis", help="ADDR:COUNT plain disassembly")
    ap.add_argument("--gte", action="store_true", help="also list NCLIP / SXY reads")
    a = ap.parse_args()
    base, code = load_exe(a.cue, a.exe)
    words = struct.unpack_from(f"<{len(code) // 4}I", code)
    print(f"{a.exe}: load 0x{base:08X} size 0x{len(code):X}")
    if a.dis:
        addr, cnt = a.dis.split(":")
        i0 = (int(addr, 16) - base) // 4
        for i in range(i0, min(len(words), i0 + int(cnt))):
            print(f"  0x{base + 4 * i:08X}: {words[i]:08X}  {dis(words[i], base + 4 * i)}")
        return 0
    imms = {int(x, 0) & 0xFFFF for x in a.imm.split(",")}
    hits = []
    for i, w in enumerate(words):
        op = w >> 26
        if op in (10, 11) and (w & 0xFFFF) in imms:
            hits.append(i)
        elif a.gte and op == 18 and (w >> 21) & 31 == 0 and (w >> 11) & 31 in (12, 13, 14):
            hits.append(i)
        elif a.gte and op == 18 and (w >> 25) & 1 and (w & 63) == 6:
            hits.append(i)
    for i in hits:
        print(f"--- 0x{base + 4 * i:08X}")
        for j in range(max(0, i - a.window), min(len(words), i + a.window + 1)):
            mark = ">" if j == i else " "
            print(f" {mark}0x{base + 4 * j:08X}: {words[j]:08X}  {dis(words[j], base + 4 * j)}")
    print(f"{len(hits)} hit(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
