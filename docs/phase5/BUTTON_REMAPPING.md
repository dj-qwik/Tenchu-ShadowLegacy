# Button remapping (Phase 5, 2026-11-30)

Launcher → Settings → **Controls**. One map for both games, for the controller and the keyboard.
Click a binding, then press the new button or key; Esc or a click elsewhere cancels. If the new
button is already used by another PlayStation button, the two swap, so every button stays bound
exactly once. "Reset controller" / "Reset keyboard" return to the defaults.

## How it works
No game or framework code changes. The PSXRecomp runtime already reads two files next to the
executable at every start:

| File | Section | What the launcher writes |
|---|---|---|
| `input.ini` (controller) | `[mapping]` | `cross`…`select` (12 buttons): one SDL controller button each. `up/down/left/right` stay on the D-pad, plus the right-stick directions when "Right stick: look around" is on. |
| `keybinds.ini` (keyboard) | `[player1]` | all 16 buttons; each direction key is also written to the matching `ls_*` key, because Tenchu 2 reads an analog pad and moves with the left stick (the runtime's own defaults do the same with the arrow keys). |

`tools/shadow.py` stores the map in the launcher config (`controls.pad`, `controls.keys`) and
rewrites only those keys at launch (`apply_input_map`); comments, other sections (`[controller]`,
`[player2]`…, `[guncon]`, `[mapping.<guid>]`) and other keys are kept. The defaults are the
runtime's own, so an untouched map leaves both files equivalent to what the runtime writes.
CLI: `shadow.py controls get | set pad|keys <button> <source> | reset pad|keys|all`.

Not remappable:
- Controller D-pad and sticks (they keep their places; the right stick is set by "Right stick").
- The PS / Xbox button (system).
- Keys the game window or Windows uses: F1–F12 (runtime menu, save states, fast forward, full
  screen …), Tab (fast forward), Esc, Alt (Alt+Enter full screen, Alt+Tab) and the Windows key.

The launcher now also opens game controllers (SDL game-controller subsystem), so the pad can
navigate the launcher; that navigation pauses while a binding waits for a press so the pressed
button does not also click something.

## Verification (2026-11-30)
- Unit tests `tools/test_shadow_controls.py` (7/7): defaults equivalent to the runtime's files,
  right-stick-look lines unchanged from before, swaps, other sections kept, idempotent rewrite,
  invalid saved values fall back. (A)
- Real key presses into the running games (SendInput scancodes; `pad_status` from the debug
  server), map: Cross → Space, Up → W (W was R1, so R1 took the Up arrow).
  Tenchu 1 and Tenchu 2: Space → Cross; X → nothing; W → Up; Up arrow → R1. Tenchu 2 also
  moved the left stick fully up on W. Evidence: `local/reports/tenchu{1,2}/remap_e2e/result.json`. (A)
- Launcher press-to-bind: the launcher waiting on Keyboard/Circle, a real Space press → config
  `keys.circle = "Space"`. The first run bound Alt (the tap used to bring the window forward):
  Alt and the Windows keys are now ignored while waiting, and leaving the window cancels. (A)
- Controller remapping writes the same names the runtime's parser accepts
  (`SDL_GameControllerGetStringForButton`); **not tested with a physical press** (no way to press
  a pad from here) — untested (U) until the user tries it.

## Limits
- Rebinding in a game's own runtime menu (F1) is replaced by the launcher's map at the next
  launch for the buttons above.
- One map for both games and all profiles; no per-game maps, dead zones or vibration settings yet.
