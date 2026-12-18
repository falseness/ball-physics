# Level rubric: is a new level "interesting enough"?

Used by the level tickets (levels 18-22, TASK-129 onwards). A level passes only if **every hard gate G1-G4
passes** and the **subjective score passes**. All measurements use `tools/level_search.py` (placement through
the game's own `handleClick`, physics through `gameMechanics()` frames; see the tool's docstring). A level
that is still being designed is tested in-page with `--level INDEX --level-json FILE` (an editor export);
the final gates run on the committed `js/levels.js` entry (`--level INDEX` only).

Notation: `lineK` = the level's line count (2, 3 or 4); the *reference* = the designer's k-line winning solution
(k = lineK), stored with the level ticket's evidence.

## Hard gates (metrics)

| Gate | Requirement | How to measure |
|------|-------------|----------------|
| **G1 – fewer lines cannot win** | No win with fewer than `lineK` lines. One line: `dense1` must simulate **>= 12000 valid** candidates and find **0 wins** (refinement included). For `lineK` 3 also two lines: `sample --lines 2` with **>= 10000 valid** pairs and **0 wins**. For `lineK` 4 see the next row (dense1 plus two- and three-line samples). | `--mode dense1 --lines 1 [--step 40] [--shard i/n]` (+ `--mode merge`); `--mode sample --lines 2 --random 10000 --seed S` |
| **G1 (lineK 4)** | One line: `dense1` as above (**>= 12000 valid**, **0 wins**). Two lines: `sample --lines 2` with **>= 10000 valid** candidates and **0 wins**. Three lines: `sample --lines 3` with **>= 10000 valid** candidates and **0 wins**. Each sample also gets `--around` seeds: every 2-subset (for k=2) and every 3-subset (for k=3) of the reference's 4 lines, each run once with `--step 20` and once with `--step 40` (the +-20/+-40 px single-coordinate shifts); these seed rows count towards the totals. `tools/level_search.py` sample mode is used unchanged (k=3 smoke: TASK-140 k3_smoke.json). | `--mode sample --lines 2 --random 10000 --seed S [--around subsets2.json --step 20/40]`; `--mode sample --lines 3 --random 10000 --seed S [--around subsets3.json --step 20/40]` (shard + merge for long runs) |
| **G2 – every line is needed** | Each drop-one-line variant of the reference **loses** (valid placement, no win). | `--mode necessity --lines lineK --solution REF` -> `allDropsLose: true` |
| **G3 – the reference is robust** | **>= 50 %** of the single-coordinate ±2 px variants of the reference win (`variantsWin / variants >= 0.5`); the reference itself wins. | `--mode local --lines lineK --solution REF` |
| **G4 – not trivially solvable, portals matter** | A random sample of **3000 valid** `lineK`-line candidates has a win rate **< 10 %**, and **every distinct win found has >= 1 teleport** (`winsWithoutTeleport == 0`). | `--mode sample --lines lineK --random 3000 --seed S` |

Notes:
- "valid" = every line of the candidate was accepted by the game exactly like a real click (snap, ball
  refusal, line count). Invalid candidates do not count towards the totals.
- G1 counts only simulated valid candidates; if the whole-field lattice at `--step 40` has fewer than 12000
  valid lines, use a finer step (or more shards) until the count is reached.
- A run ending at `--max-frames` (default 2000 frames, ~33 s of play) without a win counts as a loss; the
  reference must win well within it (see Flow).
- Record each gate as compact JSON with the command line, the counts the gate names and pass/fail.
- **Hard rule – no embedded or trapped runs (TASK-176).** Every gate search (G1, G2, G3 and G4) must report
  **`embedded == 0`** and **`trapped == 0`** in its `tools/level_search.py` summary (the shared detectors of
  `tests/portal/embed.py` (TASK-171/173) and `tests/portal/rimtrap.py` (TASK-166); a row ending `end: embedded` or
  `end: trapped` is a ball sliding inside a line or shuttling on a portal rim). A gate with either count > 0 **FAILS**
  even when its win counts pass: fix the layout (or the engine) and re-run; never filter those rows out.
- **Hard rule – lines near a portal opening (TASK-176).** A non-host line (level line or wall) whose distance to a
  portal opening is less than the ball radius r (10 px) is allowed **only** because of the exit-overlap block
  (TASK-172/173): an exit whose ball centre would overlap a non-host line is refused (`blocked`, reason `overlap`)
  and the ball bounces off the entry portal instead of being teleported into the line. Such a line must be a
  deliberate part of the design: the level's `design.md` must name the line and the portal, say which entries
  are blocked by it (e.g. level 24: the shelf starting on B's centre blocks entries within ~r of A's centre), and
  show that effect (a screenshot or trace of a blocked bounce). `python3 tests/portal/levels_audit.py --risk`
  lists every such line; `python3 tests/portal/levels_audit.py --levels N` (entry sweep) must report embedded 0
  and trapped 0.

## Subjective score (rubric)

Score each item 1-5 using the anchors below and write one sentence of justification per item.
**Pass = every item >= 3 and the mean >= 3.5.**

### Idea – one clear sentence, distinct from levels 1-17
- **1** No describable idea, or a copy of an existing level's idea with a different layout.
- **3** A clear one-sentence idea, but a close variant of an existing level (same portal use, same trick).
- **5** A clear one-sentence idea that no level 1-17 uses (new use of portal orientation, using a portal twice,
  redirecting the exit stream, speed gained through height, a gate passed twice ...).

### Aha – the solution is not obvious from the screenshot; each line does a different job
- **1** The solution is the first thing anyone would draw; the lines do the same job (e.g. two halves of one ramp).
- **3** Needs a moment of thought; the lines have different roles but one of them is obvious.
- **5** The winning idea becomes clear only after understanding how the portals redirect the ball; every line
  has a distinct, necessary role (catch, redirect, launch, guard ...).

### Readability – portal fronts, flag and obstacles readable, nothing under the HUD
- **1** Portal fronts ambiguous, flag or walls hard to see, or something under the HUD icons (top right).
- **3** Everything readable after a short look; minor clutter.
- **5** Instantly readable: portal fronts and pair obvious, the flag pocket and obstacles clear, generous
  space for the player's lines, nothing near the HUD.

### Flow – the winning run looks deliberate, not a lucky bounce chain; win within ~25 s of physics
- **1** The win is a chaotic bounce chain or takes far longer than 25 s (~1500 frames).
- **3** The run is mostly understandable, with one surprising bounce; win within ~25 s.
- **5** A clean, deliberate path (roll, drop, teleport, land) that the player can predict; win well within 25 s.

## Report template (per level)

```
G1 dense1: valid N (>= 12000) wins 0 [ + sample k=2: valid N (>= 10000) wins 0 ] [ + sample k=3: valid N (>= 10000) wins 0 ]   PASS/FAIL
G2 necessity: drops lose [true, true(, true)]                                        PASS/FAIL
G3 local ±2: variantsWin/variants = a/b (>= 0.5), reference win frame F              PASS/FAIL
G4 sample k=lineK: valid 3000, win rate r (< 0.10), winsWithoutTeleport 0            PASS/FAIL
G1-G4 embedded 0, trapped 0 (every search); near-opening lines: none | listed in design.md   PASS/FAIL
Idea s/5, Aha s/5, Readability s/5, Flow s/5, mean m (every >= 3, mean >= 3.5)        PASS/FAIL
```

## Frozen layouts

User request (verbatim, TASK-243): "undo change to levels pls". The layouts that the physics re-check tickets
TASK-202..212 changed are back to their definitions at git `5685fc4^` (just before TASK-202), exactly, and are frozen:

- srcId 1, 2, 3, 9, 13, 15, 19, 21

TASK-247 removed srcId 8, 11, 14, 27 and 29 from the game (user: "lets remove completely levels: 3, 6, 19, 21, 30",
display numbers at 32 levels); 11 and 27 left the frozen set with them. Their definitions in `js/levels.js` are `null`
placeholders so the remaining 27 levels keep their srcId; saved data naming a removed srcId is ignored.
TASK-299 removed srcId 25, 28, 30 and 32 the same way (23 levels left); 30 left the frozen set. The play order is
now the explicit srcId list `LEVEL_ORDER` in `js/levels.js` (`node tests/levels/order_check.mjs`).
TASK-308 removed srcId 7 (the non-portal level with the ball at (645, 100)) the same way (22 levels left; it was
not frozen).

TASK-327 (user: "2 lines less in level 11", display 11 = srcId 13 'accelerator') changed srcId 13's `lineK` from 4
to 2 and nothing else; its frozen hash in `tests/levels/frozen.json` was refreshed (only key "13"). Its reference
solution already has 2 lines, so placing the 2nd line starts physics by itself.

TASK-328 (user: "lets make 1 line less available in the level 10", display 10 = srcId 31 'low door') changed srcId
31's `lineK` from 4 to 3 and nothing else (srcId 31 is not frozen). The old reference `LEVEL31_LINES` used 4 lines,
which the game now refuses. A bounded 3-line search found no win, so `level31` was briefly a limit check; TASK-332
replaced it with a real player's 3-line win from telemetry (TASK-331 audit: (1228,324)-(873,610), (165,538)-(306,524),
(356,664)-(524,596), win frame ~118 via A->B), so `level31` is a win scenario again (see `tests/visual/shoot.py`,
LEVEL31_LINES comment).

TASK-329 (user: "also 2 lines in 15 level", display 15 = srcId 24 'pick the half') changed srcId 24's `lineK` from 3
to 2 and nothing else (srcId 24 is not frozen). A bounded 2-line search found no win, so `level24` was briefly a limit
check; the TASK-331 audit then found a real player's fragile 2-line win in telemetry, and TASK-333 ran a `level_search.py
--mode local --delta 2` around it: `LEVEL24_LINES` = (224,429)-(427,777), (560,760)-(1257,33), win frame 386 via A->B,
B->A, A->B, 11 of its 16 +-2 px variants win, so `level24` is a win scenario again. The old 3-line reference is refused
by `route_check.py` (valid 0, "invalid placement"); the example below uses the 2-line `LEVEL24_LINES`.

`node tests/levels/frozen_check.mjs` (also in `tests/regression/run_checks.sh`, preview and full) compares a sha256 of
each normalised definition with `tests/levels/frozen.json` and exits 1 naming the srcId on any change. Under the
current contact physics (TASK-199..201) some of these levels fail the hard gates above again. Such gate failures are
reported (TASK-245 style: the gate, the numbers, the evidence), not fixed by layout edits: do not edit a frozen
definition, do not change the physics to make a gate or a reference pass, and do not delete or skip a shoot
scenario. Only the reference solutions are re-found (TASK-244).

Gate status of the frozen layouts (TASK-245, informational, preview budget: dense1 step 80, k=2/3 and G4 samples of
1000, at HEAD 3edc3fe; FAIL is recorded, not fixed):

| srcId | lineK | G1 | G2 | G3 | G4 | embedded/trapped |
|---|---|---|---|---|---|---|
| 1 | 1 | PASS (0 lines lose) | PASS | 8/8 | n/a | 0/0 |
| 2 | 1 | FAIL: 0 lines win (frame 120) | FAIL | 8/8 | n/a | 0/0 |
| 3 | 2 | FAIL: 370/13854 one-line wins | FAIL: line 2 alone wins | 15/16 | n/a | 0/0 |
| 9 | 1 | PASS | PASS | 6/8 | n/a | 0/0 |
| 11 | 2 | FAIL: 586/13893 one-line wins (reference is 1 line) | PASS | 8/8 | 17/1000 | 0/0 |
| 13 | 2 (4 until TASK-327) | FAIL: 594 one-line, 5 two-line, 6 three-line wins (reference is 2 lines; measured at lineK 4) | FAIL | 12/16 | 4/1000 | 0/0 |
| 15 | 1 | PASS | PASS | 8/8 | 6/1000 | FAIL: 0/7 (G4 sample) |
| 19 | 2 | FAIL: 1/13756 | PASS | 15/16 | 0/1000 | 0/0 |
| 21 | 2 | FAIL: 1/13648 | PASS | 16/16 | 1/1000 | 0/0 |
| 27 | 3 | PASS (0/13693, 0/1000 k=2) | PASS | 16/24 | 0/1000 | FAIL: 0/1 (dense1) |
| 30 | 2 | FAIL: 3/13828 | PASS | 14/16 | 0/1000 | 0/0 |

## Route predicates

Some levels can be won by a route other than the designed one (TASK-250..253: srcId 24 "pick the half", srcId 32
"under the wall"). `tools/route_check.py` replays a solution headless (the `tools/level_search.py` harness: index.html
over file://, lines placed through `handleClick`, `gameMechanics()` stepped per frame), records a per-frame trace
(ball position, speed in px/frame, line contacts within radius + 1 px, teleports with entry offset `s` and exit
offset `exitS`) and tests the level's route predicate. A **proper** win satisfies the predicate; any other win is
**easy**. A layout is "proper" when a G1-budget search (dense1 step 80, k=2 sample 10000, plus a 3000 sample with
all lineK lines) finds wins and none of them is easy. Predicates test the route, never the reference's coordinates.

- **srcId 24 'speed panel'** (artifacts/TASK-250/predicate.md): the win must use a near-horizontal player line as a
  speed panel: a player line with |angle| <= 15 deg carries the ball for >= 30 frames or >= 60 px (a contact run:
  contact frames with gaps <= 2 frames merged), the speed at the run's last contact minus its first is >= 2 px/frame,
  and the run ends before the decisive entry into A (the last A teleport before the win). Thresholds: `P24`.
- srcId 32 'round trip' (artifacts/TASK-252/predicate.md) had a teleport-log predicate (`pred32`); TASK-300 removed
  it with the level (TASK-299).

Run it (`--level` is the srcId, not the play-order index):

    python3 tools/route_check.py --level 24 --lines '224,429,427,777;560,760,1257,33'
    python3 tools/route_check.py --level 24 --lines-file wins.jsonl --out res.jsonl   # batch, rows with "lines" or "c"

Output is compact JSON `{win, frame, proper, reasons, end, lines, teleports, runs}`; `--trace FILE` writes the
per-frame trace and `--screenshot FILE.png` draws the path (never overwrites). Predicates live in `PREDICATES`;
add a level by writing `predN(row) -> (ok, reasons, runs)`.

### New portal levels srcId 33-52 (TASK-349..390, docs TASK-391)

One row per level: idea, lineK and the `tools/route_check.py` predicate that checks the idea; the full rule, example and lessons are
in the `predNN` paragraph below. Regression: shoot scenario `levelNN` (shard2, preview SH1) wins with `shoot.LEVELNN_LINES`;
TASK-390's review (artifacts/TASK-390/residuals.md) lists the levels that still fail the rubric.

| srcId | display | name | lineK | idea | predicate |
| --- | --- | --- | --- | --- | --- |
| 33 | 17 | 'portal off' | 2 | the portal A refuses the ball, so the way to the flag does not use the pair at all | `pred33`: >= 1 refused entry at A at or before the win, no teleport before it |
| 34 | 18 | 'chimney' | 3 | the ball climbs down a chimney between two player walls | `pred34`: >= 4 alternating bounce runs on the same two player lines, >= 150 px lower, no teleport between |
| 35 | 19 | 'backboard' | 2 | a steep player line behind the flag throws the ball back into its pocket | `pred35`: last contact a steep (>= 45 deg) player line right of the pocket, vx turns from > 0 to < 0 |
| 36 | 20 | 'back of the portal' | 2 | the ball uses the back of A's host line before it goes through A | `pred36`: a contact with A's host line from behind, then a teleport from A |
| 37 | 21 | 'round trip' | 2 | the ball leaves its closed box through A and comes back through B higher | `pred37`: a teleport A -> B, later B -> A |
| 38 | 22 | 'skipping stone' | 2 | the stream out of B skips along one flat player line | `pred38`: after the last teleport >= 3 separate contact runs on one flat (<= 15 deg) player line |
| 39 | 23 | 'two-cushion bank' | 3 | the ball banks off the two diagonal level walls to reach the flag | `pred39`: after the last player contact, the lower cushion (line 6), then the upper one (line 7) |
| 40 | 24 | 'ceiling bounce' | 2 | the rising stream from B is turned down by a ceiling line | `pred40`: after the last teleport the rising ball hits a player line from below |
| 41 | 25 | 'mirror pair' | 1 | two portals facing up turn the ball's sideways motion round | `pred41`: last teleport A -> B with entry vx > 0 and exit vx < 0, wall behind A touched before it |
| 42 | 26 | 'the long way round' | 4 | the flag is next to the start behind a wall, the ball goes far away and back | `pred42`: max distance to the flag >= start distance + 500 px |
| 43 | 27 | 'decoy portal' | 3 | the portals are a trap; the win flies over A's wall | `pred43`: no teleport, ball crosses A's wall x left to right above its top |
| 44 | 28 | 'speed from height' | 2 | a long free fall into A gives B's stream the speed to cross the pit | `pred44`: last entry into A >= 22 px/frame downwards, then the stream crosses the pit untouched |
| 45 | 29 | 'periscope' | 2 | after B the ball is turned across the tunnel and thrown up by a second line | `pred45`: after the last A -> B a player line left of the tunnel, a crossing to the right, a line beyond throws it up |
| 46 | 30 | 'backwards through the pair' | 3 | only the B -> A direction gives the height the flag needs | `pred46`: >= 1 teleport before the win and every one is B -> A |
| 47 | 31 | 'overshoot and come back' | 3 | B's stream flies over the flag, and the ball has to be brought back | `pred47`: >= 2 crossings of the flag's x at >= 60 px, one to the right after the last teleport, then x > 900 before the return |
| 48 | 32 | 'ski jump' | 2 | a low player ramp throws the ball over a wall into the flag's pit | `pred48`: last crossing of the wall above its top, last player contact after the last teleport, below the top, left with vy < 0 |
| 49 | 33 | 'switchback' | 3 | the ball zigzags down a staircase and turns round at each line | `pred49`: horizontal direction turns at contacts with >= 3 different lines, >= 2 of them player lines |
| 50 | 34 | 'bridge over the trap' | 2 | a player line bridges the ball over the trap B into A | `pred50`: before the first teleport the ball crosses B's opening on a player line, first teleport from A |
| 51 | 35 | 'portal elevator' | 1 | the pair lifts the ball 550 px to a flag above its start | `pred51`: a teleport puts the ball >= 100 px above its start, never that high before |
| 52 | 36 | 'tiny portal funnel' | 4 | two player lines on opposite sides funnel the ball into the tiny A (h 18) | `pred52`: within 60 frames before a teleport through A, bounces off two player lines on opposite sides under the roof |


`pred33` (TASK-350, srcId 33 'portal off'): the win needs at least one refused (blocked) entry at A at or before the win
frame and no teleport before it. The trace field `blk` (frames with refused teleports, `{A: n, B: n}` per entry portal)
comes from wrapping `portalTeleport` in the trace script. Example: `python3 tools/route_check.py --level 33 --lines
'8,70,8,220;450,520,930,520'` (shoot.LEVEL33_LINES: proper true, no teleport; TASK-390 moved B up to the left edge).

`pred34` (TASK-352, srcId 34 'chimney'): the win needs >= 4 bounce runs that alternate between the same two player lines
(a, b, a, b, ...) with no teleport in between, and the ball must get >= 150 px lower over that streak (`P34`). Bounces
come from the trace field `hit` (player lines touched inside a frame's physics steps, from wrapping
`ball.contactCollision`): the frame-end `contacts` miss the bounces of a fast ball. Example: `python3
tools/route_check.py --level 34 --lines '870,150,930,170;20,30,20,640;200,260,190,790'` (shoot.LEVEL34_LINES: win
frame 187, proper true, 4 alternating runs on the two walls, 343 px down).

`pred35` (TASK-354, srcId 35 'backboard'): the last line contact before the win must be a bounce back off a steep
player line behind the flag. Contacts are the frame-end `contacts` plus the sub-frame `hit` (player) and `hitL` (level
lines, new trace field) sets; the flag pocket's own roof, back wall and floor stub (`P35['pocket']`) are skipped,
because a ball that came off the backboard may graze them in the frame it reaches the flag. That last contact must be a
player line with |angle| >= 45 deg and no other level line in the frame, the ball must be right of the pocket's mouth
there (x > `P35['behindX']` 740), and vx must go from > 0 to < 0 across the contact run. 45 deg, not 60: the ball
falls at ~38 deg when it gets there, so a ~52 deg line is square to its path and throws it straight back. Example:
`python3 tools/route_check.py --level 35 --lines '95,135,140,200;802,290,802,450'` (shoot.LEVEL35_LINES: win frame 79,
proper true, the vertical backboard reverses vx +17.6 -> -17.6 at x 776).

`pred36` (TASK-356, srcId 36 'back of the portal'): before the win the ball must touch A's host line from behind and
later go through A. A back contact is a frame whose frame-end `contacts` or sub-frame `hitL` holds A's host line
(`P36['host']`) while the ball centre is on the side opposite A's front (d = (p - a).n <= 0, n = side * (-ty, tx) as in
portalResolve); then a teleport from A must follow in a later frame, at or before the win. `hitL` now also records a
portal's host line (it reaches `ball.contactCollision` as `portalHostSegs` pieces, which TRACE_JS maps back to the
line); before TASK-356 a fast bounce off a host line was missed. Example: `python3 tools/route_check.py --level 36
--lines '505,662,595,528;158,618,242,702'` (shoot.LEVEL36_LINES: proper true, back contact from frame 1, then the A -> B
teleport).

`pred37` (TASK-358, srcId 37 'round trip'): before the win the ball must go through the pair both ways: a teleport
A -> B and, in a later frame (at or before the win), a teleport B -> A (`teleports()` of the trace, entry portal and
exit portal). The layout makes this the only way to win: the ball and the flag are shut in a box whose only way out is
A, every contact is elastic, so the ball can never rise above its start without a teleport, and the lift comes from
leaving B high and coming back into it low (a teleport keeps the offset along the opening). Example: `python3
tools/route_check.py --level 37 --lines '16,420,155,647;1072,524,696,631'` (shoot.LEVEL37_LINES: win
frame 154, proper true, A -> B in frame 36, B -> A in frame 71).

`pred38` (TASK-360, srcId 38 'skipping stone'): after the last teleport before the win the ball must skip along one flat
player line: at least 3 separate contact runs (frame-end `contacts` plus sub-frame `hit`) on the same player line with
|angle| <= 15 deg, with at least 5 frames without contact between one run and the next (`P38`). Only contacts after
that teleport count, because the ball can bounce on the tip line on the deck many times before it falls into A.
Example: `python3 tools/route_check.py --level 38 --lines '900,646,1000,614;90,785,1120,785'` (shoot.LEVEL38_LINES: win
frame 155, proper true, 4 skips in frames 54, 82, 109, 136).

`pred39` (TASK-362, srcId 39 'two-cushion bank'): after the last player-line contact before the win the ball must bank
off the two diagonal level walls: first the lower cushion (level line 6), in a later frame the upper one (line 7)
(`P39`; contacts are frame-end `contacts` plus sub-frame `hit`/`hitL`). Touches of other level lines are allowed.
Example: `python3 tools/route_check.py --level 39 --lines '100,250,155,198;1105,420,1251,552;1087,765,1225,631'`
(shoot.LEVEL39_LINES: win frame 132, proper true, last player contact in frame 78, cushions in frames 91 and 114).
TASK-363 added two level lines (index 15: a slope from the chute's top to the roof, 16: the shaft's right side down to the
field's bottom edge). Uniform random samples (G4) found no win at all, but a probe aimed over the roof found 14 wins past both
cushions; with the lines the only way in is the gap at the shaft's foot.

`pred40` (TASK-364, srcId 40 'ceiling bounce'): after the last teleport before the win the rising ball must hit a player line
from below: a contact (frame-end `contacts` plus sub-frame `hit`) where in the frame before the ball centre is below the
line's closest point and vy < 0. Contacts before that teleport (the tip line in the ball's chamber) do not count.
Example: `python3 tools/route_check.py --level 40 --lines '69,211,117,261;832,74,990,160'` (shoot.LEVEL40_LINES: win frame
105, proper true, ceiling hit in frame 83).

`pred41` (TASK-390, srcId 41 'mirror pair', before that TASK-366 'trampoline pair'): two portals that both face up turn the ball's
sideways motion round, and the flag is to the left of B, so the ball has to go into A moving right. The last teleport before the win
must be A -> B with entry vx > 0 and exit vx < 0, and the ball must have touched the wall behind A (`P41`) before it. Example:
`python3 tools/route_check.py --level 41 --lines '230,410,501,315'` (shoot.LEVEL41_LINES: win frame 106, proper true).

`pred42` (TASK-368, srcId 42 'the long way round'): the flag hangs next to the ball's start, behind a wall, and the ball must
first go far away from it: up to the win, the largest distance between the ball's centre and the flag's base is at least the
distance at the ball's start + 500 px (`P42`: flag, ball start, extra). Example: `python3 tools/route_check.py --level 42
--lines '329,197,412,160;1176,599,1265,348;648,782,805,708;14,707,114,787'` (shoot.LEVEL42_LINES: win frame 218, proper true).
TASK-369 extended the tunnel's roof (level line 0) from x 260 to x 130, under the flag. Uniform samples found no 3-line win on the
old layout, but an evolutionary search aimed at the flag found some that also win in the real engine: one long, almost flat floor
line did the valley's and the lift's job. pred42 is true for every win through B, so it cannot flag such a shortcut; count the lines.

`pred43` (TASK-370, srcId 43 'decoy portal'): the portals are a trap and the win flies over them: no teleport at or before the
win frame, and the ball's centre crosses the x of A's wall from left to right above the wall's top end (`P43`: x, top). The
level's G4 gate therefore expects wins without a teleport (the 'winsWithoutTeleport 0' rule does not apply to it). Example:
`python3 tools/route_check.py --level 43 --lines '61,196,103,106;20,674,235,737;1181,538,1249,296'` (shoot.LEVEL43_LINES: win
frame 169, proper true, 60 px above the wall's top). TASK-371 changed the layout (shaft at the left edge with a ledge in it, longer
floor under the flag, roof over B's room to the right edge): an aimed search won TASK-370's layout with 2 lines, which uniform
samples had missed. A few 2-line wins are left; all of those found are pixel-exact (none of 20 random +-2 px variants of each wins).
pred43 is true for most of them, so it cannot flag a missing line: count the lines.

`pred44` (TASK-372, srcId 44 'speed from height'): the last entry into A before the win is fast straight into the opening
(>= 22 px/frame downwards, the speed of a 484 px free fall; `P44`), and B's stream then crosses the pit to the far wall's x without
touching a player line. The total speed at A is always ~25 px/frame; only its downward part comes out of B as speed across the pit.
Example: `python3 tools/route_check.py --level 44 --lines '320,194,572,91;1052,734,1277,546'` (shoot.LEVEL44_LINES: win frame 114,
proper true, speed into A 24.48). Rare wins with a weak entry exist (a long line in the pit lifts the stream); pred44 rejects them.

TASK-373 changed srcId 44's layout: on TASK-372's layout an aimed search found real one-line wins that the dense1 lattice (12925 lines, 0 wins)
had missed. The flag's pole ends on its shelf's line, so a ball touching the shelf **from below** won through it. A flag whose shelf can be
reached from below needs a thick shelf (two lines); the flag also stands 70 px back from the shelf's end now.

`pred45` (TASK-390, srcId 45 'periscope', before that TASK-374 'redirect the geyser'): after the last teleport before the win (A -> B) a
player line left of the tunnel (`P45`) must be touched, then the ball must cross the tunnel to the right, and another player line beyond
it must throw the ball up. Example: `python3 tools/route_check.py --level 45 --lines '230,293,95,531;782,459,625,538'`
(shoot.LEVEL45_LINES: win frame 105, proper true).

`pred46` (TASK-376, srcId 46 'backwards through the pair'): at least one teleport before the win, and every one of them is B -> A; a win
that also went into A (the trap beside the start) is not proper. The flag is higher than the ball's start, so a win needs the height that
only B -> A gives. Example: `python3 tools/route_check.py --level 46 --lines '182,305,295,406;482,771,660,609;1236,258,1182,538'`
(shoot.LEVEL46_LINES: win frame 202, proper true).
Lesson of TASK-377: a round trip A -> B -> A is not free of height. Each teleport mirrors the offset along the opening, so a ball that enters low
and leaves high gains up to 2 h (+ ~10 px, the ball touching the rim) per teleport. TASK-376's layout (h 45, flag 60 px over the start)
had robust wins that went into the trap first (20 of 20 +-2 px variants in the real engine), although a random sample showed none. If a
win must not come from such a trip, put the flag more than 4 h + 20 px over the ball's start, and search for wins by route (first
portal), not only at random.

`pred47` (TASK-378, srcId 47 'overshoot and come back'): before the win the ball crosses the flag's x at least twice at >= 60 px from the
flag; one of these crossings is to the right after the last teleport (B's stream over the flag), and the ball then gets beyond
the deck's right end (x > 900) before it comes back. Example: `python3 tools/route_check.py --level 47 --lines '34,337,447,471;1268,212,1279,447;661,691,1086,757'`
(shoot.LEVEL47_LINES: win frame 190, proper true).
Lesson of TASK-378: a tall steep line can do two jobs when the ball zigzags between it and a level wall. Let the pocket open
downwards behind a long lip, so that the return needs a steep line and a flat one, and keep the feed line's extension away from the
space below the opening.
Lesson of TASK-379: the free tip of a level line near the opening can do a player line's job. TASK-378's layout had 2-line wins in the real
engine (18 of 2274 aimed pairs) in which the backstop's tip kicked the ball up; a random sample would hardly show them. Join such tips
to their neighbours. And when hill climbing for leaks, do not score by the straight distance to the flag: through a wall it has a
plateau, and "0 wins after climbing" then proves little; score the progress along the only way in.

`pred48` (TASK-380, srcId 48 'ski jump'): the ball's last crossing of the wall's x before the win passes above the wall's top, and the last
player-line contact before it is after the last teleport, lower than that top, and left with vy < 0. Example:
`python3 tools/route_check.py --level 48 --lines '42,460,167,540;549,714,788,637'` (shoot.LEVEL48_LINES: win frame 147, proper true).
Lesson of TASK-380: with elastic contacts a ball between two upright level walls keeps its height and zigzags until it gets over the
lower one. Cover the start with one long ceiling (a ball that comes back over it runs off the field) and lean the wall out.
Lesson of TASK-381: TASK-380's layout had a 1-line win in the real engine ((42,693)-(732,795): a feed line drawn on through the pillar, so that
its end is also the ramp); neither dense1 nor the old hill climbing had found it. Keep the space beyond a portal's host line closed
to the feed line's extension, and give balls that stay low a way out of the field. A fast simulator must copy the engine's portal rule
(capture on touch, depth kept at the exit, `portalClampU`, refused exits): one that teleports at the plane missed whole classes of wins.

`pred49` (TASK-382, srcId 49 'switchback'): before the win the ball's horizontal direction turns round at contacts with at least 3 different
lines, at least 2 of them player lines (a teleport is no turn). Example:
`python3 tools/route_check.py --level 49 --lines '396,212,398,394;52,602,179,781;1063,44,1221,228'` (shoot.LEVEL49_LINES: win frame 171, proper true).
Lesson of TASK-382: a shaft that swallows the balls that miss a line can be dammed by the next line's far end, and the ball then comes
back off the shaft's wall. Let such balls fall out of the field over open space instead. And a flag on a thin floor can be touched
from below: make that floor double, or keep balls away from its underside.
Lesson of TASK-383: TASK-382's layout had 2-line wins in the real engine (4 of 2065 aimed pairs; dense1 and 700,000 random pairs had none). An
upright level wall opposite a deck does a turning line's job: it threw the ball back over deck 2. Lean such a wall so that it throws
the ball down. Close the ends of a double floor: a 30 px gap lets the 20 px ball in. And climb on the two halves of the run apart
(way to A, then way from B to the flag, round the level lines), starting from the best single lines: that is what found the wins.

`pred50` (TASK-384, srcId 50 'bridge over the trap'): before the first teleport the ball crosses B's opening on a player line (it is over the
opening, touches the line there and leaves on the other side of the opening's centre), and the first teleport is from A. Example:
`python3 tools/route_check.py --level 50 --lines '458,213,629,526;964,788,1148,579'` (shoot.LEVEL50_LINES: win frame 129, proper true).
Lesson of TASK-384: any line that throws the ball into A can also catch the stream that a wrong entry sends out of A, and return it. To keep
that from being a one-line win, make sure no single line can do it a second time: here a ceiling over A falls to a narrow mouth. Such a pair
can also gain height without the idea: each wrong round trip moves the ball by up to one opening (2h), because entry and exit offsets differ.
Lesson of TASK-385: TASK-384's layout had 2-line wins without the bridge in the real engine (312 of 1496 aimed pairs; random samples had none).
One line, a steep one at A's outlet or a floor under it, gave the ball back to A, and the other helped it to the flag. A trap must be final: let the ball
enter it at the end of the opening that comes out next to the field's edge, so that no line fits under the stream. And make the flag's entrance fit only the
idea's stream: a curtain at the box's mouth lets the flat stream from the bridge's underside pass and stops the lobs that come straight out of B.

`pred51` (TASK-386, srcId 51 'portal elevator'): a teleport before the win puts the ball out >= 100 px above its start y, and the ball was never
that high before that teleport (the lift comes from the pair, not from a throw off a player line). Example:
`python3 tools/route_check.py --level 51 --lines '590,575,1074,745'` (shoot.LEVEL51_LINES: win frame 104, proper true).
Lesson of TASK-386: with elastic contacts the ball never gets above its start without a teleport, so a flag well above the start proves the idea by itself.

`pred52` (TASK-388, srcId 52 'tiny portal funnel'): within 60 frames before a teleport through the tiny portal A (h 18, limit 20) the ball bounces off two
different player lines in turn, both times under the roof over A, one wall on the ball's right and one on its left (TASK-389). Example:
`python3 tools/route_check.py --level 52 --lines '442,148,559,218;540,727,699,575;488,572,405,752;813,499,1062,720'` (shoot.LEVEL52_LINES: win frame 131, proper true).
Lesson of TASK-388: a small portal alone needs no funnel, one line can aim into it. A high lip next to the opening and a low roof make every direct shot too flat,
so the ball has to be turned back from the other side. TASK-389: that is not enough when the other side is open (one wall there won with 2 lines in all): close it, and make
the pit so deep and its gap so low (130 px, 26 px) that a bounce off the roof cannot come down steeply enough.

Known limitation (TASK-273, re-checked in TASK-254 at 50d1cf6): since the elastic contacts (TASK-270) the ball hops
along srcId 24's panel (one contact every ~7 frames, speed still rising) instead of rolling, so the <= 2 frame gap
merge never forms a 30-frame run and `pred24` reported the then 3-line reference (win frame 283) as easy; since TASK-329 (lineK 2) that reference is refused; the 2-line `LEVEL24_LINES` (TASK-333, win frame 386) is not 'proper' (no panel run). (srcId 32, removed by
TASK-299, was unaffected.) Until `pred24` is adapted to bouncing contact, treat its 'easy' verdicts as unreliable.
