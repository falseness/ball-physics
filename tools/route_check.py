#!/usr/bin/env python3
"""Route check (TASK-250): replays a level with given player lines headless and tests a per-level route predicate.

Same harness as tools/level_search.py (open_page: index.html via file://, live loop stopped, relay hosts blocked,
lines placed through the game's own handleClick, gameMechanics() stepped frame by frame). Unlike level_search,
--level is the level's srcId (1-based definition number; levelBySrc maps it to the play order).

Trace, one entry per physics frame f (1-based, after gameMechanics()):
  pos      ball centre [x, y]
  speed    |v| in px per frame (|ball.speed| per physics step * cyclesPerTact, after the frame)
  contacts lines whose segment is within radius + CONTACT_TOL px of the ball centre: [lineIndex, kind, angleDeg]
           kind 'player' or 'level'; angleDeg = the segment's direction angle folded to (-90, 90] (0 = horizontal)
  tp       teleports that happened in this frame: {from, to, s (entry offset along A's opening), kind,
           exitS (offset along the exit opening, mirrored: -s, clamped for a 'touch'), before, after}
  blk      (TASK-350, only in frames that had one) refused teleports in this frame per entry portal {A: n, B: n}: the
           exit spot was blocked by a line (portalTeleport reason 'path' or 'overlap', TASK-104/172) and the ball
           bounced off the entry portal instead
  hit      (TASK-352, only in frames that had one) player lines the ball touched inside the frame's physics steps
           (within radius + CONTACT_TOL after a contact step): a fast ball bounces off a line and is far from it again
           by the frame's end, so 'contacts' misses most bounces; made by wrapping ball.contactCollision in TRACE_JS
  hitL     (TASK-354, only in frames that had one) the same for level lines (indices into the level's lines); TASK-356:
           a portal's host line is recorded too (it reaches contactCollision as portalHostSegs pieces, mapped back to it)
Rows also carry lineInfo: [[isPlayer 0/1, angle], ...] per line index (angles as in 'contacts').
End: win (levelCompletedWindow), off (ball left the map), still (60 frames at rest), max (--max-frames).

Predicates (PREDICATES below, chosen by srcId; documented in artifacts/TASK-250/predicate.md):
  24 'speed panel'  the win must use a horizontal speed panel: a player line with |angle| <= 15 deg along which the
     ball rolls/slides (a contact run on that line: consecutive contact frames, gaps <= 2 frames merged, of at least
     30 frames or 60 px of travel) and whose run raises the ball's speed (speed at the run's last contact frame minus
     speed at its first >= 2 px/frame), ending before the decisive entry into A (the last A teleport before the win).
  (TASK-300: the srcId 32 'round trip' predicate of TASK-252 was removed with the level, TASK-299.)
  33 'portal off' (TASK-350)  the win must come from switching the pair off: at least one refused (blocked) entry at
     portal A at or before the win frame (a player line next to B's opening makes A refuse the ball, the exit-overlap
     block of TASK-172), and no teleport at all before the win (the ball never goes through the pair).
  34 'chimney' (TASK-352)  the win must come down a player-built shaft: before the win, at least 4 bounce runs (sub-frame
     'hit' frames per player line, gaps <= 2 frames merged) that alternate between the same two player lines
     (a, b, a, b, ...; a teleport between two runs ends the streak), and over that streak the ball gets >= 150 px
     lower (the lowest run's y minus the first run's y). Thresholds: P34. runs: [{alternation, pair, drop, streaks,
     seq: [[line, f0, f1, y0], ...]}] of the best streak.
  35 'backboard' (TASK-354)  the win must come off a backboard: the last line contact before the win (frame-end
     'contacts' plus sub-frame 'hit'/'hitL'; any line except the flag pocket's own roof, back wall and floor stub,
     P35['pocket'], which the ball may graze once it is in) is a player line with |angle| >= 45 deg and no other
     level line in that frame; the ball is behind the flag there (x > P35['behindX'], right of the pocket's mouth), and
     it bounces back: vx > 0 just before the contact run and vx < 0 just after it (position differences). Thresholds:
     P35. runs: [{line, angle, f0, f1, x, vxIn, vxOut, lastFrame, levelLinesLast, pocketAfter}].
  36 'back of the portal' (TASK-356)  the ball must touch A's host line from behind first and enter A through its
     front later: a frame before the win whose frame-end 'contacts' or sub-frame 'hitL' holds A's host line
     (P36['host']) while the ball centre is on the side opposite A's front (d = (p - a).n <= 0, n = A's front normal
     side * (-ty, tx), as in portalResolve), and a teleport from A in a later frame, at or before the win.
     runs: [{backFrames, firstBack, firstBackPos, firstBackD, lastBackBeforeA, aFrame, aKind, aTeleports}].
  37 'round trip' (TASK-358)  the ball must go through the pair both ways before the win: a teleport A -> B and, in
     a later frame (at or before the win), a teleport B -> A.
     runs: [{seq (entry portals in order, first 12), ab (first A -> B frame), ba (first later B -> A frame), nTeleports}].
  38 'skipping stone' (TASK-360)  the ball must skip along one flat player line: after the last teleport before the win
     (the tip line on the deck, which the ball may hit again and again, does not count), at least 3 separate contact
     runs (frame-end 'contacts' plus sub-frame 'hit') on the same player line with |angle| <= 15 deg, each separated
     from the next by at least 5 frames without contact with that line. Thresholds: P38.
     runs: [{line, angle, from, skips, seq: [[f0, f1, x0], ...]}] (from = the frame of that last teleport, 0 if none) of
     the flat line with the most skips.
  39 'two-cushion bank' (TASK-362)  after the last player-line contact before the win (frame-end 'contacts' plus sub-frame
     'hit') the ball must touch the lower cushion (level line 6, the 45 deg wall at the shaft's foot) and in a later
     frame the upper one (level line 7), so at least 2 different level lines and no player line in between or after.
     Touches of other level lines are allowed. Indices and the count: P39.
     runs: [{lastPlayer, cushion1, cushion2, levelLines, seq: [[line, frame], ...]}] (-1 = not hit).
  40 'ceiling bounce' (TASK-364)  the ball must hit a player line from below on its way up: after the last teleport before
     the win there is a contact with a player line (frame-end 'contacts' plus sub-frame 'hit') where, in the frame before,
     the ball centre is below the line (below the line's closest point) and vy < 0 (position difference; right after a
     teleport the exit speed). Contacts before that teleport (the tip line in the ball's chamber) do not count.
     runs: [{line, angle, from, frame, pos, vyIn, vyOut, hits}] of the first such contact (from = the frame of the
     last teleport, 0 if none; pos = the ball in the frame before; vyOut = vy in the frame after; hits = their number).
  41 'trampoline pair' (TASK-366)  the ball must be thrown up by the pair, higher than it fell from: a teleport at or before
     the win whose entry velocity points down (before vy > 0) and whose exit velocity points up (after vy < 0), and between
     it and the win the ball's centre gets above the highest point it had before that teleport (the start included).
     runs: [{from, to, frame, vyIn, vyOut, topBefore, topAfter, gain}] of the first such teleport (or, if none lifts the
     ball, of the down -> up teleport with the largest gain; gain = topBefore - topAfter in px, > 0 = higher).
  42 'the long way round' (TASK-368)  the ball must first go far away from the flag: the largest distance between the ball's
     centre (frame ends up to the win) and the flag's base is at least the distance at the ball's start + 500 px. P42.
     runs: [{startDist, maxDist, extra, frame, pos}] (frame, pos = where the distance is largest).
  43 'decoy portal' (TASK-370)  the portals are a trap, the win flies over them: no teleport at or before the win frame, and
     the ball's centre crosses the x of A's wall from left to right above the wall's top end. P43.
     runs: [{nTeleports, overFrame, overY, clearance}] (the first such crossing; clearance = px above the top end).
  44 'speed from height' (TASK-372)  the last entry into A before the win is fast straight into the opening (downward speed
     >= P44 minSpeed px/frame, i.e. a long drop), and B's stream then crosses the pit up to the far wall's x without touching
     a player line. P44. runs: [{frame, speedIn, dropPx, crossFrame, crossY}] (dropPx = the free fall that gives speedIn).
  45 'redirect the geyser' (TASK-374)  after the last teleport before the win, which is A -> B, the next contact (B's own floor
     does not count) is a player line hit while the ball is still rising (vy < 0), and it turns the ball to the right (vx > 0
     after it), towards the flag. P45. runs: [{from, frame, line, angle, pos, vIn, vOut}] (from = that teleport's frame; pos and
     vIn = the ball in the frame before the hit, vOut = in the frame after it).
  46 'backwards through the pair' (TASK-376)  at least one teleport before the win, and every one of them is B -> A (a win that
     also went into A, the trap, is not proper). runs: [{frame, from, to, yIn, yOut}] (the ball before / after each teleport).
  47 'overshoot and come back' (TASK-378)  the ball crosses the flag's x at least twice before the win while it is >= 60 px away
     from the flag (pole and pennant), and one of these crossings is the overshoot: to the right, after the last teleport, and
     the ball then gets beyond the deck's right end (x > P47 beyond, 300 px past the flag) and comes back to win. The last such
     crossing is reported.
     runs: [{crossings: [[frame, dir, distance], ...], overFrame, overDist, maxX, maxFrame}] (dir 1 = to the right; first 12).
  48 'ski jump' (TASK-380)  the win comes over the wall, thrown up by a player line: the flight is the ball's last crossing of the
     wall top's x (P48) to the right before the win; it must pass above the top, the last player-line contact before it (frame-end
     'contacts' plus sub-frame 'hit') must be after the last teleport, lie lower than the wall's top, and the ball must leave
     it with vy < 0. runs: [{line, angle, takeOff, pos, vOut, overFrame, overY, clearance, direct}] (takeOff = the contact's last
     frame, pos = the ball there, direct = no level line touched between take-off and the wall; reported, not required).
  49 'switchback' (TASK-382)  the ball zigzags: before the win, the horizontal direction of its flight turns round at least 3 times
     (P49 turns), at contacts with 3 different lines (player or level; frame-end 'contacts' plus sub-frame 'hit'/'hitL' of the
     frame of the turn or the one before), at least 2 of them player lines. A teleport is no turn. Each line counts once.
     runs: [{turns: [[frame, line, 1 player / 0 level, x, dir after], ...], lines, playerLines}] (the first turn at each line).
  50 'bridge over the trap' (TASK-384)  before the first teleport the ball crosses B's opening on a player line: it is over the opening
     (P50: |s| <= h, at most 150 px above it), touches a player line there (frame-end 'contacts' plus sub-frame 'hit') and leaves on
     the other side of the opening's centre than it came from (or started at); and the first teleport is from A.
     runs: [{cross: {line, touchFrame, pos, overFrame, overPos}, firstTeleport: [frame, from], under: [frame, line, pos]}]
     (under = the first player line touched after the last A teleport: the bridge from below; reported, not required).
  51 'portal elevator' (TASK-386)  a teleport before the win puts the ball out >= 100 px above its start y (P51), and before that
     teleport the ball was never that high: the lift comes from the pair.
     runs: [{from, to, frame, yIn, yOut, topBefore, topAfter}] (topBefore / topAfter: least y before / after that teleport).
  52 'tiny portal funnel' (TASK-388)  within 60 frames before a teleport through A (h 18, <= 20) at or before the win, and since the
     teleport before it, the ball bounces off two different player lines in turn (sub-frame 'hit' runs, gaps <= 2 frames merged),
     both times under the roof over A (y > 624), one wall on the ball's right and one on its left: the funnel's two walls. Thresholds: P52.
     runs: [{aFrame, kind, h, funnelPairs, seq: [[line, f0, f1, side 'L'/'R', x, y], ...]}] of the first such teleport.

Output (stdout, and --out FILE): compact JSON {win, frame, proper, reasons, end, level, lines, teleports, runs}.
  win: bool, frame: win frame or -1, proper: predicate result (false when not won), reasons: list of strings.
--trace FILE writes the full per-frame trace (compact JSON). --screenshot FILE.png draws the level after the run
with the ball's whole path (cyan polyline, teleports dashed) and the player lines.

Examples:
  python3 tools/route_check.py --level 24 --lines '224,429,427,777;560,760,1257,33'   (TASK-333: srcId 24 lineK 2,
      shoot.LEVEL24_LINES: win frame 386, proper false; the old 3-line reference is refused, valid 0)
  python3 tools/route_check.py --level 24 --lines-file wins.jsonl --out res.jsonl   (batch: one result per row)
"""
import argparse
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from level_search import open_page, parse_solution  # noqa: E402
import ga_close  # noqa: E402  TASK-284: level_search puts tests/platform on sys.path

CONTACT_TOL = 1.0   # px beyond the radius: a resting/rolling ball sits at exactly radius (CONTACT_SLOP 1e-9)

TRACE_JS = r"""([idx, cands, maxF, still, tol]) => {
const r2 = x => Math.round(x * 100) / 100
const fresh = i => typeof levelReset === 'function' ? levelReset(i) : levelChoosed(i)
const segDist = (l, x, y) => {
  const ax = l.posX, ay = l.posY, dx = l.posX2 - ax, dy = l.posY2 - ay, L2 = dx * dx + dy * dy
  let t = L2 ? ((x - ax) * dx + (y - ay) * dy) / L2 : 0
  t = Math.max(0, Math.min(1, t))
  return Math.hypot(x - ax - t * dx, y - ay - t * dy) }
const ang = l => { let a = Math.atan2(l.posY2 - l.posY, l.posX2 - l.posX) * 180 / Math.PI
  if (a > 90) a -= 180; if (a <= -90) a += 180; return Math.round(a * 100) / 100 }
const res = []
// TASK-350: refused (blocked) teleports per entry portal, counted by wrapping portalTeleport (portalState.blocked
// keeps only the first RIM_LOG_MAX records); restored before returning
const blkN = {}, ptOrig = portalTeleport
portalTeleport = function (A, B, s, d, kind) { const ok = ptOrig(A, B, s, d, kind); if (!ok) blkN[A.name] = (blkN[A.name] || 0) + 1; return ok }
// TASK-352: player lines touched inside a frame's physics steps (a fast ball can bounce off a line and be more than
// radius + tol away again by the frame's end, so the frame-end 'contacts' miss it): ball.contactCollision is wrapped
// on the instance; after each call every player line among its segs within radius + tol of the ball is recorded
// TASK-356: a portal's host line reaches contactCollision as pieces (portalHostSegs: new objects carrying hostList), not
// as the line itself; a piece is recorded as its host line (hostList[0].line), else host-line bounces never show in hitL
const hitS = new Set(), hitLS = new Set()  // TASK-354: hitLS = level lines touched inside the frame
ball.contactCollision = function (segs) { const out = Ball.prototype.contactCollision.call(this, segs)
  for (const l of segs) if (segDist(l, this.posX, this.posY) <= this.radius + tol)
    l.hostList ? hitLS.add(lines[l.hostList[0].line]) : (l.type == 'player' ? hitS : hitLS).add(l)
  return out }
for (const c of cands) {
  editorMode = false; playtestLevel = null; drawMenu = false; levelCompletedWindow = false; line = false
  thisLevel = idx; fresh(idx)
  let ok = true
  for (const s of c) {
    const n0 = lines.length, k0 = linesK
    handleClick([s[0], s[1]])
    if (!line || linesK !== k0 + 1) { ok = false; break }
    handleClick([s[2], s[3]])
    if (line || lines.length !== n0 + 1 || lines[n0].type !== 'player') { ok = false; break }
  }
  if (!ok) { line = false; res.push({c, valid: 0}); continue }
  const placed = lines.filter(l => l.type == 'player').map(l => [r2(l.posX), r2(l.posY), r2(l.posX2), r2(l.posY2)])
  if (!physics) { selectionClear(); physics = true; levelStarted = true }
  for (const k in blkN) delete blkN[k]
  hitS.clear(); hitLS.clear()
  const R = ball.radius, angs = lines.map(ang)
  const fr = []
  let win = -1, f = 0, end = 'max', st = 0, px = ball.posX, py = ball.posY, nt = portalState.teleports.length
  for (; f < maxF; ++f) {
    gameMechanics()
    const e = {pos: [r2(ball.posX), r2(ball.posY)], speed: Math.round(Math.hypot(ball.speedX, ball.speedY) * cyclesPerTact * 1000) / 1000, contacts: []}
    for (let i = 0; i < lines.length; ++i)
      if (segDist(lines[i], ball.posX, ball.posY) <= R + tol) e.contacts.push([i, lines[i].type == 'player' ? 'player' : 'level', angs[i]])
    const T = portalState.teleports
    if (T.length > nt) {
      e.tp = T.slice(nt).map(t => { const P = (currentPortals() || []).find(p => p.name === t.to)
        const exitS = t.kind === 'touch' && P ? Math.max(-P.h, Math.min(P.h, t.s)) : t.s
        return {from: t.from, to: t.to, s: r2(t.s), exitS: r2(-exitS), kind: t.kind, before: t.before.map(r2), after: (t.after || []).map(r2)} })
    }
    nt = T.length
    if (Object.keys(blkN).length) { e.blk = Object.assign({}, blkN); for (const k in blkN) delete blkN[k] }
    if (hitS.size) { e.hit = [...hitS].map(l => lines.indexOf(l)).filter(i => i >= 0).sort((a, b) => a - b); hitS.clear() }
    if (hitLS.size) { e.hitL = [...hitLS].map(l => lines.indexOf(l)).filter(i => i >= 0).sort((a, b) => a - b); hitLS.clear() }
    fr.push(e)
    if (levelCompletedWindow) { win = f + 1; end = 'win'; ++f; break }
    if (!levelStarted) { end = 'off'; ++f; break }
    if (Math.abs(ball.posX - px) < 0.01 && Math.abs(ball.posY - py) < 0.01) { if (++st >= still) { end = 'still'; ++f; break } } else st = 0
    px = ball.posX; py = ball.posY
  }
  res.push({c, valid: 1, lines: placed, win, end, frames: f, radius: R, trace: fr,
    lineInfo: lines.map((l, i) => [l.type == 'player' ? 1 : 0, angs[i]])})
}
portalTeleport = ptOrig
delete ball.contactCollision
editorMode = false; playtestLevel = null; physics = false; levelStarted = false; levelCompletedWindow = false; line = false
return res }"""

# draws the level (game draw() after a reset with the lines placed) and the ball's whole path over it
SHOT_JS = r"""([idx, c, path, tps]) => {
levelReset(idx)
for (const s of c) { handleClick([s[0], s[1]]); handleClick([s[2], s[3]]) }
selectionClear(); levelCompletedWindow = false; physics = false; levelStarted = false
draw()
ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); applyViewTransform()
ctx.strokeStyle = 'rgba(80,230,255,0.95)'; ctx.lineWidth = 2.5; ctx.beginPath()
let pen = false
for (const p of path) { if (p === null) { pen = false; continue }
  if (!pen) { ctx.moveTo(p[0], p[1]); pen = true } else ctx.lineTo(p[0], p[1]) }
ctx.stroke()
ctx.setLineDash([6, 6]); ctx.strokeStyle = 'rgba(255,120,200,0.9)'; ctx.lineWidth = 1.5
for (const t of tps) { ctx.beginPath(); ctx.moveTo(t[0], t[1]); ctx.lineTo(t[2], t[3]); ctx.stroke() }
ctx.restore(); return true }"""


def contact_runs(trace, gap=2):
    """Contact runs per player line: consecutive contact frames (gaps <= gap frames merged).
    Returns [{line, angle, f0, f1, frames, travel, v0, v1, gain}] (f0/f1 1-based frames of first/last contact)."""
    per = {}
    for f, e in enumerate(trace, 1):
        for i, kind, a in e['contacts']:
            if kind == 'player':
                per.setdefault(i, (a, []))[1].append(f)
    runs = []
    for i, (a, fs) in per.items():
        start = prev = fs[0]
        for f in fs[1:] + [None]:
            if f is not None and f - prev <= gap + 1:
                prev = f
                continue
            seg = trace[start - 1:prev]
            travel = sum(math.dist(seg[j]['pos'], seg[j + 1]['pos']) for j in range(len(seg) - 1)
                         if not seg[j + 1].get('tp'))
            v0, v1 = trace[start - 1]['speed'], trace[prev - 1]['speed']
            runs.append({'line': i, 'angle': a, 'f0': start, 'f1': prev, 'frames': prev - start + 1,
                         'travel': round(travel, 1), 'v0': v0, 'v1': v1, 'gain': round(v1 - v0, 3)})
            if f is not None:
                start = prev = f
    return sorted(runs, key=lambda r: r['f0'])


def teleports(trace):
    out = []
    for f, e in enumerate(trace, 1):
        for t in e.get('tp', []):
            out.append(dict(t, frame=f))
    return out


# srcId 24 thresholds (artifacts/TASK-250/predicate.md)
P24 = {'maxAngle': 15.0, 'minFrames': 30, 'minTravel': 60.0, 'minGain': 2.0, 'gap': 2}


def pred24(row):
    reasons = []
    trace = row['trace']
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    tps = teleports(trace)
    a_in = [t for t in tps if t['from'] == 'A' and t['frame'] <= row['win']]
    if not a_in:
        return False, ['no teleport from A before the win'], []
    dec = a_in[-1]
    reasons.append('decisive A entry: frame %d s %.1f -> %s exitS %.1f' % (dec['frame'], dec['s'], dec['to'], dec['exitS']))
    runs = contact_runs(trace, P24['gap'])
    panels = []
    for r in runs:
        flat = abs(r['angle']) <= P24['maxAngle']
        long_ = r['frames'] >= P24['minFrames'] or r['travel'] >= P24['minTravel']
        before = r['f1'] < dec['frame']
        gain = r['gain'] >= P24['minGain']
        r['panel'] = flat and long_ and before and gain
        if flat and long_ and before:
            panels.append(r)
        if r['panel']:
            reasons.append('speed panel: line %d angle %.1f frames %d-%d (%d, travel %.0f px) speed %.2f -> %.2f'
                           % (r['line'], r['angle'], r['f0'], r['f1'], r['frames'], r['travel'], r['v0'], r['v1']))
    ok = any(r['panel'] for r in runs)
    if not ok:
        if panels:
            reasons.append('flat long run(s) before A without speed gain >= %.1f: %s'
                           % (P24['minGain'], ['line %d gain %.2f' % (r['line'], r['gain']) for r in panels]))
        else:
            reasons.append('no player line with |angle| <= %g carries the ball >= %d frames or %g px before the decisive A entry'
                           % (P24['maxAngle'], P24['minFrames'], P24['minTravel']))
    return ok, reasons, runs


def blocked_entries(trace, portal):
    """[(frame, n)] of the frames with refused teleports at the entry portal `portal` (trace 'blk', TASK-350)."""
    return [(f, e['blk'][portal]) for f, e in enumerate(trace, 1) if e.get('blk', {}).get(portal)]


def pred33(row):
    """srcId 33 'portal off' (TASK-350): >= 1 blocked entry at A at or before the win, no teleport before the win."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    blk = [(f, n) for f, n in blocked_entries(trace, 'A') if f <= win]
    tps = [t for t in teleports(trace) if t['frame'] <= win]
    reasons = []
    if not blk:
        reasons.append('no blocked (refused) entry at A before the win')
    if tps:
        reasons.append('%d teleport(s) before the win: %s' % (len(tps), ['%s%s@%d' % (t['from'], t['to'], t['frame']) for t in tps[:5]]))
    runs = [{'blockedA': sum(n for _, n in blk), 'blockedFramesA': len(blk), 'firstBlockedA': blk[0][0] if blk else -1,
             'lastBlockedA': blk[-1][0] if blk else -1}]
    return not reasons, reasons, runs


def hit_runs(trace, gap=2):
    """Bounce runs per player line from the trace's sub-frame 'hit' field (TASK-352): consecutive frames with a hit
    on the line (gaps <= gap frames merged). Returns [{line, f0, f1, y0, y1}] sorted by f0 (y0/y1: the ball's y at the
    run's first/last frame)."""
    per = {}
    for f, e in enumerate(trace, 1):
        for i in e.get('hit', []):
            per.setdefault(i, []).append(f)
    runs = []
    for i, fs in per.items():
        start = prev = fs[0]
        for f in fs[1:] + [None]:
            if f is not None and f - prev <= gap + 1:
                prev = f
                continue
            runs.append({'line': i, 'f0': start, 'f1': prev, 'y0': trace[start - 1]['pos'][1], 'y1': trace[prev - 1]['pos'][1]})
            if f is not None:
                start = prev = f
    return sorted(runs, key=lambda r: (r['f0'], r['line']))


def alternations(runs, tp_frames=()):
    """Maximal streaks of consecutive runs that alternate between the same two lines (a, b, a, b, ...); a teleport
    between two runs ends the streak."""
    out, cur = [], []
    for r in runs:
        cut = cur and any(cur[-1]['f1'] < f <= r['f0'] for f in tp_frames)
        if not cur or (not cut and r['line'] != cur[-1]['line'] and (len(cur) < 2 or r['line'] == cur[-2]['line'])):
            cur.append(r)
            continue
        out.append(cur)
        cur = [cur[-1], r] if r['line'] != cur[-1]['line'] and not cut else [r]
    if cur:
        out.append(cur)
    return out


# srcId 34 thresholds: >= 4 alternating bounce runs on the same two player lines (no teleport in between) during which
# the ball gets >= 150 px lower (the lowest run's y minus the first run's y)
P34 = {'minRuns': 4, 'minDrop': 150.0, 'gap': 2}


def pred34(row):
    """srcId 34 'chimney' (TASK-352): before the win the ball bounces back and forth between the same two player lines
    (>= 4 alternating bounce runs, sub-frame hits) and gets >= 150 px lower over that streak."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    runs = [r for r in hit_runs(trace, P34['gap']) if r['f0'] <= win]
    streaks = alternations(runs, [t['frame'] for t in teleports(trace)])
    dropOf = lambda st: max(max(r['y0'], r['y1']) for r in st) - st[0]['y0']
    good = [st for st in streaks if len(st) >= P34['minRuns'] and dropOf(st) >= P34['minDrop']]
    best = max(good or streaks, key=lambda st: (len(st), dropOf(st)), default=[])
    n = len(best)
    drop = round(dropOf(best), 1) if best else 0.0
    pair = sorted({r['line'] for r in best})
    reasons = []
    if n < P34['minRuns']:
        reasons.append('longest alternation between two player lines has %d run(s) (< %d)' % (n, P34['minRuns']))
    elif drop < P34['minDrop']:
        reasons.append('the %d-run alternation on lines %s drops only %.1f px (< %g)' % (n, pair, drop, P34['minDrop']))
    else:
        reasons.append('chimney')
    ok = bool(good)
    return ok, ([] if ok else reasons), [{'alternation': n, 'pair': pair, 'drop': drop, 'streaks': len(good),
                                         'seq': [[r['line'], r['f0'], r['f1'], r['y0']] for r in best]}]


# srcId 35 thresholds: the last contact before the win is a player line at least this steep, where vx changes sign
# pocket: level line indices of srcId 35's flag pocket (roof, back wall, floor stub), ignored when finding the last
# contact (a ball that came off the backboard may graze the roof or land on the stub in the frame it hits the flag)
# (TASK-354: 45, not 60 deg: the ball falls at ~38 deg below level when it reaches the backboard's place, so a line at
# ~52 deg is square to its path and sends it straight back; 50-59 deg lines are backboards too, see design.md)
P35 = {'minAngle': 45.0, 'gap': 2, 'pocket': (6, 7, 8), 'behindX': 740}


def pred35(row):
    """srcId 35 'backboard' (TASK-354): the last line contact before the win (the flag pocket's own lines aside) is a
    steep (|angle| >= 45 deg) player line with no level line in that frame, behind the flag (x > behindX), and the ball
    bounces back there (vx > 0 before the contact run, < 0 after it)."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, info = row['trace'], row['win'], row.get('lineInfo') or []
    allT = lambda e: {c[0] for c in e['contacts']} | set(e.get('hit', [])) | set(e.get('hitL', []))
    touched = lambda e: allT(e) - set(P35['pocket'])
    last = next((f for f in range(min(win, len(trace)), 0, -1) if touched(trace[f - 1])), 0)
    if not last:
        return False, ['no line contact before the win'], []
    lastSet = sorted(touched(trace[last - 1]))
    levelL = [i for i in lastSet if i >= len(info) or not info[i][0]]
    steep = [i for i in lastSet if i < len(info) and info[i][0] and abs(info[i][1]) >= P35['minAngle']]
    reasons, runs = [], []
    if levelL:
        reasons.append('last contact (frame %d) touches level line(s) %s' % (last, levelL))
    if not steep:
        reasons.append('last contact (frame %d) has no player line with |angle| >= %g: lines %s angles %s'
                       % (last, P35['minAngle'], lastSet, [info[i][1] if i < len(info) else None for i in lastSet]))
    else:
        b = steep[0]
        f1 = last
        f0 = f1
        while True:  # the contact run on line b that ends at the last contact (gaps <= gap frames merged)
            prev = next((g for g in range(f0 - 1, max(0, f0 - 1 - (P35['gap'] + 1)), -1) if b in touched(trace[g - 1])), 0)
            if not prev:
                break
            f0 = prev
        px = lambda f: trace[f - 1]['pos'][0]
        vxIn = round(px(f0 - 1) - px(f0 - 2), 2) if f0 >= 3 else 0.0
        vxOut = round(px(f1 + 1) - px(f1), 2) if f1 + 1 <= len(trace) else 0.0
        x = trace[f0 - 1]['pos'][0]
        if not (vxIn > 0 > vxOut):
            reasons.append('the ball does not bounce back at line %d (frames %d-%d): vx %.2f -> %.2f' % (b, f0, f1, vxIn, vxOut))
        if x <= P35['behindX']:
            reasons.append('the bounce at line %d is not behind the flag: x %.1f <= %g' % (b, x, P35['behindX']))
        runs.append({'line': b, 'angle': info[b][1], 'f0': f0, 'f1': f1, 'x': x, 'vxIn': vxIn, 'vxOut': vxOut})
    pocketAfter = sorted({i for f in range(last + 1, min(win, len(trace)) + 1) for i in allT(trace[f - 1])})
    if runs:
        runs[0].update(lastFrame=last, levelLinesLast=levelL, pocketAfter=pocketAfter)
    else:
        runs.append({'lastFrame': last, 'lastLines': lastSet, 'levelLinesLast': levelL})
    return not reasons, reasons, runs


# srcId 36 'back of the portal' (TASK-356): A's host line (level line index, end points and the portal's side, as in
# js/levels.js: line 0 (240,240)-(420,420), side 1, so A faces down-left), front normal n = side * (-ty, tx) like
# portalResolve. A contact on the back is a frame whose frame-end 'contacts' or sub-frame 'hitL' holds the host line while
# the ball centre is on the back (d = (p - a).n <= 0)
P36 = {'host': 0, 'a': (240, 240), 'b': (420, 420), 'side': 1}


def pred36(row, P=None):
    """srcId 36 'back of the portal' (TASK-356): before the win the ball touches A's host line from behind (the side
    opposite A's front), and later (in a later frame, at or before the win) it teleports through A."""
    P = P or P36
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    (ax, ay), (bx, by) = P['a'], P['b']
    L = math.hypot(bx - ax, by - ay)
    nx, ny = P['side'] * -(by - ay) / L, P['side'] * (bx - ax) / L
    dOf = lambda e: (e['pos'][0] - ax) * nx + (e['pos'][1] - ay) * ny
    back = [f for f, e in enumerate(trace[:win], 1)
            if (P['host'] in {c[0] for c in e['contacts']} or P['host'] in e.get('hitL', [])) and dOf(e) <= 0]
    a_in = [t for t in teleports(trace) if t['from'] == 'A' and t['frame'] <= win]
    after = [t for t in a_in if back and t['frame'] > back[0]]
    reasons = []
    if not back:
        reasons.append("no contact with A's host line (line %d) from behind before the win" % P['host'])
    if not a_in:
        reasons.append('no teleport through A before the win')
    elif back and not after:
        reasons.append('every A teleport (frames %s) comes before the first back contact (frame %d)'
                       % ([t['frame'] for t in a_in][:5], back[0]))
    runs = [{'backFrames': len(back), 'firstBack': back[0] if back else -1,
             'firstBackPos': trace[back[0] - 1]['pos'] if back else None,
             'firstBackD': round(dOf(trace[back[0] - 1]), 2) if back else None,
             'lastBackBeforeA': max([f for f in back if after and f < after[0]['frame']], default=-1),
             'aFrame': after[0]['frame'] if after else -1, 'aKind': after[0]['kind'] if after else None,
             'aTeleports': len(a_in)}]
    return not reasons, reasons, runs


def pred37(row):
    """srcId 37 'round trip' (TASK-358): before the win the ball goes through the pair both ways: a teleport A -> B and,
    in a later frame (at or before the win), a teleport B -> A."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    win = row['win']
    tps = [t for t in teleports(row['trace']) if t['frame'] <= win]
    ab = [t for t in tps if t['from'] == 'A' and t['to'] == 'B']
    ba = [t for t in tps if t['from'] == 'B' and t['to'] == 'A' and ab and t['frame'] > ab[0]['frame']]
    reasons = []
    if not ab:
        reasons.append('no teleport A -> B before the win')
    elif not ba:
        reasons.append('no teleport B -> A after the first A -> B (frame %d) before the win' % ab[0]['frame'])
    runs = [{'seq': ''.join(t['from'] for t in tps)[:12], 'ab': ab[0]['frame'] if ab else -1,
             'ba': ba[0]['frame'] if ba else -1, 'nTeleports': len(tps)}]
    return not reasons, reasons, runs


# srcId 38 thresholds: >= 3 contact runs on one player line at most 15 deg off level, >= 5 contact-free frames between them
P38 = {'minSkips': 3, 'minGap': 5, 'maxAngle': 15.0}


def pred38(row):
    """srcId 38 'skipping stone' (TASK-360): after the last teleport before the win the ball skips along one flat player
    line: >= 3 contact runs on it, with >= 5 frames without contact between one run and the next."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, info = row['trace'], row['win'], row['lineInfo']
    start = max([t['frame'] for t in teleports(trace) if t['frame'] <= win], default=0)
    best = None
    for i, (player, angle) in enumerate(info):
        if not player or abs(angle) > P38['maxAngle']:
            continue
        seq = []
        for f, e in enumerate(trace[:win], 1):
            if f <= start or i not in e.get('hit', []) and i not in [c[0] for c in e['contacts']]:
                continue
            if seq and f - seq[-1][1] - 1 < P38['minGap']:
                seq[-1][1] = f
            else:
                seq.append([f, f, e['pos'][0]])
        if best is None or len(seq) > best['skips']:
            best = {'line': i, 'angle': angle, 'from': start, 'skips': len(seq), 'seq': seq}
    if best is None:
        return False, ['no player line with |angle| <= %g' % P38['maxAngle']], []
    ok = best['skips'] >= P38['minSkips']
    return ok, ([] if ok else ['at most %d separate contact run(s) on one flat player line after the last teleport (< %d)'
                               % (best['skips'], P38['minSkips'])]), [best]


# srcId 39: the two diagonal level walls (cushions) by level line index, in the order the ball must hit them
P39 = {'cushions': (6, 7), 'minLines': 2}


def pred39(row):
    """srcId 39 'two-cushion bank' (TASK-362): after the last player-line contact before the win the ball touches the
    lower cushion and, in a later frame, the upper one (so >= 2 different level lines and no player line)."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, info = row['trace'], row['win'], row['lineInfo']
    touched = [set(e.get('hit', [])) | set(e.get('hitL', [])) | {c[0] for c in e['contacts']} for e in trace[:win]]
    last = max([f for f, t in enumerate(touched, 1) if any(info[i][0] for i in t)], default=0)
    if not last:
        return False, ['no player-line contact before the win'], []
    seq = []  # level lines in the order of contact, repeats in a row merged: [line, first frame]
    for f in range(last + 1, win + 1):
        for i in sorted(touched[f - 1]):
            if not seq or seq[-1][0] != i:
                seq.append([i, f])
    c1, c2 = P39['cushions']
    f1 = next((f for i, f in seq if i == c1), -1)
    f2 = next((f for i, f in seq if i == c2 and 0 < f1 < f), -1)
    n = len({i for i, _ in seq})
    reasons = []
    if n < P39['minLines']:
        reasons.append('%d different level line(s) after the last player-line contact (frame %d), < %d' % (n, last, P39['minLines']))
    if f1 < 0:
        reasons.append('lower cushion (line %d) not hit after the last player-line contact (frame %d)' % (c1, last))
    elif f2 < 0:
        reasons.append('upper cushion (line %d) not hit after the lower one (frame %d)' % (c2, f1))
    runs = [{'lastPlayer': last, 'cushion1': f1, 'cushion2': f2, 'levelLines': n, 'seq': seq[:20]}]
    return not reasons, reasons, runs


def pred40(row):
    """srcId 40 'ceiling bounce' (TASK-364): after the last teleport before the win the ball, moving up (vy < 0 in the
    frame before), touches a player line from below (the ball centre is below the line's closest point)."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, info = row['trace'], row['win'], row['lineInfo']
    nLevel = sum(1 for p, _ in info if not p)  # player lines follow the level lines, in row['lines'] order
    start = max([t['frame'] for t in teleports(trace) if t['frame'] <= win], default=0)

    def vy(f):  # px per frame in frame f (1-based); the frame of a teleport jumps, so it takes the exit speed's sign
        if trace[f - 1].get('tp'):
            return trace[f - 1]['tp'][-1]['after'][3]
        return trace[f - 1]['pos'][1] - trace[f - 2]['pos'][1]

    hits = []
    for f in range(max(start + 1, 3), win + 1):
        e, (x, y) = trace[f - 1], trace[f - 2]['pos']
        for i in sorted(set(e.get('hit', [])) | {c[0] for c in e['contacts'] if c[1] == 'player'}):
            x1, y1, x2, y2 = row['lines'][i - nLevel]
            dx, dy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
            if y > y1 + t * dy and vy(f - 1) < 0:
                hits.append((f, i))
    if not hits:
        return False, ['no player line hit from below by a rising ball after the last teleport (frame %d)' % start], []
    f, i = hits[0]
    return True, [], [{'line': i, 'angle': info[i][1], 'from': start, 'frame': f, 'pos': trace[f - 2]['pos'],
                       'vyIn': round(vy(f - 1), 2), 'vyOut': round(vy(f + 1), 2) if f < len(trace) else None, 'hits': len(hits)}]


def pred41(row):
    """srcId 41 'trampoline pair' (TASK-366): before the win a teleport turns a falling ball (entry vy > 0) into a rising
    one (exit vy < 0), and the ball then gets higher than it ever was before that teleport."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    runs = []
    for t in teleports(trace):
        f = t['frame']
        if f > win or not (t['before'][3] > 0 > t['after'][3]):
            continue
        # frame f itself ends after the teleport; its entry point 'before' is the last position before it
        before = min([e['pos'][1] for e in trace[:f - 1]] + [t['before'][1]])
        after = min(e['pos'][1] for e in trace[f - 1:win])
        runs.append({'from': t['from'], 'to': t['to'], 'frame': f, 'vyIn': t['before'][3], 'vyOut': t['after'][3],
                     'topBefore': before, 'topAfter': after, 'gain': round(before - after, 2)})
    if not runs:
        return False, ['no teleport before the win turns a falling ball into a rising one'], []
    good = [r for r in runs if r['gain'] > 0]
    if not good:
        best = max(runs, key=lambda r: r['gain'])
        return False, ['the ball never gets higher than before its teleport (best gain %.1f px)' % best['gain']], [best]
    return True, [], [good[0]]



# srcId 42: the level's flag base and ball start (js/levels.js), and how much farther than at the start the ball must get
P42 = {'flag': (210, 100), 'ball': (330, 180), 'extra': 500.0}


def pred42(row):
    """srcId 42 'the long way round' (TASK-368): up to the win the ball gets >= 500 px farther from the flag than it was
    at its start."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    start = math.dist(P42['ball'], P42['flag'])
    far, f = max((math.dist(e['pos'], P42['flag']), i) for i, e in enumerate(row['trace'][:row['win']], 1))
    runs = [{'startDist': round(start, 1), 'maxDist': round(far, 1), 'extra': round(far - start, 1), 'frame': f,
             'pos': row['trace'][f - 1]['pos']}]
    if far < start + P42['extra']:
        return False, ['the ball gets only %.1f px farther from the flag than its start (< %g)' % (far - start, P42['extra'])], runs
    return True, [], runs


# srcId 43: the wall that hosts portal A (js/levels.js level line 0): its x and the y of its top end
P43 = {'x': 600.0, 'top': 410.0}


def pred43(row):
    """srcId 43 'decoy portal' (TASK-370): no teleport at or before the win, and the ball's centre crosses the x of A's wall
    from left to right above the wall's top end."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    tps = [t for t in teleports(trace) if t['frame'] <= win]
    over = []
    for f in range(2, win + 1):
        (x0, y0), (x1, y1) = trace[f - 2]['pos'], trace[f - 1]['pos']
        if x0 <= P43['x'] < x1 and not trace[f - 1].get('tp'):
            y = y0 + (P43['x'] - x0) / (x1 - x0) * (y1 - y0)
            if y < P43['top']:
                over.append((f, round(y, 1)))
    reasons = []
    if tps:
        reasons.append('%d teleport(s) before the win (first in frame %d, %s -> %s): the pair is the decoy'
                       % (len(tps), tps[0]['frame'], tps[0]['from'], tps[0]['to']))
    if not over:
        reasons.append("the ball never crosses the portal wall (x %g) above its top (y %g)" % (P43['x'], P43['top']))
    runs = [{'nTeleports': len(tps), 'overFrame': over[0][0] if over else -1, 'overY': over[0][1] if over else None,
             'clearance': round(P43['top'] - over[0][1], 1) if over else None}]
    return not reasons, reasons, runs


# srcId 44: the far wall of the pit (js/levels.js level lines 2, 3): its x; the least downward speed into A (px/frame) with
# which B's stream can reach the window in that wall (sweep in artifacts/TASK-372/design.md); gravity in px/frame^2
P44 = {'farX': 1000.0, 'minSpeed': 22.0, 'g': 0.5}


def pred44(row):
    """srcId 44 'speed from height' (TASK-372): the last A -> B teleport before the win is entered with >= P44 minSpeed straight
    into A, and B's stream then crosses the pit to the far wall's x without touching a player line. A faces up and B right, so
    the downward speed into A is the stream's rightward speed, constant in flight: it is read from the first whole frame after
    the teleport (the teleport records round the per-cycle speed too coarsely)."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    into = [t for t in teleports(trace) if t['from'] == 'A' and t['frame'] <= win]
    if not into:
        return False, ['no teleport from A before the win'], []
    f = into[-1]['frame']
    v = trace[f]['pos'][0] - trace[f - 1]['pos'][0] if f < win else 0.0
    run = {'frame': f, 'speedIn': round(v, 2), 'dropPx': round(v * v / (2 * P44['g'])), 'crossFrame': -1, 'crossY': None}
    reasons = []
    if v < P44['minSpeed']:
        reasons.append('speed into A %.2f < %g px/frame: no long drop before A' % (v, P44['minSpeed']))
    for k in range(f + 1, win + 1):
        e, (x0, y0), (x1, y1) = trace[k - 1], trace[k - 2]['pos'], trace[k - 1]['pos']
        if x0 < P44['farX'] <= x1:
            run.update(crossFrame=k, crossY=round(y0 + (P44['farX'] - x0) / (x1 - x0) * (y1 - y0), 1))
            break
        if e.get('hit'):
            reasons.append("B's stream touches a player line over the pit (frame %d)" % k)
            break
    else:
        reasons.append("B's stream never crosses the pit")
    return not reasons, reasons, [run]


# srcId 45: the index of B's host line (the shaft's floor, js/levels.js): the stream starts on it, so it is not a 'next contact'
P45 = {'hostB': 1}


def pred45(row):
    """srcId 45 'redirect the geyser' (TASK-374): B shoots the ball up; the next contact after that teleport (the last one before
    the win) is a player line, hit while vy < 0, and the ball moves to the right after it."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, info = row['trace'], row['win'], row['lineInfo']
    tps = [t for t in teleports(trace) if t['frame'] <= win]
    if not tps:
        return False, ['no teleport before the win'], []
    if tps[-1]['from'] != 'A':
        return False, ['the last teleport before the win is not A -> B'], []
    start = tps[-1]['frame']

    def vel(f):  # px per frame in frame f (1-based); the frame of the teleport jumps, so the next frame's is used there
        f = max(f, start + 1)
        (x0, y0), (x1, y1) = trace[f - 2]['pos'], trace[f - 1]['pos']
        return [round(x1 - x0, 2), round(y1 - y0, 2)]

    for f in range(start + 1, win + 1):
        e = trace[f - 1]
        player = sorted(set(e.get('hit', [])) | {c[0] for c in e['contacts'] if c[1] == 'player'})
        level = sorted((set(e.get('hitL', [])) | {c[0] for c in e['contacts'] if c[1] == 'level'}) - {P45['hostB']})
        if level:
            return False, ['the stream touches level line %d first (frame %d), not a player line alone' % (level[0], f)], []
        if player:
            break
    else:
        return False, ['no contact with a player line after the teleport (frame %d)' % start], []
    vIn, vOut = vel(f - 1), vel(min(f + 1, len(trace)))
    reasons = []
    if vIn[1] >= 0:
        reasons.append('the ball is not rising when it hits the player line (frame %d)' % f)
    if vOut[0] <= 0:
        reasons.append('the player line does not turn the ball to the right (frame %d)' % f)
    return not reasons, reasons, [{'from': start, 'frame': f, 'line': player[0], 'angle': info[player[0]][1],
                                   'pos': trace[f - 2]['pos'], 'vIn': vIn, 'vOut': vOut}]


def pred46(row):
    """srcId 46 'backwards through the pair' (TASK-376): the win teleports at least once and only B -> A (A is the trap)."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    tps = [t for t in teleports(trace) if t['frame'] <= win]
    if not tps:
        return False, ['no teleport before the win'], []
    runs = [{'frame': t['frame'], 'from': t['from'], 'to': t['to'], 'yIn': trace[max(t['frame'] - 2, 0)]['pos'][1],
             'yOut': trace[t['frame'] - 1]['pos'][1]} for t in tps]
    wrong = [t['frame'] for t in tps if t['from'] != 'B']
    reasons = ['the ball went into A, the trap (frames %s)' % wrong[:5]] if wrong else []
    return not reasons, reasons, runs


# srcId 47: the flag's base, the flag's outline (js/flag.js flagCoords, flagRotate 0), the least distance of a counted crossing
# and the x of the deck's right end (js/levels.js level line 3)
P47 = {'flag': (600.0, 340.0), 'outline': [(-9, 0), (-9, -99), (0, -99), (50, -75), (0, -50), (0, 0)], 'away': 60.0, 'beyond': 900.0}


def flag_dist47(p):
    """Distance from p to the outline of srcId 47's flag."""
    pts = [(P47['flag'][0] + x, P47['flag'][1] + y) for x, y in P47['outline']]
    best = math.inf
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy))
    return best


def pred47(row):
    """srcId 47 'overshoot and come back' (TASK-378): >= 2 crossings of the flag's x at >= 60 px from the flag, one of them to the
    right after the last teleport, then beyond the deck's right end and back to the flag."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, fx = row['trace'][:row['win']], row['win'], P47['flag'][0]
    tps = [t['frame'] for t in teleports(row['trace']) if t['frame'] <= win]
    cross = []
    for f in range(2, win + 1):
        a, b = trace[f - 2]['pos'], trace[f - 1]['pos']
        if f in tps or (a[0] < fx) == (b[0] < fx):   # a teleport's jump is no crossing
            continue
        t = (fx - a[0]) / (b[0] - a[0])
        d = flag_dist47((fx, a[1] + t * (b[1] - a[1])))
        if d >= P47['away']:
            cross.append([f, 1 if b[0] > a[0] else -1, round(d, 1)])
    last = tps[-1] if tps else 0
    right = [c for c in cross if c[1] == 1 and c[0] > last]
    far = lambda c: max((trace[f - 1]['pos'][0], f) for f in range(c[0], win + 1))
    over = next((c for c in reversed(right) if far(c)[0] > P47['beyond']), right[-1] if right else None)
    maxX, maxF = far(over) if over else (-1, -1)
    runs = [{'crossings': cross[:12], 'overFrame': over[0] if over else -1, 'overDist': over[2] if over else -1,
             'maxX': maxX, 'maxFrame': maxF}]
    reasons = []
    if len(cross) < 2:
        reasons.append('the ball crosses the flag\'s x only %d times at >= %g px from the flag (< 2)' % (len(cross), P47['away']))
    if not over:
        reasons.append('no far crossing of the flag\'s x to the right after the last teleport')
    elif maxX <= P47['beyond']:
        reasons.append('after the overshoot the ball gets only to x %.1f (<= %g, the deck\'s end)' % (maxX, P47['beyond']))
    return not reasons, reasons, runs


# srcId 48: the top end of the wall in front of the flag's pit (js/levels.js level line 4)
P48 = {'x': 840.0, 'top': 230.0}


def pred48(row):
    """srcId 48 'ski jump' (TASK-380): the ball leaves a player line with vy < 0, lower than the wall's top, and its flight then
    passes above that top; the last crossing of the wall before the win counts."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, info = row['trace'], row['win'], row['lineInfo']
    tps = [t['frame'] for t in teleports(trace) if t['frame'] <= win]
    start = tps[-1] if tps else 0
    over = 0
    for f in range(2, win + 1):   # a teleport's jump is no crossing
        if f not in tps and trace[f - 2]['pos'][0] < P48['x'] <= trace[f - 1]['pos'][0]:
            over = f
    if not over:
        return False, ["the ball never crosses the wall's x to the right"], []
    (x0, y0), (x1, y1) = trace[over - 2]['pos'], trace[over - 1]['pos']
    overY = y0 + (P48['x'] - x0) / (x1 - x0) * (y1 - y0)
    player = lambda e: sorted(set(e.get('hit', [])) | {c[0] for c in e['contacts'] if c[1] == 'player'})
    level = lambda e: e.get('hitL') or any(c[1] == 'level' for c in e['contacts'])
    run = {'line': -1, 'overFrame': over, 'overY': round(overY, 1), 'clearance': round(P48['top'] - overY, 1)}
    reasons = []
    if overY >= P48['top']:
        reasons.append("the ball crosses the wall's x below its top (y %.1f >= %g)" % (overY, P48['top']))
    f = next((k for k in range(over - 1, start, -1) if player(trace[k - 1])), None)
    if f is None:
        return False, reasons + ['no player line touched between the last teleport (frame %d) and the wall' % start], [run]
    i, pos = player(trace[f - 1])[0], trace[f - 1]['pos']
    vOut = [round(trace[f]['pos'][k] - pos[k], 2) for k in (0, 1)]
    run.update(line=i, angle=info[i][1], takeOff=f, pos=pos, vOut=vOut,
               direct=not any(level(trace[k - 1]) for k in range(f + 1, over + 1)))
    if vOut[1] >= 0:
        reasons.append('the ball does not leave the player line upwards (frame %d, vy %.2f)' % (f, vOut[1]))
    if pos[1] <= P48['top']:
        reasons.append("the take-off (y %.1f) is not lower than the wall's top" % pos[1])
    return not reasons, reasons, [run]


# srcId 49: turns = lines at which the ball must turn round, player = how many of them must be player lines
P49 = {'turns': 3, 'player': 2}


def pred49(row):
    """srcId 49 'switchback' (TASK-382): the sign of vx turns round at contacts with >= 3 different lines, >= 2 of them the player's."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, info = row['trace'], row['win'], row['lineInfo']
    tps = {t['frame'] for t in teleports(trace) if t['frame'] <= win}
    # player lines first: where a player line crosses a level line the ball may touch both
    touched = lambda e: sorted(set(e.get('hit', [])) | set(e.get('hitL', [])) | {c[0] for c in e['contacts']}, key=lambda i: (-info[i][0], i))
    turns, seen, s = [], set(), 0
    for f in range(2, win + 1):
        if f in tps:
            s = 0   # the pair may turn the ball; that is no turn at a line
            continue
        vx = trace[f - 1]['pos'][0] - trace[f - 2]['pos'][0]
        if abs(vx) < 0.05:
            continue
        d = 1 if vx > 0 else -1
        if s and d != s:
            near = touched(trace[f - 1]) or touched(trace[f - 2])
            new = [i for i in near if i not in seen]
            if new:
                seen.add(new[0])
                turns.append([f, new[0], info[new[0]][0], trace[f - 1]['pos'][0], d])
        s = d
    nP = sum(t[2] for t in turns)
    run = {'turns': turns, 'lines': len(turns), 'playerLines': nP}
    reasons = []
    if len(turns) < P49['turns']:
        reasons.append('the ball turns round at %d different lines only (needs %d)' % (len(turns), P49['turns']))
    if nP < P49['player']:
        reasons.append('only %d of them are player lines (needs %d)' % (nP, P49['player']))
    return not reasons, reasons, [run]


# srcId 50: B's opening (centre, half width) and how far above it the ball still counts as over it (the ball starts 140 px above)
P50 = {'x': 590.0, 'y': 480.0, 'h': 28.0, 'above': 150.0}


def pred50(row):
    """srcId 50 'bridge over the trap' (TASK-384): over B's opening on a player line, without a teleport, then into A first."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    tps = [t for t in teleports(trace) if t['frame'] <= win]
    first = tps[0]['frame'] if tps else win + 1
    cross, side, touch = None, 0, None   # side = the half of the opening where this stay over it began, touch = first player contact
    for f in range(1, min(first, win + 1)):
        e = trace[f - 1]
        s, d = e['pos'][0] - P50['x'], P50['y'] - e['pos'][1]
        if abs(s) <= P50['h'] and 0 < d <= P50['above']:
            side = side or (1 if s > 0 else -1)
            on = e.get('hit', []) + [c[0] for c in e['contacts'] if c[1] == 'player']
            if on and touch is None:
                touch = [f, on[0], e['pos']]
            continue
        if side and touch and s * side < 0 and abs(s) > P50['h'] and d > 0:
            cross = {'line': touch[1], 'touchFrame': touch[0], 'pos': touch[2], 'overFrame': f, 'overPos': e['pos']}
            break
        side, touch = 0, None
    reasons = []
    if cross is None:
        reasons.append("the ball does not cross B's opening on a player line before the first teleport")
    if not tps or tps[0]['from'] != 'A':
        reasons.append('the first teleport is %s, not from A' % ('from ' + tps[0]['from'] if tps else 'missing'))
    run = {'cross': cross, 'firstTeleport': [tps[0]['frame'], tps[0]['from']] if tps else None}
    # reported, not required: the first player line touched after the last A -> B teleport while the ball is rising (the bridge's underside)
    last = [t['frame'] for t in tps if t['from'] == 'A'][-1:]
    for f in range(last[0] + 1 if last else win + 1, win + 1):
        e = trace[f - 1]
        on = e.get('hit', []) + [c[0] for c in e['contacts'] if c[1] == 'player']
        if on:
            run['under'] = [f, on[0], e['pos']]
            break
    return not reasons, reasons, [run]


# srcId 51: the ball's start y (js/levels.js) and how far above it a teleport must put the ball out
P51 = {'startY': 470.0, 'lift': 100.0}


def pred51(row):
    """srcId 51 'portal elevator' (TASK-386): a teleport lifts the ball: it comes out >= 100 px above its start y, and before that
    teleport the ball was never that high."""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win, limit = row['trace'], row['win'], P51['startY'] - P51['lift']
    tps = [t for t in teleports(trace) if t['frame'] <= win]
    if not tps:
        return False, ['no teleport before the win'], []
    runs = []
    for t in tps:
        f = t['frame']
        # frame f itself ends after the teleport; its entry point 'before' is the last position before it
        before = min([P51['startY'], t['before'][1]] + [e['pos'][1] for e in trace[:f - 1]])
        runs.append({'from': t['from'], 'to': t['to'], 'frame': f, 'yIn': t['before'][1], 'yOut': t['after'][1], 'topBefore': before,
                     'topAfter': min(e['pos'][1] for e in trace[f - 1:win])})
    good = [r for r in runs if r['yOut'] <= limit < r['topBefore']]
    if not good:
        return False, ['no teleport lifts the ball from below to above y %g (%g px over its start)' % (limit, P51['lift'])], runs[:1]
    return True, [], [good[0]]


# srcId 52: portal A (js/levels.js; h must stay <= maxH), the roof over it (y) and the frames before the teleport that count
P52 = {'h': 18, 'maxH': 20, 'roofY': 624.0, 'window': 60, 'gap': 2}


def wall_side(line, pos):
    """'L' or 'R': the side of the ball on which the line's nearest point lies."""
    x0, y0, x1, y1 = line
    dx, dy = x1 - x0, y1 - y0
    t = max(0.0, min(1.0, ((pos[0] - x0) * dx + (pos[1] - y0) * dy) / float(dx * dx + dy * dy or 1)))
    return 'L' if x0 + t * dx < pos[0] else 'R'


def pred52(row):
    """srcId 52 'tiny portal funnel' (TASK-388): within 60 frames before a teleport through the tiny portal A the ball bounces off two
    different player lines in turn, under the roof, one on the ball's right and one on its left: the two walls of a funnel.
    (TASK-389: the side is the wall's, seen from the ball; comparing the ball's x with A's centre missed left walls that lean over A.)"""
    if row['win'] <= 0:
        return False, ['not won (end %s)' % row['end']], []
    trace, win = row['trace'], row['win']
    first = sum(not i[0] for i in row['lineInfo'])   # index of the first player line
    tps = [t for t in teleports(trace) if t['frame'] <= win]
    entries = [t for t in tps if t['from'] == 'A']
    if not entries:
        return False, ['no teleport through A before the win'], []
    runs = []
    for t in entries:
        f = t['frame']
        # bounces since the previous teleport, at most 60 frames before this one, below the roof over A
        start = max([f - P52['window']] + [q['frame'] + 1 for q in tps if q['frame'] < f])
        seq = [r for r in hit_runs(trace[:f], P52['gap']) if r['f0'] >= start and r['y0'] > P52['roofY']]
        side = lambda r: wall_side(row['c'][r['line'] - first], trace[r['f0'] - 1]['pos'])
        # in the teleport's own frame the position is already B's: those bounces have no side
        seq = [r for r in seq if r['f0'] < f]
        pairs = sum(a['line'] != b['line'] and side(a) != side(b) for a, b in zip(seq, seq[1:]))
        runs.append({'aFrame': f, 'kind': t['kind'], 'h': P52['h'], 'funnelPairs': pairs,
                     'seq': [[r['line'], r['f0'], r['f1'], side(r)] + trace[r['f0'] - 1]['pos'] for r in seq]})
    good = [r for r in runs if r['funnelPairs'] >= 1 and r['h'] <= P52['maxH']]
    if not good:
        return False, ['no two bounces in turn off two player lines, one on each side of the ball, within %d frames before a teleport through A'
                       % P52['window']], runs[:1]
    return True, [], [good[0]]


PREDICATES = {24: pred24, 33: pred33, 34: pred34, 35: pred35, 36: pred36, 37: pred37, 38: pred38, 39: pred39, 40: pred40, 41: pred41, 42: pred42, 43: pred43, 44: pred44, 45: pred45, 46: pred46, 47: pred47, 48: pred48, 49: pred49, 50: pred50, 51: pred51, 52: pred52}  # TASK-300: pred32 removed (TASK-299)


def check(rows, src):
    out = []
    pred = PREDICATES.get(src)
    for row in rows:
        if not row.get('valid'):
            out.append({'c': row['c'], 'valid': 0, 'win': False, 'frame': -1, 'proper': False, 'reasons': ['invalid placement']})
            continue
        if pred is None:
            ok, reasons, runs = False, ['no route predicate for srcId %d' % src], []
        else:
            ok, reasons, runs = pred(row)
        out.append({'level': src, 'lines': row['lines'], 'win': row['win'] > 0, 'frame': row['win'], 'end': row['end'],
                    'proper': bool(ok and row['win'] > 0), 'reasons': reasons,
                    'teleports': [{k: t[k] for k in ('frame', 'from', 'to', 's', 'exitS', 'kind')} for t in teleports(row['trace'])],
                    'runs': runs})
    return out


def screenshot(pg, idx, row, path):
    if os.path.exists(path):
        raise SystemExit('refusing to overwrite %s (save as -v2, -v3 ...)' % path)
    pts, tps = [], []
    for e in row['trace']:
        for t in e.get('tp', []):
            tps.append(t['before'][:2] + t['after'][:2])
            pts.append(None)
        pts.append(e['pos'])
    pg.evaluate(SHOT_JS, [idx, row['c'], pts, tps])
    pg.screenshot(path=path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--level', type=int, required=True, help='srcId (1-based definition number)')
    ap.add_argument('--lines', help="x1,y1,x2,y2[;x1,y1,x2,y2 ...]")
    ap.add_argument('--lines-file', help='json list / jsonl rows with "lines" or "c" (batch mode)')
    ap.add_argument('--max-frames', type=int, default=2000)
    ap.add_argument('--still', type=int, default=60)
    ap.add_argument('--out', help='write the result JSON (batch: jsonl)')
    ap.add_argument('--trace', help='write the full per-frame trace (single --lines only)')
    ap.add_argument('--screenshot', help='PNG of the level with the ball path (single --lines only; never overwrites)')
    ns = ap.parse_args()
    if not ns.lines and not ns.lines_file:
        ap.error('--lines or --lines-file required')
    if ns.lines:
        cands = [parse_solution(ns.lines)]
    else:
        from level_search import load_around
        cands = load_around(ns.lines_file)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b, pg, errors, idx = open_page(pw, {'level': ns.level - 1, 'level_json': None})
        rows = []
        for i in range(0, len(cands), 10):
            rows += pg.evaluate(TRACE_JS, [idx, cands[i:i + 10], ns.max_frames, ns.still, CONTACT_TOL])
        if ns.screenshot and rows[0].get('valid'):
            screenshot(pg, idx, rows[0], ns.screenshot)
        ga_close.close_browser(b)
    if errors:
        raise SystemExit('page errors: %s' % errors[:3])
    res = check(rows, ns.level)
    if ns.trace and rows:
        with open(ns.trace, 'w') as f:
            json.dump(rows[0], f, separators=(',', ':'))
    if ns.lines:
        txt = json.dumps(res[0], separators=(',', ':'))
    else:
        txt = '\n'.join(json.dumps(r, separators=(',', ':')) for r in res)
    if ns.out:
        with open(ns.out, 'w') as f:
            f.write(txt + '\n')
    print(txt)
    return 0


if __name__ == '__main__':
    sys.exit(main())
