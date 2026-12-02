#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""Tenchu 2 mission layouts (GAME\\LAYOUT\\SEQ<mission>.LAY): player start, actors, patrol routes.

  python tools/assets/t2_layout.py list                      # every layout, its stage and actors
  python tools/assets/t2_layout.py show 1                    # one mission as JSON
  python tools/assets/t2_layout.py export 1 [--out f.glb]    # markers + routes, to overlay on the stage
  python tools/assets/t2_layout.py export --all

Format (worked out 2026-12-02 from GAME.EXE, see docs/phase6/R6C_TENCHU2_DISCOVERY.md; our own
code). Loader 0x8002ECD8 (`%sgame\\layout\\seq%03d.lay`, read into a 7,000-byte buffer; 3,616
bytes are used, the rest is padding):
- 0x000: player start: s32 x, y, z, s32 facing (the game drops the player from y - 10).
- 0x010: 40 actors x 24 bytes: s16 type (-1 = empty; the character table in DATAMNG.BIN names
  it, e.g. 104 roujin), s16 route (0 = none), u16 behaviour (not decoded), u16 facing
  (4096 per turn), s32 x, y, z, s16 id, s16 0. The game copies them to 0x800C21A8.
- 0x3D0: 20 routes x 132 bytes: s16 actor, s16 point count, then up to 8 points of s32 x,
  s32 mode (not decoded), s32 z, s32 wait. Copied to 0x800C2568.
The character table: GAME\\MODULE\\DATAMNG.BIN is linked to load at 0x800CEA50 (checked in
RAM); its 24-byte entries (s16 type, s16 health, u32 name, u32 motion table, ...) start with
type 0 = "rikimaru" and end at type -1.
A mission's stage: the stage on whose collision floors most of the start and actor positions
stand; near-twin stages (MAP0 / MAP17, MAP2 / MAP3) are told apart by the mission's MG<n>.CAB
loading cache or the MAP2.OSD rule where those apply, otherwise both are reported.

Output stays under local/assets/tenchu2/layouts/ (game-derived, never committed).
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t2_collision as C  # noqa: E402
import t2_vol  # noqa: E402
from tmd_extract import SCALE, Glb  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
VOL = ROOT / "local" / "assets" / "tenchu2" / "vol"
LAYOUT_DIR = VOL / "_4C3BB4F8"          # O:\CDIMAGE\GAME\LAYOUT (key 0x4C3BB4F8)
DATAMNG = VOL / "GAME" / "MODULE" / "DATAMNG.BIN"
DATAMNG_BASE = 0x800CEA50
OUT = ROOT / "local" / "assets" / "tenchu2" / "layouts"


def layout_files() -> dict:
    keys = {t2_vol.t2hash(f"SEQ{n:03d}.LAY"): n for n in range(1000)}
    out = {}
    for p in LAYOUT_DIR.iterdir():
        if p.name.upper().startswith("SEQ"):
            out[int(p.name[3:6])] = p
        elif p.suffix.lower() == ".bin" and int(p.stem, 16) in keys:
            out[keys[int(p.stem, 16)]] = p
    return dict(sorted(out.items()))


def characters() -> dict:
    """{type: (name, health)} from DATAMNG.BIN's character table."""
    d = DATAMNG.read_bytes()

    def name(ptr):
        o = ptr - DATAMNG_BASE
        if not 0 <= o < len(d):
            return None
        e = d.find(b"\0", o)
        return d[o:e].decode("ascii", "replace")
    for start in range(0, len(d) - 24, 4):
        t, hp, np_ = struct.unpack_from("<hhI", d, start)
        if t == 0 and name(np_) == "rikimaru":
            break
    else:
        return {}
    out, o = {}, start
    while o + 24 <= len(d):
        t, hp, np_ = struct.unpack_from("<hhI", d, o)
        if t == -1:
            break
        out[t] = (name(np_), hp)
        o += 24
    return out


def read_layout(d: bytes) -> dict:
    x, y, z, facing = struct.unpack_from("<4i", d, 0)
    actors = []
    for i in range(40):
        t, route, beh, ang, ax, ay, az, ident, _z = struct.unpack_from("<hhHH3ihh", d, 16 + 24 * i)
        if t == -1:
            continue
        actors.append({"slot": i, "type": t, "route": route, "behaviour": beh, "facing": ang,
                       "pos": (ax, ay, az), "id": ident})
    routes = []
    for i in range(20):
        o = 0x3D0 + 132 * i
        owner, n = struct.unpack_from("<hh", d, o)
        if owner == -1 or n <= 0:
            continue
        pts = [dict(zip(("x", "mode", "z", "wait"), struct.unpack_from("<4i", d, o + 4 + 16 * k)))
               for k in range(min(n, 8))]
        routes.append({"index": i, "actor": owner, "points": pts})
    return {"start": {"pos": (x, y, z), "facing": facing}, "actors": actors, "routes": routes}


_mcd_cache: dict = {}


def mission_bundles() -> dict:
    """{mission: stage} from the MG<mission>.CAB loading caches (the pieces they carry)."""
    import t2_motion as M
    out = {}
    for cab in VOL.glob("*/MG*.CAB"):
        try:
            n = int(cab.stem[2:])
        except ValueError:
            continue
        for e in M.cab_entries(cab.read_bytes()):
            for sd in C.STAGE.iterdir():
                if t2_vol.t2hash("O:\\CDIMAGE\\GAME\\STAGE\\" + sd.name) == e["dir"]:
                    out[n] = sd.name
            if n in out:
                break
    return out


def stage_candidates(lay: dict) -> list:
    """Stages ranked by how many of the start and actor positions stand on their floors (a
    floor 50 above to 800 below the point)."""
    pts = [lay["start"]["pos"]] + [a["pos"] for a in lay["actors"]]
    score = {}
    for sd in sorted(C.STAGE.iterdir()):
        mcd = sd / "MAP.MCD"
        if not mcd.is_file() or mcd.stat().st_size <= 16:
            continue
        if sd.name not in _mcd_cache:
            _mcd_cache[sd.name] = C.read_mcd(mcd.read_bytes())
        n = 0
        for x, y, z in pts:
            f = C.floor(_mcd_cache[sd.name], x, y - 10, z)
            n += f is not None and -50 <= f - y <= 800
        if n:
            score[sd.name] = n
    top = max(score.values(), default=0)
    return [s for s, n in score.items() if n == top]


def stage_of(mission: int, lay: dict, bundles: dict) -> tuple:
    """(stage or None, tied candidates, how it was decided)."""
    import t2_stage as T
    cands = stage_candidates(lay)
    if len(cands) == 1:
        return cands[0], cands, "floors"
    if mission in bundles and bundles[mission] in cands:
        return bundles[mission], cands, "floors + mission bundle"
    if mission in (47, 58, 64, 72, 74, 79, 144):         # these load MAP2.OSD (VARIANT_RULES)
        with_2 = [s for s in cands if "MAP2.OSD" in T.stage_files(C.STAGE / s)]
        if len(with_2) == 1:
            return with_2[0], cands, "floors + MAP2.OSD rule"
    need = {179: "MAP2.MCD", 216: "MAP2.MCD", 245: "MAP3.MCD"}.get(mission)   # t2_collision rule
    if need:
        with_m = [s for s in cands if (C.STAGE / s / need).is_file()]
        if len(with_m) == 1:
            return with_m[0], cands, f"floors + {need} rule"
    return None, cands, "tie"


def describe(mission: int, chars: dict | None = None, bundles: dict | None = None) -> dict:
    chars = characters() if chars is None else chars
    bundles = mission_bundles() if bundles is None else bundles
    lay = read_layout(layout_files()[mission].read_bytes())
    for a in lay["actors"]:
        a["name"] = chars.get(a["type"], (None, None))[0]
    lay["mission"] = mission
    lay["stage"], lay["stage_candidates"], lay["stage_by"] = stage_of(mission, lay, bundles)
    return lay


def export(mission: int, out: Path, chars=None, bundles=None) -> dict:
    lay = describe(mission, chars, bundles)
    g = Glb()
    del g.j["samplers"]
    nodes = []

    def p(x, y, z):
        return [x * SCALE, -y * SCALE, -z * SCALE]

    def node(name, pos, extras):
        g.j["nodes"].append({"name": name, "translation": p(*pos), "extras": extras})
        nodes.append(len(g.j["nodes"]) - 1)
    node("player_start", lay["start"]["pos"], {"facing": lay["start"]["facing"]})
    for a in lay["actors"]:
        node(f"actor{a['slot']:02d}_{a['name'] or a['type']}", a["pos"],
             {k: a[k] for k in ("type", "name", "route", "behaviour", "facing", "id")})
    g.j["materials"].append({"name": "route", "pbrMetallicRoughness": {"baseColorFactor": [1, 0.8, 0.1, 1]}})
    for r in lay["routes"]:
        owner = next((a for a in lay["actors"] if a["slot"] == r["actor"]), None)
        y = owner["pos"][1] if owner else lay["start"]["pos"][1]
        pts = [v for q in r["points"] for v in p(q["x"], y - 100, q["z"])]
        n = len(r["points"])
        idx = [i for k in range(n) for i in (k, (k + 1) % n)] if n > 1 else [0, 0]
        g.j["meshes"].append({"name": f"route{r['index']:02d}", "primitives": [
            {"attributes": {"POSITION": g.accessor(pts, 3, minmax=True)},
             "indices": g.accessor(idx, 1, 5125), "material": 0, "mode": 1}]})
        g.j["nodes"].append({"name": f"route{r['index']:02d}_actor{r['actor']:02d}", "mesh": len(g.j["meshes"]) - 1,
                             "extras": {"points": r["points"]}})
        nodes.append(len(g.j["nodes"]) - 1)
    g.j["scenes"][0]["nodes"] = nodes
    if not g.j["materials"]:
        del g.j["materials"]
    out.parent.mkdir(parents=True, exist_ok=True)
    g.write(out)
    return {"mission": mission, "stage": lay["stage"], "stage_candidates": lay["stage_candidates"],
            "stage_by": lay["stage_by"], "out": str(out), "actors": len(lay["actors"]),
            "routes": len(lay["routes"])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("show"); p.add_argument("mission", type=int)
    p = sub.add_parser("export"); p.add_argument("mission", type=int, nargs="?"); p.add_argument("--out", type=Path)
    p.add_argument("--all", action="store_true")
    a = ap.parse_args()
    chars, bundles = characters(), mission_bundles()
    if a.cmd == "list":
        for m in layout_files():
            lay = describe(m, chars, bundles)
            kinds = {}
            for x in lay["actors"]:
                kinds[x["name"] or x["type"]] = kinds.get(x["name"] or x["type"], 0) + 1
            print(json.dumps({"mission": m, "stage": lay["stage"], "by": lay["stage_by"],
                              "candidates": lay["stage_candidates"], "actors": len(lay["actors"]),
                              "routes": len(lay["routes"]), "kinds": kinds}))
        return 0
    if a.cmd == "show":
        print(json.dumps(describe(a.mission, chars, bundles), indent=1))
        return 0
    for m in (layout_files() if a.all else [a.mission]):
        out = a.out if (a.out and not a.all) else OUT / f"seq{m:03d}_layout.glb"
        print(json.dumps(export(m, out, chars, bundles)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
