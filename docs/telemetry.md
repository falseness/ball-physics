# Telemetry

Game telemetry goes through the ANALYTICS facade (`analytics.js`, ported from grapnelninja in TASK-190;
backends in `analytics/backends/`). Game code never calls the backend directly. Level telemetry lives in
`js/telemetry.js` (`TELEMETRY`, TASK-191; UI, line and session events TASK-192). Builds from automated browsers start with `test-` (see
`analyticsBuild()` in `index.html`) so reports can leave them out.

## Where the data goes

```
game (TELEMETRY -> ANALYTICS facade -> gameanalytics backend + GA SDK v5.0.0)
  -> relay https://stats.playdiplomacy.online  (first-party host, so ad blockers do not drop it)
       -> tap ga_tap.py -> GameAnalytics api.gameanalytics.com -> game "ball-physics" (dashboards)
                        -> raw copy of every request body, user id kept, one file per game key and UTC day
            /var/lib/ga-tap/events-<game key>-<YYYY-MM-DD>.jsonl
```

- **GameAnalytics game**: "ball-physics". Its keys are `GA_KEYS` in `analytics/backends/gameanalytics.js` (copy in
  `/root/credentials/ball-physics/gameanalytics.json`). `GA_COLLECTOR_HOST` points the SDK at the relay; the browser
  never talks to `gameanalytics.com`.
- **Relay**: Caddy on `stats.playdiplomacy.online` (`/etc/caddy/Caddyfile`) reverse-proxies to the tap
  (`/usr/local/bin/ga_tap.py`, systemd unit `ga-tap`, 127.0.0.1:8790), which saves each request and forwards it
  unchanged to `https://api.gameanalytics.com` (`/v2/<key>/init`, `/v2/<key>/events`). The relay is shared with
  grapnelninja; the per-key files keep the two games apart.
- **Raw files**: `/var/lib/ga-tap/events-<game key>-<day>.jsonl` (since TASK-194, 2026-11-24 03:11 UTC). Older days
  are in the combined `events-<day>.jsonl` (all games; the request path holds the key). Requests without a key go to
  `events-unknown-<day>.jsonl`. Each line is one request record (`ts`, `test`, `ip`, `ua`, `path`, `status`, `body`: GA event list with
  `user_id`, `session_id`, `build`, `event_id`, `value`, `event_uuid`). This is the source of `tools/stats_report.py`;
  GameAnalytics keeps aggregated dashboards only.
- **Backend `none`** (`analytics/backends/none.js`): sends nothing, only fills `ANALYTICS.debugLog`. Used by the
  `telemetry_levels` / `telemetry_ui` shoot scenarios and `tests/platform/test_analytics.py --backend none`; the
  other regression scenarios load the `gameanalytics` backend (see "Regression (TASK-196)" below).

## Test builds

The GA build name is `<build id>` from `js/buildinfo.js` (`BUILD_CONFIG.build`). The repo keeps it empty: a page
served straight from the repo reports `dev-<YYYYMMDD>`; a release copy is stamped with
`python3 tools/stamp_build.py --root DIR` -> `<git short sha>-<YYYYMMDD>` (with a portal source:
`<portal>-<build id>`). Any automated browser (`navigator.webdriver`, i.e. playwright: shoot.py, sim.py, the
platform checks) or a page opened with `?gaTest=1` gets the prefix `test-` (`test-dev-20261124`,
`test-live-20261124`). The backend adds the prefix itself, so `BUILD_CONFIG.build` must never carry it. Test
records are also flagged `test: true` by the tap. `tools/stats_report.py` drops both unless `--include-test`;
in GameAnalytics filter out builds starting with `test-`. Live checks use a new build name per run
(`--build <name>-<day>`) so their counts are not mixed with an earlier run.

## Level attempts (TASK-191)

Each level start is one **attempt** of that level. Levels are identified by `srcId` (`levels[thisLevel].srcId`),
never by play-order index. An attempt starts when:

| reason    | where                                                                     |
|-----------|---------------------------------------------------------------------------|
| `boot`    | the page opens the current level (`boot()` in `index.html`)               |
| `map`     | a level is picked on the route map (`levelPick`, `js/levelsRects.js`)     |
| `next`    | 'next level' on the completion window                                     |
| `skip`    | 'skip level' in the pause menu (TASK-260)                                 |
| `restart` | a restart button: HUD restart box, pause menu 'restart', completion window 'restart' |
| `offmap`  | the automatic restart after the ball left the map                         |
| `resume`  | a run starts and no attempt is open (back from the editor, map closed back to the level, bfcache restore) |

An attempt ends once: a win (`Complete`), off-map / restart / abandon (`Fail`), or silently when the editor
is opened from the level. Leaving an unwon attempt by opening the map, by 'next level' or by page hide sends
`abandon`; leaving it by pause-menu 'skip level' sends `skip` instead (TASK-260). Play-tests and the editor send no level events and count nothing (editor events: TASK-232 section below).

## Event catalogue

`<srcId>` is the level's source id, level names in progression events are `L<srcId>`.

| event id | when | value | ticket |
|----------|------|-------|--------|
| progression `Start`, `L<srcId>` | an attempt starts (any reason above) | - | TASK-191 |
| progression `Complete`, `L<srcId>` | the attempt's first win (ball reaches the flag) | - | TASK-191 |
| progression `Fail`, `L<srcId>` | an unwon attempt ends by off-map, restart button or abandon | - | TASK-191 |
| `level:<srcId>:attempt` | an attempt starts, right after progression `Start` | attempt number of this user for this level (1, 2, ...) | TASK-191 |
| `level:<srcId>:win` | win, right after progression `Complete` | seconds from the attempt's first run to the win | TASK-191 |
| `level:<srcId>:win_attempt` | win, after `win` | attempt number of the winning attempt | TASK-191 |
| `level:<srcId>:first_win` | the user's first win of this level (once per user, from `bp.stats.v1`) | - | TASK-191 |
| `level:<srcId>:fail:offmap` | the ball left the map (automatic restart follows) | TASK-311: seconds since the attempt started (0.01; was -) | TASK-191 |
| `level:<srcId>:restart` | the player pressed a restart button (HUD, pause menu, completion window) | TASK-311: seconds since the attempt started (the open attempt, or the last attempt of this level when it is already won; was -) | TASK-191 |
| `level:<srcId>:abandon` | an unwon attempt was left: map opened, next level, page hide | TASK-311: seconds since the attempt started (was -) | TASK-191 |
| `level:<srcId>:skip` | pause menu 'skip level' on an unwon attempt, sent in place of `abandon` (then progression `Fail`, then the next level's `Start` / `attempt` with reason `skip`); counts in `skips` of `bp.stats.v1`; the level stays unsolved | TASK-311: seconds since the attempt started (was -) | TASK-260 |
| `level:<srcId>:end_seconds:<win\|offmap\|restart\|abandon\|skip>` | once when an attempt ends with that reason, right after the reason's own event (`win`: after `win_attempt` / `first_win`; the others: before `Fail`); an attempt that ends silently (editor opened, won attempt left) sends none | seconds since the attempt started (0.01; for `win` this is the whole attempt, while `level:<srcId>:win` keeps the time from the first run) | TASK-311 |
| facade `startSession` | the page boots (`analyticsStart()`), and a page restored from the back/forward cache; TASK-311: only when no facade session is open (each start opens a new `ANALYTICS.sessionId()`) | - | TASK-190 |
| facade `endSession` | `pagehide` (after `flush`); TASK-311: once per facade session: a second `pagehide` of the same session (or one after a reload's) delegates nothing | - | TASK-190 |
| facade `addErrorEvent` | a JS error: window `error` or `unhandledrejection` (`ANALYTICS.error('error', message)`), at most 3 times per distinct message and 100 per session | `'<Error name>: <message> @ <file>:<line>'` cut to 200 chars | TASK-311 |
| `ui:run:<ctx>` | the HUD play box starts or resumes the run | - | TASK-192 |
| `ui:pause:<ctx>` | the HUD play box pauses the run | - | TASK-192 |
| `ui:restart:<ctx>` | a restart button: HUD restart box, pause menu 'restart', completion window 'restart' (before the `level:` events) | - | TASK-192 |
| `ui:menu_open:<ctx>` | the HUD menu icon opens the pause menu (buttons top to bottom: resume / restart / skip level / Levels / editor, TASK-260; no 'skip level' on the last level in play order or in a play-test) | - | TASK-192 |
| `ui:menu_close:<ctx>` | the pause menu closes by any of its buttons, right after that button's event | - | TASK-192 |
| `ui:resume:<ctx>` | pause menu 'resume' | - | TASK-192 |
| `ui:skip_level:<ctx>` | pause menu 'skip level' (`<ctx>` = `L<srcId>` of the skipped level): then `menu_close`, `level:<srcId>:skip` (no `abandon`), `Fail`, and the next level in play order starts | - | TASK-260 |
| `ui:map_open:<ctx>` | pause menu or completion window 'Levels' opens the route map (TASK-255: the completion window has no `menu_close`; TASK-256: after a win it sends no `abandon`, the won attempt is already closed; a play-test's completion window sends no `ui:` event) | - | TASK-192 |
| `ui:map_close:<ctx>` | the map closes: its menu icon (back to the pause menu) or a level starts from it | - | TASK-192 |
| `ui:map_level:<ctx>` | a click / tap on a level slot on the map (selects it, or starts the selected one) | srcId of that level | TASK-192 |
| `ui:map_editor:<ctx>` | the route map's `editor` button after the last level (`<ctx>` = `map`); then `editor:open:new:map` | - | TASK-258 |
| `ui:preview_play:<ctx>` | the preview card's play button | srcId of that level | TASK-192 |
| `ui:next_level:<ctx>` | completion window 'next level' (buttons top to bottom: next level / restart / editor / Levels; no 'next level' on the last level or in a play-test, TASK-255) | - | TASK-192 |
| `ui:speed_on:<ctx>` | the HUD speed box switches to 3x | - | TASK-192 |
| `ui:speed_off:<ctx>` | the HUD speed box switches back to 1x | - | TASK-192 |
| `ui:editor_open:<ctx>` | the editor button, under 'restart' (pause menu or completion window; the small logo-frame editor button is gone, TASK-255; not in play-tests) | - | TASK-192 |
| `ui:line_delete_bin:<ctx>` | the bin of a selected player line | - | TASK-192 |
| `ui:rotate_prompt:<rctx>` | the portrait-phone rotate prompt is shown (a touch-first device: coarse primary pointer, or touch points with a screen short side <= 600 CSS px; window taller than wide), once per show, on every resize into portrait and at boot when the page opens in portrait; a level on screen gets the pause menu (no `ui:menu_open`). `<rctx>` = `L<srcId>`, `map`, or `editor` (editor and its play-tests); sent in every state, play-tests included. Covered by the `portrait_prompt` shoot scenario. `tools/stats_report.py` counts it per user and context in `users.<uid>.rotate_prompt` (`{rctx: shows}`, TASK-341), not as a button | - | TASK-338 |
| `lines:<srcId>:place` | a player line is placed (second click / touch release; TASK-347: also the lift of an aim touch that started with a line in progress, still or moved) | the line's index in this attempt (1, 2, ...) | TASK-192 |
| `lines:<srcId>:delete` | a player line is deleted with the bin (after `ui:line_delete_bin`) | - | TASK-192 |
| `lines:<srcId>:drag` | a player line end is dragged and dropped | 1 = drop accepted, 0 = rejected (end put back) | TASK-192 |
| `lines:<srcId>:reject_limit` | a click / tap on the field while the level's `lineK` limit is reached | - | TASK-192 |
| `lines:<srcId>:used` | every run start (last line placed, play box run / resume) | player lines on the field | TASK-192 |
| `lines:<srcId>:geo:<idx>:<x1>_<y1>_<x2>_<y2>` | right after `lines:<srcId>:place` (`<idx>` = the place index) and after every accepted `lines:<srcId>:drag` (`<idx>` = the index the line was placed with, 0 = a line restored from storage); integer logical px of both ends after the action (negative clamped to 0) | line length in logical px (0.01) | TASK-311 |
| `session:play_seconds` | active play time reaches a milestone | 30, 60, 120, 300, 600, TASK-311: then every further 600 (1200, 1800, ...); each once per session | TASK-192 |
| `session:play_total` | `pagehide`, after `levels_seen`; once per facade session | active play seconds this session (0.01; 0 = none) | TASK-311 |
| `session:hide` | `visibilitychange` to hidden | - | TASK-192 |
| `session:levels_seen` | `pagehide` (before `flush` / `endSession`); TASK-311: once per facade session | distinct srcIds with an attempt this session | TASK-192 |
| `screen:<pause\|map\|win\|editor>:<ctx>` | a visit to that screen ends (another screen is shown, or `pagehide` while on it, before `session:screen_total`); `<ctx>` = `L<srcId>` of the current level when the visit started, `new` in a blank route-map editor session (also its play-tests) | visible seconds of the visit (0.01) | TASK-313 |
| `session:screen_total:<pause\|map\|win\|editor\|play>` | `pagehide`, after `play_total`, in this order; once per facade session | visible seconds on that screen this session (0.01; 0 = none) | TASK-313 |
| `session:pending_drop` | the backend goes live (GA init answered) after more than 200 (`PENDING_MAX`) calls waited for it, on this page or saved by earlier pages that unloaded before going live; once per such go-live, before this page's own held calls | calls not kept (past the 200 oldest) | TASK-320 |
| `error:js:<error\|promise>` | right after the facade `addErrorEvent` of a reported JS error (`error` = window `error`, `promise` = `unhandledrejection`) | JS errors reported so far this session, this one included | TASK-311 |
| `error:js:suppressed` | `pagehide`, after `play_total`, when this session had errors over the caps (a 4th+ copy of a message, or over 100 errors) | errors not reported this session | TASK-311 |
| `editor:open:<ctx>:<from>` | the editor opens; `<from>` = `menu` (pause menu button), `win` (completion window button) or `map` (the route map's `editor` button, TASK-258: a blank level, so `<ctx>` = `new` for every `editor:` event of that session; its `exit` returns to the map and changes no level) | - | TASK-232 |
| `editor:sum:<ctx>:<h>:lines` | level summary at `play`, `export` and `exit`, before the action | level lines | TASK-232 |
| `editor:sum:<ctx>:<h>:portals` | same moment, after `lines` | portals (0 or 2) | TASK-232 |
| `editor:sum:<ctx>:<h>:linek` | same moment, after `portals` | `lineK` | TASK-232 |
| `editor:sum:<ctx>:<h>:changed` | same moment, after `linek` | 1 = `editorLevelToJSON` differs from the copy taken at open, 0 = same | TASK-232 |
| `editor:actions:<ctx>` | right before `editor:exit` / `editor:abandon` | toolbar button clicks + object edits this editor session | TASK-232 |
| `editor:exit:<ctx>` | toolbar `exit` (after the summary and `actions`) | seconds in the editor since open, play-test time excluded | TASK-232 |
| `editor:abandon:<ctx>` | `pagehide` while the editor is open (not during a play-test), after `actions` | seconds, as `exit` | TASK-232 |
| `editor:draft_restore:<ctx>` | right after `editor:open`, when the session starts from the saved draft (`bp.editorDrafts.v1`) instead of the level (or the blank level) | - (not an action) | TASK-309 |
| `editor:tool:<ctx>:<select\|line\|portal\|delete>` | a tool button | - | TASK-233 |
| `editor:snap:<ctx>:<on\|off>` | the `snap` toggle (state after the click) | - | TASK-233 |
| `editor:rotate:<ctx>:<cw\|ccw>:<flag\|portal\|line>` | ⟳ / ⟲; the last part is what the button rotated (selected portal, selected line, else the flag) | - | TASK-233 |
| `editor:portal_size:<ctx>:<bigger\|smaller>` | `size +` / `size -` | new opening h; 0 = refused or no change (no portal selected, limit, does not fit) | TASK-233 |
| `editor:linek:<ctx>:<inc\|dec>` | `lines +` / `lines -` | `lineK` after the click (also when clamped at 0 / 5) | TASK-233 |
| `editor:btn:<ctx>:<new\|revert\|play\|export\|import\|exit>` | an action button (TASK-309: + `revert`), before its action (so before the `sum` rows of `play` / `export` / `exit`) | - | TASK-233 |
| `editor:import:<ctx>:<ok\|invalid\|old_format>` | `editorImportText` finished (after the picked file was read) | - | TASK-233 |
| `editor:bar_move:<ctx>` | a toolbar drag that moved the panel (mouseup / touchend) | - | TASK-233 |
| `editor:line:<ctx>:<add\|cancel>` | line tool: `add` = the second click appended a line, `cancel` = the second click hit the pending point | `add`: level lines after it | TASK-234 |
| `editor:line_move:<ctx>:<ok\|refused>` | a dropped whole-line drag (select tool): `ok` = the line moved, `refused` = reverted with an error | - | TASK-234 |
| `editor:line_end:<ctx>:<ok\|refused\|degenerate>` | a dropped line-end drag: `ok` = the end moved, `refused` = reverted with an error, `degenerate` = reverted (< 1 px) | - | TASK-234 |
| `editor:line_del:<ctx>:<tool\|key>` | a line removed by the delete tool / by Delete or Backspace | - | TASK-234 |
| `editor:portal:<ctx>:<a\|b>` | portal tool: `a` = portal A placed (pending), `b` = the pair completed | - | TASK-234 |
| `editor:portal_move:<ctx>:<ok\|refused>` | a dropped portal drag: `ok` = it moved, `refused` = reverted (`portals overlap`) | - | TASK-234 |
| `editor:portal_del:<ctx>` | the delete tool removed the portal pair | - | TASK-234 |
| `editor:move:<ctx>:<ball\|flag>` | a dropped ball start / flag drag that moved it | - | TASK-234 |
| `editor:error:<ctx>:<code>` | once per `editorShowError` call (sent by it); `<code>` = the message slugged to `[a-z0-9_]` | - | TASK-234 |
| `edit:<h>:attempt` | play-test: an attempt starts (`play`, a restart, an off-map restart, a run after a win) | attempt number for this `<h>` in this session | TASK-235 |
| `edit:<h>:run` | play-test: the run starts (last line or the play box) | - | TASK-235 |
| `edit:<h>:restart` | play-test: a restart button (HUD box, pause menu, completion window), before the new `attempt` | - | TASK-235 |
| `edit:<h>:offmap` | play-test: the ball left the map (automatic restart), before the new `attempt` | - | TASK-235 |
| `edit:<h>:win` | play-test: the ball reached the flag (once per attempt) | seconds from the attempt's first run | TASK-235 |
| `edit:<h>:line_place` | play-test: a player line placed | the line's index in this attempt | TASK-235 |
| `edit:<h>:line_delete` | play-test: the bin removed a player line | - | TASK-235 |
| `edit:<h>:line_drag` | play-test: a player line end dropped | 1 = accepted, 0 = rejected | TASK-235 |
| `edit:<h>:<speed_on\|speed_off>` | play-test: the HUD speed box | - | TASK-235 |
| `edit:<h>:back` | play-test: back to the editor (HUD `edit` box, completion window `editor`, pause menu `editor`) | - | TASK-235 |

Order on a restart: `restart`, then `end_seconds:restart` + `Fail` (only for an unwon attempt), then `Start` + `attempt`.
Order on an off-map: `fail:offmap`, `end_seconds:offmap`, `Fail`, then `Start` + `attempt`.

### Screen time (TASK-313)

Screens (js/telemetry.js `screenName`, first match): `editor` = editor mode, not a play-test; `map` = the route map,
preview card included; `win` = the completion window; `pause` = the pause menu; `play` = everything else (the level,
play-tests and their menus count as their screens: a play-test's pause menu is `pause`). The screen is checked every
game-loop frame (`TELEMETRY.tick`), at `visibilitychange` and at `pagehide`; a change ends the open visit. Time counts
only while the page is visible: `visibilitychange` to hidden stops the visit's clock at once, visible restarts it (a
hidden tab adds nothing to a visit or a total). `play` visits send no `screen:` event; their time is in
`session:screen_total:play`. A page restored from the back/forward cache starts its new session's visits and totals
from zero. Changed: `tests/visual/telemetry_expected_ui.json` gains the five `session:screen_total:*` rows ('time>0')
after `session:play_total`, written by `tests/visual/telemetry_expected_313.py` from a telemetry_ui run; no existing
event changed. Test: shoot.py scenario `telemetry_screens` (page.clock: pause 4 s + 0.5 s, map 7 s visible with 10 s
hidden, win 3 s, editor 5 s, pause 2 s ended by pagehide; values within +-0.05 s, totals = sums) -> `screens.json`.

### Gaps closed (TASK-311)

Changes to existing events: `fail:offmap`, `restart`, `abandon` and `skip` now carry a value (seconds since the
attempt started, rounded to 0.01; before: none); `session:play_seconds` goes on after 600 s every further 600 s;
`session:levels_seen` and the facade `endSession` are sent once per facade session (a duplicate `pagehide` sent them
again before); a page restored from the back/forward cache counts play time, milestones and JS errors from zero for
its new session. New: `end_seconds`, `lines:<srcId>:geo`, `session:play_total`, `addErrorEvent` + `error:js:*`.

Sessions: `analytics.js` keeps a facade session `{id, open}`. `sessionStart()` opens one with a new id
(`ANALYTICS.sessionId()`, `<page token>-<n>`) only when none is open; `sessionEnd()` ends it once. `pagehide` ends
it (normal close, reload, navigation, entering the back/forward cache), `pageshow` with `persisted` opens the next one
(`TELEMETRY.sessionRestarted()`). So every session id gets exactly one `endSession`, whatever mix of reload, bfcache
restore and repeated `pagehide` happens. `debugLog` entries carry `sid` (the session id at the call).

JS errors: `js/telemetry.js` adds window `error` and `unhandledrejection` listeners when it loads. The message is
`'<name>: <message> @ <file base name>:<line>'` (a rejection takes the first location of `reason.stack`), cut to
200 chars. Each distinct message is reported at most 3 times and at most 100 errors per session; the rest are counted
and sent at `pagehide` as `error:js:suppressed`. These caps are the only throttling of any event.

Check: `python3 tests/visual/shoot.py --task TASK-NNN --scenarios telemetry_gaps` (page.clock, ~1 min) writes
`gaps.json` (milestones up to 1200 in a 1300 s session, `play_total` = active time, the four valued reasons and
`end_seconds` against scripted durations, geo against the drawn coordinates, injected errors and the caps) and
`session_end.json` (start / end per session id across reload, back navigation, bfcache hide / restore, duplicate
`pagehide` and a normal close). `tests/visual/telemetry_expected_311.py <run dir> --write` rewrote the levels / ui
expected files from a run, changing only the events above.

## UI, line and session events (TASK-192)

`<ctx>` is the context segment of a button event: `L<srcId>` inside a level, `map` on the route map. Buttons are
sent outside the editor and outside play-tests (the map counts even when it was opened from a play-test). Line
events are sent for real levels only. Nothing is sampled, rate-limited or deduplicated; touch taps and drags go
through the same handlers as mouse clicks (`handleClick`, `dragDrop`), so they send the same events.

Order of a pause menu button (menu order resume / restart / skip level / Levels / editor, TASK-260): the button (`resume`, `restart`, `skip_level`, `map_open`, `editor_open`), then `menu_close`, then
the level events it causes (`restart` / `Fail` / `Start`, `abandon`, `skip`). A level started from the map:
`map_level` or `preview_play`, `map_close`, then `Start` + `attempt`.

Active play (`session:play_seconds`) counts game-loop frame time (at most 1 s per frame) while a level is shown
without the map, the pause menu or the completion window, outside the editor and play-tests, in a visible page.

## Editor events (TASK-232)

`<ctx>` of an editor event is `L<srcId>` of the level the editor was opened on (kept for the whole editor session,
also after `new` / `import`). `<h>` = `TELEMETRY.levelHash(W)`: 8-hex FNV-1a (32 bit) of `editorLevelToJSON(W)` of
the working copy (at `play`: the copy that gets play-tested, which has the same JSON). Editor events go through
`TELEMETRY.editor(name, value)` and are sent only while `TELEMETRY.editorActive()` (editor on, no play-test).
An editor action is one toolbar button click (tool, `snap`, every action button including `play`, `export` and `exit`)
or one object event (TASK-234 below). Play-test time is subtracted from the
`exit` / `abandon` seconds. Script and expected list: shoot.py `telemetry_editor`, tests/visual/telemetry_expected_editor.json.

TASK-233: every toolbar event above (`tool`, `snap`, `rotate`, `portal_size`, `linek`, `btn`, `import`, `bar_move`)
is one editor action (it replaces the plain button-click count of TASK-232; an `import` thus counts `btn` and the
outcome). They are sent from `editorClick` / `editorMouseUp` / `editorImportText`, which mouse and touch input share.

TASK-234: object events (`line`, `line_move`, `line_end`, `line_del`, `portal`, `portal_move`, `portal_del`, `move`) are
sent from `editorLineClick`, `editorPortalClick`, `editorDeleteAt`, `editorMouseUp` (mouse and touch) and `editorKeyDown`
(`TELEMETRY.editorEdit`). Each one is one editor action, also `cancel`, `refused` and `degenerate`; they replace the
TASK-232 "changed the working copy" edit count. A press that only selects (no change) and the first click of a line
send nothing. `editor:error:<ctx>:<code>` is sent by `editorShowError` itself (codes: `portals_overlap`,
`portals_go_on_lines`, `portal_does_not_fit`, `line_would_leave_the_field`, `line_too_short_for_its_portal`,
`invalid_level_file`, `old_portal_format`) and is not an action; it comes before the refused event of the same drop
(`error`, then `line_end:...:refused`) and after `import:...:<invalid|old_format>`.

TASK-235: play-test events `edit:<h>:<name>` go through `TELEMETRY.playtest(name, value)` and are sent only while the
play-test started by the editor's `play` runs (`playtestLevel` is that copy, editor closed). `<h>` is
`levelHash(playtestLevel)` taken at `play`, so it equals the `editor:sum:<ctx>:<h>` hash sent right before. The play-test
sends no `level:`, `lines:` or `ui:` events (the route map, opened from a play-test, still sends `ui:`) and never touches
`bp.stats.v1`. Order at `play`: `editor:btn:...:play`, the four `editor:sum` rows, `edit:<h>:attempt`. Order on a
restart / off-map: `restart` / `offmap`, then `attempt`. `back` comes before the editor is on again.

Order at `exit`: `btn:...:exit`, `sum:...:lines`, `portals`, `linek`, `changed`, `actions`, `exit`. Order on `pagehide` with the editor open:
`editor:actions`, `editor:abandon`, then the level / session events below.

On `pagehide`: `abandon` / `Fail` for an unwon attempt, `session:levels_seen`, then `flush` and `endSession`.

## First 60 seconds (TASK-238..241, TASK-312)

Why players leave at the start. **t0** = the rAF time of the first `gameLoop` frame after `bootComplete`
(`TELEMETRY.firstFrame`, `index.html` `boot()`). The **window** is t0..t0+60 s (TASK-312; it was t0..t0+30 s with the prefix `f30:` before). `load:` / `ctx:` rows are sent once per
page load at t0; `f60:` rows only inside the window (plus one `leave` when the page hides or closes inside it). Times are
integer ms (load stages: since navigation start; `f60:` values: since t0). `<k>` = `new` for a visitor's first-ever session
(no `bp.first.v1` at boot; the key is read and written only through `PLATFORM.storage`, written after t0) or `ret`.
Ids follow the GameAnalytics design-id form (at most 5 parts, `[A-Za-z0-9_.-]`, 64 chars each, numeric values). Nothing
is sampled, throttled or coalesced; touch input goes through the same listeners as the mouse. Scripts and expected
values: shoot.py `telemetry_first60` (alias `telemetry_first30`; visitors A-F under a paused `page.clock`),
`tests/visual/telemetry_expected_first60.json` (written by `tests/visual/f60_expected.py` from a run).

TASK-312 changes (listed reason for the expected-file change): the first-30 window (`f30:` ids, TASK-239..240) became the
first-60 window: every `f30:` id is now sent as `f60:` with the same step names, `leave` / `leave_step` / `end` (`end` at
t0+60 s), heartbeats at 5..60 s (12 beats), plus the detail rows marked TASK-312 below. Builds before TASK-312 sent
`f30:` ids; `tools/stats_report.py` still reads them into its `first30` section (old rows: the same table with `f30:`,
`end` at 30 s, beats 5..30 s). `tests/visual/telemetry_expected_first30.json` was replaced by the first-60 file.

| event id | when | value | ticket |
|----------|------|-------|--------|
| `load:html` | t0, once per page load | ms since navigation start: `responseEnd` of the navigation entry; -1 = not measurable | TASK-238 |
| `load:dom` | t0, once per page load | ms since navigation start: `domContentLoadedEventEnd`; -1 = not measurable | TASK-238 |
| `load:onload` | t0, once per page load | ms since navigation start: `loadEventEnd`; -1 when the load event has not ended yet; -1 = not measurable | TASK-238 |
| `load:boot` | t0, once per page load | ms since navigation start: `boot()` entry (`TELEMETRY.loadMark`); -1 = not measurable | TASK-238 |
| `load:platform` | t0, once per page load | ms since navigation start: after `PLATFORM.init`; -1 = not measurable | TASK-238 |
| `load:storage` | t0, once per page load | ms since navigation start: after the storage `getMany`; -1 = not measurable | TASK-238 |
| `load:fonts` | t0, once per page load | ms since navigation start: after `fontsReady`; -1 = not measurable | TASK-238 |
| `load:first_frame` | t0, once per page load | ms since navigation start: t0 itself; -1 = not measurable | TASK-238 |
| `load:transfer_kb` | t0, after the stages | navigation + resource `transferSize` / 1024, rounded | TASK-238 |
| `load:resources` | t0 | resource entries loaded so far | TASK-238 |
| `load:nav:<navigate\|reload\|back_forward\|prerender>` | t0 | - | TASK-238 |
| `ctx:input:<touch\|mouse>` | t0; `touch` = `(pointer: coarse)` | - | TASK-238 |
| `ctx:embed:<top\|iframe>` | t0 | - | TASK-238 |
| `ctx:platform:<platformId>` | t0; `PLATFORM.platformId` (`local` without one) | - | TASK-238 |
| `ctx:vw:<lt480\|lt768\|lt1024\|lt1440\|ge1440>` | t0; `innerWidth` bucket | - | TASK-238 |
| `ctx:visitor:<new\|ret>` | t0; `<k>` of this page load | - | TASK-238 |
| `f60:<k>:first_move` | funnel step 1 (pointer): the first `mousemove` / `touchmove`; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:first_press` | funnel step 2 (pointer): the first `mousedown` / `touchstart` anywhere on the page; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:point1` | funnel step 3 (line): a line's first point (`handleClick`'s new `Line`, `startLineAtEnd`, a touch drag start); once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:point2` | funnel step 4 (line): a player line placed (`TELEMETRY.linePlaced`); once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:line_drag` | funnel step 5 (line): a player line end dropped (accepted or not); once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:line_delete` | funnel step 6 (line): a player line deleted with the bin; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:reject_limit` | funnel step 7 (line): a press on the field with the `lineK` limit reached; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:run` | funnel step 8 (play): a run starts (auto-run after the last line, or the play box); once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:pause` | funnel step 9 (play): the HUD play box pauses the run; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:offmap` | funnel step 10 (play): the ball left the map; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:restart` | funnel step 11 (play): a restart button; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:win` | funnel step 12 (play): the ball reached the flag; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:menu_open` | funnel step 13 (navigation): the HUD menu icon opens the pause menu; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:map_open` | funnel step 14 (navigation): the route map opens; once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:level_change` | funnel step 15 (navigation): a level started from the map, by 'next level' or by pause-menu 'skip level' (TASK-260); once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:hidden` | funnel step 16 (tab): `visibilitychange` to hidden (after `leave`); once, first time inside the window | ms since t0 | TASK-239 |
| `f60:<k>:end` | t0+60 s, if the page is still open (no `pagehide` before) | furthest funnel index reached (0 = none) | TASK-239 |
| `f60:<k>:leave` | `visibilitychange` hidden or `pagehide` inside the window, once | ms since t0 | TASK-239 |
| `f60:<k>:leave_step:<step>` | right after `leave` (then `ANALYTICS.flush`) | - (`<step>` = last step sent before, or `none`) | TASK-239 |
| `f60:press:<target>:<gx>_<gy>` | every `mousedown` / `touchstart` inside the window | ms since t0 | TASK-240 |
| `f60:hb:<s>:moved` | heartbeat at `<s>` = 5, 10, ..., 60 s after t0 (12 beats) while the page is open | pointer path in logical px since the previous beat | TASK-240 |
| `f60:hb:<s>:idle` | same beat, after `moved` | ms since the last pointer / key input (or t0) at the nominal beat time | TASK-240 |
| `f60:hb:<s>:visible` | same beat | 1 = visible, 0 = hidden | TASK-240 |
| `f60:hb:<s>:step` | same beat | furthest funnel index so far | TASK-240 |
| `f60:hb:<s>:hover:<htarget>` | same beat, after `step` (TASK-312) | - (`<htarget>` = the press target at the last pointer position, mouse or touch; `none` before any pointer input) | TASK-312 |
| `f60:pt:<point1\|point2\|drag>:<gx>_<gy>:<x>_<y>` | every line point inside the window: `point1` = a line's first point, `point2` = the placed line's second point, `drag` = the pointer at a line drop (accepted or not); `<x>_<y>` = exact logical px, rounded | ms since t0 | TASK-312 |
| `f60:run:<win\|offmap\|restart\|abandon>:<gx>_<gy>` | a run (from `TELEMETRY.run`, a resumed run keeps its start) ends inside the window; cell = the ball's last position (before the off-map / restart reset); skip, editor and level changes end a run without it | run time in ms | TASK-312 |
| `f60:key:<arrow\|letter\|digit\|space\|enter\|escape\|other>` | every `keydown` (by `KeyboardEvent.key`) | ms since t0 | TASK-312 |
| `f60:rclick:<gx>_<gy>` | every `contextmenu` (right click, long press) | ms since t0 | TASK-312 |
| `f60:resize:<lt480\|lt768\|lt1024\|lt1440\|ge1440>` | every window `resize` (`innerWidth` bucket, as `ctx:vw`) | ms since t0 | TASK-312 |
| `f60:orient:<portrait\|landscape>` | `matchMedia('(orientation: portrait)')` change | ms since t0 | TASK-312 |
| `f60:wheel` | every `wheel` event without `ctrlKey` | ms since t0 | TASK-312 |
| `f60:pinch` | a pinch-zoom attempt: a `touchstart` that brings the touches to 2 or more, or a `wheel` with `ctrlKey` (trackpad pinch) | ms since t0 | TASK-312 |

Funnel indexes (`end` / `hb:<s>:step` values; index = position in `F60_STEPS` + 1):

| index | step | group |
|---|---|---|
| 1 | first_move | pointer |
| 2 | first_press | pointer |
| 3 | point1 | line |
| 4 | point2 | line |
| 5 | line_drag | line |
| 6 | line_delete | line |
| 7 | reject_limit | line |
| 8 | run | play |
| 9 | pause | play |
| 10 | offmap | play |
| 11 | restart | play |
| 12 | win | play |
| 13 | menu_open | navigation |
| 14 | map_open | navigation |
| 15 | level_change | navigation |
| 16 | hidden | tab |

Press targets (`<target>`, `index.html` `f60PressTarget`, decided in the capture phase before any game handler, in
`handleClick`'s priority): `map` (route map open), `other` (editor, completion window, play-test edit box, outside the
field / letterbox), `menu` (pause menu open), `hud_menu`, `hud_play`, `hud_restart`, `hud_speed`, `bin`, `line_end`,
`line`, `ball`, `flag` (bounding box of the flag), `field` (anything else on the field). `<gx>_<gy>` = `floor(x / 40)` _
`floor(y / 40)` on the logical 1280x800 field, clamped to 0..31 / 0..19. TASK-346: a `touchstart` press is classified
with the touch hit radii the game itself uses for fingers (`js/select.js` `hitRadius(..., 'touch')`: end 26, line 22,
bin 26 CSS px, never below the mouse's logical 12 / 8 / 26; a touch near an end with no line within reach counts as
`line`), so on a phone `line_end` / `line` / `bin` cover more of the field than for a mouse press; mouse presses are unchanged.

Hover / press with the full-window canvas (TASK-335..339): pointer events in the window margins (outside the scaled
field) reach the canvas and give logical coordinates outside 0..1280 / 0..800, so their `<target>` / `<htarget>` is
`other` (`map` while the route map is open, its check comes first) and the cell is clamped to the border cells (`0` / `31`, `0` / `19`); `mouseCoords` subtracts the field offset
`VIEW.ox/oy`, so field targets are the same at every window size. A margin press (the red hatched margins of level play, TASK-343)
starts no line and sends no line event (TASK-344: no `f60:<k>:point1`, `f60:pt:point1:...`, `f60:<k>:reject_limit` or
`lines:<srcId>:reject_limit`); only the generic `f60:press:other:<cell>` (and `f60:new:first_press`) is logged. A line
whose second point is placed in a margin is clamped to the field edge, so its `f60:pt:point2` `<x>_<y>` stays inside
0..1280 / 0..800. While the portrait rotate prompt is shown (TASK-338)
the capture listeners still record presses and the pointer, but the game state behind the prompt decides the target:
a level shows the pause menu, so `<htarget>` is `menu` (telemetry_first60 visitor F, 600x900 touch context).

Order at t0: `load:html` .. `load:resources`, `load:nav`, `ctx:input`, `embed`, `platform`, `vw`, `visitor`. A press: `f60:press`
first (capture phase), then the steps it causes (`first_press`, `point1`, ...). Hide inside the window: `leave`,
`leave_step`, `hidden`. A beat (moved, idle, visible, step, hover) at 60 s comes before `end`. A run's end: the step it causes (`win`, `offmap`, `restart`)
first, then `f60:run`; `f60:run:abandon` right after `level:<srcId>:abandon`.

Checks: `shoot.py --scenarios telemetry_first60` (alias `telemetry_first30`) (TASK-238..240: load/ctx sequence, visitors A-E exact ids and values,
`funnel.json`, `window.json`, `targets.json`, `heartbeat.json`). Since TASK-241 the scenario's log (both loads of the
first part + every visitor's debug log) covers every `load:` / `ctx:` / `f60:` row above (`sequence_first60.json`
`coverage`), and with `telemetry_levels,telemetry_ui,telemetry_editor` in the same run it rewrites `coverage.json` over
every catalogue row against the four logs (`scope`: `all rows, levels+ui+editor+first30 logs`). Without the first30
scenario the other three keep their old scopes (first-30 rows left out).

## Per-user counters

`PLATFORM.storage` key `bp.stats.v1` (platform facade, never `localStorage` directly), read at boot with the
other keys (`getMany`) and passed to `TELEMETRY.load`:

```
{"<srcId>": {"attempts": n, "wins": n, "restarts": n, "offmap": n, "abandons": n, "skips": n, "seconds": s}}
```

`seconds` is the wall-clock time spent inside attempts (attempt start to end). Counters survive reloads; a
blocked storage keeps them in memory only.

## Checks

- `python3 tests/visual/shoot.py --task TASK-NNN --scenarios telemetry_levels`: none backend over a local http
  server, real input script; `ANALYTICS.debugLog` (level events) must equal
  `tests/visual/telemetry_expected_levels.json`; writes `sequence_levels.json` (TASK-191: `sequence.json`) and `counters.json` (`bp.stats.v1`
  after a reload).
- `python3 tests/visual/shoot.py --task TASK-NNN --scenarios telemetry_levels,telemetry_ui`: telemetry_ui plays every
  button, line and session event (one touch tap on the HUD menu icon; play-time milestones driven with
  `TELEMETRY.tick`); the ui:/lines:/session: events must equal `tests/visual/telemetry_expected_ui.json` in order
  (`sequence.json`). With telemetry_levels in the same run it writes `coverage.json`: every first-cell event id of the
  catalogue above (progression status, facade function, or design id with `<srcId>` / `<ctx>` as patterns) found in
  the two full debug logs; `uncovered` must be `[]`.
- `python3 tests/visual/shoot.py --task TASK-NNN --scenarios telemetry_levels,telemetry_ui,telemetry_editor` (TASK-236):
  telemetry_editor rewrites `coverage.json` over every catalogue row, `editor:` / `edit:` included (`<h>`, `<from>`,
  `<code>` and `<a\|b>` alternatives as patterns), against all three full debug logs (`scope`: `all rows,
  levels+ui+editor logs`); `uncovered` must be `[]`.
- `python3 tests/visual/shoot.py --task TASK-NNN --scenarios telemetry_levels,telemetry_ui,telemetry_editor,telemetry_first60,telemetry_gaps,telemetry_screens`
  (TASK-314): telemetry_gaps and telemetry_screens rewrite `coverage.json` too, with their logs added (`scope` ends
  `+ gaps+screens logs`): every catalogue row incl. the `error:js` / `addErrorEvent` rows (only with the gaps log),
  `screen:` and `session:screen_total:` rows; `uncovered` must be `[]` (the scenario fails otherwise).
- `python3 tests/platform/test_analytics.py --out DIR`: facade boot with both backends (TASK-190).
- `python3 tests/platform/live_check.py --out DIR` (TASK-193): live delivery through the relay. Plays the
  telemetry_ui script with the committed gameanalytics backend and build `test-live-<YYYYMMDD>` (buildinfo stamped
  `live-<day>`; a preview should pass `--build livepre-<day>` so it stays out of that count), waits 9 s at two
  menu-open steps so the SDK's 8 s timer sends several batches, then reads the tap's raw copy
  `/var/lib/ga-tap/events-<game key>-<UTC day>.jsonl` (lines whose path holds the game key and whose body build matches). The
  design + progression events there must equal the ones in `ANALYTICS.debugLog` (count, ids, unique uuids), every
  relay answer 200/201, every tap line `test: true`. Writes `live.json` and `live_excerpt.jsonl` (5 lines as
  recorded, user ids kept). Sends real events: run it once per day per build name.
  `--scenario telemetry_editor` (TASK-237) plays the telemetry_editor script instead (9 s waits at `export`,
  `import x3`, `portals`, editor open) and adds `live.json` `editor`: the `editor:`/`edit:` design ids sent vs the ones
  counted in the tap file (checks `editorSent`, `editorTapEqualsSent`).
  `--scenario telemetry_first30` (TASK-242) plays a real-clock first-30 session (the SDK's send timer needs real time,
  so not shoot's page.clock script): visitor 1 (new) moves, presses the ball, places a line by mouse, taps the field by
  touch and stays past t0 + 60 s (TASK-312: heartbeats to 60 s + `end`), then pagehide; visitor 2 (ret: visitor 1's localStorage copied
  to its origin) presses once and leaves at ~4 s. Writes `sequence_first30_live.json` and `live.json` `first30`: the
  `load:`/`ctx:`/`f60:` (TASK-312) design ids sent vs the ones counted in the tap file, ids and counts only (checks
  `first30Sent`, `first30TapEqualsSent`). The regression runs the page.clock scenario (`telemetry_first60` since
  TASK-312) in shard 3 (preview and full); seq_check.py compares its `sequence_first60.json` with
  `telemetry_expected_first60.json` (+ the `detail` events).
  `--scenario telemetry_gaps|telemetry_first60|telemetry_screens` (TASK-316) runs shoot's own scenario (page.clock
  where it uses one, the scenario's own pass checks) with the gameanalytics backend. These reload, open several pages
  and send more than debugLog's 500 rows, so `sent` is every design / progression call the facade delegated on any
  page, captured as it happens (analytics.js served with a `debugLog.push` wrapper calling the page binding
  `__liveSent`). A call made while the facade session is closed (the real close's `session:hide` after a scenario's
  synthetic pagehide) is not delivered by the backend (nothing after endSession) and is listed in
  `sent.afterSessionEnd`, not counted. `designDiff` lists ids sent but not in the tap and the reverse. A keepalive POST
  of a reloading / navigating page is reported to the page as `net::ERR_ABORTED` while the browser still delivers it:
  `responsesAll200or201` accepts that (and `requestsAnswered` a request the unloading page never saw answered) only
  when `netlogAll200or201`: every relay POST in ga_close's NetLog got an HTTP 200/201 status line (a CANCELLED after
  it = the page stopped reading the body; `live.json` `netlog`). telemetry_gaps waits 30 s after the 105 thrown errors (step `cap thrown`) so the
  SDK's timed sends carry the 200 error rows (more than one 60 000-byte close batch takes), and before each reload /
  navigation of its sessions page (step `sessions load`) until the SDK's init answered
  (`isRemoteConfigsReady()`): before TASK-320 a page unloaded before that lost the events the backend holds in memory
  until the SDK is ready (seen as a whole missing first load in one run); now they are saved and replayed on the next
  visit (see "Pre-init calls replayed" below), the wait still keeps each page's events in its own page.
- `python3 tests/platform/tap_split_check.py --out FILE` (TASK-194, on the relay host): the tap (`/usr/local/bin/ga_tap.py`)
  writes one file per game key, `events-<key>-<UTC day>.jsonl` (key from `/v2/<key>/...` or `?game_key=`; none ->
  `events-unknown-<day>.jsonl`); the old combined `events-<day>.jsonl` files are no longer written. Sends one signed
  init (build `test-split`) per game (ball-physics, grapnelninja) and checks each lands only in its own file.
  Rollback: `cp -p /usr/local/bin/ga_tap.py.bak-before-split-20261124 /usr/local/bin/ga_tap.py; systemctl restart ga-tap`.
- Cut uploads (TASK-284): GameAnalytics signs the raw body (HMAC), so a POST cut short by a closing page or browser
  reached GA as a short or empty body and was answered 401. Three fixes:
  - every test / tool that loads the game launches and closes Chromium through `tests/platform/ga_close.py`
    (`launch`, `close_page`, `close_context`, `close_browser`): pages close with runBeforeUnload (pagehide, the game
    flushes), then every request to the relay, keepalive ones included (read from the browser's NetLog; Playwright does
    not report requests started during unload), answers or fails (10 s cap, pending ones logged) before the browser
    closes;
  - `gameanalytics.js` sends unload batches by keepalive again (it matched only `/events`, but the relay path is
    `/q/<key>/e`, so every unload batch had gone by the SDK's XHR); a batch over the 60 000-byte keepalive budget
    sends its oldest events that fit by keepalive and the rest by XHR (same change in grapnelninja; the XHR rest is
    gone since TASK-286);
  - the tap no longer forwards a body shorter than its Content-Length: it answers 400 and records
    `"truncated": {"got", "want"}` (superseded by TASK-285 below).
- Relay record format for cut uploads (TASK-285): the tap reads a body in chunks with a 15 s socket timeout
  (`GA_TAP_BODY_TIMEOUT`, set only while a body is being read, so idle keep-alive connections from Caddy are not cut).
  When the body ends early, the read fails or stalls, the request is never forwarded. The client gets 400
  (`Connection: close`) and the line is recorded with `"status": "truncated"`, `expected_bytes`, `received_bytes`,
  `error` (`eof`, `TimeoutError`, ...), the usual ts / test / ip / ua / path and the partial body (decoded or
  `{"undecoded": ...}`). Normal requests (gzip included) are forwarded byte for byte as before. The test flag uses the
  same rule as other records. Rollback: `cp -p /usr/local/bin/ga_tap.py.bak-20261127 /usr/local/bin/ga_tap.py;
  systemctl restart ga-tap`. `tools/stats_report.py` counts these lines as `truncated` and `truncated_by_day`.
- Client hang-up before the answer (TASK-297): `_handle` writes the answer inside `try/except OSError: pass`, as
  `_truncated` does, so a client that closes before reading it (closing pages) no longer adds a BrokenPipeError
  traceback to the `ga-tap` journal. The record and the forwarding happen before that write and are unchanged.
  Rollback: `cp -p /usr/local/bin/ga_tap.py.bak-20261128 /usr/local/bin/ga_tap.py; systemctl restart ga-tap`.
- No XHR at close (TASK-286, supersedes the TASK-284 XHR rest): while the page closes or hides (`endSession` /
  pagehide / `flush`), `/events` goes only by fetch(keepalive), never by the SDK's XHR (since TASK-291 the SDK's
  timed sends go by keepalive too, see *Timed sends by keepalive too* below). Each batch sends its
  `session_end` first, then its newest rows, while the keepalive bodies in flight stay within `KEEPALIVE_MAX`
  (60 000 bytes); each body is signed with the HMAC of its own body as the SDK signs. Rows that do not fit go back
  to `new` in the SDK's localStorage store, so the next visit sends them (a hidden page: the SDK's own timer).
  `flush()` leaves `END_RESERVE` (4 000 bytes) for the pagehide `session_end` batch that follows it. Same change in
  grapnelninja. Check: `python3 tests/visual/shoot.py --task TASK-NNN --scenarios telemetry_bigclose`
  (tests/visual/bigclose.py: the committed backend pointed at a local relay stub, 260 design events stored, close,
  reopen; writes `bigclose.json`: 0 XHR /events after pagehide, keepalive bytes <= 60 000, HMAC per request,
  leftover rows sent on the reopened page, every event uuid received once). The scenario waits until the SDK's
  GA-thread queue has stored the burst (~4 ms per event, a localStorage save each) before closing.
  TASK-318: a closing page is killed about 0.5 s after the close starts (Chrome under CPU load: the probe saw the
  last line of the pagehide handler ~480 ms after beforeunload, inside the session end's store save, so the
  `session_end` batch, already out of the saved store, never left). On pagehide the backend now sends a small batch
  first: `session_end` and the newest rows stored by that pagehide's GA-thread run (the game's pagehide events), up
  to `END_RESERVE` bytes, fetched with no store save before it (those rows were never saved: the run skips the
  SDK's saves, so a page killed after the fetch cannot send them again next visit); then the bulk batch (store saved
  first, TASK-287) with what is left of the budget. `flush()` called from a pagehide handler
  (`window.event.type === 'pagehide'`; index.html flushes, then ends the session) sends nothing, so the 55 KB bulk
  batch no longer runs before `session_end`. bigclose.py counts the rows of an SDK timed send that left page 1 between the burst and the
  close toward `queuedOver200` / `newestRowsSentAtClose` (a timer tick just before the close is not a failure).
  TASK-322: the kill timer starts once `beforeunload` has run (a 600 ms busy beforeunload still left pagehide its
  full window), and under load pagehide came up to ~340 ms after it, so the bulk batch built inside pagehide died
  before its fetch (1-2 in 6 loaded runs). The backend now sends the bulk batch from its own `beforeunload`
  listener as a hide flush (`flush()` semantics: store saved first, `END_RESERVE` left); pagehide only builds the
  `session_end` batch (and whatever still fits). Browsers without beforeunload (mobile) keep the pagehide path.
  bigclose's close bodies are then `[bulk, afterPagehide false]` + `[session_end batch, afterPagehide true]`.
  TASK-322 (second part): a pagehide that comes >= ~450 ms after beforeunload dies before any pagehide JS runs
  (bigclose `BUSY_PH=500`, a busy-wait in a capture pagehide listener under 8 busy loops: `keepaliveBodies []` at
  8250a1c, the TASK-321 failure, and only the bulk body at 2e8fbd6; artifacts/TASK-322/sweep_before.txt), so
  `session_end` and the game's pagehide rows were lost. index.html now runs its close sequence
  (`analyticsClose()`: editor draft, abandon/leave, `TELEMETRY.pageHide()`, f60 leave, flush, `ANALYTICS.sessionEnd()`)
  on `beforeunload` too, and again on pagehide (where it sends nothing new: the facade session is closed, pageHide is
  once per session). A session end inside beforeunload (`window.event.type`) runs the GA-thread tasks; the rows
  they stored (the game's close rows, health, `session_end`) are the end set: the store is saved WITH them and the
  bulk batch (the other rows, newest first; `endCount` not counted, so a failed answer is restored only if no
  pagehide came, TASK-316) goes with room kept for the end set (its bytes, 4000..15000). The pagehide after it takes
  the end set out of the store, saves (TASK-287) and sends it by keepalive, `session_end` first (same rows, same
  uuids). A page killed before pagehide leaves the end set in the saved store; the next visit sends it (no SDK
  regenerated `session_end`: the session row left the saved sessions table with it). No pagehide after beforeunload
  (a canceled or download navigation): the next pointerdown/keydown opens a new session (as the bfcache pageshow).
  Check (TASK-325): `tests/platform/ga_unload_cancel.py` (row `ga_unload_cancel` of tests/regression/run_checks.sh,
  both modes; local relay stub): synthetic beforeunload, click, 20 s, close: session closed then reopened with a new
  GA session id, the old session's `session_end`, `session:levels_seen`, `session:play_total` each received once,
  the new session's `session_end` once at close, no duplicate uuids, every body HMAC-signed.
  bigclose: `keepaliveBytesAtCloseLe60000` (every close body, all in flight at once) replaces
  `keepaliveBytesAfterPagehideLe60000`; `sessionEndSentAtCloseFirst` accepts, when page 1 sent no body after
  pagehide, page 1's `session_end` left over in the saved store; new `pagehideRowsReceivedOnce` (page 1's
  `session_end`, `session:levels_seen`, `session:play_total` each received once, at close or on the next visit).
- Hide flush with no answer (TASK-290): the picked rows leave the saved store before the keepalive (persist before
  sending, TASK-287). On the `flush()` path (tab hidden, page still alive) a fetch that rejects (offline, a phone
  changing network) or an answer with an empty body is NoResponse to the SDK, which can only retry rows still marked
  with the batch id, so the backend puts the rows back as `new` and the SDK's next timed send (8 s) delivers them.
  The pagehide (ending) path keeps them out (no duplicates on the next visit). Same change in grapnelninja.
  TASK-316: a hide flush followed by pagehide (a reload or link navigation hides the page first) keeps its rows out
  too: the unloading page sees its keepalive fetch rejected (`net::ERR_ABORTED`) while the browser still delivers
  it, and the restore saved those rows back, so the next load sent them again (duplicate uuids, found by live_check
  telemetry_first60 / telemetry_gaps). The backend counts endNow calls and restores only when none ran since the
  request went out. Not yet mirrored in grapnelninja. Check:
  `--scenarios telemetry_hidedrop` (tests/visual/hidedrop.py, the bigclose.py stub cutting every keepalive /events
  connection while hidden; writes `hidedrop.json`: dropped rows back in the store, all received later, 0
  duplicates). It runs in shard 2.

## Rejected uploads: rules and audit (TASK-287)

Why GA answers 401: it authenticates `/events` with an HMAC SHA-256 of the raw body, so any body that is not the
one the client signed (cut short, empty) is rejected. The rules that keep real uploads whole:

- **Page-close sending rule** (`analytics/backends/gameanalytics.js`, same file in grapnelninja; TASK-286): while
  the page closes or hides, `/events` goes only by fetch(keepalive), never by the SDK's XHR (a closing page can cut
  an XHR off). Per batch: `session_end` first, then the newest rows, while all keepalive bodies in flight stay
  <= `KEEPALIVE_MAX` = 60 000 bytes (browsers cap keepalive bodies in flight at 64 KiB); each body carries its own
  HMAC. Rows that do not fit stay `new` in the SDK's localStorage store and go on the next visit.
  **Persist before sending** (TASK-287): the picked rows leave the store and the store is saved to localStorage
  *before* the keepalive fetch starts (a fetch that throws at once puts them back as `new`). A busy page (a slow
  phone, a loaded CPU) can be cut anywhere in the pagehide handler; when the save ran after the fetch, a cut in
  between left the sent rows in the saved store and the next visit sent them again (9 duplicates). The trade-off:
  a page cut between the save and the fetch loses those rows (at most one keepalive batch) instead of sending them
  twice. A page cut before the save keeps every row `new` and the next visit sends it once.
  **Close batch from the store** (TASK-291, supersedes the TASK-287 pagehide hold and `atob` unmark): the close
  path is CPU-bound and a closing page is killed after a few hundred ms (24 busy loops on 8 cores: before the first
  fetch). `flushForUnload` now runs the SDK's queued GA-thread tasks (the pagehide events, then health and
  `session_end`) with the SDK's `GAStore.save` (one full localStorage save per event) and `GAEvents.processEvents`
  (its JS `decode64` of every stored row, and its own send) switched off, then builds one batch itself: the `new`
  rows straight from `GAStore`, `session_end` first, then the newest; only the picked rows are decoded (native
  `atob` + `decodeURI`, the SDK's `encode64` is base64 of `encodeURI(json)`; an invalid `client_ts` is dropped as
  the SDK does), signed, removed from the store, one save, then fetch(keepalive). One batch per close, so no hold.
  **Timed sends by keepalive too** (TASK-291): the SDK's own `/events` sends (its 8 s timer, session start) go through
  the same batch builder (`useKeepaliveSends` wraps `GAHTTPApi.sendRequest`; the rows the SDK marked with the batch
  id, newest that fit in `KEEPALIVE_MAX - END_RESERVE`, the rest back to `new`; the SDK's answer callback still
  runs). Under load a timed XHR started while the page closed reached the collector, the page died before its
  answer and its rows stayed marked in the saved store, so the next visit sent them again (duplicates). Now no
  `/events` XHR is ever in flight and every send is persist-before-send. Anything else (init) uses the SDK's XHR.
  Evidence: artifacts/TASK-291/bigclose_heavy.txt (5/5 pass under 24 busy loops, 2/2 idle, 0 duplicates).
  **session_end length capped at 86400 s** (TASK-319): every `session_end` row the backend sends (`rowJson`, so
  the close batch and the SDK's timed sends through `useKeepaliveSends` alike) carries `length` = min(length,
  `SESSION_END_MAX` = 86400); other fields and rows are unchanged. Why: GA answers HTTP 400 to a whole `/events`
  batch holding a `session_end` with length over 86400 s (probed through the relay, artifacts/TASK-319/probe.json:
  86400 -> 200, 86401 and 99875 -> 400) and the SDK never resends after a 400. A tab left open for more than a day
  stores such a `session_end`, and since `session_end` rows go first in our batches, the current session's game
  events in the same batch were lost with it (TASK-317: 44 uuids on 2026-11-30 / 12-02, never accepted later). The
  play time of such a session reads as 24 h in reports. Check: `tests/platform/ga_endcap.py` (row `ga_endcap` of
  tests/regression/run_checks.sh, both modes: a stored `session_end` of length 100000 + 3 design rows, page closed
  against the bigclose.py stub; the body holds `length` 86400 and the design rows unchanged); `--live` sends the
  same through the relay and checks the tap (status 200, every uuid).
  **Pre-init calls replayed** (TASK-320): until GA's init request answers, the backend holds every add*Event call
  in memory (`pending`, the 200 oldest kept: `PENDING_MAX`; the calls past it are counted). Before TASK-320 a page
  that unloaded first (a quick bounce on a slow network: exactly the first-60-seconds player) lost them all
  (TASK-316 live_run2: a whole first page). Now `endNow()` (pagehide / facade `endSession`) before the SDK is live
  saves them through `PLATFORM.storage` under the key `bp.ga_pending.v1` as
  `{v: 1, calls: [[fn, args, client ms], ...], dropped: n}` (at most 200 calls, oldest first). The next visit reads
  the key at `initialize` (and at a back/forward-cache `restart` that was not live) and sets it to `''` at once, so
  a saved call is never sent twice (a page that itself unloads before going live saves the read calls again, ahead
  of its own, under the same 200 cap). When that page goes live the saved calls go to the SDK first, in their
  order, then one design event `session:pending_drop` with value = calls not kept (saved count + this page's own
  overflow; only when > 0), then the page's own held calls. Replayed events arrive in the **next visit's session**
  (its session_id, build and `client_ts`): the SDK has no way to set an event's client time, so the stored client
  ms is kept only in the saved JSON, not sent; session/level reports put such events in the later session (a
  `load:*` / `ctx:*` / `f60:new:leave` set of a bounced page shows up as a second set in the next session). Nothing
  is saved when the page was live (the SDK's own store already persists its rows) or the visitor never comes back.
  A remote storage backend (Playgama) may not finish the write during pagehide; the local backend writes
  synchronously. Check: `tests/platform/ga_pending.py` (row `ga_pending` of tests/regression/run_checks.sh, both
  modes; bigclose.py stub holding the init request: index.html page 1 never live, page 2 rows == page-1 calls +
  page-2 calls, page 3 rows == its own calls; backend-only page tests/platform/ga_pending.html with 250 pre-init
  calls -> pend:d0..d199 once + `session:pending_drop` 50, replay before the page's own call).
- **Relay `truncated` status** (`/usr/local/bin/ga_tap.py`, TASK-285): a body with fewer bytes than its
  Content-Length (EOF, reset, or no bytes for 15 s) is never forwarded to GA (it could only get 401). The client
  gets 400 and the tap records `"status": "truncated"`, `expected_bytes`, `received_bytes`, `error` and the partial
  body. It is never counted as delivered (`tools/stats_report.py`: `truncated`, `truncated_by_day`).
- **Tests** close browsers through `tests/platform/ga_close.py` so test uploads finish before Chromium exits
  (TASK-284).

Audit: `python3 tools/tap_audit.py --out DIR [--dir /var/lib/ga-tap] [--after ISO_TS [--after-label TEXT]] [--key KEY ...]` (on the
relay host, reads the tap files only, ~2 min for 3.5 GB). For each game key and UTC day it counts
`POST /v2/<key>/events` records as `200`, `401`, `truncated` (also the old TASK-284 records with a `truncated`
{got, want} field) or `other` (counted per code), each split into real / test traffic (record `test` flag or a
`test-` build, as stats_report). Every record is counted in exactly one class: nothing is filtered out. It lists the
first 3 examples of each non-200 class per day and traffic (ts, masked IP, UA, status, body shape and its last 60
characters, so cut-off JSON shows). It also gives the same counts for records at or after `--after` (default
2026-11-27T18:14:31Z, the TASK-285 relay deploy) so a fix can be judged on the traffic it saw. The header line
(audit.md line 3) and the printed summary name the cut-off "TASK-285 relay deploy" only for the default `--after`; a
custom time is printed alone, or followed by `(TEXT)` with `--after-label TEXT` (TASK-323; asserted by the self-test). Writes `DIR/audit.json`
(compact) and `DIR/audit.md` (tables, cells are `real / test`). Expected: 0 real 401 and 0 real truncated after the
deploy. Test-traffic non-200 lines are listed, not hidden. Old combined `events-<day>.jsonl` files are split by the
key in each record's path. First run (artifacts/TASK-287): ball-physics 71 341 /events, 17 test 401s before
the deploy (HeadlessChrome; empty or cut bodies), 0 real 401; after the deploy 376 /events, all 200.

**Duplicates** (TASK-293): the audit also counts events GA accepted twice. An event in a real `200` `/events`
record whose `event_uuid` was already in an earlier real `200` record of the same game key (files in day order,
lines in file order) is a duplicate. It is counted by the day of the repeat, in the `total` and `after` buckets too
(`dup: {real: n}`), shown as the `dup real` column and as `real duplicates = N` on the After line, with the first 3
real examples per day (`dup_examples`: uuid's first 8 chars, first and repeat as `file:line ts`, build). A repeat
inside a 401 / truncated / other record is never counted. A uuid twice inside one record is not a repeat. Test
duplicates are **not counted**: flagged test records are not fully parsed, and checking them would mean parsing
~3 GB of test JSON. Expected: 0 real duplicates after a duplicate-send fix. Self-test:
`python3 tests/stats/tap_audit_check.py` builds a temp tap dir and checks these rules (exit 0 on pass); run by run_checks row
`tap_audit_selftest` (TASK-295, both modes: passes on exit 0, an `N/N assertions passed` line and a final `PASS`). First run
(artifacts/TASK-293/live): ball-physics 26 real duplicates (3 on 11-24, 12 on 11-26, 11 on 11-27, dev builds, each
repeat in the next record), 0 after the TASK-286 fix (2026-11-27T18:44:48Z). grapnelninja has 1604 real duplicates
from 11-06 to 11-26 (1099 on 11-19), 0 after the fix.

## Stats report (TASK-195)

`python3 tools/stats_report.py [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--include-test] [--out DIR] [--root DIR]`
reads the tap's raw copy (on the relay host): every `events-<ball-physics key>-<day>.jsonl` plus the older combined
`events-<day>.jsonl` files (lines whose request path holds the key), found by glob in `--root` (default
`/var/lib/ga-tap`); `--since` / `--until` filter on the file day. Test traffic (record `test` flag or an event
build starting with `test-`) is left out unless `--include-test`. Events are de-duplicated by `event_uuid`. Lines
that are not tap records, or carry a body that is not a GA body, are counted as `unparsed` and listed `file:line`;
bodiless GET / OPTIONS records are counted as `no_body_records`; uploads the relay cut off (status `truncated`, test
traffic included) are counted apart as `truncated` plus `truncated_by_day` {day: n} (TASK-285) and never read as events; design ids not in the catalogue go to
`unknown_events`.

Writes `DIR/report.json` and `DIR/report.md`:
- per user (GA `user_id`): first/last seen, builds, inits, sessions (id, build, events, play-time milestone,
  `session_end` length), levels tried, per level attempts / highest attempt number / wins / first-win attempt /
  win seconds / restarts / abandons / skips (`level:<srcId>:skip`, pause-menu 'skip level', TASK-261) / off-map /
  progression Start-Complete-Fail / lines placed, deleted, dragged,
  drag rejected, over the limit, runs, max lines used; button counts by name (and by `<ctx>`), play seconds (sum of
  the highest `session:play_seconds` milestone per session), hides, totals;
- per level: users tried / won, attempts, wins, win rate (wins / attempts), median attempt number of the first win,
  restarts, abandons, skips and users who skipped it (`users_skipped`, TASK-261), off-map, lines placed; user totals
  include `skips`.
- TASK-314, per user: `play_total_seconds` = per session `session:play_total` when the session sent it, else its
  highest `session:play_seconds` milestone (summed; `play_total_source` counts the sessions of each kind; every
  `session_list` row has `play_total` (null when not sent) and `ended`), `sessions_without_end` (sessions with no GA
  `session_end` event), `js_errors` (`events` = GA `error` events (facade `addErrorEvent`) and `by_message`
  {message: n}, `by_kind` = `error:js:<error|promise>` rows, `suppressed` = sum of `error:js:suppressed`),
  `screen_seconds` {pause, map, win, editor, play} = sums of `session:screen_total:<k>` and `screen_total_sessions`;
  per user level: `end_seconds` {reason: [values]}, `screen_seconds` / `screen_visits` {screen: s / visits} from
  `screen:<name>:L<srcId>`, `geo` (geo rows).
- TASK-314, per level: `give_up` = `end_seconds` of offmap / restart / abandon / skip (count, median seconds,
  `by_reason` {reason: count, median}), `win_time` = `end_seconds:win` (count, median seconds; the whole attempt),
  `screen_seconds` / `screen_visits` per screen, `geo_lines` (geo rows) and `top_lines`: the 10 most frequent drawn
  lines `[x1_y1_x2_y2, n]` (both ends of every `lines:<srcId>:geo` row (place and accepted drag) rounded to the nearest
  40 px grid point, halves up, ends ordered so a line drawn either way is one line; count desc, then key).
  `screen_new` = visits / seconds of `screen:<name>:new` (route-map editor). report.md: `## Level times and screens`
  (table + top lines) after `## Levels`, per user a play-time / session_end / screen-time / JS-error line, the JS
  error messages and session columns `play total s` and `session_end`. A `screen:` / `session:screen_total:` /
  `error:js:` / `end_seconds` id that does not fit (unknown screen, non-numeric value) goes to `unknown_events`.
- `editor` (TASK-236), from the `editor:` / `edit:` rows of the catalogue (`<ctx>` = `L<srcId>` the editor was opened on, or `new` for a route-map session,
  `<h>` = 8-hex FNV-1a of `editorLevelToJSON`, see "Editor events"):
  - `editor.users[<user>]` (users with any editor / play-test event): editor sessions (`open`) by source (`menu` / `win`; `map` once seen, TASK-258),
    exits, abandons, seconds in the editor (sum of `exit` + `abandon` values, play-test time already excluded),
    actions (counted: every editor event except `open`, `sum`, `actions`, `exit`, `abandon`, `error`) and
    `actions_reported` (sum of the `editor:actions` values; the two agree for complete sessions), event counts by name
    (second id part), tool switches by tool, `snap` on/off, `rotate` by `<dir>:<target>`, `portal_size` bigger /
    smaller / refused (value 0), `linek` inc/dec, action buttons, imports by outcome (`ok` / `invalid` / `old_format`),
    exports (`btn:export`), toolbar moves, lines added / cancelled / moved / move refused / ends moved / end refused /
    end degenerate / deleted (tool, key), portals A placed / pairs placed / moved / move refused / deleted, ball and flag
    moves, errors by `<code>`, `hashes_summarised` (distinct `<h>` with a `sum`), and per `<h>`: the base levels, number
    of summaries, the latest `lines` / `portals` / `linek` / `changed` values, and the play-test (`edit:<h>:...`)
    attempts, highest attempt number, runs, wins, win seconds, restarts, off-map fails, lines placed / deleted /
    dragged / drag rejected, speed on / off, backs; `playtest` = totals over the hashes;
  - `editor.levels[<ctx>]`: editor opens by source, distinct users, exits, abandons. `<ctx>` is `L<n>` (sorted numerically) or `new` (route-map session, TASK-258; sorted last, TASK-289); report.md shows from menu / win / map.
  An `editor:` / `edit:` id that does not fit the catalogue (unknown name, wrong part, non-hex hash) goes to
  `unknown_events`. Error codes: `portals_overlap`, `portals_go_on_lines`, `portal_does_not_fit`,
  `line_would_leave_the_field`, `line_too_short_for_its_portal`, `invalid_level_file`, `old_portal_format` (any other
  `[a-z0-9_]` code is counted as is).

- `first30` (TASK-241), from the `load:` / `ctx:` / `f30:` rows (old builds; "First 60 seconds" above describes them), per GA session (one page
  load), split `kinds.new` / `kinds.ret` (by `ctx:visitor`, else the `<k>` of the `f30:` ids) / `kinds.all`; sessions =
  sessions with any of these rows:
  - `load[<stage>]` for `html`, `dom`, `onload`, `boot`, `platform`, `storage`, `fonts`, `first_frame`, `transfer_kb`,
    `resources`: count, `missing` (value -1, left out), median, p75, p90 (nearest rank: the value at rank ceil(q * n));
    `context`: counts of `nav`, `input`, `embed`, `platform`, `vw`, `visitor`;
  - `funnel`: for each step in funnel order (index 1..16): sessions that reached it, `pct` of the sessions with
    `load:first_frame`, `conversion` = sessions at this step / sessions at the previous step (the first step: / first-frame
    sessions; `null` when the previous step has 0; steps are not nested, so it can exceed 1), `median_ms` since t0. The
    `point1` row = sessions that placed the first point of a line, `point2` = sessions that placed a whole line.
    `end`: sessions still open at 30 s and their furthest index;
  - `leaves`: count, by `leave_step`, by 5 s bucket of the `leave` value (`0_5` .. `25_30`);
  - `presses`: total, by target, the top 20 `<gx>_<gy>` cells per target (count desc, then cell), and `field`: field
    presses, those made before the session's `point1` (or with no `point1`), and of those the ones not followed by
    `point1` within 2 s (`no_point1_2s`: presses on the field that did not start a line);
  - `heartbeat[<s>]`: sessions with that beat, median `moved` and `idle`, sessions idle more than 10 s (`idle` > 10000)
    and their share, sessions with `visible` 0.
  Medians are ints when whole. A `load:` / `ctx:` / `f30:` id that does not fit the rows (unknown step or target,
  non-numeric value) goes to `unknown_events`. Markdown: `## First 30 seconds`, one subsection per kind.
- `first60` (TASK-312), only when the data has `f60:` rows (a report over old data has no `first60` key): the same
  structure as `first30` over the sessions with an `f60:` row (60 s window: `end` at 60 s, `leaves.by_bucket` `0_5` ..
  `55_60`, `heartbeat` for 5..60 s, `beats`), plus per kind `hover` (per beat: sessions by hover target) and `detail`:
  for `pt`, `run`, `key`, `rclick`, `resize`, `orient`, `wheel`, `pinch` the events, the sessions, `by` (pt kind, run
  outcome, key category, vw bucket, orientation), `top_cells` (pt, run, rclick: top 20 cells per kind) and `median_ms`
  (run: per outcome, run time). The `first30` section keeps reading the old `f30:` rows (builds before TASK-312); a
  session with only `load:` / `ctx:` rows counts there. Markdown: `## First 60 seconds` after the first-30 one.
  TASK-314, per kind: `heartbeat[<s>].hover` (sessions by hover target at that beat; the per-beat table moved / idle /
  hover), `to60` (sessions, `reached_60` = sessions with `f60:<k>:end`, `left` = sessions with `f60:<k>:leave`,
  `reached_share`), `run_outcomes` (runs ended in the first minute: win, offmap, restart, abandon) and `inputs`
  (events of key, rclick, resize, orient, wheel, pinch). Markdown: `### First 60 s summary: <kind>` (funnel to 60 s,
  run outcomes, inputs, beat table with hover) before each detail subsection.

Check: `python3 tools/stats_report.py --root tests/stats/fixture --out DIR && python3 tests/stats/check_fixture.py
DIR/report.json` (fixture written by `tests/stats/make_fixture.py`, expected report hand-written in
`tests/stats/fixture_expected.json`; since TASK-236 the fixture has editor and play-test events for user-a and user-b
and one malformed `edit:` id; since TASK-241 five first-30 sessions of users d, e, f (new + ret) and h: one win, two
leaves, one malformed `f30:` id; since TASK-261 user-b skips L2 by pause-menu 'skip level' in sb2: `ui:skip_level:L2`,
`level:2:skip`, `Fail:L2`, then L3 starts, so level 2 has skips 1 / users_skipped 1 and user-b totals skips 1;
since TASK-314 a 2026-11-22 file with users i (si1: f60 new visitor, end_seconds of offmap / win / restart, screen
visits, line geometries, 3 JS errors with 2 messages, play_total and screen totals; si2: no `session_end`, no
`play_total`, skips L2) and j (sj1: f60 ret visitor on touch, leaves at 22 s, restart / abandon, route-map editor
screen, `error:js:suppressed` 4, no `session_end`) and one malformed `screen:lobby:L2` id; the expected changes are
written by `tests/stats/expected_314.py --write` from hand-written values, never from a report run).

Typical use on the relay host: `python3 tools/stats_report.py --since 2026-11-25 --out /tmp/bp-stats` and read
`report.md` (per user: levels tried, attempts, wins, restarts, buttons, lines, play time; per level totals).

## Regression (TASK-196)

The telemetry rows of the full regression: `shoot.py` (all scenarios, includes `telemetry_levels` and
`telemetry_ui`, whose debug logs must equal `tests/visual/telemetry_expected_levels.json` /
`telemetry_expected_ui.json`, and `coverage.json` `uncovered: []`), `tests/platform/test_backends.py`
(`pageErrors=0` on all five platform backends) and the stats fixture check above. The two telemetry scenarios use
the `none` backend; the other shoot / sim scenarios load the committed `gameanalytics` backend and send `test-`
builds to the relay (left out of reports). `test_analytics.py`, `live_check.py` and `tap_split_check.py` send
real requests to the relay and are run on purpose, not in every regression.
`telemetry_bigclose` (TASK-286) runs inside parallel shard 1 (`tests/regression/shard1.txt`), with the other
shards using the CPU. Under that load it found the duplicate-send defect fixed in TASK-287 (rows saved as sent only
after their keepalive fetch; see *Persist before sending* above) and the slow close path / timed-XHR duplicates
fixed in TASK-291 (*Close batch from the store*), so it must stay in a loaded shard, never alone.
