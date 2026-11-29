#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Verify user-supplied Tenchu BIN/CUE dumps and PS1 BIOS images.

Read-only. Never modifies, renames or writes the inputs. Checks:
  * CUE parses; every referenced FILE exists and is readable
  * BIN size is a whole number of 2352-byte raw sectors
  * every sector has a valid sync pattern, mode byte 2 and a sequential MSF header
  * whole-track MD5/SHA-1/SHA-256/CRC32 against tools/known_inputs.json
  * ISO9660 PVD, SYSTEM.CNF BOOT line, boot EXE PS-X header and SHA-256
  * BIOS size and SHA-256 against the known profile list

Usage:
  python tools/verify_inputs.py --cue "<file.cue>" [--cue ...] [--bios <bios.bin>] [--json out.json]
Exit status: 0 = every input verified, 1 = at least one input rejected, 2 = usage error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path

RAW = 2352
SYNC = b"\x00" + b"\xff" * 10 + b"\x00"
HERE = Path(__file__).resolve().parent
KNOWN = json.loads((HERE / "known_inputs.json").read_text(encoding="utf-8"))


def bcd(v: int) -> int:
    return (v >> 4) * 10 + (v & 0xF)


def parse_cue(cue: Path) -> list[dict]:
    files: list[dict] = []
    cur = None
    for raw in cue.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        m = re.match(r'FILE\s+"(.+)"\s+(\S+)', line, re.I) or re.match(r"FILE\s+(\S+)\s+(\S+)", line, re.I)
        if m:
            cur = {"file": m.group(1), "type": m.group(2).upper(), "tracks": []}
            files.append(cur)
            continue
        m = re.match(r"TRACK\s+(\d+)\s+(\S+)", line, re.I)
        if m and cur is not None:
            cur["tracks"].append({"number": int(m.group(1)), "mode": m.group(2).upper(), "indexes": {}})
            continue
        m = re.match(r"INDEX\s+(\d+)\s+(\d+):(\d+):(\d+)", line, re.I)
        if m and cur is not None and cur["tracks"]:
            mm, ss, ff = int(m.group(2)), int(m.group(3)), int(m.group(4))
            cur["tracks"][-1]["indexes"][int(m.group(1))] = (mm * 60 + ss) * 75 + ff
    return files


class Image:
    """Random access to 2048-byte user data of a MODE2/2352 single-track image."""

    def __init__(self, path: Path):
        self.f = path.open("rb")

    def sector(self, lba: int) -> bytes:
        self.f.seek(lba * RAW)
        return self.f.read(RAW)

    def data(self, lba: int, count: int = 1) -> bytes:
        out = bytearray()
        for i in range(count):
            s = self.sector(lba + i)
            out += s[24:24 + 2048]  # MODE2 Form1: 12 sync + 4 header + 8 subheader
        return bytes(out)

    def read_extent(self, lba: int, size: int) -> bytes:
        return self.data(lba, (size + 2047) // 2048)[:size]


def iso_dir(img: Image, lba: int, size: int) -> dict[str, tuple[int, int, bool]]:
    buf = img.read_extent(lba, size)
    out: dict[str, tuple[int, int, bool]] = {}
    i = 0
    while i < len(buf):
        ln = buf[i]
        if ln == 0:
            i = (i // 2048 + 1) * 2048
            continue
        rec = buf[i:i + ln]
        ext = struct.unpack_from("<I", rec, 2)[0]
        sz = struct.unpack_from("<I", rec, 10)[0]
        flags = rec[25]
        nlen = rec[32]
        name = rec[33:33 + nlen].decode("ascii", errors="replace")
        if name not in ("\x00", "\x01"):
            out[name.split(";")[0].upper()] = (ext, sz, bool(flags & 2))
        i += ln
    return out


def iso_lookup(img: Image, root: tuple[int, int], path: str):
    lba, size = root
    parts = [p for p in re.split(r"[\\/]+", path.upper()) if p]
    entry = None
    for n, part in enumerate(parts):
        d = iso_dir(img, lba, size)
        entry = d.get(part.split(";")[0])
        if entry is None:
            return None
        lba, size, _ = entry
    return entry


def verify_disc(cue: Path) -> dict:
    r: dict = {"cue": str(cue), "ok": False, "errors": [], "warnings": []}
    if not cue.is_file():
        r["errors"].append("CUE file not found")
        return r
    files = parse_cue(cue)
    r["cue_files"] = files
    if not files:
        r["errors"].append("CUE references no FILE entries")
        return r
    for fe in files:
        p = cue.parent / fe["file"]
        fe["exists"] = p.is_file()
        if not p.is_file():
            r["errors"].append(f"Referenced file missing: {fe['file']}")
    if r["errors"]:
        return r
    tracks = [t for fe in files for t in fe["tracks"]]
    r["track_count"] = len(tracks)
    first = files[0]
    if not first["tracks"] or first["tracks"][0]["mode"] != "MODE2/2352":
        r["errors"].append("Track 01 is not MODE2/2352 (PlayStation data track expected)")
        return r

    bin_path = cue.parent / first["file"]
    size = bin_path.stat().st_size
    r["bin"] = {"file": first["file"], "size": size}
    if size % RAW:
        r["errors"].append(f"BIN size {size} is not a multiple of {RAW}: truncated or wrong format")
        return r
    sectors = size // RAW
    r["bin"]["sectors"] = sectors

    md5, sha1, sha256, crc = hashlib.md5(), hashlib.sha1(), hashlib.sha256(), 0
    bad_sync = bad_mode = bad_msf = form2 = 0
    first_bad = None
    chunk_sectors = 4096
    with bin_path.open("rb") as f:
        lba = 0
        while True:
            buf = f.read(RAW * chunk_sectors)
            if not buf:
                break
            md5.update(buf); sha1.update(buf); sha256.update(buf)
            crc = zlib.crc32(buf, crc)
            for off in range(0, len(buf), RAW):
                s = buf[off:off + RAW]
                if s[:12] != SYNC:
                    bad_sync += 1
                    first_bad = first_bad if first_bad is not None else lba
                else:
                    m, sec, fr, mode = bcd(s[12]), bcd(s[13]), bcd(s[14]), s[15]
                    if mode != 2:
                        bad_mode += 1
                        first_bad = first_bad if first_bad is not None else lba
                    if (m * 60 + sec) * 75 + fr - 150 != lba:
                        bad_msf += 1
                        first_bad = first_bad if first_bad is not None else lba
                    if s[18] & 0x20:
                        form2 += 1
                lba += 1
    r["hashes"] = {"md5": md5.hexdigest(), "sha1": sha1.hexdigest(),
                   "sha256": sha256.hexdigest(), "crc32": f"{crc & 0xffffffff:08x}"}
    r["sector_check"] = {"bad_sync": bad_sync, "bad_mode": bad_mode, "bad_msf": bad_msf,
                         "form2_sectors": form2, "first_bad_lba": first_bad}
    if bad_sync or bad_mode or bad_msf:
        r["errors"].append(f"Sector header damage: sync={bad_sync} mode={bad_mode} msf={bad_msf} (first LBA {first_bad})")

    img = Image(bin_path)
    pvd = img.data(16)
    if pvd[0] != 1 or pvd[1:6] != b"CD001":
        r["errors"].append("No ISO9660 primary volume descriptor at LBA 16")
        return r
    r["iso"] = {
        "system_id": pvd[8:40].decode("ascii", "replace").strip(),
        "volume_id": pvd[40:72].decode("ascii", "replace").strip(),
        "volume_space_sectors": struct.unpack_from("<I", pvd, 80)[0],
        "creation_date": pvd[813:830].decode("ascii", "replace").strip("\x00 "),
    }
    root = struct.unpack_from("<I", pvd, 156 + 2)[0], struct.unpack_from("<I", pvd, 156 + 10)[0]
    if r["iso"]["volume_space_sectors"] > sectors:
        r["errors"].append(f"Filesystem claims {r['iso']['volume_space_sectors']} sectors but image has {sectors}: truncated dump")
    r["iso"]["root_entries"] = sorted(iso_dir(img, *root).keys())

    cnf = iso_lookup(img, root, "SYSTEM.CNF")
    if cnf is None:
        r["errors"].append("SYSTEM.CNF not found")
        return r
    cnf_text = img.read_extent(cnf[0], cnf[1]).decode("ascii", "replace")
    r["system_cnf"] = cnf_text.replace("\r", "").strip()
    m = re.search(r"BOOT\s*=\s*cdrom:\\?([^\s;]+)(;1)?", cnf_text, re.I)
    if not m:
        r["errors"].append("SYSTEM.CNF has no BOOT line")
        return r
    boot = m.group(1).lstrip("\\")
    r["boot_exe"] = {"path": boot}
    be = iso_lookup(img, root, boot)
    if be is None:
        r["errors"].append(f"Boot executable {boot} not found in filesystem")
        return r
    exe = img.read_extent(be[0], be[1])
    r["boot_exe"]["size"] = len(exe)
    r["boot_exe"]["sha256"] = hashlib.sha256(exe).hexdigest()
    if exe[:8] != b"PS-X EXE":
        r["errors"].append("Boot executable lacks PS-X EXE header")
    else:
        pc0, gp0, t_addr, t_size = struct.unpack_from("<IIII", exe, 0x10)
        s_addr, s_size = struct.unpack_from("<II", exe, 0x30)
        r["boot_exe"].update({"entry_pc": f"0x{pc0:08X}", "load_address": f"0x{t_addr:08X}",
                              "text_size": f"0x{t_size:08X}", "stack_base": f"0x{s_addr:08X}",
                              "region_marker": exe[0x4C:0x80].split(b"\x00")[0].decode("ascii", "replace")})
        if t_size + 2048 > len(exe):
            r["errors"].append("Boot executable text_size exceeds file size")

    serial = re.sub(r"[_.]", "", boot.split("\\")[-1].upper())
    serial = f"{serial[:4]}-{serial[4:]}"
    r["serial"] = serial

    match = None
    for k in KNOWN["discs"]:
        if k["sha1"] == r["hashes"]["sha1"] and k["size"] == size:
            match = k
    if match is None:
        known_serial = [k for k in KNOWN["discs"] if k["serial"] == serial]
        if known_serial:
            r["errors"].append(f"{serial} recognised but this dump's hash matches no known-good revision; "
                               "re-dump the original disc (do not patch or convert the image)")
        else:
            r["errors"].append(f"Serial {serial} is not a supported title")
    else:
        r["identified_as"] = {"title": match["title"], "serial": match["serial"], "revision": match["revision"],
                              "game_id": match["game_id"]}
        if match["serial"] != serial:
            r["errors"].append(f"Hash matched {match['serial']} but SYSTEM.CNF boots {serial}")
        if match.get("boot_exe_sha256") and match["boot_exe_sha256"] != r["boot_exe"]["sha256"]:
            r["errors"].append("Boot EXE SHA-256 differs from the known-good value")
        if len(tracks) != match["tracks"]:
            r["errors"].append(f"Expected {match['tracks']} track(s), CUE lists {len(tracks)}")
    r["ok"] = not r["errors"]
    return r


def verify_bios(path: Path) -> dict:
    r: dict = {"bios": str(path), "ok": False, "errors": []}
    if not path.is_file():
        r["errors"].append("BIOS file not found")
        return r
    data = path.read_bytes()
    r["size"] = len(data)
    r["sha256"] = hashlib.sha256(data).hexdigest()
    r["md5"] = hashlib.md5(data).hexdigest()
    r["sha1"] = hashlib.sha1(data).hexdigest()
    m = re.search(rb"CEX-\d+ [^\x00]{0,40}", data)
    r["version_string"] = m.group(0).decode("ascii", "replace") if m else None
    for b in KNOWN["bios"]:
        if b["sha256"] == r["sha256"]:
            r["identified_as"] = b["profile"]
            r["required_by"] = b["required_by"]
    if len(data) != 524288:
        r["errors"].append("BIOS must be exactly 524288 bytes")
    if "identified_as" not in r:
        r["errors"].append("BIOS hash not in the supported list (the Tenchu builds require SCPH-1001)")
    r["ok"] = not r["errors"]
    return r


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cue", action="append", default=[], type=Path)
    ap.add_argument("--bios", action="append", default=[], type=Path)
    ap.add_argument("--json", type=Path, help="write the full report here")
    a = ap.parse_args()
    if not a.cue and not a.bios:
        ap.print_usage()
        return 2
    report = {"discs": [verify_disc(c) for c in a.cue], "bios": [verify_bios(b) for b in a.bios]}
    for d in report["discs"]:
        tag = "PASS" if d["ok"] else "FAIL"
        ident = d.get("identified_as", {})
        print(f"[{tag}] {Path(d['cue']).name}")
        if ident:
            print(f"       {ident['title']} {ident['serial']} {ident['revision']}")
        if "hashes" in d:
            print(f"       sectors={d['bin']['sectors']} sha1={d['hashes']['sha1']} crc32={d['hashes']['crc32']}")
            print(f"       sector headers: {d['sector_check']}")
        if "boot_exe" in d:
            print(f"       boot={d['boot_exe']}")
        for e in d["errors"]:
            print(f"       ERROR: {e}")
    for b in report["bios"]:
        tag = "PASS" if b["ok"] else "FAIL"
        print(f"[{tag}] {Path(b['bios']).name} {b.get('identified_as', '')} {b.get('version_string', '')}")
        for e in b["errors"]:
            print(f"       ERROR: {e}")
    if a.json:
        a.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if all(x["ok"] for x in report["discs"] + report["bios"]) else 1


if __name__ == "__main__":
    sys.exit(main())
