"""Unit tests for the launcher's button remapping (tools/shadow.py). MIT.

Run: C:\\msys64\\mingw64\\bin\\python3.exe -I tools\\test_shadow_controls.py
"""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shadow  # noqa: E402

# The runtime's first-run files (psxrecomp main.cpp default_input_ini_text, psx_keybinds.c write_ini),
# reduced to what matters here: comments, other sections and unmanaged keys must survive.
RUNTIME_INPUT_INI = """; PSXRecomp input mapping.
; Axis capture may append +/\u2212; both forms are accepted.

[controller]
enabled = true
device = 0
deadzone = 3277

[mapping]
up = dpup
down = dpdown
left = dpleft
right = dpright
cross = a
circle = b
square = x
triangle = y
l1 = leftshoulder
r1 = rightshoulder
l2 = lefttrigger
r2 = righttrigger
l3 = leftstick
r3 = rightstick
start = start
select = back
ls_up = lefty-
ls_down = lefty+
ls_left = leftx-
ls_right = leftx+
rs_up = righty-
rs_down = righty+
rs_left = rightx-
rs_right = rightx+
"""
RUNTIME_KEYBINDS = """# PSXRecomp Keyboard Keybinds (keyboard -> DualShock).

[player1]
up        = Up
down      = Down
left      = Left
right     = Right
cross     = X
circle    = S
square    = Z
triangle  = A
l1        = Q
r1        = W
l2        = E
r2        = R
l3        = T
r3        = Y
start     = Return
select    = Right Shift
ls_up     = Up
ls_down   = Down
ls_left   = Left
ls_right  = Right
rs_up     = None

[player2]
cross     = X

[guncon]
trigger        = Mouse1
"""


def ini(text: str) -> dict:
    """{section: {key: value}} with whitespace normalised, comments dropped."""
    out, sec = {}, ""
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s[0] in ";#":
            continue
        if s.startswith("["):
            sec = s[1:-1].lower()
            out.setdefault(sec, {})
            continue
        k, v = s.split("=", 1)
        out.setdefault(sec, {})[k.strip().lower()] = ", ".join(p.strip() for p in v.split(","))
    return out


class Controls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        (self.d / name).write_text(text, encoding="utf-8", newline="\n")

    def read(self, name):
        return (self.d / name).read_text(encoding="utf-8")

    def test_defaults_leave_runtime_files_equivalent(self):
        self.write("input.ini", RUNTIME_INPUT_INI)
        self.write("keybinds.ini", RUNTIME_KEYBINDS)
        shadow.apply_input_map(self.d, False, {})
        self.assertEqual(ini(self.read("input.ini")), ini(RUNTIME_INPUT_INI))
        self.assertEqual(ini(self.read("keybinds.ini")), ini(RUNTIME_KEYBINDS))
        self.assertIn("\u2212", self.read("input.ini"))   # non-ASCII comment kept intact

    def test_right_stick_look_lines_unchanged_from_before(self):
        self.write("input.ini", RUNTIME_INPUT_INI)
        shadow.apply_input_map(self.d, True, {})
        m = ini(self.read("input.ini"))["mapping"]
        self.assertEqual(m["l1"], "leftshoulder, rightx-, rightx+, righty-, righty+")
        self.assertEqual(m["up"], "dpup, righty-")
        self.assertEqual(m["right"], "dpright, rightx+")
        self.assertEqual(m["cross"], "a")

    def test_swap_keeps_every_button_bound_once(self):
        cfg = {}
        shadow.remap(cfg, "pad", "cross", "b")
        m = shadow.controls(cfg)["pad"]
        self.assertEqual((m["cross"], m["circle"]), ("b", "a"))
        shadow.remap(cfg, "keys", "cross", "space")
        shadow.remap(cfg, "keys", "circle", "Space")   # case-insensitive clash -> swap
        k = shadow.controls(cfg)["keys"]
        self.assertEqual((k["circle"], k["cross"]), ("Space", "S"))
        self.assertEqual(len({v.lower() for v in k.values()}), len(k))

    def test_remap_reaches_both_files(self):
        self.write("input.ini", RUNTIME_INPUT_INI)
        self.write("keybinds.ini", RUNTIME_KEYBINDS)
        cfg = {}
        shadow.remap(cfg, "pad", "l1", "rightshoulder")
        shadow.remap(cfg, "keys", "up", "W")
        shadow.apply_input_map(self.d, True, cfg)
        m = ini(self.read("input.ini"))["mapping"]
        self.assertEqual(m["l1"], "rightshoulder, rightx-, rightx+, righty-, righty+")
        self.assertEqual(m["r1"], "leftshoulder")
        self.assertEqual(m["ls_up"], "lefty-")
        kb = ini(self.read("keybinds.ini"))
        p1 = kb["player1"]
        self.assertEqual((p1["up"], p1["ls_up"], p1["r1"]), ("W", "W", "Up"))
        self.assertEqual(kb["player2"], {"cross": "X"})
        self.assertEqual(kb["guncon"], {"trigger": "Mouse1"})

    def test_missing_files_are_created_minimal(self):
        shadow.apply_input_map(self.d, False, {})
        self.assertEqual(ini(self.read("input.ini"))["mapping"]["select"], "back")
        self.assertEqual(ini(self.read("keybinds.ini"))["player1"]["start"], "Return")

    def test_rewrite_is_idempotent(self):
        self.write("input.ini", RUNTIME_INPUT_INI)
        shadow.apply_input_map(self.d, True, {})
        first = self.read("input.ini")
        shadow.apply_input_map(self.d, True, {})
        self.assertEqual(first, self.read("input.ini"))

    def test_deadzone_settings_toml(self):
        self.assertEqual(shadow.deadzone_raw({}), 3277)            # runtime default kept
        self.assertEqual(shadow.deadzone_raw({"deadzone": "25"}), 8192)
        self.assertEqual(shadow.deadzone_raw({"deadzone": "bogus"}), 3277)
        # A runtime-written settings.toml keeps its other tables and top-level keys.
        self.write("settings.toml", "# psxrecomp user settings\n\nsettings_format = 2\n\n"
                                    "[video]\nrenderer = \"opengl\"\n")
        shadow.apply_input_map(self.d, True, {"deadzone": "20"})
        s = ini(self.read("settings.toml"))
        self.assertEqual(s["controller"], {"deadzone": "6553", "p1_deadzone": "6553"})
        self.assertEqual(s["video"], {"renderer": "\"opengl\""})
        self.assertEqual(s[""], {"settings_format": "2"})
        # Created when missing, with the top-level format key before any table.
        (self.d / "settings.toml").unlink()
        shadow.apply_input_map(self.d, True, {})
        text = self.read("settings.toml")
        self.assertLess(text.index("settings_format"), text.index("\n[controller]"))
        self.assertEqual(ini(text)["controller"]["deadzone"], "3277")

    def test_rumble_env(self):
        self.assertEqual(shadow.RUMBLE_LEVELS[-1], "100")
        self.assertIn("0", shadow.RUMBLE_LEVELS)

    def test_volume_and_stick_sensitivity_env(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin", graphics_mode="classic")
        _, env, _ = shadow.launch_args(dict(base), "tenchu2")
        self.assertEqual((env["SHADOW_VOLUME"], env["SHADOW_STICK_SENS"], env["SHADOW_STICK_DZ"]),
                         ("100", "100", "3277"))                     # defaults = unchanged
        _, env, _ = shadow.launch_args(dict(base, volume="40", stick_sensitivity="150",
                                            deadzone="20"), "tenchu2")
        self.assertEqual((env["SHADOW_VOLUME"], env["SHADOW_STICK_SENS"], env["SHADOW_STICK_DZ"]),
                         ("40", "150", "6553"))
        _, env, _ = shadow.launch_args(dict(base, volume="55", stick_sensitivity="999"), "tenchu2")
        self.assertEqual((env["SHADOW_VOLUME"], env["SHADOW_STICK_SENS"]), ("100", "100"))

    def test_aspect_ratio_choice(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin", graphics_mode="enhanced")
        for game in ("tenchu1", "tenchu2"):
            args, env, _ = shadow.launch_args(dict(base, aspect_ratio="21:9"), game)
            self.assertEqual(env["SHADOW_ASPECT"], "21:9")
            self.assertTrue(args[args.index("--game") + 1].endswith("shadow.game.21x9.toml"))
            _, env, _ = shadow.launch_args(dict(base, aspect_ratio="99:1"), game)
            self.assertEqual(env["SHADOW_ASPECT"], "4:3")          # unknown saved value
            _, env, _ = shadow.launch_args(dict(base, aspect_ratio="21:9", graphics_mode="classic"), game)
            self.assertEqual(env["SHADOW_ASPECT"], "4:3")          # Classic is always original

    def test_right_stick_orbit_camera(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin", graphics_mode="enhanced")
        def rs(**kw):
            _, env, _ = shadow.launch_args(dict(base, **kw), "tenchu2")
            return env["SHADOW_RIGHT_STICK_LOOK"], env["SHADOW_MODERN_CAMERA"]
        self.assertEqual(rs(), ("1", "0"))                                # default: look
        self.assertEqual(rs(right_stick_look="orbit"), ("0", "1"))
        self.assertEqual(rs(right_stick_look="off"), ("0", "0"))
        self.assertEqual(rs(right_stick_look="orbit", graphics_mode="classic"), ("1", "0"))   # Classic: look
        self.assertEqual(rs(right_stick_look="bogus"), ("1", "0"))
        self.assertEqual(shadow.right_stick_mode(dict(base, right_stick_look="orbit")), "orbit")

    def test_analog_move_env(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin", graphics_mode="enhanced")
        _, env, _ = shadow.launch_args(dict(base), "tenchu1")
        self.assertEqual(env["SHADOW_ANALOG_MOVE"], "0")                  # default: tank controls
        _, env, _ = shadow.launch_args(dict(base, analog_move="on"), "tenchu2")
        self.assertEqual(env["SHADOW_ANALOG_MOVE"], "1")
        _, env, _ = shadow.launch_args(dict(base, analog_move="bogus"), "tenchu2")
        self.assertEqual(env["SHADOW_ANALOG_MOVE"], "0")

    def test_remastered_preset(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin")
        _, env, _ = shadow.launch_args(dict(base, graphics_mode="enhanced"), "tenchu1")
        self.assertNotIn("PSX_BLOOM", env)                                # Enhanced: framework default
        self.assertEqual(env["SHADOW_REMASTERED"], "")
        _, env, _ = shadow.launch_args(dict(base, graphics_mode="remastered", aspect_ratio="16:9"), "tenchu1")
        self.assertEqual(env["PSX_BLOOM"], "1.0")
        self.assertEqual(env["SHADOW_REMASTERED"],
                         "bloom=medium,ambient_occlusion=on,tone_mapping=on,sharpening=low")   # defaults
        self.assertEqual(env["SHADOW_ASPECT"], "16:9")                    # Enhanced settings still apply
        self.assertEqual(env["SHADOW_PGXP"], "on")                        # AO needs PGXP depth + mask
        self.assertNotEqual(env["PSX_INTERNAL_RESOLUTION"], "native")
        pfx = Path(env["PSX_POST_SHADER"]).read_text(encoding="utf-8")
        self.assertIn("pass ssao", pfx); self.assertIn("pass sharpen", pfx); self.assertNotIn("pass fog", pfx)
        self.assertTrue(pfx.index("pass ssao") < pfx.index("pass tonemap") < pfx.index("pass sharpen"))
        self.assertIn("input u_src source", pfx); self.assertIn("input u_depth depth", pfx)
        self.assertEqual(env["PSX_PGXP_DEPTH"], "1")                      # AO needs the depth buffer
        off = dict(base, graphics_mode="remastered", bloom="off", ambient_occlusion="off",
                   tone_mapping="off", sharpening="off", depth_fog="off")
        _, env, _ = shadow.launch_args(off, "tenchu2")
        self.assertEqual((env["PSX_BLOOM"], env["SHADOW_REMASTERED"]), ("0", ""))
        self.assertNotIn("PSX_POST_SHADER", env); self.assertNotIn("PSX_PGXP_DEPTH", env)
        self.assertEqual(env["SHADOW_PGXP"], "off")
        _, env, _ = shadow.launch_args(dict(base, graphics_mode="classic", bloom="high"), "tenchu2")
        self.assertNotIn("PSX_BLOOM", env); self.assertNotIn("PSX_POST_SHADER", env)

    def test_fsr_upscaling(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin", graphics_mode="remastered", internal_resolution="4x")
        old = os.environ.get("SHADOW_DISPLAY_LINES")
        try:
            os.environ["SHADOW_DISPLAY_LINES"] = "1200"
            _, env, _ = shadow.launch_args(dict(base), "tenchu1")
            self.assertEqual((env["PSX_INTERNAL_RESOLUTION"], env["SHADOW_FSR"]), ("4x", "0"))   # off: unchanged
            _, env, _ = shadow.launch_args(dict(base, upscaling="quality"), "tenchu1")
            self.assertEqual((env["PSX_INTERNAL_RESOLUTION"], env["SHADOW_FSR"]), ("3x", "1"))   # 1200/1.5 -> 720
            pfx = Path(env["PSX_POST_SHADER"]).read_text(encoding="utf-8")
            self.assertTrue(pfx.index("pass fsr_easu") < pfx.index("pass ssao") < pfx.index("pass tonemap")
                            < pfx.index("pass fsr_rcas") < pfx.index("pass sharpen"))
            self.assertIn("uniform u_grid 0 0", pfx); self.assertIn(f"uniform u_stops {shadow.FSR_RCAS_STOPS}", pfx)
            _, env, _ = shadow.launch_args(dict(base, upscaling="performance"), "tenchu2")
            self.assertEqual(env["PSX_INTERNAL_RESOLUTION"], "2x")                               # 1200/2 -> 480
            os.environ["SHADOW_DISPLAY_LINES"] = "2160"
            self.assertEqual((shadow.fsr_internal_resolution("quality"),
                              shadow.fsr_internal_resolution("performance")), ("6x", "4x"))
            os.environ["SHADOW_DISPLAY_LINES"] = "300"
            self.assertEqual(shadow.fsr_internal_resolution("performance"), "1x")                # never below 1x
            _, env, _ = shadow.launch_args(dict(base, upscaling="quality", graphics_mode="enhanced"), "tenchu1")
            self.assertEqual((env["PSX_INTERNAL_RESOLUTION"], env["SHADOW_FSR"]), ("4x", "0"))   # Remastered only
            _, env, _ = shadow.launch_args(dict(base, upscaling="bogus"), "tenchu1")
            self.assertEqual(env["SHADOW_FSR"], "0")
        finally:
            if old is None: os.environ.pop("SHADOW_DISPLAY_LINES", None)
            else: os.environ["SHADOW_DISPLAY_LINES"] = old

    def test_lighting_and_weather(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin", graphics_mode="remastered", ambient_occlusion="off")
        _, env, _ = shadow.launch_args(dict(base), "tenchu1")
        self.assertEqual(env["SHADOW_LIGHTING"], "0")                     # both off by default
        self.assertNotIn("PSX_PGXP_DEPTH", env)
        _, env, _ = shadow.launch_args(dict(base, lighting="moonlight", weather="snow"), "tenchu2")
        self.assertEqual((env["SHADOW_LIGHTING"], env["PSX_PGXP_DEPTH"], env["SHADOW_PGXP"]), ("1", "1", "on"))
        pfx = Path(env["PSX_POST_SHADER"]).read_text(encoding="utf-8")
        self.assertTrue(pfx.index("pass light") < pfx.index("pass weather") < pfx.index("pass tonemap"))
        self.assertIn("uniform u_kind 1", pfx); self.assertIn("uniform u_light", pfx)
        _, env, _ = shadow.launch_args(dict(base, lighting="moonlight", graphics_mode="enhanced"), "tenchu1")
        self.assertEqual(env["SHADOW_LIGHTING"], "0")                     # Remastered only

    def test_native_textures(self):
        """Covered sub-rectangles of one upload and text-like textures keep their native look:
        never upscaled, old replacements moved aside (kept), not counted as new."""
        from PIL import Image, ImageDraw
        old = shadow.TEXTURE_PACKS
        tmp = Path(tempfile.mkdtemp())
        shadow.TEXTURE_PACKS = tmp
        try:
            pack = shadow.texture_pack_dir("tenchu2")
            (pack / "dumps").mkdir(parents=True); (pack / "replacements").mkdir()
            names = ["texupload-P4-2644437F081CD43D-398622E402DB1A86-64x200-0-0-256x200-P0-15.png",
                     "texupload-P4-2644437F081CD43D-398622E402DB1A86-64x200-16-0-240x200-P0-15.png",
                     "texupload-P4-003ECE16FB82B830-A01E3BEA0A2DB1A3-16x64-0-0-64x64-P0-15.png",
                     "texupload-STP4-8FE38119E850361E-2C18A53F0913C2DF-80x240-0-0-320x240-P0-15.png"]
            art = Image.new("RGBA", (64, 64), (150, 60, 20, 255))            # opaque, coloured
            for n in names[:3]:
                art.save(pack / "dumps" / n)
            text = Image.new("RGBA", (320, 240), (0, 0, 0, 0))               # mostly clear, white strokes
            ImageDraw.Draw(text).text((10, 10), "When you have trained enough", fill=(255, 255, 255, 255))
            text.save(pack / "dumps" / names[3])
            for n in (names[1], names[3]):
                (pack / "replacements" / n).write_bytes(b"y")
            self.assertEqual({p.name for p in shadow.native_textures(pack / "dumps")}, {names[1], names[3]})
            st = shadow.texture_status("tenchu2")
            self.assertEqual((st["native"], st["new"]), (2, 2))            # the two art textures are new
            self.assertEqual(shadow.prune_native_textures("tenchu2"), 2)
            self.assertFalse((pack / "replacements" / names[3]).exists())
            self.assertTrue((pack / "replacements-native" / names[3]).is_file())   # kept, not deleted
        finally:
            shadow.TEXTURE_PACKS = old
            shutil.rmtree(tmp, ignore_errors=True)

    def test_hd_textures_state(self):
        import tomllib
        exe_dir = Path(tempfile.mkdtemp())
        (exe_dir / "mods").mkdir()
        # The runtime's own entries (written by its in-game Mods menu) must survive.
        (exe_dir / "mods" / "state.toml").write_text(
            'format_version = 2\n\n[[package]]\nid = "psx.enhancement.pgxp"\n\n[[feature]]\n'
            'package_id = "psx.enhancement.pgxp"\nid = "pgxp"\nenabled = true\n[feature.values]\nmode = "on"\n',
            encoding="utf-8")
        old = shadow.TEXTURE_PACKS
        shadow.TEXTURE_PACKS = exe_dir / "packs"
        try:
            base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin")
            def state():
                return tomllib.loads((exe_dir / "mods" / "state.toml").read_text(encoding="utf-8"))
            def hd(st):
                return next((f for f in st.get("feature", []) if f["package_id"] == shadow.HD_PACKAGE), None)
            shadow.apply_hd_textures(exe_dir, "tenchu1", dict(base, graphics_mode="enhanced", hd_textures="on"))
            self.assertIsNone(hd(state()))                                    # Enhanced: no replacements
            shadow.apply_hd_textures(exe_dir, "tenchu1", dict(base, graphics_mode="remastered", hd_textures="on"))
            f = hd(state())
            self.assertEqual((f["enabled"], f["values"]["replacements"], f["values"]["dump"]), (True, "true", "false"))
            self.assertTrue(f["resources"]["pack"].endswith("SLUS-00706"))
            self.assertTrue((exe_dir / "packs" / "SLUS-00706" / "replacements").is_dir())
            pg = next(x for x in state()["feature"] if x["package_id"] == "psx.enhancement.pgxp")
            self.assertEqual((pg["enabled"], pg["values"]["mode"]), (True, "on"))   # untouched
            shadow.apply_hd_textures(exe_dir, "tenchu1", dict(base, graphics_mode="enhanced", texture_dump="on"))
            f = hd(state())
            self.assertEqual((f["values"]["replacements"], f["values"]["dump"]), ("false", "true"))
            shadow.apply_hd_textures(exe_dir, "tenchu1", dict(base, graphics_mode="classic", texture_dump="on",
                                                               hd_textures="on"))
            self.assertFalse(hd(state())["enabled"])                          # Classic: switched off
            _, env, _ = shadow.launch_args(dict(base, graphics_mode="remastered", hd_textures="on",
                                                texture_dump="on"), "tenchu2")
            self.assertEqual(env["SHADOW_HD_TEXTURES"], "replace,dump")
            self.assertEqual(shadow.texture_status("tenchu1")["dumps"], 0)
        finally:
            shadow.TEXTURE_PACKS = old
            shutil.rmtree(exe_dir, ignore_errors=True)

    def test_model_pack(self):
        old = shadow.PACKS
        tmp = Path(tempfile.mkdtemp())
        shadow.PACKS = tmp
        try:
            base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin", graphics_mode="remastered", ambient_occlusion="off")
            _, env, _ = shadow.launch_args(dict(base, model_pack="enhanced-auto"), "tenchu1")
            self.assertNotIn("SHADOW_MODEL_PACK", env)                     # not built yet: nothing
            (tmp / "enhanced-auto" / "tenchu1").mkdir(parents=True)
            (tmp / "enhanced-auto" / "tenchu1" / "rikimaru.slm").write_bytes(b"SLM2")
            _, env, _ = shadow.launch_args(dict(base, model_pack="enhanced-auto"), "tenchu1")
            self.assertTrue(env["SHADOW_MODEL_PACK"].endswith("tenchu1"))
            self.assertEqual((env["SHADOW_PGXP"], env["PSX_PGXP_DEPTH"]), ("on", "1"))   # swap needs PGXP
            _, env, _ = shadow.launch_args(dict(base, model_pack="enhanced-auto"), "tenchu2")
            self.assertNotIn("SHADOW_MODEL_PACK", env)                     # no Tenchu 2 section built
            (tmp / "enhanced-auto" / "tenchu2").mkdir(parents=True)
            (tmp / "enhanced-auto" / "tenchu2" / "rikimaru.slm").write_bytes(b"SLM3")
            _, env, _ = shadow.launch_args(dict(base, model_pack="enhanced-auto"), "tenchu2")
            self.assertTrue(env["SHADOW_MODEL_PACK"].endswith("tenchu2"))     # each game its own section
            self.assertEqual(shadow.asset_status("tenchu2")["packs"].get("enhanced-auto"), 1)
            self.assertEqual(env["SHADOW_HOST_SCENE"], "0")                 # character lighting: opt-in
            _, env, _ = shadow.launch_args(dict(base, model_pack="enhanced-auto", character_lighting="on"), "tenchu2")
            self.assertEqual(env["SHADOW_HOST_SCENE"], "1")
            self.assertEqual(env["SHADOW_HOST_MATERIALS"], "1,1,1")          # generated materials: on (R6e)
            _, env, _ = shadow.launch_args(dict(base, model_pack="enhanced-auto", character_lighting="on",
                                                character_materials="off"), "tenchu2")
            self.assertEqual(env["SHADOW_HOST_MATERIALS"], "0")
            _, env, _ = shadow.launch_args(dict(base, model_pack="off", character_lighting="on"), "tenchu2")
            self.assertEqual(env["SHADOW_HOST_SCENE"], "0")                 # needs a model pack
            _, env, _ = shadow.launch_args(dict(base, model_pack="enhanced-auto", graphics_mode="enhanced"), "tenchu1")
            self.assertNotIn("SHADOW_MODEL_PACK", env)                     # Remastered only
            _, env, _ = shadow.launch_args(dict(base, model_pack="enhanced-auto", character_lighting="on"), "tenchu1")
            self.assertEqual(env["SHADOW_HOST_SCENE"], "1")                 # both games (R6d)
            self.assertEqual(shadow.asset_status("tenchu1")["packs"].get("enhanced-auto"), 1)
        finally:
            shadow.PACKS = old
            shutil.rmtree(tmp, ignore_errors=True)

    def test_dithering(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin")
        _, env, _ = shadow.launch_args(dict(base, graphics_mode="enhanced"), "tenchu1")
        self.assertEqual(env["PSX_DITHERING"], "0")                         # default off (grid lines)
        _, env, _ = shadow.launch_args(dict(base, graphics_mode="remastered", dithering="fine"), "tenchu2")
        self.assertEqual(env["PSX_DITHERING"], "2")
        _, env, _ = shadow.launch_args(dict(base, graphics_mode="classic", dithering="off"), "tenchu1")
        self.assertEqual(env["PSX_DITHERING"], "1")                         # Classic keeps the PS1 grid

    def test_display_sync(self):
        base = dict(shadow.DEFAULT_CONFIG, bios="bios.bin", graphics_mode="remastered")
        _, env, _ = shadow.launch_args(dict(base), "tenchu1")
        self.assertNotIn("PSX_VSYNC", env)                                # fixed: player's setting
        _, env, _ = shadow.launch_args(dict(base, display_sync="vrr"), "tenchu1")
        self.assertEqual(env["PSX_VSYNC"], "2")
        _, env, _ = shadow.launch_args(dict(base, display_sync="vrr", graphics_mode="classic"), "tenchu2")
        self.assertNotIn("PSX_VSYNC", env)

    def test_invalid_saved_values_fall_back(self):
        cfg = {"controls": {"pad": {"cross": "guide", "bogus": "a"}, "keys": {"start": "F5", "up": "W"}}}
        m = shadow.controls(cfg)
        self.assertEqual(m["pad"]["cross"], "a")
        self.assertNotIn("bogus", m["pad"])
        self.assertEqual((m["keys"]["start"], m["keys"]["up"]), ("Return", "W"))
        self.assertFalse(shadow.valid_key_name("Tab"))
        self.assertFalse(shadow.valid_key_name("Left Alt"))
        self.assertTrue(shadow.valid_key_name("Left Ctrl"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
