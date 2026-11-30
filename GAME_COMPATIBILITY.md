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

## Optional gameplay changes
| Option | Default | Effect on gameplay |
|---|---|---|
| Widescreen 16:9 (Enhanced → Aspect ratio) | Off (4:3); Classic always 4:3 | Wider horizontal view during missions. The games' own "is it on screen" checks see the wider view, so objects in the revealed side strips are drawn and animated as visible (KI-021). Game timing is unchanged (identical CPU cycles in replays). At 4:3 the build is bit-identical to the original. Manual balance check pending. |
