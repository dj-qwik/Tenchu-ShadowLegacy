#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Refuse to commit/push retail data, BIOS images, generated retail code or secrets.

Checks every path in the git index (staged + tracked) by name, size and content
signature. Run manually before any push, and installed as a pre-commit hook:

    python tools/check_repo_clean.py            # check the index
    python tools/check_repo_clean.py --install  # install .git/hooks/pre-commit

Exit 0 = clean, 1 = violations found.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 2 * 1024 * 1024  # anything larger needs an explicit review
CD_SYNC = b"\x00" + b"\xff" * 10 + b"\x00"
BAD_NAME = re.compile(
    r"(\.(bin|cue|iso|img|chd|pbp|ecm|mdf|mds|ccd|sub|cso|rom|mcd|mcr|gme|srm|sav|state|vol|tim|tmd|vab|str|xa|exe|dll|pem|key|pfx|p12|env)$)"
    r"|(^|/)(scph[^/]*|SLUS_[^/]*|SLPS_[^/]*|SCUS_[^/]*|SLES_[^/]*)$"
    r"|(^|/)(generated|disc|discs|bios|saves|local|_upstream)/"
    r"|_full_\d+\.c$|_dispatch\.c$|_decls\.h$"
    # HD texture packs (Phase 6 R4): dumps and upscales are derived from the game's own art.
    r"|(^|/)texture-packs/|(^|/)(texupload|vram-write|texture-P\d|texpage)-[^/]*\.(png|jpe?g|webp|dds|bmp)$"
    # Extracted/generated game assets (Phase 6 R6b): models, scenes and converted meshes.
    r"|\.(glb|gltf|slm|mad|amd|acm|tpd|tmd|blend|fbx)$|(^|/)assets/(captures|vol|models)/",
    re.I,
)
SECRET = re.compile(rb"(ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16})")
KNOWN_BIOS_SHA256 = {"71af94d1e47a68c11e8fdb9f8368040601514a42a5a399cda48c7d3bff1e99d3"}
ALLOW_LARGE = {"Tenchu_Shadow_Legacy_Master_Plan_BIN_CUE.pdf"}
# Reviewed large files, pinned by content: path -> SHA-256. A changed file needs a new review.
ALLOW_LARGE_SHA256 = {
    # Maintainer's original menu theme, published at their direction 2026-12-01 (THIRD_PARTY_NOTICES).
    "launcher/audio/menu_theme.mp3": "4e2a555bc71fe30fc1d10ffc3a1ce162d70b5170c45154fd7e047f43995e8b1a",
}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True,
                          encoding="utf-8", errors="replace").stdout


def index_paths() -> list[str]:
    out = git("ls-files", "--cached", "-z")
    return [p for p in out.split("\0") if p]


def staged_blob(path: str) -> bytes:
    return subprocess.run(["git", "show", f":{path}"], cwd=ROOT, capture_output=True).stdout


def check() -> int:
    problems: list[str] = []
    for p in index_paths():
        # submodule gitlinks have mode 160000 and no blob content to scan
        mode = git("ls-files", "-s", "--", p).split(" ", 1)[0]
        if mode == "160000":
            continue
        if BAD_NAME.search(p):
            problems.append(f"forbidden path pattern: {p}")
        data = staged_blob(p)
        if (len(data) > MAX_BYTES and Path(p).name not in ALLOW_LARGE
                and ALLOW_LARGE_SHA256.get(p) != hashlib.sha256(data).hexdigest()):
            problems.append(f"file larger than {MAX_BYTES} bytes (review needed): {p} ({len(data)} B)")
        if data[:8] == b"PS-X EXE":
            problems.append(f"PlayStation executable content: {p}")
        if data[:12] == CD_SYNC or data[16 * 2048 + 1:16 * 2048 + 6] == b"CD001":
            problems.append(f"CD image content: {p}")
        if len(data) == 524288 and hashlib.sha256(data).hexdigest() in KNOWN_BIOS_SHA256:
            problems.append(f"BIOS image content: {p}")
        if SECRET.search(data):
            problems.append(f"possible credential/secret: {p}")
    for line in problems:
        print("BLOCKED:", line)
    if problems:
        print(f"{len(problems)} violation(s). Unstage them (git rm --cached <path>) before committing.")
        return 1
    print(f"repo-clean: {len(index_paths())} indexed path(s) checked, no violations")
    return 0


def install() -> int:
    hook = ROOT / ".git" / "hooks" / "pre-commit"
    py = Path(sys.executable).as_posix()
    hook.write_text(f'#!/bin/sh\nexec "{py}" -I tools/check_repo_clean.py\n',
                    encoding="utf-8", newline="\n")
    print(f"installed {hook}")
    return 0


if __name__ == "__main__":
    sys.exit(install() if "--install" in sys.argv else check())
