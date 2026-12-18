# Route map (level select)

The **Levels** button of the pause menu (resume / restart / skip level / Levels / editor, TASK-260; 'skip level' is hidden on
the last level and in a play-test) and of the level-complete window (next level / restart / editor / Levels; TASK-255, both from `menuLayout(kind)` in js/menu.js) opens a full-screen route map (concept
`artifacts/concepts/routemap/305-wall-full.png`). Every level is a flag on a platform ("slot");
hovering or the first click/tap on a level shows its preview card, the card's play button or a
second click/tap on the same level starts it. The HUD menu icon goes back to the pause menu.

Level tab (TASK-306/307): the pause menu and the level-complete window show a 'level N' tab on top of the panel (N = play-order index + 1 = `thisLevel + 1`, the route map's numbers; 'test level' in an editor play-test).
`menuLayout(kind).tab` puts it centred on the panel rect (160x38, bottom 4 px over the panel top) and `drawMenuTab()` (js/menu.js) draws the glass trapezoid (concept `artifacts/concepts/levelmenu/02-tab.png`); it is not clickable.
Checked by the shoot scenario `menu_tab` (shard3, also in the `run_checks.sh` preview).

Screen / menu layout (TASK-335..339): the canvas covers the whole window (`fitCanvas` in index.html); the logical
1280x800 field is scaled uniformly (`VIEW.k = min(innerWidth / 1280, innerHeight / 800)`) and centred (`VIEW.ox/oy`).
The margins left and right (wide windows) or above and below (tall windows) are not flat strips: `buildBackground`
(js/draw.js) paints the gradient, blotches, the 16/80 engineering grid (same phase as the field's) and a window-centred
vignette over `bgWindowRect()`, and the route-map dim and the pause / level-complete eclipse cover the whole window too.
Only the field is interactive; the route map, HUD and menus stay in field coordinates. The pause menu / level-complete
block (tab top .. panel bottom) is centred in the field height by `menuLayout` (gaps 31/30 for 705-px panels, 73/73 for
620-px ones), so it is centred in the window as well. On a touch-first phone in portrait the canvas is hidden behind
`#rotate-prompt` (TASK-338) and a running level opens the pause menu.
Field edge (TASK-343): in level play (also under the pause menu / win window, never on the route map or in the editor)
`drawMarginHatch()` (js/draw.js, called from `draw()` after the map / editor returns) blits a red (`THEME.limit`
#ff2d55) sketch hatch over every margin (22 px apart, alpha 0.35, clipped to the margins) plus a wobbly pencil line
along each field side with a margin; no text. `buildMarginHatch()` renders it once per `VIEW.key` (fixed `sketchRng`
seeds, `window.marginHatchBuildCount`); at an exact 16:10 window there is nothing to draw.
The hatched margins appear in level play only; the pencil edge is the field edge. Line points are clamped to the field
(TASK-344, `inField` / `clampToField` in js/newline.js): a press in a margin starts no line, and a line's second point,
the mouse preview and the bounce request are clamped to [0, 1280] x [0, 800], so a line ending in the margin stops at
the pencil edge. Checked by the shoot scenario `margin_lines` (shard0; 1920x1080, mouse and touch).

Touch targets (TASK-346): hit radii are logical px and the field is scaled down on phones, so touch input uses
finger-sized radii given in CSS px and converted per window (`cssToLogical`: CSS x `VIEW.b` (backing px per CSS px,
devicePixelRatio capped like the backing store) / `VIEW.k`): end pick-up 26, line select 22, bin 26, tap slop 8 CSS px,
each at least the mouse's logical value (`END_HIT` 12, `SEL_HIT` 8, `BIN_R` 26, `TAP_SLOP` 10). The input kind is passed
through `handleClick` / `lineStartAccepted` / `dragStart` / `playerEndAt` / `playerLineAt` / `endStartPoint` / `inBin`
(default `'mouse'`: desktop controls unchanged). At touchstart an end within reach is dragged (a tap on it still
selects / starts a line there, TASK-116), else a line within reach (or the line of an end within reach) is selected by
the tap; only a press away from every player line starts a line, so a touch near a line never sends
`lines:<n>:reject_limit`. The enlarged touch bin only counts on its own side (closer to its centre than to the selected
line), so a tap next to the selected line never deletes it. Checked by the shoot scenario `touch_targets` (shard0 and
preview SH0; 844x390 DPR 3 phone with CDP touches + the same probes with the mouse at 1280x800).

Touch aim (TASK-347): with a line in progress a touchstart (not on the speed / restart icon, `aimAccepted`) moves the
second point under the finger at once (`touchMoveTo`: clamped to the field, `bounce.request`), so the trail preview
shows while the finger is down; touchmove follows the finger and the lift places the line there (`handleClick`), a
still touch too. A refused place (through the ball) keeps the line in progress. The one-gesture flow (press on empty
field, drag, lift) is unchanged; mouse controls are untouched. Checked by the shoot scenario `touch_aim` (shard0 and
preview SH0; phone context, level srcId 26 + a visible-trail probe on srcId 1).

Touch controls in short (TASK-346/347, TASK-348 docs): touch hit radii are given in CSS px (end 26, line 22, bin 26,
tap slop 8; converted with `cssToLogical`, never below the mouse's logical values). Touch priority at touchstart:
end > line > new line (an end within reach is dragged, else a line within reach is selected, only a press away from
every player line starts a new line). Aim-then-lift: with a line in progress, put the finger down anywhere on the
field, the second point jumps under it and the trail preview shows; move to adjust, lift to place. Desktop (mouse)
radii and controls are unchanged.
Checked by the shoot scenario `viewports` (TASK-339; shard0, also in the `run_checks.sh` preview SH0): 1920x1080,
2560x1080, 1366x768, 1280x1024, 1024x768 and 844x390, each with game screen, pause menu and route map screenshots in
`<out>/viewports/`, and `viewports.json` per size: canvas = window (CSS rect, backing store, no scroll, no prompt), every
game / pause margin strip shows the red hatch (TASK-343, `hatch_strips` >= 200 reddish px), the map shot has 0 reddish
margin px and every map margin strip shows the grid (detrended profile peaks at the 80/16 phase, not one flat colour) and the menu block is
centred both in logical px (`layout_check`) and on screen (`|gapTop - gapBottom| <= VIEW.k + 0.5`, x centre within 1 px).

TASK-258: a plain `editor` button (the menus' `menuButton` look, 150x50) sits after the last level, on the floor row:
`routeEditorButton(levels)` (js/routemap.js) puts it 20 px right of the box of the last used extra-branch slot
(`routeAssign`; X7 = play-order level 23 with 23 levels), its bottom 4 px above that platform's top, so it follows the
level count. A click or tap sends `ui:map_editor:map` and opens the editor on a blank level (`editorBlankLevel()`, the
`new` content) with `editor.origin = 'map'` (`editor:open:new:map`); play-test / back, export and import work as
usual, and `exit` returns to the map without writing anything into `levels[]` or changing `thisLevel`. Preview cards
avoid the button (`mapCardLayout`), and map_check fails when the button leaves the 30..1250 area or overlaps a used
flag / platform, an obstacle, a preview card or the menu icon.
Regression (TASK-259): the shoot scenario `map_editor` (tests/visual/shoot.py: click the button, blank editor, exit
back to the map, `levels[]` sha256 unchanged) runs in `tests/regression/run_checks.sh` preview (SH1) and full
(tests/regression/shard1.txt); map_check (both modes) checks the button position and overlaps.

Files:

| File | Role |
| --- | --- |
| `js/routemap.js` | Data only: `ROUTEMAP` (slots, branches, wall, portals, obstacles, hops) and helpers (`routeBranch`, `routeAssign`, `routeSlotBox`, `routeLevelAt`, `routeLevelPoint`, `routeFlagRect`, `routeSlotOf`). |
| `js/mapdraw.js` | Drawing (cached map layer + live hover/selection/card layer), input (`mapOpen`, `mapClick`, `mapMove`) and the debug hook. |
| `js/levelsRects.js` | `levelPick(i)`: the single "start level i from a menu" path. The old 8-column grid is gone. |
| `tests/visual/map_check.mjs` | Node validator of the map data (no browser). |
| `tests/visual/map_slots.py` | Debug render of the validated boxes over the concept image. |

## Level order and srcId

`js/levels.js` defines the levels in a fixed source order. Each level gets
`srcId` = its 1-based position in that definition list. srcIds are never renumbered; tools, tests
and saved progress address a level by srcId through `levelBySrc(n)` (index into the play order).

The play order (the `levels` array the game uses) is the explicit srcId list `LEVEL_ORDER` in
`js/levels.js` (TASK-299, the user's order); loading throws if it does not name every defined srcId exactly
once (`node tests/levels/order_check.mjs`). The first 16 entries are the upper route, the last 7 (srcId 2, 4,
5, 6, 7, 9, 10, all non-portal) the lower layer. 'next level' follows this one sequence; 'Thanks for
playing!' comes after srcId 10.

The map (`routeBranch`): play-order levels 0 and 1 are the **start** branch,
portal levels the **main** branch (left of the central wall, through portal A/B, up the right
side), the rest the **extra** branch (floor row). `routeAssign` gives each branch's levels to that
branch's slots (`ROUTEMAP.branches`) in play order. The number shown on a flag is the play-order
position (index + 1), not the srcId.

## Level table (42 levels)

TASK-349..390 added 20 portal levels, srcId 33-52 (display 17-36, main slots M15-M34; TASK-391 documented them here and in
docs/level_rubric.md, "New portal levels srcId 33-52"). The extra branch moved to display 37-42.

TASK-247 removed srcId 8, 11, 14, 27 and 29 (display 30, 3, 6, 19 and 21 of the earlier 32-level order; user:
"lets remove completely levels: 3, 6, 19, 21, 30"). TASK-299 removed srcId 25, 28, 30 and 32 (display 15, 17, 18
and 20 of the 27-level order) and set the play order. TASK-308 removed srcId 7 (display 25 of the 27-level order,
display 21 / X5 of the 23-level order; user: "lets also remove \"current level 25\""). Removed entries in `js/levels.js` are `null` placeholders, so
the remaining levels keep their srcId; display numbers and map slots close the gaps. Current play order
(display = number on the flag; from `node tests/visual/map_check.mjs` `assignment`):

| display | srcId | branch | slot | level (portal levels: name, lineK, idea, predicate) |
| --- | --- | --- | --- | --- |
| 1 | 1 | start | S1 | |
| 2 | 3 | start | S2 | |
| 3 | 18 | main | M1 | |
| 4 | 21 | main | M2 | |
| 5 | 15 | main | M3 | |
| 6 | 12 | main | M4 | |
| 7 | 19 | main | M5 | |
| 8 | 17 | main | M6 | |
| 9 | 22 | main | M7 | |
| 10 | 31 | main | M8 | |
| 11 | 13 | main | M9 | |
| 12 | 16 | main | M10 | |
| 13 | 20 | main | M11 | |
| 14 | 23 | main | M12 | |
| 15 | 24 | main | M13 | |
| 16 | 26 | main | M14 | |
| 17 | 33 | main | M15 | 'portal off' (lineK 2): the portal A refuses the ball, so the way to the flag does not use the pair at all; `pred33` |
| 18 | 34 | main | M16 | 'chimney' (lineK 3): the ball climbs down a chimney between two player walls; `pred34` |
| 19 | 35 | main | M17 | 'backboard' (lineK 2): a steep player line behind the flag throws the ball back into its pocket; `pred35` |
| 20 | 36 | main | M18 | 'back of the portal' (lineK 2): the ball uses the back of A's host line before it goes through A; `pred36` |
| 21 | 37 | main | M19 | 'round trip' (lineK 2): the ball leaves its closed box through A and comes back through B higher; `pred37` |
| 22 | 38 | main | M20 | 'skipping stone' (lineK 2): the stream out of B skips along one flat player line; `pred38` |
| 23 | 39 | main | M21 | 'two-cushion bank' (lineK 3): the ball banks off the two diagonal level walls to reach the flag; `pred39` |
| 24 | 40 | main | M22 | 'ceiling bounce' (lineK 2): the rising stream from B is turned down by a ceiling line; `pred40` |
| 25 | 41 | main | M23 | 'mirror pair' (lineK 1): two portals facing up turn the ball's sideways motion round; `pred41` |
| 26 | 42 | main | M24 | 'the long way round' (lineK 4): the flag is next to the start behind a wall, the ball goes far away and back; `pred42` |
| 27 | 43 | main | M25 | 'decoy portal' (lineK 3): the portals are a trap; the win flies over A's wall; `pred43` |
| 28 | 44 | main | M26 | 'speed from height' (lineK 2): a long free fall into A gives B's stream the speed to cross the pit; `pred44` |
| 29 | 45 | main | M27 | 'periscope' (lineK 2): after B the ball is turned across the tunnel and thrown up by a second line; `pred45` |
| 30 | 46 | main | M28 | 'backwards through the pair' (lineK 3): only the B -> A direction gives the height the flag needs; `pred46` |
| 31 | 47 | main | M29 | 'overshoot and come back' (lineK 3): B's stream flies over the flag, and the ball has to be brought back; `pred47` |
| 32 | 48 | main | M30 | 'ski jump' (lineK 2): a low player ramp throws the ball over a wall into the flag's pit; `pred48` |
| 33 | 49 | main | M31 | 'switchback' (lineK 3): the ball zigzags down a staircase and turns round at each line; `pred49` |
| 34 | 50 | main | M32 | 'bridge over the trap' (lineK 2): a player line bridges the ball over the trap B into A; `pred50` |
| 35 | 51 | main | M33 | 'portal elevator' (lineK 1): the pair lifts the ball 550 px to a flag above its start; `pred51` |
| 36 | 52 | main | M34 | 'tiny portal funnel' (lineK 4): two player lines on opposite sides funnel the ball into the tiny A (h 18); `pred52` |
| 37 | 2 | extra | X1 | |
| 38 | 4 | extra | X2 | |
| 39 | 5 | extra | X3 | |
| 40 | 6 | extra | X4 | |
| 41 | 9 | extra | X5 | |
| 42 | 10 | extra | X6 | |

Spare slots: main M35-M39 (all of M15-M34 are used by srcId 33-52; TASK-349: M28 above bumper_R3, the top-left row M29-M34 reached over the top of the central wall, the left column M35-M39; room for 34 portal levels plus 4 spares), extra X7-X8. The map editor button sits right of X6 (the last level).

Editor drafts (TASK-309, see Editor drafts below) are keyed by these srcIds (or `new` for the blank map-editor
level); a saved draft naming a removed srcId (7, 8, 11, 14, 25, 27-30, 32) stays in storage but is never opened (no
level has that srcId).

## Saved progress

Solved levels are stored under the key `bp.progress.v1` as JSON `{"solved": [srcId, ...]}`
(sorted srcIds, never play-order indices, so reordering levels keeps progress). All levels are
unlocked from the start (`unlock` 1); a solved level has `unlock` 2 (completed flag on the map).
All storage goes through the platform facade (`PLATFORM.storage`, see docs/platform-sdk.md): boot
(index.html `boot()`) awaits `PLATFORM.init()`, reads `bp.progress.v1` and `bp.editorBar.v1` with
`getMany` before the first frame (`loadProgress`, `editorBarLoad`), and `saveProgress` writes with
`setMany`. Blocked storage or a malformed value means "nothing solved" without console errors (the
local backend keeps values in memory). To reset progress with the local backend:
`localStorage.removeItem('bp.progress.v1')`.

## Storage (platform facade)

The game never touches `localStorage` directly; every read and write goes through `PLATFORM.storage`
(`platform.js` + one backend under `platform/backends/`, copied as-is from grapnelninja c61a049).
Boot (`boot()` in index.html) awaits `PLATFORM.init()`, then reads all its keys in one
`PLATFORM.storage.getMany([...])` call before the first frame and sets `bootComplete = true`.

| key | owner | value |
| --- | --- | --- |
| `bp.progress.v1` | js/levels.js (`PROGRESS_STORE`, `loadProgress` / `saveProgress`) | `{"solved": [srcId, ...]}` |
| `bp.lines.v1` | js/linestore.js (`LINES_STORE`, `linesLoad` / `linesSaveDraft` / `linesSavePassed`) | `{[srcId]: {draft, passed, sha}}`, see Saved lines |
| `bp.editorBar.v1` | js/editor.js (`EDITOR_BAR_STORE`, `editorBarLoad` / `editorBarSave`) | editor toolbar position |
| `bp.editorDrafts.v1` | js/editor.js (`EDITOR_DRAFTS_STORE`, `editorDraftsLoad` / `editorDraftSave` / `editorRevert`) | `{"<srcId>" \| "new": {level, ts}}`, see Editor drafts |
| `bp.speed.v1` | index.html (`SPEED_STORE`, `speedLoad` / `speedToggle`) | `'3'` = 3x, anything else 1x; see Speed button |

Writes use `PLATFORM.storage.setMany`; a throwing or rejecting backend (blocked storage) is swallowed,
so the game keeps playing with in-memory values and no console errors.

### Editor drafts (TASK-309)

The editor remembers its working copy per session key: the srcId of the level it was opened on (pause menu /
completion window), or `new` for the route map's blank session. `bp.editorDrafts.v1` holds
`{"<key>": {"level": editorLevelToJSON string, "ts": ms}}`. `editorDraftTick` (gameLoop, not during a drag) and
the toolbar `play` / `exit` and `pagehide` call `editorDraftSave`, which writes only when the copy's JSON differs from
the stored draft; a copy equal to the original level (or the blank level) has no draft. `editorOpen` starts from the
draft when it parses (`editorLevelFromData`), and sends `editor:draft_restore:<ctx>`; otherwise from the level / blank
level as before. The toolbar `revert` button deletes the session's draft and reloads the pristine level
(`EDITOR_ORIGINALS`, cloned at load, so an earlier `exit` write-back does not count) or the blank level. Drafts never
change `levels[]` after a reload, progress, saved player lines or stats; `exit` still writes the copy back to
`levels[thisLevel]` for the session, and `import` replaces the copy (the draft follows). Blocked storage: drafts live in
memory only. Regression: shoot scenario `editor_drafts`.

Switching the backend: index.html loads `platform/backends/local.js` and then `platform.js`. For a
portal build add the portal SDK tag (if any) and the portal backend tag right after `local.js`, e.g.

```html
<script src = "platform/backends/local.js"></script>
<script src = "platform/backends/itch.js"></script>
<script src = "platform.js"></script>
```

The SDK tags and backend ids (`local`, `itch`, `gamepix`, `y8`, `playgama`) are listed in
docs/platform-sdk.md ("Selecting a backend"). `python3 tests/platform/test_backends.py --out DIR`
(it writes DIR/backends.json) does this tag swap in a Playwright route for all five backends and
checks a storage round trip and zero page errors.

## Saved lines

The player's lines are saved per level in `bp.lines.v1`, keyed by `srcId` (never the play-order
index). When a level is opened (`levelChoosed(i)` = `levelReset(i)` + `linesRestore(i)`):

- a) level not passed yet: the last state of the lines is shown (`draft`, written by
  `linesSaveDraft` after a line is drawn, a dragged line is dropped, or a line is deleted);
- b) level passed at least once: the lines of the last pass are shown (`passed`, written by
  `linesSavePassed` once per real win). `passed` wins over `draft`; nothing saved means no lines.

At most `lineK` lines are restored; `linesK` is set to the restored count. Saved values survive a page
reload (they are read at boot through the facade).

Sha guard: each entry stores `sha = levelGeometrySha(level)` (FNV-1a over the level's lines, portals,
ball start and flag). If the level's geometry changes (edited in the editor), the sha no longer matches,
the stale entry is ignored and the next save replaces it, so lines are never restored onto a different
layout. The editor and play-tests (`editorMode`, `playtestLevel`) never read or write this key.

Restart: the menu 'restart', the win-window 'restart' and a ball falling off the map call
`restartKeepLines()`: the ball and level go back to the start and the player's current lines (and
`linesK`) are kept, not reloaded from storage. `restart()` (used by tests/portal/sim.py) is
`levelChoosed(thisLevel)` and restores the saved lines. Checked by the `lines_*` scenarios of
tests/visual/shoot.py.

## Speed button

Placement and visibility: a square 63x63 HUD box with two arrows and a "3x" label (concept
artifacts/concepts/speed/14-arrow-centre-big3x-v2.png), drawn by `drawSpeedIcon()` in js/menu.js.
`speedIconRect()` in index.html is the restart box shifted 73 px left (63 px box + 10 px gap), i.e.
`(978, 20, 63, 63)`, left of the restart box; the run/play box is unchanged. `speedIconVisible()` is
`restartIconVisible()`: shown only after 'run' was clicked (`levelStarted`), and hidden in the editor,
the level menu and the win window. Off = plain HUD box and ink; on = coral box with green arrows. A
click or tap toggles `speedMul` 1 <-> 3 (`speedToggle()`); it is checked before the restart box and
never starts a player line. The play-test 'edit' box moved to `x-292` to make room.

Storage: key `bp.speed.v1` via `PLATFORM.storage` (`'3'` or `'1'`). `speedLoad()` reads it in the
boot `getMany`, so the choice survives a reload; a blocked backend is swallowed and the game keeps the
in-memory value.

Chunked stepping: `gameMechanics()` runs `speedMul` chunks per frame; each chunk is exactly one 1x
frame (`cyclesPerTact` physics steps with the same per-step flag-collision, play-test and off-map
handling). The frame ends after a chunk with an off-map restart, physics turned off, or a new win
(`levelCompletedWindow` false -> true), so a 3x run reaches the same state as 1x in ceil(n/3) frames.

Trail rule: one `trailRecord` sample per chunk (a teleport during the chunk starts a new segment),
so a 3x run draws the same trail points as 1x, only faster.

Checks: `tests/visual/speed_check.py` (srcId 1, 12 win and srcId 24 (2-line win `LEVEL24_LINES` since TASK-333, lineK 2) win at 1x and 3x, 0 state mismatches,
identical trails) and the `speed_*` scenarios of tests/visual/shoot.py.

## Adding a slot for a new level

1. Add the level to `js/levels.js` (at the end, so existing srcIds do not change).
2. Decide its branch: portal level -> `main`, otherwise `extra`.
3. Check whether the branch has a spare slot: `node tests/visual/map_check.mjs` prints
   `branchLevels`, `slotsUsed`, `spareSlots` and `assignment`. The main branch keeps spare slots
   (M15-M39 at the time of writing, the validator requires at least 4); the extra branch
   (X1-X8) has one spare slot (X8); once it is used, a new non-portal level needs a new `X` slot.
   The map's `editor` button follows the last used `X` slot: with X8 used it would leave the field, so
   map_check fails until the floor row (or `ROUTE_EDITOR_BTN`) is rearranged.
4. To add a slot, in `js/routemap.js`:
   - add `ID: [cx, top, w, s]` to `slots` (platform centre x, platform top y, platform width,
     flag scale; 1280x800 game coordinates);
   - append the id to its branch in `branches` (the array order is the play order on the map);
   - add a hop `[prevId, ID]` (optionally with via points `[[x, y], ...]` for banks/bounces, or
     `'gap'` for a portal crossing) so the route line reaches it.
5. Run the validator and, if needed, the debug render:

   ```sh
   node tests/visual/map_check.mjs            # one JSON line, exit 1 on any problem
   python3 tests/visual/map_slots.py --out /tmp/slots.png   # boxes over the concept image
   ```

   map_check fails when a level has no slot, two slots are closer than 70 px, an obstacle / the
   wall / a portal intersects a platform or flag box, a hop is missing or references an unknown
   slot, a slot or obstacle is off the 30..1250 x 30..772 area, a slot overlaps the menu icon, or
   fewer than 4 spare main slots remain, or the `editor` button (TASK-258) is misplaced or overlaps
   something. `problems` lists the failures.
6. Run the map scenarios: `python3 tests/visual/shoot.py --task <dir> --scenarios map,map_progress,map_open,map_play`.

## Debug hook

In the browser console (or from tests via `page.evaluate`):

```js
window.mapDebug([1, 2, 11, 12])   // srcIds to show as solved
```

It opens the map with exactly those srcIds solved (all others unlocked, unsolved), in memory only
(nothing is written to `bp.progress.v1`), stops physics and closes the menus. It returns the
1-based number of the next level to play (the lamp). After drawing, `window.mapState` holds the
render stats (`next`, `hops`, `coralHops`, `lamps`, `flags`, `slots`, `builds`); `window.mapCard` /
`window.mapCardInfo` describe the preview card, and `window.mapCardCheck()` returns the card
layout of every level (overlap / on-screen check). `shoot.py` scenarios `map` and `map_progress`
use the hook.
