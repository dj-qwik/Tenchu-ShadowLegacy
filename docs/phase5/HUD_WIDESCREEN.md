# Widescreen HUD in the corners (Tenchu 1 and 2)

Status: implemented 2026-11-30 (part of the experimental 16:9 option). Automated verification
below; manual play pending.

## Problem
In native-wide 16:9 the games' HUD keeps its 4:3 screen position, so the health block and item
box sit about 53 native pixels in from the wide frame's corners. The framework can translate a
GPU packet to the wide edges (`psx_mod_anchor_hud_primitive`), but only for packets the title
identifies as HUD. Its generic options do not fit Tenchu:
- `nw_hud_corners` (screen thirds for every untagged primitive) would also move world polygons
  that happen to lie in an outer third, because Tenchu tags no sprites.
- `nw_left_hud_packet_lo/hi` needs a dedicated HUD packet arena. Census (`ws_census`) shows
  Tenchu's HUD packets in the same per-frame buffer as the world, at an address that changes
  every frame (T1: two buffers around 0x97xxx / 0xA7xxx).

## How the HUD is drawn (evidence)
Both games draw the HUD with the PsyQ libgs sprite call (GsSortSprite), which takes packet
memory from the libgs bump pointer `GsOUT_PACKET_P`.

| | Tenchu 1 (MAIN.EXE) | Tenchu 2 (GAME.EXE) |
|---|---|---|
| Sprite routine | GsSortSprite `0x80062508` | wrapper `0x80017888` → GsSortSprite `0x800703B0` |
| Packet pointer | `0x800C4180` (read at `0x8006256C`) | `0x800CD430` (read at `0x80070414`) |
| HUD functions (callers) | `0x80049CF0` ki indicator + health, `0x80049F30` digits/bar (via `0x8004A14C`), `0x8004A1DC` item box | `0x80054AF0` ki indicator, `0x80060A88` item box, `0x80060F64` digits |
| Gameplay callers measured | only `0x80049E54`..`0x8004A398` (menus use other callers) | only the HUD functions above |

Found by: primitive census at 16:9 (which commands are HUD), RAM write trace over the packet
buffers (which code writes them), function-entry trace of the sprite routine across menus and
gameplay (who calls it), and disassembly with `tools/mips_scan.py`. Reproduce with
`tools/gpu_census.py` (census + `func_override`/`mod_counters` per frame) and
`tools/fn_callers.py` (callers of one guest function at chosen replay frames).

## Mechanism (`patches/common/hud_anchor.c`, MIT)
A guarded function override (`func_override_add_guarded`, first four instruction words) wraps
the sprite routine:
1. If widescreen is not active (`psx_mod_widescreen_x_margin() <= 0`: 4:3, and the menus that
   the gameplay gate keeps 4:3), or the caller is not a HUD function, or the word at `$ra-8` is
   not the expected `jal`, the wrap **declines** and the original runs as always.
2. Otherwise the original runs in full (`func_override_call_original`, `FO_CREDIT_SELF`, so it
   charges its own guest cycles), and the wrap walks the packets it just wrote (between the
   packet pointer before and after), measures their drawn horizontal extent, and tags every
   drawing command left / right / centre by screen third of that extent. One edge per call
   keeps multi-command sprites together.

Tags are host-side presentation state only: guest RAM, registers and timing are unchanged.
`patches/common/inject.cmake` adds the file with `SHADOW_LEGACY_GAME_<id>`;
`-DSHADOW_LEGACY_NO_HUD_ANCHOR=ON` leaves it out. Counters: TCP `mod_counters`
(`shadow.hud.left/right/centre/decline`), `func_override` (calls, guard misses).

A first version classified by the sprite record's x before the call; one digit of "100" in
T1 landed in the centre third and stayed behind. Measuring the written packets fixed it.

## Verification
See TESTING.md (2026-11-30 rows).
