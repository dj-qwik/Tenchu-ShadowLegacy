# Third-party notices

Our own files are MIT (see `LICENSE`). Components below keep their own licenses. Pins are
authoritative once added as submodules (Phase 1); until then they record the evaluated commits.

| Component | Pinned commit | License | How used | Obligations |
|---|---|---|---|---|
| PSXRecomp (Alexbeav fork of mstan/psxrecomp) | `578bd3bedd48e2403a5d3de1cdc3eb260065ed7d` | PolyForm Noncommercial 1.0.0 (© 2026 Matthew Stan) | Recompiler + runtime for both games | Noncommercial use only; keep license + `Required Notice` lines; pass license to recipients |
| tenchu-stealth-assassins-recomp | `9831d3362a322f15d6121abed91b893ba1fa45b1` | PolyForm Noncommercial 1.0.0 | Tenchu 1 title project | Same as above |
| tenchu-2-birth-of-the-stealth-assassins-recomp | `dab97c447eec61658a4f7d94f344ebf931d395dc` | PolyForm Noncommercial 1.0.0 | Tenchu 2 title project | Same as above |
| recomp-ui (RetroPortingToolKit) | `5302f1fc0823afb1a9c4554036902bb5b48fd896` | MIT | Runtime launcher UI (pulled by title repos) | Keep copyright + license |
| retcomm-rbengine (TechnicallyComputers) | `b29bdde642bc087f21303b827fadba40496b502d` | MIT | Rewind/snap-ring backend (nested in psxrecomp) | Keep copyright + license |
| Dear ImGui | via recomp-ui (runtime); `third_party/imgui` submodule `c1aaac65e896` = v1.93.0 (launcher) | MIT (© Omar Cornut) | In-game menu; Shadow Legacy launcher UI | Keep copyright + license |
| SDL2 | MSYS2 `mingw-w64-x86_64-SDL2` (launcher) | zlib | Launcher window/input | Notice |
| SDL 3.4.10 / SDL2 | via psxrecomp (SHA-pinned) | zlib | Window/input/audio | Notice |
| fmt, toml11, ELFIO, rabbitizer, libchdr | vendored in psxrecomp | MIT / BSD-style (see each) | Recompiler/runtime | Notices |
| OpenBIOS (pcsx-redux) | bundled by psxrecomp | MIT | Bundled; not used by Tenchu builds | Notice |

Launcher fonts (Segoe UI, Constantia, Yu Gothic) are read from the user's own Windows
installation at runtime and are not redistributed.

| stb_image (Sean Barrett) | `third_party/stb` @ `553cfdb33d66` | MIT or Public Domain (dual) | Launcher image loading | Notice |

**Launcher artwork** (`launcher/art/`): fan art supplied by Monkey Business Software, committed
at the maintainer's direction on 2026-11-29. Not covered by the MIT license. Some images depict
characters resembling the Tenchu franchise's protagonists; Tenchu characters and names are
trademarks/copyrights of their owners, and this unofficial noncommercial project claims no rights
to them. The launcher works without the art (procedural fallback), so it can be removed or
replaced without code changes.

**Remastered post passes** (`patches/common/postfx/*.glsl`): our own code (MIT). The tone-mapping
curve is the published ACES filmic fit by Krzysztof Narkowicz (a formula, used with credit); the
sharpening pass is our own implementation of the published contrast-adaptive sharpening idea
(AMD FidelityFX CAS); no AMD source code is included. The FSR upscaling passes (`fsr_easu.glsl`,
`fsr_rcas.glsl`) are our own implementations of the published algorithms of AMD FidelityFX Super
Resolution 1 (EASU and RCAS; AMD's reference code is MIT-licensed, but none of it is included).

**Launcher audio** (`launcher/audio/`), committed at the maintainer's direction on 2026-12-01.
Not covered by the MIT license. `menu_theme.mp3`: original composition by the maintainer
(Monkey Business Software), all rights reserved by its author. `click_sword.mp3`: sound effect
generated with ElevenLabs Sound Effects on the maintainer's account, used under that account's
ElevenLabs terms. The launcher runs silently without these files.

**HD texture upscaler** (Phase 6 R4, not distributed): `tools/texture_upscale.py` (ours, MIT) runs
Real-ESRGAN ncnn Vulkan (xinntao/Real-ESRGAN release v0.2.5.0, BSD-3-Clause, models included)
from the player's own `local/tools/realesrgan/`, downloaded there with the maintainer's approval.
Nothing of it is committed or shipped; texture packs it makes are derived from the player's
disc and stay local.

**Asset pipeline tools** (not distributed): Blender 4.5.9 LTS (GPL-3.0-or-later, official
download from download.blender.org, SHA-256 verified) runs our MIT scripts in `tools/assets/`
from the player's `local/tools/`. Tenchu 1 file-format facts (DATA.VOL, MAD, AMD, ACM, TPD
layouts) were learned from the community decompilation `tenchu-decomp` (reference only, see
below); our readers are independent implementations. Extracted and generated assets are derived
from the player's disc and stay local.
MPFB 2.0.18 (MakeHuman plugin for Blender, GPL-3.0-or-later, installed from the official Blender
extensions platform into the project's portable Blender) and the MakeHuman system asset pack
(`makehuman_system_assets_cc0.zip`, CC0, official makehumancommunity.org mirror, 280,737,770
bytes, SHA-256 `b542127a8e25547c7c29c19f2d1d2adb9a664c80396ecd694095dbc8028a0107`) generate the
modern Remastered characters (R6g) on the player's PC; neither is distributed, and our scripts
only call MPFB's Python services.
Outfit: "F_Ninja" by Mindfront (Sweden), from the MakeHuman community asset pack "suits03"
(`suits03_cc-by.zip`, official makehumancommunity.org mirror, 105,317,876 bytes, SHA-256
`74ace28794d27186a3f3ee26058f16906fe3c46f9f7e35a9ac7f622cd5e821eb`), licensed CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/). It is fitted to the modern Rikimaru on the player's
PC (refit to the body, skin under it hidden except around the eyes, drawn opaque); it is not
distributed, and the credit is kept in the generated pack's `pack.json`.

Reference-only, **no code used** (no license → all rights reserved):
Fuuzetsu/tenchu-decomp, Heromachine/Tenchu-SA-Recomp.

Tools (not distributed): MSYS2 / MinGW-w64 GCC (GPL with runtime exception), CMake (BSD-3),
Ninja (Apache-2.0), Python (PSF). If a release bundles a compiler toolchain for local
generation (as upstream kits do), its GPL/source-offer obligations apply and will be handled
in Phase 7.

Note on upstream content: the pinned psxrecomp repository itself commits recompiled C generated
from retail BIOS images (`psxrecomp/generated/SCPH*_full.c`). This repo contains only a submodule
pointer (gitlink) to that upstream commit; we do not copy, modify or re-host those files, and our
release packaging (Phase 7) must decide whether to build players' BIOS backends locally instead.

Not covered by any license here: Tenchu game data, disc images, BIOS images, generated retail
code, artwork, names or trademarks.
