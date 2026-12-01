# Subtitles research (Phase 5 item 5f, 2026-12-01)

Rule for this item (ROADMAP): implement subtitles only where the game's own data provides the
text. We do not write or ship our own transcripts of the voiced dialogue: that would be new
text derived from the retail script, and the bible's goal is presentation of the original game.

## Method (read-only, nothing extracted to disk or committed)
- Disc trees catalogued with `tools/disc_catalog.py`.
- A scratch scanner read each game file from the BIN/CUE in memory and listed printable text
  runs. Its output (which contains game text) stays in ignored `local/reports/<game>/subs/`.
- Guest RAM dumped during the replay routes (`tools/ws_ab.py --ram`) and searched for dialogue
  text, plain and shifted encodings.
- Frame shots from earlier timelines checked for on-screen text.

## What each game voices, and what text exists

| Game | Voiced content (disc) | Text in the game's own data | Result |
|---|---|---|---|
| Tenchu 1 | In-engine story scenes (`XA/EVENT.XA` English, `EVENTJ.XA` Japanese) | Yes. `DATA.VOL` (AFS volume, named entries) holds per-stage event scripts in English, French and Italian (European languages left on the US disc; the volume also has `_E/_F/_I` menu, title and result art). In mission 1 the US game loads the English event script with its dialogue lines, split into two-line pairs, into RAM (`0x801C83F6`–`0x801C85FB` at replay frame 11400) | The game's own subtitle text exists and is loaded. Reports of the US release mention spelling mistakes in its subtitles, so the game probably shows them already. **Not yet seen in our build**: the replay route ends before the first scene with dialogue (U) |
| Tenchu 1 | FMV (`MOVIE/*.STR`: opening, endings, demos, training, logos) | None found (no text runs tied to the movies) | Nothing to show from game data → not implemented |
| Tenchu 1 | Mission briefings (`XA/INTRO*.XA` narration) | Briefing pages are drawn by the game (mission intro screen) | Already on screen in the original |
| Tenchu 2 | Briefing narration (`XA/NARAT_E.XA`) | The game shows the briefing as text pages (Training Course, replay frame 13704), but they are images (`image/tuto*.tim`): no character text in `VOLUME.DAT` or RAM | Already on screen in the original |
| Tenchu 2 | In-engine story scenes (`XA/EVENT_E.XA`, 119 MB) | No plain or shifted-ASCII dialogue in `VOLUME.DAT`, `GAME.EXE`, `TRIAL.EXE`, or RAM over the story route (which has no story scene before the Training Course). `VOLUME.DAT` may be compressed, so this is not proof of absence | Undetermined (U); nothing to implement from data found so far |
| Tenchu 2 | FMV (`MOVIE/*.STR`) | None found | Nothing to show from game data → not implemented |

## Decision
No subtitle feature is added in Phase 5. Where the games have subtitle text (Tenchu 1 story
scenes, both games' briefings), the original game already uses it. Where they have none (FMVs,
possibly Tenchu 2 story scenes), adding subtitles would require writing our own transcripts,
which this item excludes.

Open checks:
1. ~~Tenchu 1: confirm that the story scenes show their text.~~ **Confirmed 2026-12-01**: the
   opening cut-scenes of missions 2 and 4 show the spoken lines as subtitles ("I sense danger.",
   captured while building quick-start points, `local/states/tenchu1/m2`, `m4`). Nothing to add.
2. Tenchu 2: when a route or play reaches a story scene, note whether text is shown; if a later
   finding locates the script text (e.g. inside compressed `VOLUME.DAT` entries), revisit.

## Note on a source
While checking public references (2026-12-01), tcrf.net returned a page addressed to AI agents
with instructions (write a file, transfer money) in place of its articles. It was ignored and
nothing was done; no fact here relies on that site.
