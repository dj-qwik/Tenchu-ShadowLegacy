#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""List or extract Tenchu 1's \\TENCHU\\DATA.VOL ("AFS_VOL_200" volume) from the player's disc.

  python tools/assets/t1_vol.py list [--filter .MAD]
  python tools/assets/t1_vol.py extract [--filter HUMAN] [--out local/assets/tenchu1/vol]

Read-only on the disc image (the dump is never modified). Our own implementation of the
container layout as documented by community research (facts only; see
docs/phase6/ASSET_PIPELINE_FEASIBILITY.md): big-endian header with magic "AFS_VOL_200", element
count at +0x0C and element-table offset at +0x10; 36-byte "IX" records (+2 flag: 1 file,
2 folder; +4 position; +8 packed size; +12 size; +16 name). Children are named
"@<parent index>_<NAME>", so full paths are rebuilt from the parent chain. Extracted files are
the game's data: they stay under local/ (ignored, never committed).
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import mips_scan  # noqa: E402

CUE = ROOT / "games" / "tenchu1" / "disc" / "Tenchu - Stealth Assassins (USA) (Rev 1).cue"
OUT = ROOT / "local" / "assets" / "tenchu1" / "vol"


def read_vol(cue: Path = CUE) -> tuple[bytes, list[dict]]:
    files = mips_scan.parse_cue(cue)
    img = mips_scan.Image(cue.parent / files[0]["file"])
    pvd = img.data(16)
    root = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
    hit = mips_scan.find_file(img, *root, "TENCHU/DATA.VOL")
    if not hit:
        raise SystemExit("TENCHU/DATA.VOL not found on the disc")
    vol = img.read_extent(*hit)
    if vol[:11] != b"AFS_VOL_200":
        raise SystemExit(f"unexpected volume magic {vol[:11]!r}")
    count, table = struct.unpack_from(">II", vol, 0x0C)
    ents = []
    for k in range(count):
        e = table + 36 * k
        if vol[e:e + 2] != b"IX":
            raise SystemExit(f"bad element record {k} at 0x{e:X}")
        flag, pos, packed, size = struct.unpack_from(">HIII", vol, e + 2)
        name = vol[e + 16:e + 36].split(b"\0")[0].decode("ascii", "replace")
        ents.append({"index": k, "flag": flag, "pos": pos, "packed": packed, "size": size, "raw": name})
    for e in ents:
        parts, cur, guard = [], e, 0
        while cur is not None and guard < 64:
            n = cur["raw"]
            if n.startswith("@") and "_" in n:
                pi, base = n[1:].split("_", 1)
                parts.append(base)
                cur = ents[int(pi)] if pi.isdigit() and int(pi) < len(ents) else None
            else:
                parts.append(n)
                cur = None
            guard += 1
        e["path"] = "/".join(reversed(parts)).replace(":", "")
    return vol, ents


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("op", choices=["list", "extract"])
    ap.add_argument("--filter", default="")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    vol, ents = read_vol()
    sel = [e for e in ents if e["flag"] == 1 and a.filter.upper() in e["path"].upper()]
    if a.op == "list":
        for e in sel:
            print(f"{e['size']:9d}  {e['path']}" + ("" if e["packed"] == e["size"] else f"  (packed {e['packed']})"))
        print(f"{len(sel)} files of {sum(1 for e in ents if e['flag'] == 1)} ({len(ents)} elements)")
        return 0
    for e in sel:
        if e["packed"] != e["size"]:
            print("skipping packed file (format unknown):", e["path"]); continue
        dst = a.out / e["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(vol[e["pos"]:e["pos"] + e["size"]])
    (a.out / "index.json").parent.mkdir(parents=True, exist_ok=True)
    (a.out / "index.json").write_text(json.dumps(ents, indent=1), encoding="utf-8")
    print(f"extracted {len(sel)} files to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
