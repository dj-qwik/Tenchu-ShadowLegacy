#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Decode Tenchu 2's character motions (.MOT) exactly as the game evaluates them.

  python tools/assets/t2_motion.py list    [--char R]
  python tools/assets/t2_motion.py verify  CAPTURE.json [--char R]   # frame-exact check
  python tools/assets/t2_motion.py export  [--char R] [--out local/assets/tenchu2/motion/clips]   # JSON + GLB, all clips

Format (worked out 2026-12-02 from GAME.EXE, see docs/phase6/R6C_TENCHU2_DISCOVERY.md; our own
code). A character's motions for one stage are `<letter>_<stage>.MOT` (R Rikimaru, A Ayame,
T Tatsumaru; stages 10..23) inside that stage's bundle `<letter>_<stage>.CAB` (u32 count, then
count x (u32 offset from byte 4, u32 directory key, u32 file key); the motion directory key is
O:\\GRAPHIC\\MOTION\\BIN\\MOT). A .MOT is a zero-terminated list of u32 clip offsets (from the
file start); a clip is
  s16 id, s16 last frame, s16 track count N, s16 blend-in frames, u32 ?, u32 root track,
  N x u32 rotation tracks (one per model part, in part order)
and a track is a list of 8-byte keys (s16 x, y, z, s16 frame) from frame 0 to the last frame.
The root track is part 0's translation (y is scaled by the actor), the others are the part
angles (4096 per turn, the same Y*X*Z angles t2_motion_capture.py records).

Evaluation (0x8001B3AC / 0x8001B220 / 0x8002EC0C): for frame f in the key segment k0..k1,
t = ((f - f0) << 5) / (f1 - f0) (0..32) picks a row of the game's cubic Hermite table
(h00, h01, h10, h11, x4096), and the value is k0*h00 + k1*h01 + T0*h10 + T1*h11 (>> 12) with
Catmull-Rom tangents T0 = (k1 - kprev) * dt/(f1 - fprev), T1 = (knext - k0) * dt/(fnext - f0) in
the game's integer arithmetic. Reproduced bit for bit here.

Blend-in (0x8001A768 clip start, 0x8001ACC4 per tick): starting a clip wraps the current part
angles into -2048..2048 and sets the clip frame to -blend; while it is negative, every tick moves
each value towards the clip's first key by (key0 - value) / remaining ticks (truncated), so the
last blend tick lands on key0 exactly (`blend_frames`).

Reads the volume files extracted by t2_vol.py and the Hermite table from GAME.EXE on the
player's disc. Output is game-derived: it stays under local/ (ignored), never committed.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

VOL = ROOT / "local" / "assets" / "tenchu2" / "vol"
OUT = ROOT / "local" / "assets" / "tenchu2" / "motion" / "clips"
MOT_DIR_KEY = 0x593A6987          # t2hash("O:\\GRAPHIC\\MOTION\\BIN\\MOT")
HERMITE_ADDR = 0x800802F4         # 33 x (h00, h01, h10, h11) in GAME.EXE
CHARS = {"R": "RIKIMARU", "A": "AYAME", "T": "TATUMARU"}

_hermite: list | None = None


def hermite() -> list:
    global _hermite
    if _hermite is None:
        import mips_scan
        cue = next((ROOT / "games" / "tenchu2" / "disc").glob("*.cue"))
        base, body = mips_scan.load_exe(cue, "TENCHU2/GAME.EXE")
        o = HERMITE_ADDR - base
        _hermite = [struct.unpack_from("<4h", body, o + 8 * k) for k in range(33)]
    return _hermite


def s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def s32(v: int) -> int:
    v &= 0xFFFFFFFF
    return v - 0x100000000 if v & 0x80000000 else v


def tdiv(a: int, b: int) -> int:
    """MIPS div: truncates towards zero."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


# ---------------------------------------------------------------- containers

def cab_entries(d: bytes) -> list:
    n = struct.unpack_from("<I", d, 0)[0]
    ents = [struct.unpack_from("<3I", d, 4 + 12 * k) for k in range(n)]
    offs = sorted({4 + e[0] for e in ents} | {len(d)})     # offsets count from byte 4
    out = []
    for off, dkey, fkey in ents:
        end = next(o for o in offs if o > 4 + off)
        out.append({"offset": 4 + off, "size": end - 4 - off, "dir": dkey, "file": fkey})
    return out


def mot_files(char: str | None = None) -> list:
    """(name, bytes) of every <letter>_<stage>.MOT found in the extracted bundles."""
    import t2_vol
    want = {}
    for letter in ([char] if char else CHARS):
        for stage in range(0, 64):
            want[t2_vol.t2hash(f"{letter}_{stage:02d}.MOT")] = f"{letter}_{stage:02d}"
    seen, out = set(), []
    for cab in sorted(VOL.rglob("*.CAB")):
        d = cab.read_bytes()
        try:
            ents = cab_entries(d)
        except struct.error:
            continue
        for e in ents:
            if e["dir"] != MOT_DIR_KEY or e["file"] not in want:
                continue
            body = d[e["offset"]:e["offset"] + e["size"]]
            key = (want[e["file"]], hash(body))
            if key in seen:
                continue
            seen.add(key)
            out.append((want[e["file"]], cab.parent.name, body))
    return out


def read_mot(d: bytes) -> list:
    clips, k = [], 0
    while k + 4 <= len(d):
        off = struct.unpack_from("<I", d, k)[0]
        if off == 0:
            break
        clips.append(read_clip(d, off))
        k += 4
    return clips


def read_clip(d: bytes, off: int) -> dict:
    cid, last, n, blend = struct.unpack_from("<4h", d, off)
    ptrs = struct.unpack_from("<%dI" % (n + 1), d, off + 12)

    def keys(p):
        ks = []
        while p + 8 <= len(d) and len(ks) < 4096:
            x, y, z, f = struct.unpack_from("<4h", d, p)
            ks.append((x, y, z, f))
            p += 8
            if f >= last:
                break
        return ks
    return {"id": cid, "last": last, "blend": blend, "root": keys(ptrs[0]),
            "tracks": [keys(p) for p in ptrs[1:]]}


# ---------------------------------------------------------------- evaluation

def tangents(ks: list, i: int, last: int):
    cur, nxt = ks[i], ks[i + 1]
    prev = ks[i - 1] if cur[3] != 0 and i > 0 else cur
    nn = ks[i + 2] if nxt[3] < last and i + 2 < len(ks) else nxt
    dtq = s16(((nxt[3] - cur[3]) & 0xFF) << 8)
    a1 = s16(tdiv(dtq, nxt[3] - prev[3])) if nxt[3] != prev[3] else 0
    a0 = s16(tdiv(dtq, nn[3] - cur[3])) if nn[3] != cur[3] else 0
    t0 = [s16(s32(a1 * (nxt[c] - prev[c])) >> 8) for c in range(3)]
    t1 = [s16(s32(a0 * (nn[c] - cur[c])) >> 8) for c in range(3)]
    return t0, t1


def evaluate(ks: list, last: int, f: int):
    """The track's value at frame f (None past the clip's end: the game leaves the pose)."""
    if f > last or not ks:
        return None
    if len(ks) == 1 or f <= ks[0][3]:
        return list(ks[0][:3])
    i = 0
    while i + 1 < len(ks) - 1 and ks[i + 1][3] < f:
        i += 1
    k0, k1 = ks[i], ks[i + 1]
    t = tdiv((f - k0[3]) << 5, k1[3] - k0[3]) if k1[3] != k0[3] else 32
    t = max(0, min(32, s16(t)))
    h00, h01, h10, h11 = hermite()[t]
    t0, t1 = tangents(ks, i, last)
    out = []
    for c in range(3):
        mac = (k0[c] * h00 + k1[c] * h01 + t0[c] * h10) >> 12
        add = (s32(t1[c] * h11) & 0xFFFFFFFF) >> 12
        out.append(s16(mac + add))
    return out


def wrap_angle(a: int) -> int:
    """0x8001A964: the current pose's angles at a clip start, folded into -2048..2048."""
    if abs(a) > 2048:
        a = a - 4096 if a >= 0 else a + 4096
    q = (a + 4095 if a < 0 else a) >> 12
    return s16(a - (q << 12))


def blend_frames(prev_rot: list, clip: dict, prev_root=None, hip: int = 0) -> list:
    """The poses the game shows while blending into `clip` from the pose `prev_rot` (one
    [x, y, z] per part), one per clip frame -blend .. -1. prev_root: part 0's translation as
    the draw object holds it (x, scaled y, z), blended towards the first root key when given
    (hip = part 0's rest height, the y scale)."""
    rot = [[wrap_angle(v) for v in r] for r in prev_rot]
    root = list(prev_root) if prev_root is not None else None
    n = min(len(rot), len(clip["tracks"]))
    out = []
    for left in range(clip["blend"], 0, -1):
        for k in range(n):
            k0 = clip["tracks"][k][0]
            rot[k] = [s16(rot[k][c] + tdiv(k0[c] - rot[k][c], left)) for c in range(3)]
        if root is not None:
            r0 = clip["root"][0]
            want = [r0[0], (r0[1] * hip) >> 12, r0[2]]
            root = [root[c] + tdiv(want[c] - root[c], left) for c in range(3)]
        out.append({"rot": [list(r) for r in rot], "root_t": list(root) if root else None})
    return out


def clip_frames(clip: dict) -> list:
    """Per frame 0..last: {"rot": [[x, y, z] per part], "root": [x, y, z]}."""
    return [{"rot": [evaluate(t, clip["last"], f) for t in clip["tracks"]],
             "root": evaluate(clip["root"], clip["last"], f)} for f in range(clip["last"] + 1)]


# ---------------------------------------------------------------- commands

def cmd_list(a) -> int:
    for name, folder, body in mot_files(a.char):
        clips = read_mot(body)
        lens = [c["last"] for c in clips]
        print(f"{name} ({folder}): {len(clips)} clips, {sum(lens) + len(lens)} frames, "
              f"tracks {sorted({len(c['tracks']) for c in clips})}")
    return 0


def all_clips(char: str) -> dict:
    """Every clip of a character over all stages: {id: clip with "stages": [...]}. Clip ids are
    global per character (checked: an id never has two different contents)."""
    out = {}
    for name, _folder, body in mot_files(char):
        for c in read_mot(body):
            if c["id"] in out:
                out[c["id"]]["stages"].append(name)
            else:
                out[c["id"]] = dict(c, stages=[name])
    return dict(sorted(out.items()))


def cmd_verify(a) -> int:
    cap = json.loads(Path(a.capture).read_text(encoding="utf-8"))
    char = a.char or next((k for k, v in CHARS.items() if v == cap.get("name")), "R")
    nparts = len(cap["frames"][0]["pose"])
    table = {}
    for cid, c in all_clips(char).items():
        if len(c["tracks"]) < nparts:
            continue
        for f, pose in enumerate(clip_frames(c)):
            rot = pose["rot"][:nparts]          # the game drops tracks beyond the model's parts
            if None in rot:
                continue
            table.setdefault(json.dumps(rot), []).append((c["stages"][0], cid, f))
    frames = cap["frames"]
    match = []                                  # per captured frame: (clip id, clip frame) or None
    for fr in frames:
        m = table.get(json.dumps([p["rot"] for p in fr["pose"]]))
        match.append((m[0][1], m[0][2]) if m else None)
    hits = sum(1 for m in match if m)
    # Frames between clips: the blend-in from the last shown pose into the next clip's first key.
    clips = all_clips(char)
    hip = 0
    try:
        from t2_character import ACTOR, read_mdl
        hip = read_mdl((ACTOR / f"{CHARS[char]}.MDL").read_bytes())[0][0]["offset"][1]
    except (OSError, KeyError, IndexError):
        pass
    blend_ok, blend_bad, root_bad, miss = 0, [], 0, []
    i = 0
    while i < len(frames):
        if match[i]:
            i += 1
            continue
        j = i
        while j < len(frames) and not match[j]:
            j += 1
        if i == 0 or j == len(frames) or match[j][1] != 0:
            miss += [frames[k]["frame"] for k in range(i, j)]
            i = j
            continue
        nxt = clips[match[j][0]]
        poses, at = [], 0
        for k in range(i, j):
            pose = frames[k]["pose"]
            rot = [p["rot"] for p in pose]
            while at < len(poses) and poses[at]["rot"][:nparts] != rot:
                at += 1
            if at >= len(poses):
                # A blend starts on this tick from the pose shown before it: into the clip that
                # follows, or into a clip the game replaced again before it got anywhere.
                base = frames[k - 1]["pose"]
                for c in [nxt] + list(clips.values()):
                    if c["blend"] > 0 and len(c["tracks"]) >= nparts:
                        cand = blend_frames([p["rot"] for p in base], c, base[0]["t"], hip)
                        if cand[0]["rot"][:nparts] == rot:
                            poses, at = cand, 0
                            break
            if at < len(poses):
                blend_ok += 1
                root_bad += poses[at]["root_t"] != pose[0]["t"]
            else:
                blend_bad.append(frames[k]["frame"])
                poses, at = [], 0
        i = j
    runs = []
    for fr, m in zip(frames, match):
        if not m:
            continue
        g, (cid, f) = fr["frame"], m
        if runs and runs[-1]["clip"] == cid and g - runs[-1]["to_game"] <= 2:
            runs[-1]["to_game"], runs[-1]["to_frame"] = g, f
        else:
            runs.append({"clip": cid, "from_game": g, "to_game": g, "from_frame": f, "to_frame": f})
    print(json.dumps({"frames": len(frames), "exact": hits, "blend_exact": blend_ok,
                      "blend_root_differs": root_bad, "blend_missed": blend_bad[:20],
                      "unexplained": len(miss), "unexplained_first": miss[:20], "clip_runs": runs[:40]}, indent=1))
    return 0 if hits and not blend_bad and not miss else 1


def cmd_export(a) -> int:
    """Per character: <NAME>_motions.json (every clip, every frame) and a GLB of the model with
    every clip as an animation (named <letter>_<id>)."""
    import t2_character
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for letter in ([a.char] if a.char else CHARS):
        clips = all_clips(letter)
        if not clips:
            continue
        frames = {cid: clip_frames(c) for cid, c in clips.items()}
        name = CHARS[letter]
        doc = {"name": name, "fps": 30, "clips": [
            {"id": cid, "last": c["last"], "blend": c["blend"], "stages": c["stages"], "frames": frames[cid]}
            for cid, c in clips.items()]}
        (out / f"{name.lower()}_motions.json").write_text(json.dumps(doc), encoding="utf-8")
        glb = out / f"{name.lower()}_motions.glb"
        info = t2_character.export(name, glb, (), [(f"{letter}_{cid:04d}", frames[cid]) for cid in clips])
        res.append({"name": name, "clips": len(clips), "frames": sum(len(f) for f in frames.values()),
                    "glb": str(glb), "animations": len(info["animations"])})
    print(json.dumps({"ok": bool(res), "characters": res}))
    return 0 if res else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list"); p.add_argument("--char", choices=sorted(CHARS))
    p = sub.add_parser("verify"); p.add_argument("capture"); p.add_argument("--char", choices=sorted(CHARS))
    p = sub.add_parser("export"); p.add_argument("--char", choices=sorted(CHARS)); p.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    return {"list": cmd_list, "verify": cmd_verify, "export": cmd_export}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
