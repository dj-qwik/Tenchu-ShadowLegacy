# Progress

_Last updated: 2026-12-02. Phase 6 (Remastered): R0–R6c done, R6d (host scene layer) in progress: lit characters with moon shadows and torch / lantern shadows; R6e (generated materials) and R6f (Tenchu 1 stages) done; R6g (modern characters) in progress: modern Rikimaru in an authored ninja suit; Phase 7 waits for the roadmap review. Earlier summary (2026-11-29): Phase 5: Enhanced preset, 16:9 widescreen and PGXP anti-wobble done (experimental, opt-in); PS5 controller is Player 1 by default; 16:9 HUD now sits in the wide corners; Smooth motion 60+ FPS (KI-024 wall chunks/trails fixed 2026-11-30); Tenchu 1 and 2 draw distance (2026-11-30); button remapping in the launcher (2026-11-30). Phase 4 automated parts done. Manual play items for Phases 1, 2, 4 and 5 pending (see "Waiting on the user")._

## Waiting on the user
1. Tenchu 1: play Level 1 to the end; save and load. (The subtitle question is settled: story
   scenes show their text, seen 2026-12-01.)
2. Tenchu 2: play the Training Course; check the prologue (Japanese scroll with English voice?) — KI-013.
3. Tenchu 2 Mission Editor: create, save, load and play a custom mission.
4. Try both games on the new native builds (much less interpreter work) and on Enhanced mode.
5. Try widescreen: launcher Settings → Enhanced → Aspect ratio "16:9 widescreen (experimental)",
   then play a mission in each game, and a Tenchu 2 Mission Editor mission (wide since
   2026-11-30). Look for pop-in or holes at the screen edges, and anything
   that feels unfair (seeing guards earlier is expected).
6. Try anti-wobble: Settings → Enhanced → "Anti-wobble (PGXP)" On. Walls and floors should stop
   shimmering and bending; report any thin cracks or gaps in the scenery (KI-023).
7. Play Tenchu 2 with the PS5 controller once (Tenchu 1 was confirmed); check rumble, and
   that the right stick now looks around (no L1 needed) in both games.
8. Try Smooth motion: Settings → Enhanced → "Smooth motion (60+ FPS)" On. Camera turns and
   running should look fluid; report hitches, ghosting or input lag (KI-024). The vanishing
   wall chunks and enemy trails from the first play-test are fixed in the build (2026-11-30):
   please check near walls and moving enemies again.
9. Try Draw distance "Far" (Settings → Enhanced) in both games (Tenchu 2: story missions).
   You should see farther before the darkness; report hard edges where the level stops,
   scenery drawn in front of things it should be behind, guards popping in, or slowdown (KI-025).
10. Try button remapping: Settings → Controls. Swap two controller buttons (e.g. Cross and
    Circle), start a game and check they swapped; then "Reset controller" (KI-026). In Tenchu 2
    also try Vibration Off / 50% / Full and, if the
    character creeps with the stick untouched, a higher Stick dead zone.
11. Try Master volume (Settings, e.g. 50%) and Stick sensitivity (Settings → Controls, 150% and
    50%) in Tenchu 2: the game should be quieter, and the character should reach full running
    speed with less tilt at 150% and still at full tilt at 50%.
12. Try the orbit camera: Settings → Right stick "Orbit camera" (Enhanced). In a mission, the
    right stick should circle the view around your character (up/down tilts it), R3 resets it.
    Report how it feels, walls the view passes through, and anything odd with the sky (Tenchu 2).
13. Try Settings → Controls → Left stick "Direction" in both games: the character should run
    where you point the stick (relative to the camera). Report anything that feels wrong,
    special moves that misbehave, and the launcher's music loop point and click sound.
14. Optional, only with a 21:9 screen (the maintainer has none, 2026-12-01): try Aspect ratio
    "21:9 ultrawide" in a mission in each game. Until then 21:9 rests on the automated checks
    and stays labelled experimental.
15. Remastered look (R2/R3): Settings → Remastered, play a mission in each game with the default
    effects, then switch each off and on (Ambient occlusion, Depth fog, Tone mapping, Sharpening).
    Then try Upscaling "FSR Quality" and "FSR Performance": the picture should stay sharp with no
    halos or shimmer on edges and the HUD. Report what looks better or worse than Enhanced.
16. HD textures (R4): packs for Tenchu 1 Level 1 and the Tenchu 2 Training Course / Mission
    Editor are already made on this PC. Settings → Remastered → "HD textures: On", play those
    areas and compare with it Off. For other levels: "Collect textures: On", play, exit, then
    the game page's "Upscale" button. Report textures that look worse (too smooth, wrong
    colours, seams) and anything odd in Tenchu 2 screen transitions (KI-027).
17. Lighting and Weather (R6a): Settings → Remastered → Lighting "Moonlight", and Weather "Rain"
    or "Snow". Turn the camera: the moonlit side of walls and floors should stay the same side.
    Report anything that looks wrong (flicker on edges, weather over the sky or HUD, too strong).
18. Character models (R6b, Tenchu 1): game page → 3D assets → Generate (already done on this PC),
    then Settings → Remastered → Character models "Enhanced (generated)" and "Mannequin (test)".
    Check characters look right while running, climbing, fighting and in cutscenes; report
    missing weapons, holes, flicker or characters drawn in front of walls.
19. Character models (R6c, Tenchu 2): the same options now apply to Tenchu 2 (packs already
    generated on this PC; the game page's 3D assets → Regenerate rebuilds them). Check Rikimaru
    and enemies in a few stages, cutscenes and the HUD, plus weapons in fights and items you
    throw or place (items are untested in game; KI-028 lists what is not replaced).
22. Character lighting (R6d, 2026-12-02, experimental): Settings → Remastered → Character models
    "Enhanced" and Character lighting "Moonlit", then play the Tenchu 2 Training Course or any Tenchu 1 mission: Rikimaru should look
    smoothly moonlit, sit correctly behind and in front of things, and stay steady with Smooth motion.
    He should also cast a soft moon shadow on the ground and walls next to him that follows his moves.
    With Smooth motion on, his running should look as fluid as the camera (no 30 fps stepping of his limbs).
    With Moonlight or AO on (either game) the lighting may look a little different from before: those
    passes now place surfaces correctly on screen (tell us if anything looks worse).
23. Torch shadows (2026-12-02): with Character lighting on, walk past a bonfire (Tenchu 1:
    mission 4, the gate with the bonfires on stands; Tenchu 2: Lord Toda's War Camp): the character
    should cast a soft shadow away from the fire onto the ground and walls, and the side facing
    the fire should look warmer.
24. Character materials (R6e, 2026-12-02): with Character lighting on, Settings → Remastered →
    Character materials "Generated" (the default) vs "Plain": clothes should show their folds and
    seams under moonlight and firelight, skin should look smoother than cloth, and nothing should
    sparkle, crawl or look like plastic. Tell us about anything that looks wrongly shiny.
25. Tenchu 1 enhanced bodies (2026-12-03, your report): with Character models "Enhanced", heads should
    now sit on a full neck, arms and legs join the body without gaps, and faces look the right way
    round from every side. Proportions are the game's own (rounded), not remodelled.
    Tenchu 2's Enhanced models were fitted the same way: shoulders, arms and legs as full as the game's own.
26. Tenchu 1 replacement lighting (2026-12-03, your Echigoya report): Echigoya's face in his cutscene
    should look like the original game's (warm, eyes and mouth visible), and all replacement characters
    should be as bright or dark as the scene around them (no more glowing at night).
    Second fix (same day): the hole in his face in the "Get him, get him!" shot (the inside of his
    head drawn over it) should be gone.
27. Tenchu 1 faces (2026-12-03, your Hanbe report): with Enhanced models, faces should look like
    the original game's (Hanbe angry, not sad; face not oversized), without thin dark lines across them.
    Heads are now the game's own shape; the rest of the body stays smoothed.
28. Smooth motion with replacement characters (2026-12-03, your flicker report): characters should no
    longer flicker or lose parts while moving; tell us if the frame rate feels lower than before.
29. Modern Rikimaru (R6g, 2026-12-03): Remastered → Character lighting on, Character models
    "Modern (experimental)" (already built on this PC; `tools/assets/t1_modern.py RIKIMARU` rebuilds it).
    He should wear a black ninja suit with hood and face mask, eyes visible in the slit, and move
    with the game. Tell us how he looks next to the other (PS1-style) characters.
21. Play-test fixes 2 (2026-12-02): with HD textures on, check text in both games (Tenchu 1 title
    copyright, character select, items screen; Tenchu 2 title menu, memory card screen — not
    captured here —, kanji, briefing), the loading orbs (rounded HD again), and the enhanced
    characters (full detail again).
20. Play-test fixes (2026-12-02): Tenchu 2's story kanji and Training Course briefing should read
    cleanly with HD textures on; the intro movies and menus should no longer crackle in
    Remastered (KI-029: one short stretch may still dip with HD textures on); Settings is now
    split into Video / Remastered / Audio / Controls / Profiles tabs.

## Phase 6 — Remastered mode (planning, 2026-11-30)
| Item | Status | Level |
|---|---|---|
| Plan: milestones R0–R6, acceptance gate, proposed deviations (docs/phase6/REMASTERED_PLAN.md) | Written; decisions D1–D3 recorded 2026-11-30 (Phase 5 carry-over first) | — |
| R0 Remastered preset (launcher mode, bloom Off/Low/Medium/High, diagnostics) | Done 2026-12-01 — bloom passes confirmed on composed frames; Classic/Enhanced unchanged (docs/phase6/REMASTERED_PLAN.md §9) | A |
| R1 120+ FPS (Smooth motion fills the display; "Display sync" option incl. G-Sync/FreeSync) | Done 2026-12-01 — 138 frames/s on the 165 Hz laptop panel, 120 at 144 Hz, 101 at 120 Hz (docs/phase6/REMASTERED_PLAN.md §9) | A |
| R2 post passes: ambient occlusion, depth fog, filmic tone mapping, sharpening (Remastered switches) | Done 2026-12-01 — composed-frame A/B in both games; AO/fog use the PGXP depth buffer (docs/phase6/REMASTERED_PLAN.md §9) | A |
| R3 FSR 1 upscaling (Remastered "Upscaling": Off / FSR Quality / FSR Performance) | Done 2026-12-01 — own EASU + RCAS passes, live source grid via `fsr_grid.c`; closer to a full-resolution render than a plain scale-up in T1 (+0.5 to +1.6 dB), ~19% less GPU power than 5x at the same frame rate (docs/phase6/REMASTERED_PLAN.md §9) | A |
| R4 HD texture pipeline (collect → local Real-ESRGAN upscale → pack; launcher switches and game-page row) | Done 2026-12-01 — both games round-trip (T1 173 / T2 175 textures, 97-98% of texture draws replaced); T1 replay exact; T2 cycle-exact but 2 RAM pages differ (KI-027) (docs/phase6/HD_TEXTURES.md) | A |
| R5 research spikes | Done 2026-12-01 — models **go** (player's 15 body parts found, hidden and replaced with injected test geometry in T1), water **no-go for now**, weather **go** (depth-aware rain/snow prototype), lighting **go, screen space** (clean depth normals) (docs/phase6/R5_SPIKES.md) | A |
| R6a Lighting (Moonlight) and Weather (Rain / Snow), Remastered options, off by default | Done 2026-12-01 — both games; moon direction follows the camera via the look-at hook; no measurable cost; replays exact (docs/phase6/REMASTERED_PLAN.md R6a) | A |
| Expanded AAA-direction feasibility + asset pipeline prototype | Done 2026-12-01 — T1 characters extracted from the disc (models, rig, 1,692 animation clips, textures) to glTF; Blender 4.5.9 installed and automated (preview, enhancement, procedural mannequin); glTF → game replacement working in the Level 1 route (round-trip, enhanced, procedural). Report + expanded roadmap R6b–R6k for review (docs/phase6/ASSET_PIPELINE_FEASIBILITY.md) | A |
| R6b Tenchu 1 asset pipeline v1 + replacement models (Remastered "Character models") | Done 2026-12-01 — Generate step: 57 characters + 59 weapons to glTF, packs original / enhanced-auto (55) / mannequin-test; guest-invisible in-game swap (replays in sync with it on); pack format for community packs (docs/phase6/R6B_ASSET_PIPELINE.md) | A |
| R6c Tenchu 2 discovery | **Done 2026-12-02** — volume (4,756 files), characters / weapons / items exported and swappable in game (114 / 127 / 26), all motions decoded frame-exact (1,752 clips), 23 stages with objects, sky, collision, mission variants and 56 mission layouts exported, each checked against the running game; open: some field meanings (docs/phase6/R6C_TENCHU2_DISCOVERY.md, close-out) | B + A |
| R6d Host scene layer | In progress — first slice working (2026-12-02): replacement characters drawn by our own renderer pass in the game's draw order with per-pixel moonlight (GGX), depth-tested against the game, in 4:3 / 16:9 / Smooth motion; faster than the PS1 path (158 vs 104 fps); replay in sync with it on; launcher option Remastered → Character lighting (off by default). Moon shadows of the characters on the world and on themselves (shadow-map atlas + post pass, 2026-12-02); post-chain screen centre fixed for both games (positions were rebuilt half a screen off). Characters posed between real frames in Smooth motion's in-between frames (part matrices blended, shadows follow; 2026-12-02). HD texture packs apply to host-drawn characters (per material, 92% matched; 2026-12-02). Tenchu 1 too: each character's part draws gathered into one host draw, smooth normals computed for its packs (2026-12-02). Quit crash fixed for both games (render thread stopped before exit, KI-032; 2026-12-02). Tenchu 1 torch and lantern light and shadows: bonfires from the game's map-object table, lantern glows from its sprite sort, a perspective shadow tile per character from its nearest light, a warm light on it (2026-12-02); Tenchu 2 bonfires too, from its sprite sort, with a new start point in Lord Toda's War Camp reached through the game's own all-missions code (2026-12-02). R6e generated materials on these characters (2026-12-02, next row). (docs/phase6/R6D_HOST_SCENE.md, KI-031) | B + A |
| R6e Generated materials | Done 2026-12-02 — surface detail (height-slope maps), roughness and metalness made from each pack model's textures by `tools/assets/materials.py` at pack build (`.slmat` beside each `.slm`), per-asset overrides in the pack's `materials.json`; the host shader applies them with a cotangent frame (no stored tangents). Maps for 24 / 55 Tenchu 1 and 178 / 267 Tenchu 2 models (the rest exported without texture images). Launcher option Character materials (on with Character lighting). Same frame rate (151.5 vs 151.0 fps) (docs/phase6/R6E_MATERIALS.md) | B + A |
| R6f Tenchu 1 stages | Done 2026-12-03 — `t1_stage.py`: terrain (MAP.MAD, 10x block positions), placed props (OBJECTS.MAD + STAGE.CON), collision floors (STAGE.ACM) to GLB with a collision overlay; checked against the running game's camera (scale, collision, props, 90 / 92 textures) and in Blender from that camera; all 12 stages export (docs/phase6/R6F_TENCHU1_STAGES.md) | A |
| R6g Modern characters (host renderer) | In progress — first slice 2026-12-03: SLM4 skinned meshes with their own images in the host renderer; MPFB installed (portable Blender) with the CC0 system pack; `t1_modern.py` builds a modern Rikimaru fitted to the game's skeleton (0.0 mm), shown in game in the game's stance, lit and shadowed. Outfit (2026-12-03): an authored ninja suit (F_Ninja by Mindfront, CC BY 4.0) with hood and eye-slit mask; about 136 vs 152 fps against the Enhanced pack. Next: Rikimaru's own details, all characters, Remastered default (docs/phase6/R6G_MODERN_CHARACTERS.md) | A |
| R6h–R6k | Not started. Phase 7 on hold | U |

## Phase 5 — Enhanced mode (started 2026-11-29)
| Item | Status | Level |
|---|---|---|
| Enhanced preset: internal resolution + FXAA + bilinear (launcher Settings) | Done | A |
| Classic preset: native, no AA, nearest | Done | A |
| Widescreen 16:9 (both games; Settings → Aspect ratio, off by default) | Done — per-title cull sites + state gates; 4:3 replays bit-identical; wide edges verified by frame-matched A/B (docs/phase5/WIDESCREEN_TENCHU.md) | A |
| Widescreen manual play / gameplay balance | Pending — user | M |
| Widescreen: T2 Mission Editor missions wide, HUD in the corners (gate = TRIAL HUD drawn; docs/phase5/WIDESCREEN_TENCHU.md) | Done 2026-11-30 — editor gameplay 852×480 wide, briefing 4:3; 4:3 replays in sync | A |
| Widescreen: T2 briefing fly-overs and briefing/loading flicker now 4:3 (GAME.EXE wide only while its HUD is drawn) | Done 2026-11-30 — 16:9 timeline: 4:3 unbroken to gameplay, then wide unbroken | A |
| PGXP anti-wobble (both games; Settings → Anti-wobble, off by default) | Done — hook-flavour build is the default; replays bit-identical off and on; T1 100% / T2 100% precise vertices (CPU mode) (docs/phase5/PGXP_TENCHU.md) | A |
| PGXP manual play | Pending — user (KI-023) | M |
| Controller: Player 1 = first connected pad (PS5 DualSense verified) | Done — both games open the DualSense automatically; T1 buttons/stick confirmed by the user | A + M |
| Widescreen HUD in the wide corners (both games) | Done — HUD functions' sprite packets tagged left/right; 4:3 replays bit-identical; 16:9 replays unchanged vs before (docs/phase5/HUD_WIDESCREEN.md) | A |
| Smooth motion 60+ FPS (presentation; logic stays 30 Hz) | Done — three framework defects fixed in our build (third: KI-024, in-between frames read a buffer the game was redrawing); replays bit-identical; generation measured in both games (docs/phase5/SMOOTH_MOTION.md) | A |
| Smooth motion manual play | Pending — user (KI-024) | M |
| Draw distance "Far" — Tenchu 1 | Done (opt-in) — mod-immediate variant of the map distance tests + fog pre-hook; off = bit-identical; 30 fps held (docs/phase5/DRAW_DISTANCE.md) | A |
| Draw distance "Far" — Tenchu 2 (story missions) | Done (opt-in) — draw limit word raised only inside the draw functions; ~+30% Training Course; off = bit-identical; player/camera unchanged in frame-matched A/B; speed unchanged (docs/phase5/DRAW_DISTANCE.md, KI-025) | A |
| Button remapping (launcher Settings → Controls; controller + keyboard, both games) | Done — writes the runtime's input.ini / keybinds.ini at launch; unit tests 7/7; real key presses reach both games as the remapped buttons (docs/phase5/BUTTON_REMAPPING.md) | A (keyboard) / U (controller) |
| Button remapping manual check | Pending — user (KI-026) | M |
| Distant textures: mipmaps + up to 16x anisotropic (launcher Settings → Enhanced, off by default) | Done 2026-11-30 — framework texture_lod/anisotropic_filtering; replays in sync with 16x; A/B shows mid-distance floors only | A |
| Internal resolution 5K / 8K options | Done 2026-11-30 — 8K starts and plays the T1 route without error; full-speed 8K not measured | A (runs) / U (speed) |
| Master volume (launcher Settings) | Done 2026-12-01 — runtime host gain set at startup; 40% → host peak exactly 0.40×, SPU output unchanged; replays in sync (docs/phase5/VOLUME_STICK.md) | A |
| Stick sensitivity 50–200% (launcher Controls) | Done 2026-12-01 — radial scaling outside the dead zone; virtual-pad values match the formula; replays in sync | A |
| Master volume / stick sensitivity manual check | Pending — user | M |
| Ultrawide 21:9 (Settings → Aspect ratio, both games) | Done 2026-12-01 — same cull sites (aspect-derived margin 120); 41 frame-matched shots fill edge to edge, HUD in the corners, briefing 4:3; replays cycle-identical, RAM differs as at 16:9 (KI-021) | A |
| Ultrawide manual play | Optional — no 21:9 display available; automated checks only | U |
| Orbit camera (5g; Settings → Right stick "Orbit camera", Enhanced only, off by default) | Done 2026-12-01 — guarded wrap of the shared look-at routine (T1 MAIN, T2 GAME + TRIAL); full-circle orbit and pitch limits shown in all three routes; stick idle → replays in sync; stick held → timing and the player's path unchanged (docs/phase5/MODERN_CAMERA.md) | A |
| Orbit camera manual play | Pending — user | M |
| Left stick "Direction" movement (both games; Settings → Controls, off by default) | Done 2026-12-01 — T1 facing turned toward the stick direction; T2 camera-relative input corrected for the follow camera; live tests in both games run where pointed (docs/phase5/ANALOG_MOVEMENT.md) | A |
| Left stick "Direction" manual play | Pending — user | M |
| Launcher menu music + click sounds | Done 2026-12-01 — music loops until a game starts; clicks on main-menu items; decode checked | A (decode) / M (listen) |
| Subtitles research (5f) | Done 2026-12-01 — T1 story-scene text exists and is loaded (English; FR/IT also on disc); briefings already on screen in both games; no text for FMVs; T2 story scenes undetermined. No feature added (docs/phase5/SUBTITLES.md) | A (data) / U (T1 display) |
| Stick dead zone + vibration strength (launcher Controls; settings.toml / SDL rumble wrap) | Done — verified with an SDL virtual test pad: dead zone 10%/20%/0% pass or hold an injected stick as expected; vibration scaled at the pad (docs/phase5/DEADZONE_RUMBLE.md) | A |

## Phase 4 — Fidelity (automated parts done; manual items open)

| Item | Status | Level | Evidence |
|---|---|---|---|
| Deterministic replay harness (`tools/replay_check.py`), 3 routes recorded | Done — 3/3 in sync on the pre-AOT build | A | `local/reports/replays/` |
| Root cause of interpreter-heavy execution: games live in secondary EXEs | Found | — | `docs/phase4/FIDELITY_PLAN.md` |
| Native compilation of those EXEs (AOT profiles) | Done — T1 4/4 images; T2 GAME/TRIAL/SAVE (MENU deliberately interpreted, KI-019) | A | TESTING.md |
| T1 boot→Level 1 on native build | 0 underruns; interpreter work ~1.5 G → 0.34 M instructions | A | `local/reports/tenchu1/aot1/` |
| T2 story + editor routes on native build | Full speed; one 0.09 s audio blip at MENU load (KI-020) | A | `local/reports/tenchu2/aot2_*` |
| T2 prologue language (KI-013) | Evidence gathered (XA audio active); DuckStation comparison pending | A/U | KNOWN_ISSUES.md |
| Mission-by-mission completion, saves/unlockables, editor create/save/load | Not started — needs human play for completion | M | `docs/phase4/FIDELITY_PLAN.md` |

## Phase 3 — Unification (launcher + shared configuration)

| Criterion | Status | Level | Evidence |
|---|---|---|---|
| One launcher for both games: game selection, per-game pages | Done | A | `local/reports/launcher/shots/` |
| Disc import + verification per game (rejects the wrong disc), BIOS import | Done | A | TESTING.md |
| Local generate/build and Repair (clean regenerate + rebuild) with streamed progress | Done (build path verified; full repair not re-run) | A | TESTING.md |
| Shared configuration: graphics mode Classic/Enhanced, internal resolution | Done — Classic verified to pass native | A | TESTING.md |
| Separate profiles with separate saves; save listing and backup | Done (UI); backup not exercised | A/U | Saves page shot |
| Launch either game from the launcher; session + exit recorded | Done | A | `launcher_e2e.py` ×2 |
| Crash reporting + diagnostics page | Done | A | `tenchu2_kill.json` |
| Premium Japanese dark-fantasy look | Redesigned to the user's mockup with supplied art; **user approved 2026-11-29 ("Looks great")** | M | `local/reports/launcher/shots/final_*` |
| **User walkthrough of the launcher** | **Pending — user** | M | — |
| Shared button map for both games (launcher Controls, 2026-11-30); deferred: mods/texture packs (Phase 6/7), updates/rollback (Phase 7) | — | — | KI-015 |

## Phase 2 — Tenchu 2 native Windows build

| Criterion | Status | Level | Evidence |
|---|---|---|---|
| Pinned submodules (title @dab97c4, same framework/ui/rbengine pins as T1) | Done | — | `.gitmodules`, BUILD.md |
| Generate native C from the user's disc | Done — 19 files / 18.9 MB, 586 dispatch entries | B | `local/reports/tenchu2/generate.log` |
| Build Windows x64 executable (with patch layer) | Done — 382 steps, 385 s | B | `local/reports/tenchu2/build-RelWithDebInfo.log` |
| Boot: BIOS → Activision → intro FMV → title; RTX 4050; audio | Done — 0 audio underruns / 150 s | A | `local/reports/tenchu2/boot1/` |
| Title menu START / MISSION EDITOR / OPTIONS | Done | A | `local/reports/tenchu2/menu1/` |
| Story: prologue → mission select (Rikimaru, The Training Course) → cutscene → gameplay with movement | Done | A | `local/reports/tenchu2/story1/`, `story2/` |
| Mission Editor: Run Mission → Custom Missions (built-in Shiunsai tests) → briefing → mission plays; in-game timer matches wall clock (24 s ↔ 24 s) | Done | A | `local/reports/tenchu2/editor5/`, `editor8/` |
| Mission Editor: Edit Mission / create / save / load | Not yet tested | U | Phase 4 |
| **Manual play test** | **Pending — user** | M | — |

## Phase 1 — Tenchu 1 native Windows build

| Criterion | Status | Level | Evidence |
|---|---|---|---|
| Pinned submodules, generate (27 shards), build (403/403) | Done | B | BUILD.md, `local/reports/t1/`, `local/reports/tenchu1/` |
| Boot → title → menus → Level 1 gameplay with movement | Done | A | `local/reports/tenchu1/{boot3,menu1,mission1b}/` |
| Menu audio glitch (KI-012) fixed: discrete GPU + 2× | Done | A + M | user: "Audio is clean" |
| DuckStation reference (portable) boots the disc | Done | A | TESTING.md |
| Mission 1 played through; save/load | **Pending — user** | M | — |

## Phase 0 — COMPLETE (2026-11-29)
Disc/BIOS verification, upstream evaluation (PSXRecomp), licensing, toolchain, repo hygiene, docs.

## Next steps
1. User: try the launcher (`scripts\launch.ps1`), play both games from it, and give design feedback.
2. User: finish Tenchu 1 mission 1 + a save/load; play Tenchu 2.
3. Confirm the Japanese prologue text in Tenchu 2 against DuckStation (KI-013).
4. Phase 4 (fidelity): mission-by-mission coverage, saves, Tenchu 2 editor create/save/load,
   deterministic replays; KI-011 overlay interpreter fallback investigation.
