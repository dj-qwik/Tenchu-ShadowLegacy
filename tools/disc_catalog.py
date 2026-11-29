#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Read-only catalogue of a PlayStation disc's ISO9660 tree (names, sizes, LBAs, types).

  python tools/disc_catalog.py <cue> [--exe-only] [--json out.json]

PS-X EXE files are listed with their header fields (entry pc, load address, text size) and
SHA-256. Reports facts only; never writes or extracts disc contents.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_inputs import Image, iso_dir, parse_cue  # noqa: E402


def walk(img, lba, size, prefix, out):
    for name, (ext, sz, is_dir) in sorted(iso_dir(img, lba, size).items()):
        path = f"{prefix}{name}"
        if is_dir:
            walk(img, ext, sz, path + "/", out)
            continue
        entry = {"path": path, "size": sz, "lba": ext}
        head = img.read_extent(ext, min(sz, 2048))
        if head[:8] == b"PS-X EXE":
            body = img.read_extent(ext, sz)
            pc0, gp0, t_addr, t_size = struct.unpack_from("<IIII", head, 0x10)
            entry.update(type="PS-X EXE", entry_pc=f"0x{pc0:08X}", load_address=f"0x{t_addr:08X}",
                         text_size=f"0x{t_size:08X}", sha256=hashlib.sha256(body).hexdigest())
        else:
            entry["type"] = head[:4].hex()
        out.append(entry)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue", type=Path)
    ap.add_argument("--exe-only", action="store_true")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    files = parse_cue(a.cue)
    img = Image(a.cue.parent / files[0]["file"])
    pvd = img.data(16)
    root = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
    out: list[dict] = []
    walk(img, *root, "", out)
    if a.exe_only:
        out = [e for e in out if e.get("type") == "PS-X EXE"]
    for e in out:
        extra = f"  pc={e['entry_pc']} load={e['load_address']} text={e['text_size']}" if "entry_pc" in e else ""
        print(f"{e['path']:<32} {e['size']:>10}  lba={e['lba']:<7} {e['type']}{extra}")
    print(f"{len(out)} file(s)")
    if a.json:
        a.json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
