# Game compatibility

## Supported input dumps
Only these exact dumps are accepted (`tools/known_inputs.json`). Other revisions/regions are
rejected with instructions; we never patch or convert a user's image.

| Game | Serial | Revision | Tracks | Raw size | SHA-1 (track 01) | Boot EXE |
|---|---|---|---|---|---|---|
| Tenchu: Stealth Assassins (USA) | SLUS-00706 | Rev 1 | 1 × MODE2/2352 | 692,960,352 | `a33ca500872e3471b8d096b21eff3d30a310284c` | SLUS_007.06 (sha256 `58512c71…`) |
| Tenchu 2: Birth of the Stealth Assassins (USA) | SLUS-00939 | original | 1 × MODE2/2352 | 744,034,032 | `0caa6a59a1d7bf16ff01acc471134f400c2df303` | SLUS_009.39 (sha256 `576ed6d3…`) |

BIOS: SCPH-1001 (USA), 524,288 bytes, SHA-256 `71af94d1…ff1e99d3`. Required by both titles
(upstream sets `openbios=false`, i.e. a verified OpenBIOS incompatibility or untested route).

Not supported (yet): Japanese/European releases, Tenchu 1 original (Rev 0) USA pressing,
CHD/PBP formats. Adding one requires its own recompilation identity and testing.

## Compatibility matrices
Legend: ✅ verified (level noted: B/A/M) · ⚠️ issues · ❌ broken · — untested

### Tenchu: Stealth Assassins
| Area | Status | Evidence |
|---|---|---|
| Build | ✅ B | RelWithDebInfo, 2026-11-29 (TESTING.md) |
| Boot / title | ✅ A | BIOS intro → logos → intro FMV → title screen |
| Menus / stage select / items | ✅ A | Select Stage + Items loadout reached by scripted input |
| Mission 1 "Punish The Evil Merchant" | ⚠️ A (partial) | Loads; character moves on input. Not played through. |
| Other missions | — | |
| Cutscenes / FMV | ✅ A (partial) | Activision, Sony Music, intro FMVs render. Others untested. |
| Audio (music, voice, SFX) | ✅ M (partial) | Clean at menus after KI-012 fix (user, 2026-11-29); gameplay audio 0 underruns (A) |
| Save / load (memory card) | — | |
| Unlockables / rankings | — | |

### Tenchu 2: Birth of the Stealth Assassins
| Area | Status | Evidence |
|---|---|---|
| Build | ✅ B | RelWithDebInfo, 2026-11-29 |
| Boot / title | ✅ A | BIOS → Activision → intro FMV → title (START / MISSION EDITOR / OPTIONS) |
| Menus / mission select | ✅ A | Rikimaru, "The Training Course" |
| Campaigns (Rikimaru, Ayame, Tatsumaru) | ⚠️ A (partial) | Rikimaru training course loads, cutscene + gameplay with movement. Not played through. |
| Cutscenes / FMV | ✅ A (partial) | Intro FMV, prologue scroll (Japanese text — KI-013), in-engine cutscene |
| Audio | ✅ A | 0 underruns in every automated run (2×, RTX 4050). Not yet heard by user. |
| Save / load | — | |
| Mission editor: Run Mission (built-in custom missions) | ✅ A | Shiunsai's First Test briefing → plays; timer matches wall clock |
| Mission editor: Edit / create / save / load | — | |

## Controllers
Player 1 is the first connected game controller by default (derived config
`[controller] p1_device = "auto"`); the keyboard stays live alongside it. SDL's HIDAPI driver
handles PS5 DualSense (USB or Bluetooth, rumble enabled), DualShock 4 and Xbox pads; a pad
plugged in after launch is picked up. Tenchu 1 presents a digital pad (upstream default; the
left stick drives the D-pad), Tenchu 2 an analog DualShock.

| Check | T1 | T2 |
|---|---|---|
| DualSense (Bluetooth) opened automatically as Player 1 | ✅ A | ✅ A |
| Cross/Circle/Square/Triangle + left stick reach the game | ✅ M (user, 2026-11-29: all four face buttons and four stick directions seen in `pad_status`) | — (same runtime code path; not pressed) |
| Rumble in game | n/a (digital pad) | ✅ A (game drives the large motor; reaches the pad, scaled by the Vibration setting; virtual test pad) — real pad pending (M) |

**Right stick looks around** (launcher Settings → Right stick, default on; 2026-11-30): the
launcher writes five managed lines into `input.ini` next to the game (`l1`, `up`, `down`, `left`,
`right` also take the right-stick directions), so pushing the right stick acts as holding L1 +
that direction, the games' look view. That works for Tenchu 1's digital pad. Tenchu 2 presents an
analog pad, where the runtime does not turn stick axes into button presses, so it uses a title pad
transform instead (`patches/common/right_stick_look.c`, package `shadow.controls`,
`SHADOW_RIGHT_STICK_LOOK=1`): while the right stick is pushed past a deadzone, L1 is held, the
matching D-pad bits are pressed and the left stick carries the right stick's position. Unit-tested;
in-game feel pending (user). Original mapping restored exactly when set to Off.

**Button remapping** (launcher Settings → Controls, 2026-11-30): one controller map and one
keyboard map for both games, written into `input.ini` / `keybinds.ini` at launch; defaults are
the runtime's own, so an untouched map changes nothing. Keyboard remaps verified with real key
presses in both games (A); controller remaps not yet pressed on a real pad (U, KI-026).
[docs/phase5/BUTTON_REMAPPING.md](docs/phase5/BUTTON_REMAPPING.md).

**Stick dead zone and vibration** (launcher Settings → Controls, 2026-11-30): dead zone 0–30%
(default 10%, the runtime's own) and vibration Off/25–75%/Full (default Full, unchanged).
Verified with an SDL virtual test pad (A); a real pad is pending (M). Tenchu 1 presents a
digital pad, so only Tenchu 2 vibrates. [docs/phase5/DEADZONE_RUMBLE.md](docs/phase5/DEADZONE_RUMBLE.md).

Framework shortcuts on the pad: Select+R1 save-state menu, Select+L1 fast forward, Select+R3
rewind (framework defaults).

## Optional gameplay changes
| Option | Default | Effect on gameplay |
|---|---|---|
| Widescreen 16:9 / 21:9 (Enhanced → Aspect ratio) | Off (4:3); Classic always 4:3 | Wider horizontal view during missions (Tenchu 2: story and Mission Editor missions). The games' own "is it on screen" checks see the wider view, so objects in the revealed side strips are drawn and animated as visible (KI-021). Game timing is unchanged (identical CPU cycles in replays). At 4:3 the build is bit-identical to the original. Manual balance check pending. |
| Draw distance "Far" (Enhanced → Draw distance; Tenchu 1, and Tenchu 2 story missions) | Original; Classic always original | More of the level is drawn and the fog starts later, so you can see farther (Tenchu 1: you may spot guards earlier; Tenchu 2: terrain only, characters keep the original distance). Game timing unchanged (same CPU cycles in replays); guest RAM differs (extra draw packets). Tenchu 2's game logic keeps reading the original limit. |
| Smooth motion (Enhanced → Smooth motion) | Off; Classic never | None: game logic stays at its 30 FPS; extra frames are drawn from recorded data. Up to half a game frame of extra display latency. Replays bit-identical with it on. |
| Orbit camera (Settings → Right stick "Orbit camera"; Enhanced only) | Off ("Look around"); Classic never | The right stick turns the view around the player (R3 resets). Movement stays the games' own (forward = the character's facing). The game's camera and the player's path are unchanged in tests; guest RAM differs while the view is turned (draw data, possibly on-screen tests). The orbited view can pass through walls. Timing unchanged. Stick untouched: bit-identical. |
| Left stick "Direction" (Settings → Controls) | Off ("Tank (original)") | The character runs where the left stick points relative to the camera instead of tank controls. Tenchu 1: the player's facing is turned toward the stick direction while standing/running/turning; Tenchu 2: its own camera-relative stick input is corrected for the follow camera's swing (nothing written). Replays are unaffected (the transform never runs under replay). Turning is faster than the original turn rate, which can change how fights and stealth feel. |
| Anti-wobble PGXP (Enhanced → Anti-wobble) | Off; Classic never | None: presentation only (sub-pixel vertices, perspective-correct textures). Replays bit-identical with it on. Precise culling, which would change game logic, is not used. |
