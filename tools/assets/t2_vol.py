#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""List or extract Tenchu 2's \\TENCHU2\\VOLUME.DAT from the player's disc.

  python tools/assets/t2_vol.py list [--filter ACTOR]
  python tools/assets/t2_vol.py extract [--out local/assets/tenchu2/vol]

Format (worked out 2026-12-01 from GAME.EXE, see docs/phase6/R6C_TENCHU2_DISCOVERY.md; our own
code): header u32 magic 0xA0617023, u32 0, u32 file count, u32 directory count, then
(directory key, first file index) pairs; from byte 0x800 one 16-byte record per file:
u32 start sector (within the volume), u32 size in bytes, u32 directory key, u32 file key, sorted
by keys. A key is the game's name hash of the upper-case path part (directory without the final
backslash, e.g. "O:\\CDIMAGE\\GAME\\ACTOR"; file name, e.g. "KUJI.TIM"): for each character at
position i, every set bit b adds 1 << (4*b + i % 4) (mod 2^32).

Names are not stored, so they are recovered by hashing candidates: every path literal, string
token and format pattern in the game's executables. Unresolved files keep their keys
(<dirkey>/<filekey>.bin). Read-only on the disc image; output stays under local/.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import mips_scan  # noqa: E402

OUT = ROOT / "local" / "assets" / "tenchu2" / "vol"
EXES = ("SLUS_009.39", "TENCHU2/GAME.EXE", "TENCHU2/TRIAL.EXE", "TENCHU2/MENU.EXE")


def t2hash(s: str) -> int:
    h = 0
    for i, ch in enumerate(s.upper()):
        c = ord(ch) & 0xFF
        b = 0
        while c:
            if c & 1:
                h += 1 << (4 * b + (i & 3))
            c >>= 1
            b += 1
    return h & 0xFFFFFFFF


def open_disc():
    cue = next((ROOT / "games" / "tenchu2" / "disc").glob("*.cue"))
    files = mips_scan.parse_cue(cue)
    img = mips_scan.Image(cue.parent / files[0]["file"])
    pvd = img.data(16)
    root = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
    return cue, img, root


def read_toc(img, root):
    lba, size = mips_scan.find_file(img, *root, "TENCHU2/VOLUME.DAT")
    head = img.data(lba)
    magic, _z, nfiles, ndirs = struct.unpack_from("<4I", head, 0)
    if magic != 0xA0617023:
        raise SystemExit(f"unexpected VOLUME.DAT magic 0x{magic:08X}")
    dirs = [struct.unpack_from("<2I", head, 16 + 8 * k) for k in range(ndirs)]
    nsec = (0x800 + 16 * nfiles + 2047) // 2048
    table = b"".join(img.data(lba + k) for k in range(nsec))
    ents = [dict(zip(("sector", "size", "dir", "file"), struct.unpack_from("<4I", table, 0x800 + 16 * k)))
            for k in range(nfiles)]
    return lba, size, dirs, ents


def candidates(img, root):
    """Directory paths and file names worth hashing, from the executables' strings."""
    strs = set()
    for exe in EXES:
        hit = mips_scan.find_file(img, *root, exe)
        if hit:
            d = img.read_extent(*hit)
            strs.update(s.decode("ascii", "replace") for s in re.findall(rb"[ -~]{3,}", d))
    dirs, names, tokens = set(), set(), set()
    for s in strs:
        if ":\\" in s or s.lower().startswith("o:"):
            q = s.split(";")[0]
            if "%" not in q:
                if q.endswith("\\"):
                    dirs.add(q.rstrip("\\"))
                elif "\\" in q:
                    a, b = q.rsplit("\\", 1)
                    dirs.add(a); names.add(b)
        tokens.update(t for t in re.findall(r"[A-Za-z][A-Za-z0-9_]{1,12}", s))
    exts = {n.rsplit(".", 1)[1].lower() for n in names if "." in n} | {
        "mdl", "mot", "tim", "cab", "arc", "mcd", "lay", "vab", "seq", "bin", "dat", "tex", "vh", "vb", "msg", "evt"}
    pats = [p for p in strs if "%" in p and ("\\" in p or "." in p)]
    for p in pats:                      # expand %d / %02d / %c / %03d / %04d / %s patterns
        tail = p.split("\\")[-1]
        rng = {"%d": range(0, 32), "%02d": range(0, 64), "%03d": range(0, 200), "%04d": range(0, 100),
               "%c": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}
        parts = re.split(r"(%0?\dd|%d|%c|%s)", tail)
        if parts.count("%s") > 1:
            continue
        pools = [rng.get(x, [x]) if x.startswith("%") and x != "%s" else
                 (["%s"] if x == "%s" else [x]) for x in parts]
        n = 1
        for pl in pools:
            n *= len(pl)
        if n > 50000:
            continue
        for combo in itertools.product(*pools):
            name = "".join(str(c) for c in combo)
            if "%s" in name:
                for t in list(tokens)[:4000]:
                    names.add(name.replace("%s", t))
            elif "\\" in name:
                a, b = name.rsplit("\\", 1)
                names.add(b)
            else:
                names.add(name)
    for t in tokens:                    # bare tokens with every known extension
        for e in exts:
            names.add(f"{t}.{e}")
    return dirs, names


def resolve(dirs_toc, ents, img, root):
    cdirs, cnames = candidates(img, root)
    want_dirs = {d for d, _ in dirs_toc}
    dirname = {}
    # directories: literals, plus every literal directory's sub-paths and map%d-style children
    extra = set()
    for d in cdirs:
        parts = d.split("\\")
        for k in range(2, len(parts) + 1):
            extra.add("\\".join(parts[:k]))
    stage_like = [d for d in extra if d.upper().endswith(("STAGE", "TRIAL\\STAGE"))]
    for d in stage_like:
        for n in range(0, 64):
            extra.update({f"{d}\\map{n}", f"{d}\\MAP{n}", f"{d}\\map{n:02d}"})
    for d in extra | cdirs:
        h = t2hash(d)
        if h in want_dirs:
            dirname[h] = d.upper()
    fname = {}
    fkeys = {e["file"] for e in ents}
    for n in cnames:
        h = t2hash(n)
        if h in fkeys:
            fname.setdefault(h, set()).add(n.upper())
    return dirname, fname


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("op", choices=["list", "extract"])
    ap.add_argument("--filter", default="")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    _cue, img, root = open_disc()
    lba, size, dirs, ents = read_toc(img, root)
    dirname, fname = resolve(dirs, ents, img, root)
    rows = []
    for e in ents:
        d = dirname.get(e["dir"], f"_{e['dir']:08X}")
        f = sorted(fname.get(e["file"], []))
        name = f[0] if len(f) == 1 else (f"{e['file']:08X}.bin" if not f else f"{e['file']:08X}~{'|'.join(f[:3])}")
        rows.append({**e, "path": f"{d}\\{name}", "named": len(f) == 1, "dir_named": e["dir"] in dirname})
    sel = [r for r in rows if a.filter.upper() in r["path"].upper()]
    nd, nf = len(dirname), sum(r["named"] for r in rows)
    if a.op == "list":
        for r in sel:
            print(f"{r['size']:9d}  {r['path']}")
        print(f"{len(sel)} of {len(rows)} files; directories named {nd}/{len(dirs)}, files named {nf}/{len(rows)}")
        return 0
    a.out.mkdir(parents=True, exist_ok=True)
    for r in sel:
        data = b"".join(img.data(lba + r["sector"] + k) for k in range((r["size"] + 2047) // 2048))[:r["size"]]
        rel = r["path"].replace("O:\\CDIMAGE\\", "").replace(":", "").replace("~", "_").replace("|", "_")
        dst = a.out / Path(*rel.split("\\"))
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        r["local"] = str(dst.relative_to(a.out))
    (a.out / "index.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"extracted {len(sel)} files to {a.out}; directories named {nd}/{len(dirs)}, files named {nf}/{len(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
