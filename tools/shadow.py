#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
"""shadow — orchestration CLI behind the TENCHU: SHADOW LEGACY launcher.

All heavy lifting the launcher offers goes through here, so every action is also scriptable:

  shadow.py status                         JSON: config, BIOS, per-game import/generate/build state
  shadow.py import-bios <bin>              verify + register a BIOS dump
  shadow.py import-disc <game> <cue>       verify + register a disc dump for one game
  shadow.py build <game> [--repair]        generate native C (from the registered disc) + compile
  shadow.py launch <game> [--wait]         start the game with the active profile and graphics mode
  shadow.py config get|set <key> [value]   shared configuration
  shadow.py profile list|add|use|remove <name>  profiles (separate save folders per profile)
  shadow.py diagnostics                    JSON: tool versions, disk, recent crashes

Streaming protocol (stdout, one line each): ordinary log lines, plus
  @@progress <stage> <percent>      @@result <json>
Exit code 0 = success. The user's original dumps are only ever read.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import verify_inputs  # noqa: E402  (our own module, same directory)
import shadow_config  # noqa: E402  (derived game.toml with our widescreen fragments)

MSYS_BASH = Path(r"C:\msys64\usr\bin\bash.exe")
MINGW_BIN = Path(r"C:\msys64\mingw64\bin")
STATE = ROOT / "local" / "launcher"
CONFIG = STATE / "config.json"
CRASHES = STATE / "crashes"
BUILD_TYPE = "RelWithDebInfo"

GAMES = {
    "tenchu1": {
        "title": "Tenchu: Stealth Assassins", "year": 1998, "serial": "SLUS-00706",
        "kanji": "天誅", "exe": "Tenchu_Stealth_Assassins_Recompiled.exe",
        "tagline": "Rikimaru and Ayame of the Azuma ninja clan move unseen through feudal Japan.",
        "staged_cue": "Tenchu - Stealth Assassins (USA) (Rev 1).cue",
        "dispatch": "SLUS_007.06_dispatch.c",
    },
    "tenchu2": {
        "title": "Tenchu 2: Birth of the Stealth Assassins", "year": 2000, "serial": "SLUS-00939",
        "kanji": "天誅弐", "exe": "tenchu_2_birth_of_the_stealth_assassins.exe",
        "tagline": "The prequel: campaigns for Rikimaru, Ayame and Tatsumaru, plus the Mission Editor.",
        "staged_cue": "Tenchu 2 - Birth of the Stealth Assassins (USA).cue",
        "dispatch": "SLUS_009.39_dispatch.c",
    },
}
# Framework [video] dithering (PSX_DITHERING): 0 off, 1 the PS1's 4x4 grid in native pixels,
# 2 the same pattern in internal-resolution pixels (fine).
DITHERING = {"off": "0", "fine": "2", "original": "1"}

GRAPHICS_MODES = {
    # mode -> internal resolution passed to the runtime (PSX_INTERNAL_RESOLUTION)
    "classic": "native",        # original resolution, the fidelity baseline
    "enhanced": None,           # uses config "internal_resolution" (default 2x, KI-012)
    "remastered": None,         # Enhanced settings + the Phase 6 passes (docs/phase6/REMASTERED_PLAN.md)
}
# Remastered: framework bloom strength ([video] bloom, PSX_BLOOM 0..2; OpenGL post chain).
BLOOM_LEVELS = {"off": "0", "low": "0.5", "medium": "1.0", "high": "1.6"}


# Remastered post passes (R2; patches/common/postfx/*.glsl, chained into one user preset that
# the framework runs as PSX_POST_SHADER). option -> {value: uniforms}; "off" = not in the chain.
POSTFX_OPTIONS = {
    "ambient_occlusion": {"off": None, "on": {"u_strength": "0.8", "u_radius": "0.035", "u_debug": "0"}},
    "depth_fog": {"off": None, "on": {"u_near": "3500", "u_far": "16000", "u_amount": "0.35",
                                      "u_color": "0.10 0.12 0.18"}},
    "tone_mapping": {"off": None, "on": {"u_exposure": "1.1", "u_saturation": "1.06"}},
    "sharpening": {"off": None, "low": {"u_sharp": "0.3"}, "high": {"u_sharp": "1.0"}},
    # FSR 1 (R3): render below the display and upscale (fsr_easu) + sharpen (fsr_rcas). u_grid is
    # replaced live by patches/common/fsr_grid.c with the real source size.
    "upscaling": {"off": None, "quality": {"u_grid": "0 0"}, "performance": {"u_grid": "0 0"}},
    # R6 (from the R5 spikes): screen-space moonlight (u_light replaced live by modern_camera.c)
    # and rain/snow. Both off by default: they change the games' look and atmosphere.
    "lighting": {"off": None, "moonlight": {"u_strength": "1.0", "u_light": "0.3 0.8 -0.5", "u_debug": "0"}},
    "weather": {"off": None, "rain": {"u_kind": "0", "u_amount": "1.0"}, "snow": {"u_kind": "1", "u_amount": "1.0"}},
    # R6d: the lit characters' moon shadows on the game's world (atlas bound by the patched
    # renderer); not a setting of its own, on with Character lighting.
    "character_shadows": {"off": None, "on": {}},
}
# Passes that read the framework's depth input (built from the PGXP depth buffer).
DEPTH_PASSES = ("ambient_occlusion", "depth_fog", "lighting", "weather")
POSTFX_DEFAULTS = {"ambient_occlusion": "on", "depth_fog": "off", "tone_mapping": "on", "sharpening": "low",
                   "upscaling": "off", "lighting": "off", "weather": "off", "character_shadows": "off"}
# FSR 1 scale factors (display lines / rendered lines, AMD's preset names).
UPSCALING_RATIO = {"quality": 1.5, "performance": 2.0}
# RCAS sharpness in stops (0 = strongest). 1.0 measured closest to a full-resolution render while
# still crisper than it (R3, docs/phase6/REMASTERED_PLAN.md); 0.25 over-sharpened.
FSR_RCAS_STOPS = "1.0"
# chain order and per-pass inputs (sampler -> framework input; "src" is the running image).
# Upscaling runs first so every later pass works on the full-size picture.
POSTFX_PASSES = [("upscaling", "fsr_easu", ()), ("lighting", "light", ("depth", "mask")),
                 ("character_shadows", "slshadow", ("depth", "mask")),
                 ("ambient_occlusion", "ssao", ("depth", "mask")), ("depth_fog", "fog", ("depth", "mask")),
                 ("weather", "weather", ("depth", "mask")),
                 ("tone_mapping", "tonemap", ()), ("upscaling", "fsr_rcas", ()), ("sharpening", "sharpen", ())]


def display_lines() -> int:
    """Height of the primary display in physical pixels (SHADOW_DISPLAY_LINES overrides; tests)."""
    v = os.environ.get("SHADOW_DISPLAY_LINES", "")
    if v.isdigit() and int(v) > 0:
        return int(v)
    try:
        import ctypes
        dm = ctypes.create_string_buffer(220)            # DEVMODEW; dmSize at 68, dmPelsHeight at 176
        ctypes.memmove(ctypes.addressof(dm) + 68, ctypes.byref(ctypes.c_ushort(220)), 2)
        if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, dm):   # ENUM_CURRENT_SETTINGS
            h = int.from_bytes(dm.raw[176:180], "little")
            if h > 0:
                return h
    except Exception:
        pass
    return 1080


def fsr_internal_resolution(level: str) -> str:
    """Internal resolution FSR renders at: the integer scale of the 240-line picture nearest to
    display / ratio, rounding down at a tie (1200 lines: quality 3x = 720, performance 2x = 480)."""
    target = display_lines() / UPSCALING_RATIO[level]
    return f"{max(1, math.ceil(target / 240 - 0.5))}x"
POSTFX_SRC = ROOT / "patches" / "common" / "postfx"
POSTFX_OUT = ROOT / "local" / "postfx"


def remastered_passes(cfg: dict) -> dict:
    """Active Phase 6 presentation passes for this config ({} outside Remastered)."""
    if cfg.get("graphics_mode") != "remastered":
        return {}
    out = {}
    bloom = cfg.get("bloom", "medium")
    if bloom in BLOOM_LEVELS and bloom != "off":
        out["bloom"] = bloom
    for key, opts in POSTFX_OPTIONS.items():
        v = cfg.get(key, POSTFX_DEFAULTS[key])
        if v in opts and opts[v] is not None:
            out[key] = v
    return out


def write_postfx_preset(passes: dict) -> Path | None:
    """Write the user-stage preset for the active R2 passes; None when there are none.
    The shaders are copied next to it (preset paths resolve relative to the preset)."""
    chain = [(key, name, ins) for key, name, ins in POSTFX_PASSES if key in passes]
    if not chain:
        return None
    POSTFX_OUT.mkdir(parents=True, exist_ok=True)
    lines = ["pfx 1", "# Shadow Legacy Remastered (generated by tools/shadow.py; do not edit)"]
    for i, (key, name, ins) in enumerate(chain):
        shutil.copyfile(POSTFX_SRC / f"{name}.glsl", POSTFX_OUT / f"{name}.glsl")
        lines += [f"pass {name}", f"  shader {name}.glsl", f"  input u_src {'source' if i == 0 else 'previous'}"]
        lines += [f"  input u_{x} {x}" for x in ins]
        uni = {"u_stops": FSR_RCAS_STOPS} if name == "fsr_rcas" else POSTFX_OPTIONS[key][passes[key]]
        lines += [f"  uniform {u} {v}" for u, v in uni.items()]
    out = POSTFX_OUT / "remastered.pfx"
    text = "\n".join(lines) + "\n"
    if not out.is_file() or out.read_text(encoding="utf-8") != text:
        out.write_text(text, encoding="utf-8", newline="\n")
    return out
# HD texture packs (R4): the framework's DuckStation-compatible pack system (built-in package
# psx.enhancement.hd-textures), switched per launch through the runtime's mods/state.toml. Packs
# hold retail-derived images and stay local (local/ is ignored; check_repo_clean also blocks them).
TEXTURE_PACKS = ROOT / "local" / "texture-packs"
HD_PACKAGE, HD_FEATURE = "psx.enhancement.hd-textures", "hd-textures"
REALESRGAN = ROOT / "local" / "tools" / "realesrgan" / "realesrgan-ncnn-vulkan.exe"


def texture_pack_dir(game: str) -> Path:
    return TEXTURE_PACKS / GAMES[game]["serial"]


def hd_texture_mode(cfg: dict) -> tuple[bool, bool]:
    """(show replacements, dump originals). Replacements are a Remastered effect; dumping (to
    make a pack) works in Enhanced and Remastered. Classic never touches textures."""
    mode = cfg.get("graphics_mode", "enhanced")
    repl = mode == "remastered" and cfg.get("hd_textures", "off") == "on"
    dump = mode != "classic" and cfg.get("texture_dump", "off") == "on"
    return repl, dump


# Replacement character models (R6b Tenchu 1, R6c Tenchu 2): packs in local/packs/<id>/
# (tools/assets/packs.py), built per game into local/packs/<id>/<game>/*.slm and loaded by
# patches/common/model_replace.c. Generated packs come from the player's disc and stay local.
PACKS = ROOT / "local" / "packs"
MODEL_PACKS = {"off": "Original (game)", "enhanced-auto": "Enhanced (generated)",
               "mannequin-test": "Mannequin (test)", "original": "Original (round-trip check)",
               "modern": "Modern (MPFB, needs Character lighting)"}   # R6g: SLM4, host renderer only
ASSET_GAMES = ("tenchu1", "tenchu2")
ASSET_GENERATORS = {"tenchu1": "t1_generate.py", "tenchu2": "t2_generate.py"}


def model_pack_dir(cfg: dict, game: str) -> Path | None:
    """Built pack folder for this launch, or None (option off, other game, not built)."""
    pid = cfg.get("model_pack", "off")
    if cfg.get("graphics_mode") != "remastered" or pid == "off" or game not in ASSET_GAMES:
        return None
    d = PACKS / pid / game
    return d if d.is_dir() and any(d.glob("*.slm")) else None


def asset_status(game: str) -> dict:
    models = ROOT / "local" / "assets" / game / "models"
    rep = models / "report.json"
    st = {"supported": game in ASSET_GAMES, "characters": 0, "weapons": 0, "packs": {}}
    if rep.is_file():
        try:
            r = json.loads(rep.read_text(encoding="utf-8"))
            st["characters"], st["weapons"] = len(r.get("characters", {})), len(r.get("weapons", {}))
        except (OSError, ValueError):
            pass
    for pid in MODEL_PACKS:
        d = PACKS / pid / game
        if d.is_dir():
            st["packs"][pid] = len(list(d.glob("*.slm")))
    st["folder"] = winpath(ROOT / "local" / "assets" / game)
    return st


_TEXUPLOAD = re.compile(r"texupload-(\w+)-([0-9A-Fa-f]{16})-([0-9A-Fa-f]{16})-(\d+x\d+)-(\d+)-(\d+)-(\d+)x(\d+)-")


def redundant_textures(dumps: Path) -> set:
    """Collected textures that must not get their own replacement: the same upload (same content
    and palette) collected again with a smaller sub-rectangle inside a bigger one. The game draws
    such textures in parts (Tenchu 2's story and briefing text is revealed letter by letter, faces
    and cloth are sampled in different areas), and the runtime then composites every replacement
    of that upload that overlaps the draw: overlapping, separately upscaled copies garbled the
    text (user reports 2026-12-01/02). Only the largest rectangle of each upload keeps its
    replacement, which covers the others. Returns paths relative to dumps/."""
    groups: dict = {}
    for p in dumps.rglob("*.png") if dumps.is_dir() else []:
        m = _TEXUPLOAD.match(p.name)
        if m:
            key = (m.group(1), m.group(2).upper(), m.group(3).upper(), m.group(4))
            x, y, w, h = (int(m.group(i)) for i in (5, 6, 7, 8))
            groups.setdefault(key, []).append((p, (x, y, x + w, y + h)))
    out = set()
    for items in groups.values():
        for p, r in items:
            if any(q is not p and o[0] <= r[0] and o[1] <= r[1] and o[2] >= r[2] and o[3] >= r[3]
                   and (o != r) for q, o in items):
                out.add(p.relative_to(dumps))
    return out


def text_like(dump: Path) -> bool:
    """A collected texture that is mostly transparent with white / grey strokes: text pages
    (Tenchu 2's story kanji and briefing, menu captions, copyright lines, font sheets) and a few
    plain 2D overlays. AI upscaling makes thin letters blotchy, and the game's own pixels read
    best (user report 2026-12-02), so these keep their native look."""
    from PIL import Image, ImageChops
    im = Image.open(dump).convert("RGBA")
    w, h = im.size
    if w * h < 32 * 32:
        return False
    alpha_hist = im.getchannel("A").histogram()
    a = im.getchannel("A").point(lambda v: 255 if v > 0 else 0)
    visible = a.histogram()[255]
    if visible == 0:
        return False
    _h, sat, val = im.convert("RGB").convert("HSV").split()
    s_on = sat.point(lambda v: 255 if v > 60 else 0)
    v_on = val.point(lambda v: 255 if v > 40 else 0)
    coloured = ImageChops.multiply(ImageChops.multiply(s_on, v_on), a).histogram()[255]
    if visible <= 0.5 * w * h:
        if coloured < 0.25 * visible:
            return True
        # A line of text with a coloured caption (Tenchu 1's item name + description strip).
        return w >= 4 * h and h <= 64
    # Blended title / caption overlays: mostly semi-transparent, grey, wide (Tenchu 1's
    # "TENCHU", "STEALTH ASSASSINS", "START", "CHARACTER"; name labels). Upscaled, their letter
    # boxes showed rough dark edges against the fire (user report 2026-12-02). Square world
    # tiles (Tenchu 2 marks many semi-transparent) and coloured art stay HD.
    semi = sum(alpha_hist[1:255])
    return semi >= 0.5 * visible and coloured < 0.25 * visible and w >= 96 and w >= 2 * h


TEXT_RULE_VERSION = 3   # bump when text_like changes: cached classes are recomputed


def native_textures(dumps: Path) -> set:
    """Collected textures that keep the game's own pixels (no HD replacement): covered
    sub-rectangles (redundant_textures) and text-like ones. The text test is cached per file
    name (names carry the content hash) in dumps/../texture-classes.json."""
    out = redundant_textures(dumps)
    if not dumps.is_dir():
        return out
    cache_file = dumps.parent / "texture-classes.json"
    try:
        stored = json.loads(cache_file.read_text(encoding="utf-8"))
        cache = stored.get("classes", {}) if stored.get("version") == TEXT_RULE_VERSION else {}
    except (OSError, ValueError, AttributeError):
        cache = {}
    changed = not cache
    for p in dumps.rglob("*.png"):
        rel = p.relative_to(dumps)
        key = rel.as_posix()
        if key not in cache:
            try:
                cache[key] = "text" if text_like(p) else "art"
            except OSError:
                continue
            changed = True
        if cache[key] == "text":
            out.add(rel)
    if changed:
        try:
            cache_file.write_text(json.dumps({"version": TEXT_RULE_VERSION, "classes": cache}, indent=0,
                                             sort_keys=True), encoding="utf-8")
        except OSError:
            pass
    return out


def prune_native_textures(game: str) -> int:
    """Move replacements of textures that keep their native look (above) out of the active pack
    into replacements-native/ (kept, not deleted). Folders of earlier rules
    (replacements-dynamic/, replacements-redundant/) are sorted back: what the current rule
    allows returns to replacements/. Returns how many moved out of replacements/."""
    pack = texture_pack_dir(game)
    repl, aside = pack / "replacements", pack / "replacements-native"
    keep_native = native_textures(pack / "dumps")
    for old in (pack / "replacements-dynamic", pack / "replacements-redundant"):
        if old.is_dir():
            for f in [f for f in old.rglob("*") if f.is_file()]:
                rel = f.relative_to(old)
                dst = (aside if rel in keep_native else repl) / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(f, dst)
            shutil.rmtree(old, ignore_errors=True)
    moved = 0
    for rel in keep_native:
        src = repl / rel
        if src.is_file():
            dst = aside / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)
            moved += 1
    return moved


def texture_status(game: str) -> dict:
    """Counts for the launcher: collected originals, installed replacements, how many collected
    ones have no replacement yet (native ones never get one), and whether the upscaler is present."""
    pack = texture_pack_dir(game)
    dumps = {p.relative_to(pack / "dumps") for p in (pack / "dumps").rglob("*.png")} if (pack / "dumps").is_dir() else set()
    repl = {p.relative_to(pack / "replacements") for p in (pack / "replacements").rglob("*")
            if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")} if (pack / "replacements").is_dir() else set()
    nat = native_textures(pack / "dumps")
    return {"pack": winpath(pack), "dumps": len(dumps), "replacements": len(repl),
            "new": len(dumps - repl - nat), "native": len(nat), "upscaler": REALESRGAN.is_file()}


def _toml_scalar(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    return json.dumps(str(v), ensure_ascii=False)   # JSON string escapes are valid TOML basic strings


def apply_hd_textures(exe_dir: Path, game: str, cfg: dict) -> None:
    """Enable/disable the HD texture feature in <exe_dir>/mods/state.toml for this launch, keeping
    every other entry (the in-game Mods menu writes the same file)."""
    import tomllib
    repl, dump = hd_texture_mode(cfg)
    if repl:
        try:
            prune_native_textures(game)       # text and covered sub-rectangles stay native
        except OSError:
            pass
    path = exe_dir / "mods" / "state.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        data = {}
    feats = list(data.get("feature", []))
    entry = next((f for f in feats if f.get("package_id") == HD_PACKAGE and f.get("id") == HD_FEATURE), None)
    on = repl or dump
    if not on and (entry is None or not entry.get("enabled")):
        return
    if on:
        pack = texture_pack_dir(game)
        for sub in ("replacements", "dumps"):
            (pack / sub).mkdir(parents=True, exist_ok=True)
        new = {"package_id": HD_PACKAGE, "id": HD_FEATURE, "enabled": True,
               "values": {"replacements": "true" if repl else "false", "dump": "true" if dump else "false"},
               "resources": {"pack": str(pack)}}
        feats = [new if f is entry else f for f in feats] if entry is not None else feats + [new]
    else:
        entry["enabled"] = False
    pkgs = list(data.get("package", []))
    if not any(p.get("id") == HD_PACKAGE for p in pkgs):
        pkgs.append({"id": HD_PACKAGE})
    out = [f"format_version = {int(data.get('format_version', 2))}"]
    for table in ("quick_mods", "sources"):
        if data.get(table):
            out += ["", f"[{table}]"] + [f"{_toml_scalar(k)} = {_toml_scalar(v)}" for k, v in data[table].items()]
    for p in pkgs:
        out += ["", "[[package]]"] + [f"{k} = {_toml_scalar(v)}" for k, v in p.items() if k != "values"]
        if p.get("values"):
            out += ["[package.values]"] + [f"{k} = {_toml_scalar(v)}" for k, v in p["values"].items()]
    for f in feats:
        out += ["", "[[feature]]"] + [f"{k} = {_toml_scalar(f[k])}" for k in ("package_id", "id", "enabled") if k in f]
        for sub in ("values", "resources"):
            if f.get(sub):
                out += [f"[feature.{sub}]"] + [f"{k} = {_toml_scalar(v)}" for k, v in f[sub].items()]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".toml.shadow-tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


DEFAULT_CONFIG = {
    "version": 1,
    "bios": None,
    "profile": "default",
    "profiles": ["default"],
    "graphics_mode": "enhanced",
    "internal_resolution": "2x",
    "antialiasing": "fxaa",          # Enhanced only: off | fxaa | fxaa_hq
    "texture_filtering": "bilinear", # Enhanced only: nearest | bilinear
    "dithering": "off",              # Enhanced only: off | fine | original (Classic: original)
    "texture_lod": "off",            # Enhanced only: off | mipmap | 4x | 8x | 16x (mip emulation + anisotropic taps)
    "aspect_ratio": "4:3",           # Enhanced only: 4:3 | 16:9 | 21:9 (native-wide, per-title fragments)
    "pgxp": "off",                   # Enhanced only: off | on (sub-pixel geometry, perspective textures)
    "smooth_motion": "off",          # Enhanced only: off | on (generated in-between frames, render thread)
    "draw_distance": "off",          # Enhanced only: off | on (farther map + fog; mod-immediate variant)
    "hd_textures": "off",            # Remastered only: off | on (local pack, local/texture-packs/<serial>)
    "texture_dump": "off",           # Enhanced/Remastered: off | on (collect originals while playing)
    "model_pack": "off",             # Remastered, Tenchu 1: off | enhanced-auto | mannequin-test | original
    "character_lighting": "off",     # Remastered with a model pack: off | on (R6d host scene layer; both games)
    "character_materials": "on",     # with Character lighting: on | off (R6e generated surface maps of the pack)
    "fullscreen": "on",              # on (borderless full screen, this run only) | off (window)
    "right_stick_look": "on",        # on: right stick = hold L1 + direction (look) | off: original map
    "deadzone": "10",                # stick dead zone, percent of travel (runtime default ~10%)
    "rumble": "100",                 # vibration strength, percent (0 = off; 100 = as the game sends)
    "stick_sensitivity": "100",      # stick travel outside the dead zone, percent (100 = original)
    "analog_move": "off",            # on: left stick = direction relative to the view (not tank controls)
    "volume": "100",                 # master volume, percent (host output only)
    "bloom": "medium",               # Remastered only: off | low | medium | high
    "display_sync": "fixed",         # Enhanced/Remastered: fixed (match display) | vrr (G-Sync/FreeSync)
    "games": {},
}


# ---------------------------------------------------------------- helpers
def winpath(p) -> str:
    """Display/pass-through form with Windows separators (MSYS2 Python keeps '/')."""
    return os.path.normpath(str(p)).replace("/", "\\")


def emit(line: str) -> None:
    print(line, flush=True)


def progress(stage: str, pct: float) -> None:
    emit(f"@@progress {stage} {max(0, min(100, int(pct)))}")


def result(obj: dict, code: int = 0) -> int:
    emit("@@result " + json.dumps(obj))
    return code


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG.is_file():
        try:
            cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            backup = CONFIG.with_suffix(f".corrupt-{int(time.time())}.json")
            shutil.copy2(CONFIG, backup)
            emit(f"warning: config was unreadable; kept a copy at {backup}")
    return cfg


def save_config(cfg: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    tmp.replace(CONFIG)


def build_dir(game: str) -> Path:
    return ROOT / "local" / "b" / f"{game}-{BUILD_TYPE}"


def saves_dir(cfg: dict, game: str) -> Path:
    # "default" keeps the pre-launcher location so existing saves stay where they are.
    if cfg["profile"] == "default":
        return ROOT / "local" / "saves" / game
    return ROOT / "local" / "saves" / "profiles" / cfg["profile"] / game


def game_state(cfg: dict, game: str) -> dict:
    g = GAMES[game]
    gd = ROOT / "games" / game
    entry = cfg["games"].get(game, {})
    exe = build_dir(game) / g["exe"]
    st = {
        "id": game, "title": g["title"], "year": g["year"], "serial": g["serial"], "kanji": g["kanji"],
        "tagline": g["tagline"],
        "source_present": (gd / "game.toml").is_file(),
        "disc_registered": bool(entry.get("cue")),
        "disc_verified": bool(entry.get("verified")),
        "disc_cue": entry.get("cue"),
        "staged": (gd / "disc" / g["staged_cue"]).is_file(),
        "generated": (gd / "generated" / g["dispatch"]).is_file(),
        "built": exe.is_file(),
        "exe": winpath(exe),
        "saves": winpath(saves_dir(cfg, game)),
        "last_run": entry.get("last_run"),
        "textures": texture_status(game),
        "assets": asset_status(game),
    }
    st["ready"] = st["built"] and st["staged"] and bool(cfg.get("bios"))
    if not st["source_present"]:
        st["state"] = "unavailable"
    elif st["ready"]:
        st["state"] = "ready"
    elif st["disc_verified"] or st["staged"]:
        st["state"] = "needs_build"
    else:
        st["state"] = "needs_disc"
    return st


def stream(cmd: list[str], cwd: Path, stage: str, log: Path, env: dict | None = None) -> int:
    """Run a command, stream its output, translate ninja '[n/m]' into progress."""
    log.parent.mkdir(parents=True, exist_ok=True)
    emit(f"$ {' '.join(cmd)}")
    with log.open("w", encoding="utf-8") as lf:
        p = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env=env, encoding="utf-8", errors="replace")
        assert p.stdout is not None
        for line in p.stdout:
            line = line.rstrip()
            lf.write(line + "\n")
            m = re.match(r"\[(\d+)/(\d+)\]", line)
            if m:
                progress(stage, 100 * int(m.group(1)) / int(m.group(2)))
            emit(line)
        return p.wait()


def msys(args: list[str]) -> list[str]:
    return [str(MSYS_BASH), "-l", str(ROOT / "scripts" / "msys.sh"), *args]


def msys_env() -> dict:
    env = dict(os.environ)
    env["MSYSTEM"] = "MINGW64"
    env["CHERE_INVOKING"] = "1"
    return env


# ---------------------------------------------------------------- commands
def cmd_status(_a) -> int:
    cfg = load_config()
    bios_ok = bool(cfg.get("bios")) and Path(cfg["bios"]).is_file()
    out = {"root": winpath(ROOT), "config": cfg, "bios_ok": bios_ok,
           "games": [game_state(cfg, g) for g in GAMES],
           "graphics_modes": ["classic", "enhanced"]}
    print(json.dumps(out, indent=2))
    return 0


def cmd_import_bios(a) -> int:
    cfg = load_config()
    progress("verify", 10)
    r = verify_inputs.verify_bios(Path(a.path))
    for e in r["errors"]:
        emit(f"ERROR: {e}")
    if not r["ok"]:
        return result({"ok": False, "errors": r["errors"]}, 1)
    cfg["bios"] = str(Path(a.path).resolve())
    save_config(cfg)
    progress("verify", 100)
    emit(f"BIOS accepted: {r.get('identified_as')}")
    return result({"ok": True, "bios": cfg["bios"], "identified_as": r.get("identified_as")})


def cmd_import_disc(a) -> int:
    cfg = load_config()
    if a.game not in GAMES:
        return result({"ok": False, "errors": [f"unknown game {a.game}"]}, 2)
    emit(f"Verifying {a.cue} (reads the whole image; ~10-20 s) ...")
    progress("verify", 5)
    r = verify_inputs.verify_disc(Path(a.cue))
    progress("verify", 100)
    errors = list(r["errors"])
    ident = r.get("identified_as", {})
    if r["ok"] and ident.get("game_id") != a.game:
        errors.append(f"This disc is {ident.get('title')}, not {GAMES[a.game]['title']}.")
    for e in errors:
        emit(f"ERROR: {e}")
    if errors:
        return result({"ok": False, "errors": errors}, 1)
    cfg["games"].setdefault(a.game, {})
    cfg["games"][a.game].update({"cue": str(Path(a.cue).resolve()),
                                  "verified": {"sha1": r["hashes"]["sha1"], "revision": ident["revision"],
                                               "date": dt.datetime.now().isoformat(timespec="seconds")}})
    save_config(cfg)
    emit(f"Disc accepted: {ident['title']} {ident['serial']} {ident['revision']}")
    return result({"ok": True, "game": a.game, "identified_as": ident})


def cmd_build(a) -> int:
    cfg = load_config()
    g = GAMES.get(a.game)
    if not g:
        return result({"ok": False, "errors": [f"unknown game {a.game}"]}, 2)
    gd = ROOT / "games" / a.game
    rep = ROOT / "local" / "reports" / a.game
    entry = cfg["games"].get(a.game, {})
    if not (gd / "game.toml").is_file():
        return result({"ok": False, "errors": ["game sources missing: run git submodule update --init --recursive"]}, 1)
    if not MSYS_BASH.is_file():
        return result({"ok": False, "errors": ["MSYS2 toolchain not found at C:\\msys64 (see BUILD.md)"]}, 1)
    staged = gd / "disc" / g["staged_cue"]
    if not entry.get("cue") and not staged.is_file():
        return result({"ok": False, "errors": ["import the disc first"]}, 1)
    t0 = time.time()
    need_gen = a.repair or not (gd / "generated" / g["dispatch"]).is_file() or not staged.is_file()
    if need_gen:
        disc = entry.get("cue") or str(staged)
        emit("Generating native code from your disc (stage 1/2) ...")
        progress("generate", 1)
        rc = stream(msys(["python3", "psxrecomp/psxrecomp_cli.py", "generate", "--config", "game.toml",
                          "--project-root", ".", "--disc", disc, "--no-toolchain-download"]),
                    gd, "generate", rep / "generate.log", msys_env())
        if rc != 0:
            return result({"ok": False, "errors": [f"generate failed (exit {rc}); see {rep / 'generate.log'}"]}, 1)
    progress("generate", 100)
    # Native code for the title's secondary executables (MAIN/GAME.EXE etc.), from the disc.
    profile = ROOT / "patches" / a.game / "aot" / "overlays.json"
    if profile.is_file() and (need_gen or not (gd / "generated" / "overlays_static.c").is_file()):
        emit("Compiling the game's executables to native code (stage 2/3, ~5-10 min) ...")
        progress("native", 5)
        rc = stream(msys([str(ROOT / "scripts" / "aot_static.sh"), a.game, "static"]),
                    ROOT, "native", rep / "aot_static_run.log", msys_env())
        if rc != 0:
            return result({"ok": False, "errors": [f"native code compile failed (exit {rc}); see {rep / 'aot_static.log'}"]}, 1)
    progress("native", 100)
    b = build_dir(a.game)
    if a.repair and b.exists():
        emit(f"Repair: removing build directory {b}")
        shutil.rmtree(b)
    emit("Compiling (stage 3/3) ...")
    rc = stream(msys(["cmake", "-S", str(gd), "-B", str(b), "-G", "Ninja", f"-DCMAKE_BUILD_TYPE={BUILD_TYPE}",
                      f"-DCMAKE_PROJECT_INCLUDE={ROOT / 'patches' / 'common' / 'inject.cmake'}",
                      # PGXP hook flavour: identical to base while PGXP is off (docs/phase5/PGXP_TENCHU.md)
                      "-DSHADOW_LEGACY_PGXP=ON"]),
                ROOT, "configure", rep / f"configure-{BUILD_TYPE}.log", msys_env())
    if rc == 0:
        # The native shard has 40-65 MB C units; 4 jobs keeps gcc within 16 GB of RAM.
        rc = stream(msys(["cmake", "--build", str(b), "--target", "psx-runtime", "-j", "4"]),
                    ROOT, "compile", rep / f"build-{BUILD_TYPE}.log", msys_env())
    if rc != 0:
        return result({"ok": False, "errors": [f"build failed (exit {rc}); see {rep}"]}, 1)
    progress("compile", 100)
    secs = int(time.time() - t0)
    emit(f"Build complete in {secs} s")
    return result({"ok": True, "game": a.game, "exe": str(b / g["exe"]), "seconds": secs})


# Controller "right stick looks" (both games: holding L1 + a direction is the look view). The
# runtime's gamepad map lives in input.ini next to the executable; each PSX button lists the
# sources that press it. With look on, L1 and the D-pad directions also list the right-stick
# directions. Only the launcher's keys are rewritten; everything else in the file is kept.
_LOOK_EXTRA = {"l1": "rightx-, rightx+, righty-, righty+", "up": "righty-", "down": "righty+",
               "left": "rightx-", "right": "rightx+"}

# Button remapping (launcher Controls page; docs/phase5/BUTTON_REMAPPING.md). One shared map for
# both games, stored in the launcher config and written into the runtime's own files at launch:
#  - controller: input.ini [mapping], one SDL controller button per PlayStation button. The D-pad
#    and sticks keep their places (directions are not remappable on the pad).
#  - keyboard: keybinds.ini [player1], one key per button; a direction key also drives the
#    matching left-stick direction (Tenchu 2's analog pad), as the runtime's defaults do.
# Defaults are the runtime's own defaults, so an untouched map changes nothing.
PAD_BUTTONS = ["cross", "circle", "square", "triangle", "l1", "r1", "l2", "r2", "l3", "r3", "start", "select"]
KEY_BUTTONS = ["up", "down", "left", "right"] + PAD_BUTTONS
PAD_DEFAULTS = {"cross": "a", "circle": "b", "square": "x", "triangle": "y", "l1": "leftshoulder",
                "r1": "rightshoulder", "l2": "lefttrigger", "r2": "righttrigger", "l3": "leftstick",
                "r3": "rightstick", "start": "start", "select": "back"}
KEY_DEFAULTS = {"up": "Up", "down": "Down", "left": "Left", "right": "Right", "cross": "X", "circle": "S",
                "square": "Z", "triangle": "A", "l1": "Q", "r1": "W", "l2": "E", "r2": "R", "l3": "T",
                "r3": "Y", "start": "Return", "select": "Right Shift"}
# SDL game-controller button names the runtime's input.ini parser accepts (guide = system button).
PAD_SOURCES = {"a", "b", "x", "y", "back", "start", "leftshoulder", "rightshoulder", "lefttrigger",
               "righttrigger", "leftstick", "rightstick", "misc1", "paddle1", "paddle2", "paddle3",
               "paddle4", "touchpad"}
# Keys the runtime keeps for itself (menus, save states, fast forward, full screen, ...).
KEY_RESERVED = {f"f{i}" for i in range(1, 13)} | {"tab", "escape", "left alt", "right alt", "left gui",
                                                   "right gui"}   # Alt+Enter / Alt+Tab, Windows key


def controls(cfg: dict) -> dict:
    """The effective map: defaults overlaid with the player's saved choices (invalid ones dropped)."""
    saved = cfg.get("controls") or {}
    pad = dict(PAD_DEFAULTS)
    pad.update({k: v for k, v in (saved.get("pad") or {}).items() if k in pad and v in PAD_SOURCES})
    keys = dict(KEY_DEFAULTS)
    keys.update({k: v for k, v in (saved.get("keys") or {}).items()
                 if k in keys and isinstance(v, str) and valid_key_name(v)})
    return {"pad": pad, "keys": keys}


def valid_key_name(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9 '\-=\[\];,./\\`+*]{1,24}", name)) and name.lower() not in KEY_RESERVED


def remap(cfg: dict, device: str, button: str, source: str) -> dict:
    """Bind `source` to `button`; a button that already had it takes over `button`'s old source,
    so every button stays reachable and nothing is bound twice."""
    m = controls(cfg)[device]
    old = m[button]
    for b, s in m.items():
        if b != button and s.lower() == source.lower():
            m[b] = old
    m[button] = source
    cfg.setdefault("controls", {})[device] = m
    return m


def _merge_ini(path: Path, section: str, want: dict, header: str = "") -> None:
    """Rewrite only the `want` keys of [section]; every other line is kept as it was."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else (
        header.splitlines())
    out, cur, seen, have = [], "", set(), False
    for raw in lines:
        s = raw.strip()
        if s.startswith("[") and s.endswith("]"):
            if cur == section:   # add any managed key the section lacked
                out += [f"{k} = {v}" for k, v in want.items() if k not in seen]
            cur = s[1:-1].strip().lower()
            have = have or cur == section
            out.append(raw)
            continue
        key = s.split("=", 1)[0].strip().lower() if "=" in s and not s.startswith((";", "#")) else ""
        if cur == section and key in want:
            if key not in seen:
                out.append(f"{key} = {want[key]}")
                seen.add(key)
        else:
            out.append(raw)
    if cur == section:
        out += [f"{k} = {v}" for k, v in want.items() if k not in seen]
    if not have:
        out += ["", f"[{section}]"] + [f"{k} = {v}" for k, v in want.items()]
    text = "\n".join(out) + "\n"
    if not path.is_file() or path.read_text(encoding="utf-8", errors="replace") != text:
        path.write_text(text, encoding="utf-8", newline="\n")


RIGHT_STICK = ("on", "off", "orbit")   # look (hold L1 + direction) | original | orbit camera


def right_stick_mode(cfg: dict) -> str:
    """Effective right-stick use. Orbit is Enhanced-only; in Classic it falls back to look."""
    v = cfg.get("right_stick_look", "on")
    v = v if v in RIGHT_STICK else "on"
    if v == "orbit" and cfg.get("graphics_mode", "enhanced") == "classic":
        v = "on"
    return v


def pad_mapping(pad: dict, right_stick_look: bool) -> dict:
    want = {d: f"dp{d}" for d in ("up", "down", "left", "right")}
    want.update(pad)
    if right_stick_look:
        for k, extra in _LOOK_EXTRA.items():
            want[k] = f"{want[k]}, {extra}"
    return want


def key_mapping(keys: dict) -> dict:
    want = dict(keys)
    for d in ("up", "down", "left", "right"):
        want[f"ls_{d}"] = keys[d]
    return want


DEADZONES = ("0", "5", "10", "15", "20", "25", "30")
RUMBLE_LEVELS = ("0", "25", "50", "75", "100")
TEXTURE_LODS = ("off", "mipmap", "4x", "8x", "16x")
STICK_SENS = ("50", "75", "100", "125", "150", "200")
VOLUMES = tuple(str(v) for v in range(0, 101, 10))
ASPECTS = tuple(shadow_config.ASPECTS)   # 4:3, 16:9, 21:9 (docs/phase5/WIDESCREEN_TENCHU.md)


def deadzone_raw(cfg: dict) -> int:
    """Launcher percent -> the runtime's raw stick units (0..32767); 10% = 3277 = runtime default."""
    pct = cfg.get("deadzone", "10")
    pct = int(pct) if pct in DEADZONES else 10
    return (pct * 32767 + 50) // 100


def apply_input_map(exe_dir: Path, right_stick_look: bool, cfg: dict | None = None) -> None:
    cfg = cfg or {}
    m = controls(cfg)
    # Stick dead zone: the runtime takes it from settings.toml [controller] (over game.toml and
    # input.ini). p1_deadzone is written too: a per-player value would otherwise win.
    dz = deadzone_raw(cfg)
    _merge_ini(exe_dir / "settings.toml", "controller", {"deadzone": str(dz), "p1_deadzone": str(dz)},
               "# psxrecomp user settings. [controller] deadzone / p1_deadzone are managed by the\n"
               "# Shadow Legacy launcher (Controls) and rewritten at each launch.\n\nsettings_format = 2\n")
    _merge_ini(exe_dir / "input.ini", "mapping", pad_mapping(m["pad"], right_stick_look))
    _merge_ini(exe_dir / "keybinds.ini", "player1", key_mapping(m["keys"]),
               "# Keyboard keybinds. [player1] button keys are managed by the Shadow Legacy launcher\n"
               "# (Controls page) and rewritten at each launch; other entries keep the runtime defaults.\n")


def launch_args(cfg: dict, game: str) -> tuple[list[str], dict, Path]:
    g = GAMES[game]
    gd = ROOT / "games" / game
    exe = build_dir(game) / g["exe"]
    saves = saves_dir(cfg, game)
    saves.mkdir(parents=True, exist_ok=True)
    mode = cfg.get("graphics_mode", "enhanced")
    # Titles with a widescreen fragment run on the derived config (identity at 4:3, same native
    # build); the aspect is applied in Enhanced mode only. Classic is always the original 4:3.
    aspect = cfg.get("aspect_ratio", "4:3") if mode != "classic" else "4:3"
    if aspect not in ASPECTS:
        aspect = "4:3"   # unknown saved value: original framing
    # PGXP (anti-wobble, perspective-correct textures): Enhanced only, armed via the derived config.
    # Remastered's depth passes (ambient occlusion, depth fog) need its depth and 3D mask, so it
    # is armed for them too (presentation only, replays bit-identical; docs/phase5/PGXP_TENCHU.md).
    rp = remastered_passes(cfg)
    packdir = model_pack_dir(cfg, game)
    # Replacement models need PGXP (the swap keys on its per-vertex lookups) and its depth buffer.
    pgxp = mode != "classic" and (cfg.get("pgxp", "off") == "on"
                                  or any(k in rp for k in DEPTH_PASSES) or packdir is not None)
    toml = gd / "game.toml"
    if pgxp or (ROOT / "patches" / game / "widescreen.toml").is_file():
        toml = shadow_config.derive(game, aspect, pgxp)
    args = [str(exe), "--game", str(toml), "--disc", str(gd / "disc" / g["staged_cue"]),
            "--bios", cfg["bios"], "--memcard-dir", str(saves), "--no-launcher"]
    env = dict(os.environ)
    env["PATH"] = f"{MINGW_BIN};{env.get('PATH', '')}"  # MinGW runtime DLLs (developer builds, KI-008)
    env["SHADOW_ASPECT"] = aspect if toml.name != "game.toml" else "4:3"   # informational (logs/tests)
    env["SHADOW_PGXP"] = "on" if pgxp else "off"                           # informational
    env["PSX_INTERNAL_RESOLUTION"] = GRAPHICS_MODES.get(mode) or cfg.get("internal_resolution", "2x")
    # FSR 1 upscaling (Remastered R3): the upscaler picks the internal resolution from the
    # display height; fsr_grid.c (SHADOW_FSR) feeds the pass the real picture size.
    if "upscaling" in rp:
        env["PSX_INTERNAL_RESOLUTION"] = fsr_internal_resolution(rp["upscaling"])
    env["SHADOW_FSR"] = "1" if "upscaling" in rp else "0"
    if packdir is not None:
        env["SHADOW_MODEL_PACK"] = str(packdir)
    else:
        env.pop("SHADOW_MODEL_PACK", None)
    # Lit characters (R6d host scene layer, docs/phase6/R6D_HOST_SCENE.md): replacement models
    # drawn by our own renderer with per-pixel moonlight. Needs a model pack (and its depth).
    env["SHADOW_HOST_SCENE"] = "1" if (mode == "remastered" and packdir is not None
                                       and cfg.get("character_lighting", "off") == "on") else "0"
    # Generated materials (R6e, docs/phase6/R6E_MATERIALS.md): the pack's .slmat surface maps
    # (normal detail, roughness, metalness) on the lit characters. Inert without the lighting.
    env["SHADOW_HOST_MATERIALS"] = "0" if cfg.get("character_materials", "on") == "off" else "1,1,1"
    repl, dump = hd_texture_mode(cfg)   # applied via mods/state.toml (apply_hd_textures)
    env["SHADOW_HD_TEXTURES"] = ",".join(x for x, on in (("replace", repl), ("dump", dump)) if on) or "off"
    # Smooth motion (docs/phase5/SMOOTH_MOTION.md): the games run their logic at 30 fps; the
    # renderer draws in-between frames from recorded data (no game code re-runs). Needs the
    # render thread. Classic always shows only the game's own frames.
    smooth = mode != "classic" and cfg.get("smooth_motion", "off") == "on"
    env["PSX_FRAME_GEN"] = "1" if smooth else "0"
    if smooth:
        env["PSX_RENDER_THREAD"] = "1"
    env["SHADOW_SMOOTH_MOTION"] = "on" if smooth else "off"                # informational
    # Display sync (Phase 6 R1): "vrr" presents each frame when ready on G-Sync/FreeSync panels
    # (framework PSX_VSYNC=2); Smooth motion then targets the panel's maximum refresh. "fixed"
    # leaves the player's own setting (settings.toml) alone. Classic never changes it.
    if mode != "classic" and cfg.get("display_sync", "fixed") == "vrr":
        env["PSX_VSYNC"] = "2"
    else:
        env.pop("PSX_VSYNC", None)
    # Extended draw distance (docs/phase5/DRAW_DISTANCE.md): read by patches/common/draw_distance.c,
    # which selects the farther map variant at session start. Classic is always the original.
    far = mode != "classic" and cfg.get("draw_distance", "off") == "on"
    env["SHADOW_DRAW_DISTANCE"] = "1" if far else "0"
    # Full screen: the runtime's game mode (PSX_GAME_MODE=1) starts borderless full screen for
    # this run only, without rewriting the player's saved window setting (Alt+Enter toggles).
    # Right stick = look: Tenchu 1 via input.ini (cmd_launch), Tenchu 2 (analog pad) via the
    # right_stick_look.c pad transform, which reads this.
    # "orbit" (Enhanced only; docs/phase5/MODERN_CAMERA.md): modern_camera.c turns the view
    # around the player with the right stick instead; the look mapping is then off.
    rs = right_stick_mode(cfg)
    env["SHADOW_RIGHT_STICK_LOOK"] = "1" if rs == "on" else "0"
    env["SHADOW_MODERN_CAMERA"] = "1" if rs == "orbit" else "0"
    # Remastered Lighting: the camera hook sends the moon direction to the light pass.
    env["SHADOW_LIGHTING"] = "1" if "lighting" in rp else "0"
    # Left stick "Direction" (docs/phase5/ANALOG_MOVEMENT.md): run the way the stick points,
    # relative to the view, instead of tank controls. Optional, off by default.
    env["SHADOW_ANALOG_MOVE"] = "1" if cfg.get("analog_move", "off") == "on" else "0"
    # Vibration strength (pad_host.c scales the runtime's SDL rumble calls; host output only).
    env["SHADOW_RUMBLE"] = cfg.get("rumble", "100") if cfg.get("rumble", "100") in RUMBLE_LEVELS else "100"
    # Stick sensitivity (pad_host.c scales stick travel outside the dead zone, which it gets in
    # the same raw units the launcher writes to settings.toml) and master volume (host gain).
    sens = cfg.get("stick_sensitivity", "100")
    env["SHADOW_STICK_SENS"] = sens if sens in STICK_SENS else "100"
    env["SHADOW_STICK_DZ"] = str(deadzone_raw(cfg))
    vol = cfg.get("volume", "100")
    env["SHADOW_VOLUME"] = vol if vol in VOLUMES else "100"
    if cfg.get("fullscreen", "on") == "on":
        env["PSX_GAME_MODE"] = "1"
    else:
        env.pop("PSX_GAME_MODE", None)
    if mode == "classic":   # original presentation: no post AA, point-sampled textures, PS1 dither
        env["PSX_AA_MODE"], env["PSX_TEXTURE_FILTER"], env["PSX_DITHERING"] = "off", "0", DITHERING["original"]
    else:
        env["PSX_AA_MODE"] = cfg.get("antialiasing", "fxaa")
        env["PSX_TEXTURE_FILTER"] = "1" if cfg.get("texture_filtering", "bilinear") == "bilinear" else "0"
        # The PS1's 4x4 dither on shaded polygons, enlarged by the internal resolution and then
        # sharpened, showed as a grid of lines on characters and the HUD (user report 2026-12-02).
        env["PSX_DITHERING"] = DITHERING.get(cfg.get("dithering", "off"), "0")
    # Distant-texture detail (framework [video] texture_lod / anisotropic_filtering; GL renderer,
    # presentation only): "mipmap" averages a texel box the size of the screen footprint,
    # "Nx" adds up to N taps along the footprint's long axis. Classic and "off" keep the faithful path.
    lod = cfg.get("texture_lod", "off") if mode != "classic" else "off"
    lod = lod if lod in TEXTURE_LODS else "off"
    env["PSX_TEXTURE_LOD"] = "0" if lod == "off" else "1"
    env["PSX_ANISO"] = lod[:-1] if lod.endswith("x") else "1"
    # Remastered (Phase 6): Enhanced plus presentation-only post passes. The upstream game.toml
    # already selects the OpenGL renderer, which these passes need. Outside Remastered nothing is
    # set, so Classic/Enhanced keep the framework defaults (bloom 0).
    passes = remastered_passes(cfg)
    if env.get("SHADOW_HOST_SCENE") == "1":
        passes["character_shadows"] = "on"      # their shadows on the world (post pass)
    env["SHADOW_REMASTERED"] = ",".join(f"{k}={v}" for k, v in passes.items()) if mode == "remastered" else ""
    if mode == "remastered":
        env["PSX_BLOOM"] = BLOOM_LEVELS[passes["bloom"]] if "bloom" in passes else "0"
        pfx = write_postfx_preset(passes)
        if pfx:
            env["PSX_POST_SHADER"] = str(pfx)
        else:
            env.pop("PSX_POST_SHADER", None)
        # AO and depth fog read the framework's depth input, which is built from the PGXP
        # depth buffer (DuckStation-style depth test for opaque 3D; no visible change measured
        # on its own, 2026-12-01). Presentation only.
        if any(k in passes for k in DEPTH_PASSES) or packdir is not None:
            env["PSX_PGXP_DEPTH"] = "1"
        else:
            env.pop("PSX_PGXP_DEPTH", None)
    else:
        env.pop("PSX_BLOOM", None)
        env.pop("PSX_POST_SHADER", None)
        env.pop("PSX_PGXP_DEPTH", None)
    return args, env, exe.parent


def cmd_launch(a) -> int:
    cfg = load_config()
    st = game_state(cfg, a.game)
    if not st["ready"]:
        missing = [k for k in ("built", "staged") if not st[k]] + ([] if cfg.get("bios") else ["bios"])
        return result({"ok": False, "errors": [f"not ready: missing {', '.join(missing)}"]}, 1)
    args, env, cwd = launch_args(cfg, a.game)
    apply_input_map(cwd, right_stick_mode(cfg) == "on", cfg)
    apply_hd_textures(cwd, a.game, cfg)
    CRASHES.mkdir(parents=True, exist_ok=True)
    log = STATE / f"last_run_{a.game}.log"
    emit(f"Launching {GAMES[a.game]['title']} (profile {cfg['profile']}, {cfg['graphics_mode']}, "
         f"internal resolution {env['PSX_INTERNAL_RESOLUTION']}, AA {env['PSX_AA_MODE']}, "
         f"texture filter {env['PSX_TEXTURE_FILTER']}, texture LOD {env['PSX_TEXTURE_LOD']}, "
         f"dithering {env['PSX_DITHERING']}"
         f"/aniso {env['PSX_ANISO']}, aspect {env['SHADOW_ASPECT']}, "
         f"PGXP {env['SHADOW_PGXP']}, smooth motion {env['SHADOW_SMOOTH_MOTION']}, "
         f"draw distance {'far' if env['SHADOW_DRAW_DISTANCE'] == '1' else 'original'}"
         + (f", Remastered passes: {env['SHADOW_REMASTERED'] or 'none'}" if cfg["graphics_mode"] == "remastered" else "")
         + ")")
    t0 = time.time()
    with log.open("wb") as lf:
        p = subprocess.Popen(args, cwd=str(cwd), env=env, stdout=lf, stderr=subprocess.STDOUT)
    started = dt.datetime.now().isoformat(timespec="seconds")
    cfg["games"].setdefault(a.game, {})["last_run"] = {"started": started, "profile": cfg["profile"]}
    save_config(cfg)
    if not a.wait:
        return result({"ok": True, "pid": p.pid})
    code = p.wait()
    secs = round(time.time() - t0, 1)
    info = {"ok": code == 0, "game": a.game, "exit_code": code, "seconds": secs, "log": str(log)}
    cfg = load_config()
    cfg["games"].setdefault(a.game, {})["last_run"] = {"started": started, "profile": cfg["profile"],
                                                        "exit_code": code, "seconds": secs}
    save_config(cfg)
    if code != 0:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        report = {"game": a.game, "exit_code": code, "exit_hex": f"0x{code & 0xffffffff:08X}",
                  "seconds": secs, "argv": args,
                  "log_tail": log.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]}
        rr = cwd / "psx_last_run_report.json"
        if rr.is_file():
            report["run_report"] = rr.read_text(encoding="utf-8", errors="replace")[:20000]
        path = CRASHES / f"{stamp}_{a.game}.json"
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        info["crash_report"] = str(path)
        emit(f"Game exited with code {report['exit_hex']}; crash report saved to {path}")
    return result(info, 0 if code == 0 else 1)


def cmd_textures(a) -> int:
    """HD texture packs (R4): status, or upscale the collected originals into the pack."""
    if a.op == "status":
        return result({"ok": True, **texture_status(a.game)})
    if not REALESRGAN.is_file():
        return result({"ok": False, "errors": [f"upscaler not installed ({winpath(REALESRGAN)}); "
                                                "see docs/phase6/HD_TEXTURES.md"]}, 2)
    st = texture_status(a.game)
    if st["new"] == 0:
        emit("No new collected textures to upscale.")
        return result({"ok": True, **st})
    emit(f"Upscaling {st['new']} collected textures with Real-ESRGAN (4x) ...")
    cmd = [sys.executable, "-I", str(ROOT / "tools" / "texture_upscale.py"), a.game]
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    for line in (p.stdout or "").splitlines():
        emit(line)
    return result({"ok": p.returncode == 0, **texture_status(a.game),
                   **({} if p.returncode == 0 else {"errors": [(p.stdout or p.stderr or "")[-400:]]})},
                  0 if p.returncode == 0 else 1)


def cmd_assets(a) -> int:
    """Generate the game's local 3D assets and replacement packs from the player's disc."""
    if a.game not in ASSET_GAMES:
        return result({"ok": False, "errors": [f"{a.game}: 3D asset extraction is not supported yet"]}, 2)
    if not (ROOT / "games" / a.game / "disc").is_dir():
        return result({"ok": False, "errors": ["import and verify the disc first"]}, 2)
    emit("Generating 3D assets from your disc (extract, export, packs) ...")
    cmd = [sys.executable, "-I", str(ROOT / "tools" / "assets" / ASSET_GENERATORS[a.game])]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    last = ""
    for line in p.stdout:
        line = line.rstrip()
        if line.startswith("@@progress "):
            _tag, rest = line.split(" ", 1)
            stage, pct = rest.rsplit(" ", 1)
            progress(stage, float(pct))
        elif line:
            emit(line)
            last = line
    rc = p.wait()
    return result({"ok": rc == 0, **asset_status(a.game), **({} if rc == 0 else {"errors": [last[-400:]]})},
                  0 if rc == 0 else 1)


def cmd_packs(a) -> int:
    sys.path.insert(0, str(ROOT / "tools" / "assets"))
    import packs as P  # noqa: E402
    if a.op == "list":
        return result({"ok": True, "packs": P.listing()})
    if not a.id:
        return result({"ok": False, "errors": ["pack id required"]}, 2)
    try:
        r = P.build(a.id)
    except SystemExit as e:
        return result({"ok": False, "errors": [str(e)]}, 1)
    return result({"ok": not r["failed"], **r}, 0 if not r["failed"] else 1)


def cmd_config(a) -> int:
    cfg = load_config()
    if a.op == "get":
        print(json.dumps(cfg.get(a.key)))
        return 0
    allowed = {"graphics_mode": set(GRAPHICS_MODES), "internal_resolution": None,
               "antialiasing": {"off", "fxaa", "fxaa_hq"}, "texture_filtering": {"nearest", "bilinear"},
               "dithering": set(DITHERING),
               "aspect_ratio": set(ASPECTS), "pgxp": {"off", "on"},
               "smooth_motion": {"off", "on"}, "draw_distance": {"off", "on"},
               "fullscreen": {"off", "on"}, "right_stick_look": set(RIGHT_STICK), "analog_move": {"off", "on"},
               "hd_textures": {"off", "on"}, "texture_dump": {"off", "on"}, "model_pack": set(MODEL_PACKS),
               "character_lighting": {"off", "on"}, "character_materials": {"off", "on"},
               "deadzone": set(DEADZONES), "rumble": set(RUMBLE_LEVELS),
               "texture_lod": set(TEXTURE_LODS), "stick_sensitivity": set(STICK_SENS),
               "volume": set(VOLUMES), "bloom": set(BLOOM_LEVELS),
               "display_sync": {"fixed", "vrr"},
               **{k: set(v) for k, v in POSTFX_OPTIONS.items()}}
    if a.key not in allowed:
        return result({"ok": False, "errors": [f"unsupported key {a.key}"]}, 2)
    if allowed[a.key] and a.value not in allowed[a.key]:
        return result({"ok": False, "errors": [f"{a.key} must be one of {sorted(allowed[a.key])}"]}, 2)
    if a.key == "internal_resolution" and not re.fullmatch(r"(native|\d{1,2}x|720p|1080p|1440p|4k|5k|8k)", a.value):
        return result({"ok": False, "errors": ["internal_resolution: native, Nx, 720p, 1080p, 1440p, 4k, 5k or 8k"]}, 2)
    cfg[a.key] = a.value
    save_config(cfg)
    return result({"ok": True, a.key: a.value})


def cmd_controls(a) -> int:
    cfg = load_config()
    if a.op == "get":
        print(json.dumps({**controls(cfg), "pad_defaults": PAD_DEFAULTS, "key_defaults": KEY_DEFAULTS,
                          "pad_buttons": PAD_BUTTONS, "key_buttons": KEY_BUTTONS}))
        return 0
    if a.device not in ("pad", "keys", "all"):
        return result({"ok": False, "errors": ["device must be pad or keys"]}, 2)
    if a.op == "reset":
        saved = cfg.setdefault("controls", {})
        for d in (("pad", "keys") if a.device == "all" else (a.device,)):
            saved.pop(d, None)
        save_config(cfg)
        return result({"ok": True, **controls(cfg)})
    buttons = PAD_BUTTONS if a.device == "pad" else KEY_BUTTONS
    if a.button not in buttons:
        return result({"ok": False, "errors": [f"button must be one of {buttons}"]}, 2)
    src = (a.source or "").strip()
    if a.device == "pad" and src not in PAD_SOURCES:
        return result({"ok": False, "errors": [f"controller button {src!r} cannot be assigned"]}, 2)
    if a.device == "keys" and not valid_key_name(src):
        return result({"ok": False, "errors": [f"{src} is used by the game window itself (menus, save states, "
                                                "full screen) or is not a key name"]}, 2)
    remap(cfg, a.device, a.button, src)
    save_config(cfg)
    return result({"ok": True, **controls(cfg)})


def cmd_profile(a) -> int:
    cfg = load_config()
    if a.op == "list":
        print(json.dumps({"active": cfg["profile"], "profiles": cfg["profiles"]}))
        return 0
    name = (a.name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 _-]{1,24}", name):
        return result({"ok": False, "errors": ["profile names: 1-24 letters, digits, space, _ or -"]}, 2)
    if a.op == "add" and name not in cfg["profiles"]:
        cfg["profiles"].append(name)
    if a.op == "use":
        if name not in cfg["profiles"]:
            return result({"ok": False, "errors": [f"no profile {name}"]}, 1)
        cfg["profile"] = name
    if a.op == "remove":
        # Only unregisters the profile; its save folder is left on disk untouched.
        if name == "default" or name not in cfg["profiles"]:
            return result({"ok": False, "errors": ["cannot remove that profile"]}, 1)
        cfg["profiles"].remove(name)
        if cfg["profile"] == name:
            cfg["profile"] = "default"
    save_config(cfg)
    return result({"ok": True, "active": cfg["profile"], "profiles": cfg["profiles"]})


def cmd_diagnostics(_a) -> int:
    def ver(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace",
                                  timeout=20).stdout.splitlines()[0]
        except Exception as e:  # report, don't fail
            return f"unavailable ({e.__class__.__name__})"
    free = shutil.disk_usage(ROOT).free
    crashes = sorted(CRASHES.glob("*.json"), reverse=True)[:10] if CRASHES.is_dir() else []
    out = {
        "root": str(ROOT), "python": sys.version.split()[0],
        "gcc": ver([str(MINGW_BIN / "gcc.exe"), "--version"]),
        "cmake": ver([str(MINGW_BIN / "cmake.exe"), "--version"]),
        "git": ver([shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe", "--version"]),
        "disk_free_gb": round(free / 2**30, 1),
        "crashes": [{"file": c.name, **{k: v for k, v in json.loads(c.read_text(encoding="utf-8")).items()
                                         if k in ("game", "exit_hex", "seconds")}} for c in crashes],
        "logs": winpath(ROOT / "local" / "reports"),
    }
    cfg = load_config()
    out["presentation"] = {"mode": cfg.get("graphics_mode", "enhanced"),
                           "remastered_passes": remastered_passes(cfg)}
    print(json.dumps(out, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    p = sub.add_parser("import-bios"); p.add_argument("path"); p.set_defaults(fn=cmd_import_bios)
    p = sub.add_parser("import-disc"); p.add_argument("game", choices=GAMES); p.add_argument("cue")
    p.set_defaults(fn=cmd_import_disc)
    p = sub.add_parser("build"); p.add_argument("game", choices=GAMES); p.add_argument("--repair", action="store_true")
    p.set_defaults(fn=cmd_build)
    p = sub.add_parser("launch"); p.add_argument("game", choices=GAMES); p.add_argument("--wait", action="store_true")
    p.set_defaults(fn=cmd_launch)
    p = sub.add_parser("config"); p.add_argument("op", choices=["get", "set"]); p.add_argument("key")
    p.add_argument("value", nargs="?"); p.set_defaults(fn=cmd_config)
    p = sub.add_parser("profile"); p.add_argument("op", choices=["list", "add", "use", "remove"]); p.add_argument("name", nargs="?")
    p.set_defaults(fn=cmd_profile)
    p = sub.add_parser("controls"); p.add_argument("op", choices=["get", "set", "reset"])
    p.add_argument("device", nargs="?"); p.add_argument("button", nargs="?"); p.add_argument("source", nargs="?")
    p.set_defaults(fn=cmd_controls)
    sub.add_parser("diagnostics").set_defaults(fn=cmd_diagnostics)
    p = sub.add_parser("textures"); p.add_argument("op", choices=["status", "upscale"])
    p.add_argument("game", choices=GAMES); p.set_defaults(fn=cmd_textures)
    p = sub.add_parser("assets"); p.add_argument("op", choices=["generate"])
    p.add_argument("game", choices=GAMES); p.set_defaults(fn=cmd_assets)
    p = sub.add_parser("packs"); p.add_argument("op", choices=["list", "build"])
    p.add_argument("id", nargs="?"); p.set_defaults(fn=cmd_packs)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
