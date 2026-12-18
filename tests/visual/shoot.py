#!/usr/bin/env python3
"""Visual test harness for Ball physics.

Opens index.html via file:// in a Chromium viewport (default 1280x800, see
--viewport) and runs named scenarios. Each scenario starts from a fresh page load.
Scenario coordinates are logical game coordinates (GAME_W x GAME_H = 1280x800);
click()/move() convert them to client coordinates through the page's own
logicalToClient() (full-window canvas, VIEW offset), so every scenario runs unchanged at any
viewport (identity at 1280x800).

Usage:
  python3 tests/visual/shoot.py --task TASK-NNN [--scenarios a,b,...] [--eval JS] [--viewport WxH] [--dpr N]
  python3 tests/visual/shoot.py [--task TASK-NNN] a b ...   (TASK-346: positional scenarios; --task defaults to the
      first pending / to-verify task in artifacts/tasks.json)

Writes artifacts/TASK-NNN/<scenario>.png and artifacts/TASK-NNN/run.json.
--eval JS is evaluated after the scenario actions (before the state snapshot
and the screenshot); its JSON-serialisable result is stored under "eval".
Exit code is non-zero if any scenario throws or logs a console error.
"""
import argparse
import contextlib
import json
import math
import os
import re
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'platform'))
import ga_close  # noqa: E402  TASK-284: close pages / the browser without cutting relay uploads
URL = 'file://' + os.path.join(ROOT, 'index.html')
VIEWPORT = {'width': 1280, 'height': 800}

STATE_JS = """() => ({thisLevel, physics, drawMenu, levelCompletedWindow, linesK,
    nLines: lines.length, ball: [ball.posX, ball.posY]})"""

# Candidate segments for the 'placed' scenario; the first is the ticket's
# default, the rest are fallbacks if the game rejects a placement.
SEGMENTS = [
    ((430, 432), (650, 488)),
    ((500, 600), (750, 650)),
    ((600, 200), (850, 260)),
    ((150, 650), (400, 700)),
]


def frames(page, n=2):
    page.evaluate("n => new Promise(r => { const f = k => k <= 0 ? r() : requestAnimationFrame(() => f(k - 1)); f(n) })", n)


# TASK-335: the page's own logicalToClient (js/newline.js) maps through the full-window canvas and VIEW
TO_CLIENT_JS = """([x, y]) => logicalToClient(x, y).map(Math.round)"""


def to_client(page, x, y):
    """Logical game coordinates -> client (CSS) coordinates of the scaled canvas, rounded to whole
    pixels (MouseEvent.clientX/Y are integers; rounding keeps the error <= 0.5 client px)."""
    return page.evaluate(TO_CLIENT_JS, [x, y])


def click(page, x, y):
    cx, cy = to_client(page, x, y)
    page.mouse.click(cx, cy)
    frames(page)


def move(page, x, y):
    cx, cy = to_client(page, x, y)
    page.mouse.move(cx, cy)


def sc_start(page, info):
    frames(page)


def sc_level3(page, info):
    # level 3 by source id (TASK-177: play order != definition order; levelBySrc maps srcId -> index)
    page.evaluate("() => { thisLevel = levelBySrc(3); levelChoosed(thisLevel) }")
    info['srcId'] = page.evaluate("levels[thisLevel].srcId")
    frames(page)


def sc_drawing(page, info):
    sc_level3(page, info)
    (x1, y1), (x2, y2) = SEGMENTS[0]
    click(page, x1, y1)
    move(page, x2, y2)
    frames(page)
    info['segment'] = [x1, y1, x2, y2]


def sc_placed(page, info):
    sc_level3(page, info)
    before = page.evaluate("lines.length")
    for (x1, y1), (x2, y2) in SEGMENTS:
        click(page, x1, y1)
        move(page, x2, y2)
        frames(page)
        click(page, x2, y2)
        if page.evaluate("lines.length") == before + 1 and not page.evaluate("!!line"):
            info['segment'] = [x1, y1, x2, y2]
            return
        info.setdefault('rejected', []).append([x1, y1, x2, y2])
        # Reset the level so the next attempt starts clean.
        page.evaluate("() => { line = false; levelChoosed(thisLevel) }")
        frames(page)
    raise RuntimeError('no segment could be placed')


def sc_running(page, info):
    sc_placed(page, info)
    x, y = page.evaluate("[menuIconRect[0][0] - 73 + 31, menuIconRect[0][1] + 31]")
    click(page, x, y)
    page.wait_for_timeout(1000)


def sc_menu(page, info):
    frames(page)
    x, y = page.evaluate("[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]")
    click(page, x, y)


def open_menu(page):
    x, y = page.evaluate("[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]")
    click(page, x, y)


# TASK-255: centre of a pause menu / completion window button, from menuLayout(kind) (js/menu.js), the layout the
# drawing and the click handler (menuButtonAt) both use. Throws in the page if that button is not in the layout.
def menu_btn_js(kind, bid):
    return ("(() => { const b = menuLayout(%s).buttons.find(b => b.id == %s); if (!b) throw new Error('no menu button %s:%s');"
            " return [b.rect[0] + b.rect[2] / 2, b.rect[1] + b.rect[3] / 2] })()" % (json.dumps(kind), json.dumps(bid), kind, bid))


# TASK-181: the pause menu's 'Levels' button opens the route map;
# a level is picked by clicking the centre of its slot hit box (routeLevelPoint -> routeSlotBox, js/routemap.js).
LEVELS_BUTTON_JS = menu_btn_js('pause', 'Levels')
PAUSE_RESTART_JS = menu_btn_js('pause', 'restart')
PAUSE_RESUME_JS = menu_btn_js('pause', 'resume')
EDITOR_BUTTON_JS = menu_btn_js('pause', 'editor')
WIN_NEXT_JS = menu_btn_js('win', 'next level')
WIN_RESTART_JS = menu_btn_js('win', 'restart')
WIN_EDITOR_JS = menu_btn_js('win', 'editor')
WIN_LEVELS_JS = menu_btn_js('win', 'Levels')
LEVEL_POINT_JS = "i => routeLevelPoint(levels, i)"
# TASK-258: centre of the route map's 'editor' button (routeEditorButton, js/routemap.js)
MAP_EDITOR_BTN_JS = "(() => { const b = routeEditorButton(levels); return [b.x + b.w / 2, b.y + b.h / 2] })()"


def open_map(page):
    # pause menu (HUD menu icon) -> 'Levels' button, real clicks
    open_menu(page)
    click(page, *page.evaluate(LEVELS_BUTTON_JS))
    if not page.evaluate("drawMap"):
        raise RuntimeError('Levels button did not open the route map')


def pick_level(page, i):
    # menu -> 'Levels' -> the level's slot on the map (real clicks); returns the clicked point. TASK-182: the first
    # click selects the level (preview card), the second click on the selected level starts it.
    open_map(page)
    pt = page.evaluate(LEVEL_POINT_JS, i)
    if pt is None:
        raise RuntimeError('level index %s has no slot on the route map' % i)
    click(page, *pt)
    if page.evaluate("mapSel") != i or not page.evaluate("drawMap"):
        raise RuntimeError('first click on level %s did not select it on the map' % i)
    click(page, *pt)
    return pt


def sc_menu_restart(page, info):
    # Place a line on level3 first so the restart has something to reset.
    sc_placed(page, info)
    open_menu(page)
    info['before'] = page.evaluate("({thisLevel, linesK, drawMenu, nLines: lines.length})")
    # Centre of the 'restart' button rect, from menuLayout('pause') (the click handler's rects).
    x, y = page.evaluate(PAUSE_RESTART_JS)
    info['click'] = [x, y]
    click(page, x, y)


def sc_menu_level(page, info):
    frames(page)
    # Every level is open from the start (js/levels.js). TASK-181: menu -> 'Levels' -> route map -> level 2's slot
    # (i = 1, centre of its routeSlotBox hit box).
    open_map(page)
    info['before'] = page.evaluate("({thisLevel, drawMenu, drawMap})")
    x, y = page.evaluate(LEVEL_POINT_JS, 1)
    info['click'] = [x, y]
    click(page, x, y)  # TASK-182: the first click selects level 2 (preview card), the second click starts it
    info['selected'] = page.evaluate("({thisLevel, drawMap, mapSel, card: window.mapCard && window.mapCard.i})")
    if info['selected'] != {'thisLevel': 0, 'drawMap': True, 'mapSel': 1, 'card': 1}:
        raise RuntimeError('menu_level: first click did not select level 2: %s' % info['selected'])
    click(page, x, y)
    info['after'] = page.evaluate("({thisLevel, drawMenu, drawMap, levelCompletedWindow})")
    if info['after'] != {'thisLevel': 1, 'drawMenu': False, 'drawMap': False, 'levelCompletedWindow': False}:
        raise RuntimeError('menu_level: level 2 not started from the map: %s' % info['after'])


def sc_complete(page, info):
    frames(page)
    page.evaluate("() => { levelCompletedWindow = true }")
    frames(page)


def sc_complete_next(page, info):
    # Level index 0 with the level-complete window open, then click the centre of the
    # 'next level' rect, from menuLayout('win') (the click handler's rects).
    sc_complete(page, info)
    info['before'] = page.evaluate("({thisLevel, levelCompletedWindow})")
    x, y = page.evaluate(WIN_NEXT_JS)
    info['click'] = [x, y]
    click(page, x, y)


def sc_complete_last(page, info):
    # Last level: the window shows 'Thanks for playing!' instead of the next-level button.
    frames(page)
    page.evaluate("() => { thisLevel = levels.length - 1; levelChoosed(thisLevel); levelCompletedWindow = true }")
    frames(page)


NEXT_ORDER = [1, 3, 18, 21, 15, 12, 19, 17, 22, 31, 13, 16, 20, 23, 24, 26, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 2, 4, 5, 6, 9, 10]  # TASK-299 LEVEL_ORDER (TASK-308: no srcId 7; TASK-350: + srcId 33 after 26; TASK-352: + srcId 34 after 33; TASK-354: + srcId 35 after 34; TASK-356: + srcId 36 after 35; TASK-358: + srcId 37 after 36; TASK-360: + srcId 38 after 37; TASK-362: + srcId 39 after 38; TASK-364: + srcId 40 after 39; TASK-366: + srcId 41 after 40; TASK-368: + srcId 42 after 41; TASK-370: + srcId 43 after 42; TASK-372: + srcId 44 after 43; TASK-374: + srcId 45 after 44; TASK-376: + srcId 46 after 45; TASK-378: + srcId 47 after 46; TASK-380: + srcId 48 after 47; TASK-382: + srcId 49 after 48; TASK-384: + srcId 50 after 49; TASK-386: + srcId 51 after 50; TASK-388: + srcId 52 after 51)


def sc_next_level_order(page, info):
    # TASK-299 play order (explicit LEVEL_ORDER, js/levels.js): from the first level (open at boot), win every level and
    # click 'next level'; the walk must visit NEXT_ORDER exactly, and the last level's win window shows 'Thanks for
    # playing!' instead of the 'next level' button. Each win is real game physics: the ball is put on the flag's pennant
    # edge and physics is turned on, so gameMechanics' flagCollision opens the level-complete window; each 'next level'
    # is a real click on its menuLayout('win') rect (the click handler's rects). Writes next.json (PROGRESS_FILES).
    frames(page)
    walk = []
    n = page.evaluate("levels.length")
    for step in range(n):
        st = page.evaluate("({thisLevel, srcId: levels[thisLevel].srcId, levelCompletedWindow, drawMenu, drawMap})")
        page.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; physics = true }")
        page.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
        frames(page, 3)
        win = page.evaluate("""() => { const m = menuLayout('win'); return {won: levelCompletedWindow, unlock: levels[thisLevel].unlock,
            buttons: m.buttons.map(b => b.id), labels: m.labels.map(l => l.text)} }""")
        rec = {'step': step, 'thisLevel': st['thisLevel'], 'srcId': st['srcId'], 'won': win['won'], 'unlock': win['unlock'],
               'buttons': win['buttons'], 'labels': win['labels']}
        walk.append(rec)
        if 'next level' not in win['buttons']:
            break
        click(page, *page.evaluate(WIN_NEXT_JS))
        frames(page)
        if page.evaluate("levelCompletedWindow"):
            raise RuntimeError("'next level' did not close the win window at step %d: %s" % (step, rec))
    order = page.evaluate("levels.map(l => l.srcId)")
    last = walk[-1]
    data = {'expected': NEXT_ORDER, 'levelsOrder': order, 'nLevels': n, 'walkSrcIds': [w['srcId'] for w in walk],
            'walk': walk, 'lastSrcId': last['srcId'], 'lastLabels': last['labels'], 'lastButtons': last['buttons']}
    data['walkEqualsOrder'] = data['walkSrcIds'] == NEXT_ORDER and order == NEXT_ORDER
    data['thisLevelSequential'] = [w['thisLevel'] for w in walk] == list(range(len(walk)))
    data['allWon'] = all(w['won'] and w['unlock'] == 2 for w in walk)
    data['lastThanks'] = bool('Thanks for playing!' in last['labels'] and 'next level' not in last['buttons']
                              and last['srcId'] == 10)
    data['nextOnAllButLast'] = all('next level' in w['buttons'] and 'Thanks for playing!' not in w['labels'] for w in walk[:-1])
    data['pass'] = bool(data['walkEqualsOrder'] and data['thisLevelSequential'] and data['allWon'] and data['lastThanks']
                        and data['nextOnAllButLast'] and n == len(NEXT_ORDER))
    info['after'] = {k: data[k] for k in ('walkSrcIds', 'lastLabels', 'pass')}
    progress_out(info, 'next_level_order', data)
    if not data['pass']:
        raise RuntimeError('next level order wrong: %s' % info['after'])


# TASK-178 saved progress. Each scenario also writes its own compact JSON (PROGRESS_FILES) into the task dir.
PROGRESS_FILES = {'progress_reload': 'progress_reload.json', 'progress_storage_blocked': 'progress_blocked.json',
                  'progress_garbage': 'progress_garbage.json', 'removed_levels_saved': 'saved.json',
                  'next_level_order': 'next.json'}
# TASK-184: 'stored' is read through the platform facade (PLATFORM.storage.getMany); 'raw' is the backend's
# localStorage value ('THROWS' when blocked; the local backend then keeps the value in memory).
PROGRESS_STATE_JS = """async () => { let raw = null; try { raw = localStorage.getItem(PROGRESS_STORE) } catch (e) { raw = 'THROWS' }
    const stored = (await PLATFORM.storage.getMany([PROGRESS_STORE]))[PROGRESS_STORE]
    return {solved: progressSolved(), stored, raw, platformId: PLATFORM.getPlatformId(), bootComplete,
        nLevels: levels.length, thisLevel, physics, drawMenu, levelCompletedWindow} }"""
# Boot (index.html) finishes asynchronously: platform init + storage reads, then the first frame
BOOT_JS = "typeof bootComplete !== 'undefined' && bootComplete"
# Every level slot (TASK-181 route map): mapClick (the click handler's map path) at its hit box centre must start it
# (TASK-182: the first click selects the level and shows its card, the second click on it starts it).
CLICKABLE_JS = """() => { const out = []; for (let i = 0; i < levels.length; ++i) {
        mapOpen(); const p = routeLevelPoint(levels, i); if (p) { mapClick(p); mapClick(p) }
        out.push({i, srcId: levels[i].srcId, clickable: !!p && thisLevel === i && !drawMap}) }
    thisLevel = 0; levelChoosed(0); return out }"""
# Overrides localStorage get/set to throw (installed before any page script runs).
# Counts game-loop frames (gameLoop re-schedules itself by name, so the wrapper sees every frame).
LOOP_COUNTER_JS = """() => { if (window.__loopFrames === undefined) { window.__loopFrames = 0; const g = gameLoop;
    gameLoop = function() { ++window.__loopFrames; return g.apply(this, arguments) } } return window.__loopFrames }"""
STORAGE_THROW_JS = """(() => { const f = () => { throw new DOMException('blocked by test', 'SecurityError') };
    Storage.prototype.getItem = f; Storage.prototype.setItem = f })()"""


def progress_out(info, name, data):
    info['progress'] = data
    with open(os.path.join(OUT_DIR, PROGRESS_FILES[name]), 'w') as f:
        json.dump(data, f, separators=(',', ':'))


# TASK-213: the win shortcuts put the ball centre on the pennant edge flag[2]-flag[3] (flagCollision is then true at
# once). They used to put it on the flag origin, which sits on the floor line: the contact push-out (TASK-199) moves
# such a ball out of the floor, away from the pole, and it fell off the map instead of winning.
def win_level_src(page, src):
    # Menu -> 'Levels' -> map slot (real clicks); real win through gameMechanics' flagCollision (ball on the flag).
    i = page.evaluate("n => levelBySrc(n)", src)
    pick_level(page, i)
    st = page.evaluate("({thisLevel, srcId: levels[thisLevel].srcId, drawMenu})")
    if st != {'thisLevel': i, 'srcId': src, 'drawMenu': False}:
        raise RuntimeError('level %s not loaded: %s' % (src, st))
    page.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; physics = true }")
    page.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
    frames(page, 5)
    return page.evaluate("i => ({levelCompletedWindow, thisLevel, srcId: levels[i].srcId, unlock: levels[i].unlock})", i)


def sc_progress_reload(page, info):
    frames(page)
    before = page.evaluate(PROGRESS_STATE_JS)
    won = win_level_src(page, 1)
    afterWin = page.evaluate(PROGRESS_STATE_JS)
    page.reload()  # same page / browser context: localStorage is kept
    page.wait_for_load_state('load')
    page.wait_for_function(BOOT_JS)
    frames(page, 3)
    restored = page.evaluate(PROGRESS_STATE_JS)
    restored['completedSrcIds'] = page.evaluate("levels.filter(l => l.unlock == 2).map(l => l.srcId)")
    clickable = page.evaluate(CLICKABLE_JS)
    open_map(page)  # screenshot: route map with level 1 completed (coral) after the reload
    allClickable = all(c['clickable'] for c in clickable)
    data = {'before': before, 'won': won, 'afterWin': afterWin, 'restored': restored,
            'restoredSolved': restored['solved'], 'contains1': 1 in restored['solved'],
            'clickableCount': sum(c['clickable'] for c in clickable), 'nLevels': len(clickable),
            'allClickable': allClickable, 'clickable': clickable}
    data['pass'] = bool(before['solved'] == [] and won['levelCompletedWindow'] and won['unlock'] == 2
                        and data['contains1'] and allClickable)
    progress_out(info, 'progress_reload', data)
    if not data['pass']:
        raise RuntimeError('progress_reload failed: %s' % {k: data[k] for k in ('restoredSolved', 'allClickable')})


def sc_progress_storage_blocked(page, info):
    # the init script is installed by run_scenario (PAGE_INIT) before page.goto
    frames(page)
    probe = page.evaluate("() => { try { localStorage.getItem('x'); return 'no throw' } catch (e) { return 'throws: ' + e.name } }")
    before = page.evaluate(PROGRESS_STATE_JS)
    won = win_level_src(page, 1)
    after = page.evaluate(PROGRESS_STATE_JS)
    # still running: the game loop keeps drawing frames after the win
    page.evaluate(LOOP_COUNTER_JS)
    frames(page, 10)
    f1 = page.evaluate("window.__loopFrames")
    f0 = 0
    data = {'storageProbe': probe, 'before': before, 'won': won, 'after': after,
            'frameCount': [f0, f1], 'gameRunning': f1 > f0}
    progress_out(info, 'progress_storage_blocked', data)  # consoleErrors added by run_scenario


def sc_progress_garbage(page, info):
    frames(page)
    st = page.evaluate(PROGRESS_STATE_JS)
    page.evaluate(LOOP_COUNTER_JS)
    frames(page, 10)
    f1 = page.evaluate("window.__loopFrames")
    f0 = 0
    data = {'storedRaw': st['stored'], 'state': st, 'solvedCount': len(st['solved']),
            'completedCount': page.evaluate("levels.filter(l => l.unlock == 2).length"),
            'frameCount': [f0, f1], 'gameRunning': f1 > f0}
    progress_out(info, 'progress_garbage', data)


# TASK-247: srcId 8, 11, 14, 27 and 29 were removed; TASK-299: srcId 25, 28, 30 and 32 too; TASK-308: srcId 7. Saved data naming them
# (bp.progress.v1 solved ids, bp.lines.v1 and bp.stats.v1 entries) must load without errors, count as nothing and stay
# stored as it was.
REMOVED_SRC = [8, 11, 14, 27, 29, 25, 28, 30, 32, 7]
_LINE_SAVE = lambda: {'draft': [[100, 100, 300, 300]], 'passed': [[100, 100, 300, 300]], 'sha': '00000000'}
_STAT_SAVE = lambda: {'attempts': 4, 'wins': 1, 'restarts': 2, 'offmap': 0, 'abandons': 0, 'seconds': 50}
REMOVED_SAVED = {
    'bp.progress.v1': json.dumps({'solved': [1, 7, 8, 11, 12, 25, 28, 30, 32]}, separators=(',', ':')),
    'bp.lines.v1': json.dumps({'11': {'draft': [[100, 100, 300, 300]], 'passed': [[100, 100, 300, 300]], 'sha': '00000000'},
                               '27': {'draft': [[200, 200, 400, 200]], 'passed': None, 'sha': '00000000'},
                               '25': _LINE_SAVE(), '28': _LINE_SAVE(), '30': _LINE_SAVE(), '32': _LINE_SAVE(),
                               '7': _LINE_SAVE()},
                              separators=(',', ':')),
    'bp.stats.v1': json.dumps({'11': {'attempts': 4, 'wins': 1, 'restarts': 2, 'offmap': 0, 'abandons': 0, 'seconds': 50},
                               '27': {'attempts': 2, 'wins': 0, 'restarts': 1, 'offmap': 1, 'abandons': 1, 'seconds': 20},
                               '25': _STAT_SAVE(), '28': _STAT_SAVE(), '30': _STAT_SAVE(), '32': _STAT_SAVE(),
                               '7': _STAT_SAVE()},
                              separators=(',', ':')),
}
REMOVED_KEPT_IDS = ('11', '27', '25', '28', '30', '32', '7')
REMOVED_SAVED_INIT = '(() => { const v = %s; for (const k in v) localStorage.setItem(k, v[k]) })()' % json.dumps(REMOVED_SAVED)


def sc_removed_levels_saved(page, info):
    frames(page)
    boot = page.evaluate("""removed => ({nLevels: levels.length, srcIds: levels.map(l => l.srcId), thisLevel,
        levelBySrc: Object.fromEntries(removed.map(n => [n, levelBySrc(n)])), solved: progressSolved(),
        completedSrcIds: levels.filter(l => l.unlock == 2).map(l => l.srcId),
        restoredLines: levels.map((l, i) => ({srcId: l.srcId, n: linesSaved(i).length})).filter(r => r.n),
        statsKeys: Object.keys(TELEMETRY.stats()).sort()})""", REMOVED_SRC)
    open_map(page)  # real clicks: HUD menu icon -> 'Levels'
    frames(page, 4)
    st = page.evaluate(MAP_STATE_JS)
    m = {k: st[k] for k in ('drawMap', 'nLevels', 'solvedNumbers', 'solvedSrcIds', 'next', 'expectedNext', 'flags', 'lamps',
                            'platforms')}
    m['nextSrcId'] = page.evaluate("n => levels[n - 1].srcId", st['next'])
    m['ballSlot'] = page.evaluate("window.mapState.ball && window.mapState.ball.slot")
    m['nextSlot'] = page.evaluate("n => { const a = routeAssign(levels); return Object.keys(a).find(k => a[k] === n - 1) || null }",
                                  st['next'])
    stored = page.evaluate("keys => Object.fromEntries(keys.map(k => [k, localStorage.getItem(k)]))", list(REMOVED_SAVED))
    first_unsolved = next((i for i, n in enumerate(boot['srcIds']) if n not in boot['solved']), None)
    # progress and lines are not written at all; stats gets the game's own counters for the level open at boot (srcId 1),
    # the removed levels' entries must stay as stored
    inj = {k: json.loads(v) for k, v in REMOVED_SAVED.items()}
    now = {k: json.loads(v) if v else None for k, v in stored.items()}
    kept = {k: {i: now[k] is not None and now[k].get(i) == inj[k][i] for i in REMOVED_KEPT_IDS} for k in ('bp.lines.v1', 'bp.stats.v1')}
    data = {'injected': REMOVED_SAVED, 'boot': boot, 'map': m, 'stored': stored,
            'progressUnchanged': stored['bp.progress.v1'] == REMOVED_SAVED['bp.progress.v1'],
            'linesUnchanged': stored['bp.lines.v1'] == REMOVED_SAVED['bp.lines.v1'], 'removedEntriesKept': kept,
            'storedUnchanged': bool(stored['bp.progress.v1'] == REMOVED_SAVED['bp.progress.v1']
                                    and stored['bp.lines.v1'] == REMOVED_SAVED['bp.lines.v1']
                                    and all(all(v.values()) for v in kept.values())),
            'firstUnsolvedSrcId': boot['srcIds'][first_unsolved],
            'removedCountedSolved': sorted(set(REMOVED_SRC) & (set(boot['solved']) | set(boot['completedSrcIds'])
                                                               | set(m['solvedSrcIds'])))}
    n = page.evaluate('LEVEL_ORDER.length')  # level count follows LEVEL_ORDER (js/levels.js), not a literal
    data['nLevelOrder'] = n
    data['pass'] = bool(boot['nLevels'] == n and not data['removedCountedSolved'] and not set(REMOVED_SRC) & set(boot['srcIds'])
                        and all(v == -1 for v in boot['levelBySrc'].values())
                        and boot['solved'] == [1, 12] and boot['completedSrcIds'] == [1, 12] and m['solvedSrcIds'] == [1, 12]
                        and not boot['restoredLines'] and m['drawMap'] and m['next'] == first_unsolved + 1
                        and m['next'] == m['expectedNext'] and m['nextSrcId'] == data['firstUnsolvedSrcId']
                        and m['lamps'] == 1 and m['ballSlot'] == m['nextSlot'] and m['platforms'] == n
                        and data['storedUnchanged'])
    progress_out(info, 'removed_levels_saved', data)


def sc_resized(page, info):
    # Start screen, then grow the window; fitCanvas() re-fits the full-window canvas and VIEW.
    frames(page)
    page.set_viewport_size({'width': 1600, 'height': 1000})
    frames(page, 3)
    info['viewport'] = [1600, 1000]
    # TASK-335: the canvas covers the window; the field rect is read through the page's logicalToClient
    info['canvasRect'] = page.evaluate(
        "() => { const a = logicalToClient(0, 0), b = logicalToClient(GAME_W, GAME_H); return [a[0], a[1], b[0] - a[0], b[1] - a[1]] }")


def sc_editor(page, info):
    # Pause menu -> 'editor' button -> toolbar 'exit', all real clicks.
    frames(page)
    open_menu(page)
    x, y = page.evaluate(EDITOR_BUTTON_JS)
    click(page, x, y)
    info['opened'] = page.evaluate("({editorMode, drawMenu})")
    if info['opened']['editorMode'] is not True:
        raise RuntimeError('editor button did not open the editor: %s' % info['opened'])
    x, y = page.evaluate("(() => { const b = EDITOR_BUTTONS.find(b => b.id == 'exit'); return [b.x + b.w / 2, b.y + b.h / 2] })()")
    click(page, x, y)
    info['exited'] = page.evaluate("({editorMode, drawMenu})")
    if info['exited'] != {'editorMode': False, 'drawMenu': False}:
        raise RuntimeError('toolbar exit did not close the editor: %s' % info['exited'])


TRAIL_COUNTER_JS = """() => { window.__trailPhysFrames = 0; window.__trailFrame0 = trailFrame;
    const g = gameMechanics;
    gameMechanics = function() { if (physics && !editorMode) ++window.__trailPhysFrames; return g() } }"""

TRAIL_STOP_JS = """() => { physics = false; const s = trailSamples();
    return {physicsFrames: window.__trailPhysFrames, trailFrameDelta: trailFrame - window.__trailFrame0,
        trailSamples: s.length, trailFinite: s.every(p => Number.isFinite(p.x) && Number.isFinite(p.y)),
        trailFrame: trailFrame, trailMax: TRAIL_MAX} }"""


def sc_trail(page, info):
    # Exact trail rule: one sample per frame while physics is on, none while it is off.
    # An in-page wrapper on the global gameMechanics counts the frames that run with physics on;
    # physics is stopped in the same evaluate that reads the counter, so no frame slips in between.
    sc_placed(page, info)
    page.evaluate(TRAIL_COUNTER_JS)
    x, y = page.evaluate("[menuIconRect[0][0] - 73 + 31, menuIconRect[0][1] + 31]")
    click(page, x, y)
    page.wait_for_timeout(1000)
    t = page.evaluate(TRAIL_STOP_JS)
    frames(page, 10)
    p = page.evaluate("() => ({trailFrame: trailFrame, trailSamples: trailSamples().length})")
    paused = (p['trailFrame'] - t['trailFrame']) + abs(p['trailSamples'] - t['trailSamples'])
    for k in ('physicsFrames', 'trailFrameDelta', 'trailSamples', 'trailFinite'):
        info[k] = t[k]
    info['pausedDelta'] = paused
    bad = []
    if t['physicsFrames'] < 10:
        bad.append('too few physics frames')
    if t['trailFrameDelta'] != t['physicsFrames']:
        bad.append('trailFrame delta != physics frames')
    if t['trailSamples'] != min(t['physicsFrames'], t['trailMax']):
        bad.append('samples != min(physics frames, TRAIL_MAX)')
    if not t['trailFinite']:
        bad.append('non-finite sample')
    if paused:
        bad.append('trail recorded while physics is off')
    if bad:
        raise RuntimeError('trail check failed (%s): %s paused=%s' % ('; '.join(bad), t, p))


def sc_touch_line(page, info):
    # Tap-tap line on a touch page (TASK-021 path): tap the segment start, then its end.
    sc_level3(page, info)
    before = page.evaluate("lines.length")
    (x1, y1), (x2, y2) = SEGMENTS[0]
    page.touchscreen.tap(*to_client(page, x1, y1))
    frames(page)
    page.touchscreen.tap(*to_client(page, x2, y2))
    frames(page)
    after = page.evaluate("({n: lines.length, linesK})")
    info['touch'] = {'before': before, 'after': after['n'], 'linesK': after['linesK']}
    if after['n'] != before + 1 or after['linesK'] != 1:
        raise RuntimeError('tap-tap did not place one line: %s' % info['touch'])


# TASK-248: the srcId 11 reference solution was removed with the level (TASK-247).

# Level 12 'understanding portals' reference solution (TASK-073): one player line (lineK 1), a
# deflector above pad A (raised to y = 310 by TASK-073). The ball drops into portal B (pad y = 510),
# leaves portal A moving up, bounces off the line up-left and flies into the flag (1 B -> A teleport,
# completed on physics frame ~70). Searched headlessly with in-page stepped frames; 14 of 81 lines with
# each coordinate moved by -3/0/+3 px also win, so keep these exact integer coordinates.
LEVEL12_LINE = ((312, 214), (388, 240))
LEVEL12_MAX_FRAMES = 3000

# Level 13 'accelerator' reference solution (TASK-074's ramp under the ball + (589,381)-(712,393) kicker). TASK-244: the
# level is restored to its pre-TASK-202 layout (TASK-243) and so is this reference; under the contact physics it still
# wins (physics frame 262), 12 of 16 single-coordinate +-2 px variants also win (artifacts/TASK-244/refs.json).
LEVEL13_LINES = (((381, 679), (696, 744)), ((589, 381), (712, 393)))
LEVEL13_MAX_FRAMES = 3000

# TASK-248: the srcId 14 reference solution was removed with the level (TASK-247).

# Level 15 (srcId 15) solution (layout from artifacts/new_level15.json, TASK-113): one long line under the ball
# rising to the right and crossing the wall x=633. The ball lands on it, rolls down-left into portal B (the floor pad
# facing up), comes out of A on the wall's right face and reaches the flag (won on physics frame 175, one B->A
# teleport). Found by a lattice + random search with in-page stepped frames (artifacts/TASK-114/search.log); all 8
# single-coordinate and all 8 whole-line +-2 px variants also win. Keep these exact integer coordinates.
LEVEL15_LINE = ((207, 547), (1024, 437))
LEVEL15_MAX_FRAMES = 3000

# Level 16 (srcId 16) solution: one line low under the ball sloping down to the left towards portal B (on the short
# wall at the bottom left, facing right). The ball drops beside the tall wall x=312 onto it, bounces down-left into B,
# comes out of A (the floor pad, facing up) and arcs right onto the flag (won on physics frame 101, one B->A teleport). TASK-205 (contact physics): the TASK-100 line
# (96,636)-(299,346) no longer wins (the ball bounces off it over B and leaves the map); this one was found by the G4
# sample of tools/level_search.py and wins with all 8 single-coordinate +-2 px variants
# (artifacts/TASK-205/gates_16.json). Keep these exact integer coordinates.
LEVEL16_LINE = ((336, 609), (227, 783))
LEVEL16_MAX_FRAMES = 3000

# Level 17 (srcId 17) solution: one long ramp under the ball sloping down to the right towards portal A (on the outer,
# left face of the flag box wall x=1091). The ball rolls off its low end into A, comes out of B (the pad on the left,
# facing up) 220 px higher, arcs over the wall x=308, bounces on the ramp and the box wall, rises through the gap above
# the box wall (y < 245) and drops onto the flag (won on physics frame 273, one A->B teleport). Found by a lattice
# search with in-page stepped frames (artifacts/TASK-101/search.log); the layout is unchanged. 6 of the 8
# single-coordinate +-2 px variants also win. Keep these exact integer coordinates.
LEVEL17_LINE = ((320, 280), (1060, 620))
LEVEL17_MAX_FRAMES = 3000

# Level 18 (srcId 18, lineK 2) solution: a ramp starting just under the ball and sloping down to the right into portal A
# (left face of the full-height wall x=640); B (right face of the pit wall x=1000) fires the ball down-right, away from
# the pit, onto a shallow second line right of the pit wall that bounces it back up-left over the wall x=1000 onto the
# flag (won on physics frame 150, one A->B teleport). Found with tools/level_search.py: a seed grid of second lines
# along the B exit path (--mode sample --around, +-6 px variants; artifacts/TASK-129/search_ref.json), then --mode local
# (+-2 px): 14 of the 16 single-coordinate variants also win (artifacts/TASK-129/local_ref.json).
# Keep these exact integer coordinates.
LEVEL18_LINES = [((130, 77), (630, 568)), ((1020, 768), (1189, 700))]
LEVEL18_MAX_FRAMES = 1500

# Level 19 (srcId 19, lineK 2) solution: a short ramp from under the ball down onto the right floor y=300 (the ball rolls
# off the floor's left end and drops under the middle shelf), and a "/" kicker below the shelf that bounces the ball up
# into portal A (the shelf's underside, facing down); B (left wall x=40, facing right) fires it up and over onto the flag
# shelf (won on physics frame 157, one A->B teleport). Found with tools/level_search.py's evaluate() (exploration wrapper
# artifacts/TASK-131/search/grid.py): the ramp fixed, every second line with both ends on a 30 px lattice under the
# shelf (x 250..700, y 480..800; artifacts/TASK-131/search_ref.json), then --mode local (+-2 px): all 16
# single-coordinate variants also win (artifacts/TASK-131/local_ref.json).
# Keep these exact integer coordinates.
LEVEL19_LINES = [((960, 270), (800, 296)), ((400, 690), (610, 660))]
LEVEL19_MAX_FRAMES = 1500

# Level 20 (srcId 20, lineK 3) solution: a short ramp from beside the ball onto the divider y=420 (the ball rolls off it
# and drops through the window x 480..800), a "/" ramp under the window that rolls the ball down-left into portal A
# (bottom pad, facing up), and a "\" deflector in B's exit stream that turns the leftward stream (B is on the right wall,
# facing left) back up through the same window onto the hanging flag (won on physics frame 183, one A->B teleport).
# Found with tools/level_search.py's evaluate() (exploration wrapper artifacts/TASK-133/search/grid.py): lines 1-2
# from a 270-pair feed grid (search/r2.json), then every third line with both ends on a 40 px lattice under the
# divider (x 500..1000, y 460..780, length 40..260; artifacts/TASK-133/search_ref.json: 49 wins), then --mode local
# (+-2 px): 22 of the 24 single-coordinate variants also win (artifacts/TASK-133/local_ref.json).
# Keep these exact integer coordinates.
# TASK-207: under the contact physics the old reference (260,395)-(460,420), (560,460)-(240,760) loses (the ball
# leaves B's stream off the map, frame 166); lines 1-2 re-found from single-coordinate +-10..60 px shifts of the old
# reference, then --mode local: 24/24 +-2 px variants win, the reference wins on frame 182 (one A->B teleport).
# TASK-273: the old reference loses under the elastic contacts (TASK-270); re-found by tools/level_search.py local scans around it (win frame 178, 20/24 +-2 px variants win).
LEVEL20_LINES = [((220, 395), (420, 420)), ((560, 456), (280, 800)), ((660, 500), (820, 580))]
LEVEL20_MAX_FRAMES = 1500

# Level 21 (srcId 21, lineK 2) solution: a shallow ramp from just under the resting ball down-left off its pad (the ball
# rolls off the ramp's left end moving left), and a steep "\" bank line below it that throws the falling ball back
# down-right, head-on into portal A (cut into the 45-degree slope, facing up-left), so B (pad on the left, facing up)
# fires it straight up into the hanging flag (won on physics frame 162, one A->B teleport).
# Found with tools/level_search.py's evaluate() (exploration wrapper artifacts/TASK-135/search/grid.py): line 1 fixed,
# every second line with both ends on a 40 px lattice (x 240..720, y 360..720, length 40..260;
# artifacts/TASK-135/search_ref.json: 55 wins of 4913; it was picked by a --mode local (+-2 px) scan of the wins of the
# first layout, artifacts/TASK-135/iter1), then --mode local on the final layout: 15 of the 16 single-coordinate variants
# win (artifacts/TASK-135/local_ref.json). Keep these exact integer coordinates.
LEVEL21_LINES = [((930, 312), (700, 360)), ((440, 440), (520, 680))]
LEVEL21_MAX_FRAMES = 1500

# Level 22 (srcId 22, lineK 3) solution: a shallow ramp from just left of the resting ball rolls it off its pad; it
# bounces between the long third line and the second line down into portal A (floor pad, facing up); B (right wall,
# 200 px higher, facing left) fires it left onto the second line, which rolls it back into A for a second lap; the
# faster ball out of B then flies up-left in a high arc, lands on line 1's right part under the shield wall and is
# thrown up past the shield's lower end into the corner flag (won on physics frame 416, teleports A->B, A->B).
# Found with tools/level_search.py's evaluate() (exploration wrapper artifacts/TASK-137/search/grid.py): line 1 fixed,
# second lines on a 40 px lattice under B's stream (85 two-lap A->B,A->B routes), then the 2 closest losing pairs with
# every third line on an 80 px lattice in the left half (artifacts/TASK-137/search_ref.json: 19 wins of 1791 including
# the reference row), then two --mode local (+-2 px) hill-climb steps for robustness. TASK-138 added the sloped roof
# over the start pad (it stopped 2-line wins off the pad); on that final layout 14 of the 24 single-coordinate +-2 px
# variants win (artifacts/TASK-138/g3_local.json). Keep these exact integer coordinates.
# TASK-208: under the TASK-199/200/201 contact physics the old second line (1140,660)-(640,760) loses (the ball leaves
# the map on frame 477, artifacts/TASK-208/logs/trace_l22_oldref.jsonl); a single-coordinate shift of it, (1140,620), wins
# on frame 395 (A->B, A->B) with 19 of 24 +-2 px variants (artifacts/TASK-208/runs/g3_l22.json).
# TASK-273: the old reference loses under the elastic contacts (TASK-270); re-found by tools/level_search.py local scans around it (win frame 368, 15/24 +-2 px variants win).
LEVEL22_LINES = [((150, 413), (400, 470)), ((1140, 620), (640, 760)), ((720, 482), (60, 540))]
LEVEL22_MAX_FRAMES = 1500

# Level 23 (srcId 23, lineK 2) solution: the ball rolls off its start slope; line 1 is a kicker under the slope's end
# (rising to the right) that throws it up and over the trap portal B in the floor (going in through B would drop it
# out of the lower portal A and lose height); it flies off the floor's open right end, falls onto line 2, a
# reflector under that end rising to the right, which sends it back left into A (low wall, facing right); B fires it
# straight up into the flag hanging high above B (won on physics frame 236, one teleport A->B).
# Found with tools/level_search.py's evaluate() (exploration wrapper artifacts/TASK-141/search/grid.py): first lines
# as kickers / slope extensions near the slope's end with 6 random second lines each, then the 15 most promising
# first lines with every second line of a reflector lattice under the floor's right end
# (artifacts/TASK-141/search_ref.json: 52 wins of 7410); 16 of the 16 single-coordinate +-2 px variants win
# (artifacts/TASK-141/local_ref.json). Keep these exact integer coordinates.
# TASK-208: under the contact physics the old kicker (330,425)-(450,395) no longer clears B (B->A, off the map on
# frame 288, artifacts/TASK-208/logs/trace_l23_oldref.jsonl); (320,425) wins on frame 232 (A->B) with 14 of 16 +-2 px
# variants (artifacts/TASK-208/runs/g3_l23.json).
# TASK-273: the old reference loses under the elastic contacts (TASK-270); re-found by tools/level_search.py local scans around it (win frame 238, 14/16 +-2 px variants win).
LEVEL23_LINES = [((320, 435), (490, 395)), ((880, 760), (1060, 580))]
LEVEL23_MAX_FRAMES = 1500

# Level 24 (srcId 24, lineK 3 until TASK-329, now 2; old 3-line reference solution): line 1 is a long, almost flat line over the start pad that rolls the ball
# off the pad and carries it right, past portal A (rolled straight off the pad it would drop onto A's left half and,
# mirrored, leave B in the lower lane, the tunnel); it falls onto line 2, a steep backboard right of A, which banks it
# back left under the small roof into A's RIGHT half, so B (mirrored offset) lets it out in the upper lane, above the
# shelf; line 3, a near-vertical reflector right of the flag pocket, sends it back left into the pocket (won on
# physics frame 283, one teleport A->B).
# Found with an exploration wrapper (artifacts/TASK-143/search/lane.py, same handleClick placement as
# tools/level_search.py): release lines over the pad, then a lattice of backboards (exit y < 360 = upper lane),
# then a lattice of third lines right of the pocket (artifacts/TASK-143/search_ref.json: 29 wins of 590);
# 15 of the 24 single-coordinate +-2 px variants win (artifacts/TASK-143/local_ref.json). Keep these exact
# integer coordinates. TASK-251: unchanged on the new roof (478,630)-(560,690); still the 'proper' speed-panel route
# of tools/route_check.py pred24 (artifacts/TASK-251/reference.json).
# TASK-329 (user: "also 2 lines in 15 level", display 15 = srcId 24): lineK 3 -> 2, so the 3-line reference above is
# refused. A bounded 2-line search (artifacts/TASK-329, 983 candidates) found no win, but a real player won with 2 lines
# (TASK-331 telemetry: (222,429)-(427,777); (560,760)-(1259,33), fragile: win frame 1802, 7 of 16 +-2 px variants).
# TASK-333: tools/level_search.py --mode local (--delta 2) around that win and its winning variants (11 centres,
# artifacts/TASK-333/search.log): LEVEL24_LINES is the centre with the most winning +-2 px variants (11 of 16, win
# frame 386, A->B, B->A, A->B; tie with ...(1259,31) broken by the smaller coordinates). Keep these exact coordinates.
LEVEL24_LINES = [((224, 429), (427, 777)), ((560, 760), (1257, 33))]
LEVEL24_MAX_FRAMES = 1500

# TASK-300: the srcId 25 reference solution was removed with the level (TASK-299).

# Level 26 ('one line, two jobs', srcId 26, lineK 4): line 1 tips the ball off its pad to the left; line 2, a long
# ramp under the pad's open side, carries the falling ball right to the shaft; line 3, a near-vertical backboard at
# the shaft (its right wall is too low), drops it steeply into floor portal A; B on the short right wall lets it out
# almost flat to the left, back over line 2, which it hits going the other way and bounces up-left off; line 4 at
# the left edge turns the rising ball right into the flag's pocket (won on physics frame 312, one teleport A->B).
# Found with exploration scans (artifacts/TASK-147/search/scan.py, same handleClick placement as
# tools/level_search.py): a lattice of ramps x backboards with a fixed release line, then reflectors at the left edge
# (artifacts/TASK-147/search_ref.json); keep these exact integer coordinates.
# TASK-210: under the contact physics the old ramp (20,480)-(700,580) loses: the ball falling off line 1 hits the
# ramp's left end point and leaves the map on frame 85 (artifacts/TASK-210/logs/trace_l26_oldref.jsonl; 0 of 32
# +-2 px variants win). Raising the ramp's left end, (10,450)-(700,620), wins on frame 310 (A->B) with 22 of 32
# +-2 px variants (artifacts/TASK-210/runs/g3_l26.json).
# TASK-273: the old reference loses under the elastic contacts (TASK-270); re-found by tools/level_search.py local scans around it (win frame 304, 16/32 +-2 px variants win).
LEVEL26_LINES = [((230, 286), (110, 300)), ((10, 450), (700, 620)), ((860, 550), (868, 765)), ((15, 240), (15, 390))]
LEVEL26_MAX_FRAMES = 1500
# TASK-248: the srcId 27 reference solution was removed with the level (TASK-247).
# TASK-300: the srcId 28 reference solution was removed with the level (TASK-299).
# TASK-248: the srcId 29 reference solution was removed with the level (TASK-247).
# TASK-300: the srcId 30 reference solution was removed with the level (TASK-299).
# Level 31 ('low door', TASK-157, lineK 4 until TASK-328, now 3; old 4-line reference solution): line 1 kicks the ball, which bounces in place on its pad,
# off to the left; line 2 is a low deflector right of the porch that turns the falling ball left into the tunnel, so
# it goes into the tall door A under the porch (the lower part: B then throws it to an energy level of ~y 150, while
# the upper part only gives y >= 240, short of the flag). Line 3 throws the ball, which rises out of B into the roof,
# out to the right under the roof's wall, and line 4 turns it straight up into the bell. Found by a staged scan
# (artifacts/TASK-157/search/probe.py: kick x deflector, 375/2432 reach A, 235 low; then line 3 under B's roof, then
# line 4 under the bell, 64/3780 wins; artifacts/TASK-157/search_ref.json). TASK-158 lengthened line 3 by 3 px at
# each end (was (99,566)->(141,524)): tools/level_search.py --mode local then wins 17/32 single-coordinate +-2 px
# variants instead of 15/32 (artifacts/TASK-158/g3_local.json); keep these exact integer coordinates.
# TASK-212 (contact physics): the old reference still won (frame 122) but entered door A at y ~757, on the opening's
# lower edge, so only 12/32 +-2 px variants won (no line-2 or line-3 shift did). Line 2 moved to a lattice winner
# (lines 1, 3, 4 kept; 4/1886 win, best local): (780,730)-(840,690), win frame 124 (A->B), 22/32 variants win.
# TASK-328 (user: "1 line less in level 10", display 10 = srcId 31): lineK 4 -> 3, so the 4-line reference above is
# refused. A bounded 3-line search (tools/level_search.py --level 30, 260 candidates: drop-one-of-4 variants, perturbed
# +-20 px, and lines 1-2 + one random line) found no win; the user chose to set 3 anyway. LEVEL31_LINES is now the old
# reference without its line 4 (the ball goes A->B and then off the field) and sc_level31 was a limit check.
# TASK-332: source is real player telemetry (TASK-331 audit: GA tap events, user 996d7c38, build dev-20261203,
# lines:31:used 3 then Complete:L31; artifacts/TASK-331/real_geo_24_31.txt). Replayed at lineK 3 it wins at frame
# ~118 via one A->B teleport and 22/24 single-coordinate +-2 px variants win (artifacts/TASK-331/replay/). The 3rd
# line starts physics by itself; sc_level31 plays it with play_solution again. Keep these exact integer coordinates.
LEVEL31_LINES = [((1228, 324), (873, 610)), ((165, 538), (306, 524)), ((356, 664), (524, 596))]
LEVEL31_MAX_FRAMES = 1500
# TASK-300: the srcId 32 reference solution was removed with the level (TASK-299).
# Level 33 ('portal off', TASK-350, lineK 2): the ball starts touching portal A on the ramp, so without help it drops
# through A and out of B into the trap (off the field). Line 1 is laid next to B's opening (just in front of B's short
# wall, x 24): every exit spot of B overlaps it, so A refuses the ball (exit-overlap block, TASK-172) and the ball rolls
# down over A like a solid ramp; line 2 is a flat floor under the ramp's end that bounces it up into the flag's bell
# (no teleport at all; tools/route_check.py pred33). Line 2 was found with an 80 px lattice search of the second line
# with line 1 fixed (artifacts/TASK-350/proto/search.py, s4.log: 7 wins of 1485, all without a teleport; floors at
# y 520 win on frame 112). 16 of its 16 single-coordinate +-2 px variants win (artifacts/TASK-350/local_ref.json).
# Keep these exact integer coordinates.
# TASK-390: B moved up to the left edge (x 20, y 145), so line 1 is at x 8 now.
LEVEL33_LINES = [((8, 70), (8, 220)), ((450, 520), (930, 520))]
LEVEL33_MAX_FRAMES = 1500
# Level 34 ('chimney', TASK-352, lineK 3): the ball bounces in place on a pad in a closed box above portal A. Line 1
# tips it off the pad, it falls into A, and B (high on a short wall at x 200, facing left) throws it fast and almost
# level to the left over a wall-less 200 px shaft. Lines 2 and 3 are the shaft's walls: one along the left edge down to
# the pocket roof, one from the end of B's wall (the click snaps onto it) down to the floor. The ball bounces back and
# forth between them down the shaft and in under the pocket's roof onto the flag (win frame 187, one A->B teleport;
# tools/route_check.py pred34: 4 alternating bounce runs on lines 2/3, 343 px down). Found by a small grid over
# prototypes of the layout (artifacts/TASK-352/proto/grid.py: tips x left-wall x x right-wall bottom x, every closed
# shaft won) and picked for robustness: all 24 single-coordinate +-2 px variants win (artifacts/TASK-352/local_ref.json).
# Keep these exact integer coordinates.
LEVEL34_LINES = [((870, 150), (930, 170)), ((20, 30), (20, 640)), ((200, 260), (190, 790))]
LEVEL34_MAX_FRAMES = 1500
# Level 35 ('backboard', TASK-354, lineK 2): the ball bounces in place on a pad in a closed box above portal A. Line 1
# tips it off the pad, it falls into A, and B (on a short wall at x 300, facing right) throws it fast and almost level
# to the right, just over the low pocket with the flag (open only to the right). Line 2 is the backboard: a vertical
# line behind the flag that reverses the ball, which comes back flat under the pocket's roof onto the flag (win frame
# 79, one A->B teleport; tools/route_check.py pred35: the last line contact before the win is this line, angle 90,
# vx +18 -> -18). How it was found: the tip decides where the ball enters A and so B's exit height, so tips came first:
# a 15 px lattice of tip lines in the box with a fixed backboard (artifacts/TASK-354/proto/tips_v4.jsonl, 21/700 won),
# then the +-2 px robustness of each winning tip (tipsrob_v4.jsonl: this one kept 6/8), then a scan of vertical
# backboards for this tip (bb_t2_v4.jsonl: x 780..824 win) and the middle of that window. 14/16 single-coordinate
# +-2 px variants win (artifacts/TASK-354/local_ref.json). The tip's lower end is the pad's right end (140, 200): the lattice
# point (140, 195) snaps onto it. Keep these exact integer coordinates.
LEVEL35_LINES = [((95, 135), (140, 200)), ((802, 290), (802, 450))]
LEVEL35_MAX_FRAMES = 1500
# Level 36 ('back of the portal', TASK-356, lineK 2): portal A sits on a 45 deg line and faces down-left into an
# L-shaped pocket open only to the left; the ball starts resting on the line's back, slides down over A (a back contact
# from frame 1) and off the line's lower end. Line 1 (a steep '/' right of the pocket) turns it back left under the
# pocket's floor (y 540); line 2 (a 45 deg '\' on the left) turns it up and right into the pocket's mouth and A's front
# (tools/route_check.py pred36: back contact, then the A teleport). How it was found: line 1 by hand (the ball's path
# after it, proto runs), then a grid of 756 second lines (artifacts/TASK-356/proto/m6.jsonl.*: 29 wins, all proper,
# most of them 45 deg lines centred x 120..260, y 620..720), the middle of that window, and both lines lengthened 1.5x
# along themselves for robustness: all 16 single-coordinate +-2 px variants win (artifacts/TASK-356/proto/
# loc12b.jsonl.*; the short lines kept 10/16). No end snaps onto a level line. Keep these exact integer coordinates.
LEVEL36_LINES = [((505, 662), (595, 528)), ((158, 618), (242, 702))]
LEVEL36_MAX_FRAMES = 1500
# Level 37 ('round trip', TASK-358, lineK 3 until TASK-390): the ball and the flag are shut in a box whose only way out is A in its
# floor; the flag hangs higher than the ball can rise. Line 1 (a steep '\\' in the ball's column) drops it into A
# near A's left end, so it leaves B (tall, far right) near the top; line 2 (a steep line left of B) throws it back
# into B near the bottom, so it leaves A at its right end ~150 px of height richer; line 3 (a shallow '/' under the
# flag) turns the arc upward onto the flag, which no free arc out of A reaches. How it was found: line 1 from a grid of
# 1024 column lines (artifacts/TASK-358/proto/g6_l1.jsonl.*: a block of angles/heights that all land at s -62..-88),
# line 2 from 1690 lines left of B (g6_l2.jsonl.*: a diagonal cluster with apex ~335), both lengthened to 160 px along
# themselves, line 3 from 1485 lines under the flag (g8_l3b.jsonl.*: 151 of the first 650 win, all proper; the middle
# of that window, 80 px long): 22 of the 24 single-coordinate +-2 px variants win (g8_loc.jsonl.*). No end snaps onto
# a level line. Keep these exact integer coordinates.
# TASK-390: lineK 2: line 2 is one long '/' through the box's wall that sends the ball back into B and later up to the flag (win frame 154;
# artifacts/TASK-390/fix/hunt.py, polish2.py).
LEVEL37_LINES = [((16, 420), (155, 647)), ((1072, 524), (696, 631))]
LEVEL37_MAX_FRAMES = 1500
# Level 38 ('skipping stone', TASK-360, lineK 2): line 1 (a '/' under the ball) tips it left off the deck into A; line 2
# is one long flat line along the floorless tunnel under the deck: B throws the ball level onto it and it skips over the
# pit (4 contacts, x 133, 417, 692, 966) to the flag. How it was found: a grid of 20 tilts x 2 heights of line 1 and 7
# long lines 2 (artifacts/TASK-360/proto/g2.jsonl: 123 of 280 win, all proper); of the fastest wins, one whose 16
# single-coordinate +-2 px variants all win and are proper (proto/g2loc.jsonl). Keep these exact integer coordinates.
LEVEL38_LINES = [((900, 646), (1000, 614)), ((90, 785), (1120, 785))]
LEVEL38_MAX_FRAMES = 1500
# Level 39 ('two-cushion bank', TASK-362, lineK 3): line 1 (a '/' over the pad) tips the ball into A; B throws it right
# over the block. Line 2 (a '\' past the block's end) turns the stream down, line 3 (a '/' below it) turns it back left,
# flat under the block: it banks off the lower 45 deg wall up the shaft and off the upper one left onto the flag (last
# player contact frame 78, cushions in frames 91 and 114, win frame 132). How it was found: 700 random pairs of 30..70 deg
# mirrors with 4 tips (artifacts/TASK-362/proto/g3m.jsonl: 18 wins), the +-2 px robustness of those wins (g3loc.jsonl:
# this mirror pair kept 16/16), then 198 tips with this pair (g3tip.jsonl: 10 wins) and their robustness (g3loc2.jsonl):
# best of them, (105, 246)-(155, 198), whose lower end snaps onto the pad's left end (100, 250), written here as placed.
# Robustness of this reference: artifacts/TASK-362/local_ref.json. Keep these exact integer coordinates.
LEVEL39_LINES = [((100, 250), (155, 198)), ((1105, 420), (1251, 552)), ((1087, 765), (1225, 631))]
LEVEL39_MAX_FRAMES = 1500
# Level 40 ('ceiling bounce', TASK-364, lineK 2): line 1 (a '\' left of the ball, through the shelf) pushes the ball right,
# off the shelf's end, into A; B shoots it straight up. Line 2 (a shallow '\' over B) is hit from below in frame 83 and
# knocks the ball down to the left through the mouth of the flag's bottle (win frame 105). How it was found: 480 random
# tip + ceiling pairs (artifacts/TASK-364/proto/g6.jsonl: 80 wins, all proper) and the +-2 px robustness of the 39 quickest
# (g6loc.jsonl), on a layout with two more level lines; on the final one (g7.jsonl) this pair wins the same way, and so
# do 14 of its 16 single-coordinate +-2 px variants. Keep these exact integer coordinates.
LEVEL40_LINES = [((69, 211), (117, 261)), ((832, 74), (990, 160))]
LEVEL40_MAX_FRAMES = 1500
# Level 41 ('mirror pair', TASK-390, lineK 1): a flat '/' through the pad sends the ball left over A against the wall behind it; it comes
# back to the right into A, and B throws it up and to the left onto the ledge (win frame 106). Found with artifacts/TASK-390/fix/hunt.py and
# polish2.py (approximate simulator), then checked in the real engine. Keep these exact integer coordinates.
LEVEL41_LINES = [((230, 410), (501, 315))]
LEVEL41_MAX_FRAMES = 1500
# Level 42 ('the long way round', TASK-368, lineK 4): line 1 (a '/' under the ball) tips it off the pad into A; line 2 (a
# steep '/' at the far right) turns B's stream back over the block; line 3 (a shallow '/' at the valley's foot) sends the
# falling ball flat into the low tunnel; line 4 (a '\\' at the tunnel's end) throws it up to the flag. How it was
# found: a staged random search of these four jobs in a fast approximate simulator, then a hill climb of its wins towards
# the ones that keep winning when the ends move (artifacts/TASK-368/proto beam.py, climb.py), then the real engine (38 of
# the best 40 win, proto/g7.jsonl); this is the best of them. No end snaps onto a level line. Keep these exact integers.
# TASK-369: the tunnel's roof now reaches x 130, so line 4 moved left, from (78,674)-(202,789): it throws the ball up and
# back to the right (win frame 218; 27 of 32 +-2 px variants win).
LEVEL42_LINES = [((329, 197), (412, 160)), ((1176, 599), (1265, 348)), ((648, 782), (805, 708)), ((14, 707), (114, 787))]
LEVEL42_MAX_FRAMES = 1500
# Level 43 ('decoy portal', TASK-370, layout TASK-371, lineK 3): line 1 (a '/' under the ball) tips it off the pad; line 2 (a
# flat '\\' under the shaft) throws it up over the portal tower; line 3 (a steep '/' at the right edge) sends it back left into
# the flag's room (win frame 169, no teleport). Found in the approximate simulator for the TASK-371 layout, then checked in
# the real engine (artifacts/TASK-371 g3_local.json). Keep these exact integer coordinates.
LEVEL43_LINES = [((61, 196), (103, 106)), ((20, 674), (235, 737)), ((1181, 538), (1249, 296))]
LEVEL43_MAX_FRAMES = 1500
# Level 44 ('speed from height', TASK-372, lineK 2): line 1 (a flat '/' high up under the ball) turns the falling ball to the
# left early, so it drops ~600 px into A and B's stream crosses the pit through the window; line 2 (a '/' at the bottom of the
# far room) throws it back up and to the left onto the flag's shelf (win frame 114). Re-found for the TASK-373 layout (thick
# shelf, flag at x 1030) from the TASK-372 reference: hill climbing for wins that survive joint +-3/+-6 px jitter in a fast
# approximate simulator (artifacts/TASK-373/adv/ref.py), then the real engine: 16 of 16 single-coordinate +-2 px variants win.
LEVEL44_LINES = [((320, 194), (572, 91)), ((1052, 734), (1277, 546))]
LEVEL44_MAX_FRAMES = 1500
# Level 45 ('periscope', TASK-390, lineK 2): the ball drops into A by itself; line 1 (a '/' over B) turns the geyser sideways into the
# tunnel, line 2 (a '/' under the bell) turns it up onto the flag (win frame 105). Found with artifacts/TASK-390/fix/hunt.py and polish2.py
# (approximate simulator), then checked in the real engine. Keep these exact integer coordinates.
LEVEL45_LINES = [((230, 293), (95, 531)), ((782, 459), (625, 538))]
LEVEL45_MAX_FRAMES = 1500
# Level 46 ('backwards through the pair', TASK-376, lineK 3): line 1 (a '\' under the ball) tips it off the pad to the right, away
# from A; line 2 (a '/' at the bottom of the gap) sends the falling ball left through the tunnel into B; line 3 (steep, at the right
# edge) sends A's fast stream back left onto the flag (win frame 202). Re-found for the TASK-377 layout (ball y 290, h 30): staged random search, line by line, then
# hill climbing for wins that survive joint +-2/+-5 px jitter in a fast approximate simulator (artifacts/TASK-376/proto find4.py,
# ref.py), then checked in the real engine (single-coordinate +-2 px variants: artifacts/TASK-377/g3_local.json).
LEVEL46_LINES = [((182, 305), (295, 406)), ((482, 771), (660, 609)), ((1236, 258), (1182, 538))]
LEVEL46_MAX_FRAMES = 1500
# Level 47 ('overshoot and come back', TASK-378, lineK 3): line 1 (a '\' under the ball) feeds it into A; line 2 (steep, beyond the
# deck's end) turns B's stream down and back to the left; line 3 (flat, below the gap) bounces it up into the flag's pocket (win
# frame 263). Re-found for the TASK-379 layout (backstop up to the shelf, lip down to y 560): random search in three stages (feed,
# then lines 2 and 3 by the progress through the pocket's mouth), then hill climbing for wins that survive joint +-2/+-5 px jitter
# in a fast approximate simulator (artifacts/TASK-379/adv q2.py, ref.py), then checked in the real engine (24 of 24
# single-coordinate +-2 px variants win, artifacts/TASK-379/g3_local.json).
# TASK-390: calmer reference for the same layout (win frame 190 instead of 263; artifacts/TASK-390/fix/polish2.py).
LEVEL47_LINES = [((34, 337), (447, 471)), ((1268, 212), (1279, 447)), ((661, 691), (1086, 757))]
LEVEL47_MAX_FRAMES = 1500
# Level 48 ('ski jump', TASK-380, layout of TASK-381, lineK 2): line 1 (a '\' under the ball) sends it into A; line 2 is the ramp across
# the in-run slope's lower half: the ball leaves it upwards and flies over the wall into the flag's pit (win frame 147). How it was
# found: random pairs, then hill climbing for direct wins with short lines that survive joint +-2/+-5 px jitter in a fast approximate
# simulator (artifacts/TASK-381/adv/ref.py), then checked in the real engine (50 of 50 joint +-2 px variants win, adv/refvar.jsonl).
LEVEL48_LINES = [((42, 460), (167, 540)), ((549, 714), (788, 637))]
LEVEL48_MAX_FRAMES = 1500
# Level 49 ('switchback', TASK-382, layout of TASK-383, lineK 3): line 1 turns the ball back to the left beyond deck 1, line 2 (a steep '\') turns it to the right
# under deck 2 into A, line 3 turns B's stream back to the left under deck 3, to the flag (win frame 171). How it was found: random
# triples with one line in each turning zone, then hill climbing for wins with exactly 3 turns and short lines that survive joint
# +-2/+-5 px jitter in a fast approximate simulator (artifacts/TASK-382/proto/ref.py), then checked in the real engine on
# TASK-383's layout (50 of 50 joint +-2 px variants win, artifacts/TASK-383/adv/ref.jsonl).
LEVEL49_LINES = [((396, 212), (398, 394)), ((52, 602), (179, 781)), ((1063, 44), (1221, 228))]
LEVEL49_MAX_FRAMES = 1500
# Level 50 ('bridge over the trap', TASK-384, layout of TASK-385, lineK 2): line 1 is the bridge over B (and later the plate that B's stream hits from below),
# line 2 sends the ball back into A (win frame 129). How it was found: random pairs (one line over B, one beyond the corridor's mouth),
# then hill climbing on the win rate under joint +-2/+-5 px jitter in a fast approximate simulator (artifacts/TASK-385/adv/refv.py),
# then checked in the real engine (16 of 16 single-coordinate and 14 of 14 joint +-2 px variants win, artifacts/TASK-385/adv/pick.jsonl).
LEVEL50_LINES = [((458, 213), (629, 526)), ((964, 788), (1148, 579))]
LEVEL50_MAX_FRAMES = 1500
# Level 51 ('portal elevator', TASK-386, lineK 1): one long ramp leads the ball down to the low portal, away from the flag (win frame 104).
# How it was found: random lines under the ball that end before A's wall, ranked by the win rate under joint +-2/+-6/+-12 px jitter in a
# fast approximate simulator (artifacts/TASK-386/proto/ref.py), then checked in the real engine (artifacts/TASK-386/local_ref.json).
LEVEL51_LINES = [((590, 575), (1074, 745))]
LEVEL51_MAX_FRAMES = 1500
# Level 52 ('tiny portal funnel', TASK-388, lineK 4): tip, the funnel's right and left walls, and the line that lifts B's stream (win frame 161).
# How it was found: random funnels ranked by the teleport rate under +-2 px jitter, random lines for B's stream, then 14 rounds of mutation
# that keep the best joint +-2/+-5 px win rates, all in a fast approximate simulator (artifacts/TASK-388/proto/ref.py, climb.py); the
# candidates were then checked in the real engine (artifacts/TASK-388/local_ref.json).
LEVEL52_LINES = [((442, 148), (559, 218)), ((540, 727), (699, 575)), ((488, 572), (405, 752)), ((813, 499), (1062, 720))]
LEVEL52_MAX_FRAMES = 1500

# Levels 1-5 (srcId 1-5, no portals) references re-found for the TASK-199/200 contact physics (TASK-202): each is the
# best of the winning random candidates of tools/level_search.py sample runs, ranked by the share of its single-
# coordinate +-2 px variants that also win (all 100 %), with every drop-one variant losing (artifacts/TASK-202/search).
# TASK-202 gave levels 1, 2 and 3 new layouts; TASK-243 restored their pre-TASK-202 layouts and these references still
# win on them (TASK-244, artifacts/TASK-244/refs.json). Keep these exact integer coordinates.
LEVEL1_LINES = [((537, 248), (83, 689))]
LEVEL1_MAX_FRAMES = 1500
LEVEL2_LINES = [((532, 325), (99, 714))]
LEVEL2_MAX_FRAMES = 1500
LEVEL3_LINES = [((387, 523), (1204, 103)), ((237, 446), (171, 44))]
LEVEL3_MAX_FRAMES = 1500
# TASK-273: the old reference loses under the elastic contacts (TASK-270); re-found by tools/level_search.py local scans around it (win frame 103, 15/16 +-2 px variants win).
LEVEL4_LINES = [((100, 200), (774, 664)), ((548, 272), (296, 689))]
LEVEL4_MAX_FRAMES = 1500
LEVEL5_LINES = [((192, 621), (1083, 9))]
LEVEL5_MAX_FRAMES = 1500

# Levels 6-10 (srcId 6-10, no portals) references found for the TASK-199/200/201 contact physics (TASK-203), the
# same way as levels 1-5 (artifacts/TASK-203/search). Keep these exact integer coordinates.
LEVEL6_LINES = [((100, 200), (700, 300)), ((414, 763), (983, 626)), ((83, 604), (495, 778))]
LEVEL6_MAX_FRAMES = 1500
# TASK-308: the srcId 7 reference solution (and shoot scenario level7) was removed with the level.
# TASK-248: the srcId 8 reference solution was removed with the level (TASK-247).
# TASK-244: level 9 is back on its pre-TASK-203 layout (TASK-243) and the TASK-203 line (476,208)-(188,259) loses on it
# (off the map); re-found by tools/level_search.py (sample 3000: 1 win, then a local scan around the old line and that
# win, ranked by +-2 px robustness): the old line with its left end 32 px further left wins on frame 138, 6/8 variants.
LEVEL9_LINES = [((476, 208), (156, 259))]
LEVEL9_MAX_FRAMES = 1500
LEVEL10_LINES = [((0, 460), (120, 580)), ((837, 355), (495, 687))]
LEVEL10_MAX_FRAMES = 1500

# Counts game frames that run physics and remembers the frame on which the level was completed.
SOLUTION_COUNTER_JS = """() => { window.__l11Frames = 0; window.__l11Win = null;
    const g = gameMechanics;
    gameMechanics = function() { const on = physics && !editorMode; const r = g();
        if (on) { ++window.__l11Frames;
            if (levelCompletedWindow && window.__l11Win === null) window.__l11Win = window.__l11Frames }
        return r } }"""


def play_solution(page, info, src, segments, max_frames, key, via=('A', 'B'), portals=2):
    # Pause menu -> level square index + 1, real clicks; then play the solution with real mouse
    # input: draw each line (click, move, click), press start (unless the last allowed line already
    # started physics), and wait until the level is completed
    # (at most max_frames physics frames) with at least one via[0] -> via[1] teleport (via None: a level without
    # portals, no teleport required; TASK-202).
    index = place_and_start(page, info, src, segments, key, portals=portals)
    page.wait_for_function("levelCompletedWindow || window.__l11Frames >= %d" % max_frames,
                           timeout=180000, polling=100)
    r = page.evaluate("""i => ({levelCompleted: levelCompletedWindow, winFrame: window.__l11Win,
        frames: window.__l11Frames, unlock: levels[i].unlock, ball: [ball.posX, ball.posY],
        teleports: portalState.teleports.map(t => ({step: t.step, from: t.from, to: t.to,
            before: t.before, after: t.after}))})""", index)
    info['play'] = r
    ab = [t for t in r['teleports'] if t['from'] == via[0] and t['to'] == via[1]] if via else [True]
    if not (r['levelCompleted'] and r['winFrame'] is not None and r['winFrame'] <= max_frames and ab):
        raise RuntimeError('%s not won with a %s->%s teleport: %s' % (key, via[0], via[1], {k: r[k] for k in (
            'levelCompleted', 'winFrame', 'frames', 'ball')}))
    # a fresh draw after the win so the screenshot shows the completed-level panel
    frames(page)


def place_and_start(page, info, src, segments, key, before_draw_js=None, portals=2):
    # play_solution's input part: menu -> 'Levels' -> map slot, draw the lines with real clicks, start physics.
    # before_draw_js runs right after the frame counter is installed (before any line is drawn).
    # src is the level's source id (definition number, TASK-177); its map slot holds levelBySrc(src).
    # Returns the play-order index.
    frames(page)
    index = page.evaluate("n => levelBySrc(n)", src)
    if index < 0:
        raise RuntimeError('%s: no level with srcId %s' % (key, src))
    pick_level(page, index)
    st = page.evaluate("({thisLevel, drawMenu, portals: (curLevel().portals || []).length})")
    info[key] = st
    info['srcId'] = page.evaluate("levels[thisLevel].srcId")
    if st != {'thisLevel': index, 'drawMenu': False, 'portals': portals} or info['srcId'] != src:
        raise RuntimeError('%s not loaded: %s' % (key, st))
    n0 = page.evaluate("lines.length")
    # installed before drawing: physics is off until the start (or the last allowed line), so the
    # counter starts with the first physics frame either way
    page.evaluate(SOLUTION_COUNTER_JS)
    if before_draw_js:
        page.evaluate(before_draw_js)
    for (x1, y1), (x2, y2) in segments:
        click(page, x1, y1)
        move(page, x2, y2)
        frames(page)
        click(page, x2, y2)
    drawn = page.evaluate("""n0 => ({added: lines.length - n0, linesK, lineK: curLevel().lineK, pending: !!line,
        physics, lines: lines.slice(n0).map(l => [l.posX, l.posY, l.posX2, l.posY2])})""", n0)
    if len(segments) == 1:  # single-line record shape (TASK-068)
        drawn['line'] = drawn['lines'][0]
    info['drawn'] = drawn
    want = [[x1, y1, x2, y2] for (x1, y1), (x2, y2) in segments]
    off = drawn['added'] != len(segments) or any(abs(a - b) > 1 for l, w in zip(drawn['lines'], want) for a, b in zip(l, w))
    # placing the last allowed line starts physics by itself (index.html click handler)
    auto = drawn['linesK'] >= drawn['lineK']
    if off or drawn['pending'] or drawn['physics'] != auto:
        raise RuntimeError('solution lines not placed: %s' % drawn)
    if auto:  # already running; the start button would pause it
        info['autoStarted'] = page.evaluate("({physics, levelStarted})")
    else:
        x, y = page.evaluate("[menuIconRect[0][0] - 73 + 31, menuIconRect[0][1] + 31]")
        click(page, x, y)
        info['startPressed'] = page.evaluate("({physics, levelStarted})")
    return index


def sc_level1(page, info):
    play_solution(page, info, 1, LEVEL1_LINES, LEVEL1_MAX_FRAMES, 'level1', via=None, portals=0)


def sc_level2(page, info):
    play_solution(page, info, 2, LEVEL2_LINES, LEVEL2_MAX_FRAMES, 'level2', via=None, portals=0)


def sc_level3_win(page, info):
    play_solution(page, info, 3, LEVEL3_LINES, LEVEL3_MAX_FRAMES, 'level3', via=None, portals=0)


def sc_level4(page, info):
    play_solution(page, info, 4, LEVEL4_LINES, LEVEL4_MAX_FRAMES, 'level4', via=None, portals=0)


def sc_level5(page, info):
    play_solution(page, info, 5, LEVEL5_LINES, LEVEL5_MAX_FRAMES, 'level5', via=None, portals=0)


def sc_level6(page, info):
    play_solution(page, info, 6, LEVEL6_LINES, LEVEL6_MAX_FRAMES, 'level6', via=None, portals=0)



def sc_level9(page, info):
    play_solution(page, info, 9, LEVEL9_LINES, LEVEL9_MAX_FRAMES, 'level9', via=None, portals=0)


def sc_level10(page, info):
    play_solution(page, info, 10, LEVEL10_LINES, LEVEL10_MAX_FRAMES, 'level10', via=None, portals=0)



def sc_level12(page, info):
    play_solution(page, info, 12, [LEVEL12_LINE], LEVEL12_MAX_FRAMES, 'level12', via=('B', 'A'))


def sc_level13(page, info):
    play_solution(page, info, 13, LEVEL13_LINES, LEVEL13_MAX_FRAMES, 'level13')



def sc_level15(page, info):
    play_solution(page, info, 15, [LEVEL15_LINE], LEVEL15_MAX_FRAMES, 'level15', via=('B', 'A'))


def sc_level16(page, info):
    play_solution(page, info, 16, [LEVEL16_LINE], LEVEL16_MAX_FRAMES, 'level16', via=('B', 'A'))


def sc_level17(page, info):
    play_solution(page, info, 17, [LEVEL17_LINE], LEVEL17_MAX_FRAMES, 'level17')


def sc_level18(page, info):
    play_solution(page, info, 18, LEVEL18_LINES, LEVEL18_MAX_FRAMES, 'level18')


def sc_level19(page, info):
    play_solution(page, info, 19, LEVEL19_LINES, LEVEL19_MAX_FRAMES, 'level19')


def sc_level20(page, info):
    play_solution(page, info, 20, LEVEL20_LINES, LEVEL20_MAX_FRAMES, 'level20')


def sc_level21(page, info):
    play_solution(page, info, 21, LEVEL21_LINES, LEVEL21_MAX_FRAMES, 'level21')


def sc_level22(page, info):
    play_solution(page, info, 22, LEVEL22_LINES, LEVEL22_MAX_FRAMES, 'level22')


def sc_level23(page, info):
    play_solution(page, info, 23, LEVEL23_LINES, LEVEL23_MAX_FRAMES, 'level23')


def sc_level24(page, info):
    # TASK-333: a 2-line win again (TASK-329 had made it a limit check; real-player win found by TASK-331)
    play_solution(page, info, 24, LEVEL24_LINES, LEVEL24_MAX_FRAMES, 'level24')


def sc_level26(page, info):
    play_solution(page, info, 26, LEVEL26_LINES, LEVEL26_MAX_FRAMES, 'level26')


LEVEL31_EXTRA_LINE = ((900, 600), (1100, 650))  # TASK-328: the 4th line its limit check drew (unused since TASK-332)
LEVEL31_STILL_FRAMES = 60
LIMIT_STILL_FRAMES = LEVEL31_STILL_FRAMES


def limit_check(page, info, src, segments, extra_line, max_frames, key):
    # TASK-328 (generalised in TASK-329; unused since TASK-333, kept for a future lineK cut without a known win). The
    # lineK lines of `segments` are accepted (the last one starts physics by itself), one more (extra_line) is
    # refused, and the run ends win, off (the ball leaves the field: the game's off-map restart) or still
    # (LIMIT_STILL_FRAMES frames without moving) within max_frames physics frames; a page error fails the scenario
    # through run_scenario. Prints LEVEL<src>_LIMIT {...} (tests/regression/assemble.py reads it).
    # still = the ball moved < 0.05 px per physics frame (ball.speedX/Y are per physics cycle, not per frame);
    # off = the game's own off-map restart (restartKeepLines: physics goes off, the ball is back at its start),
    # recorded with the last in-field position and the run's teleports (the reset clears them)
    k = len(segments)
    still_js = """() => { window.__limStill = 0; window.__limOff = null; window.__limTp = []; const g = gameMechanics;
        gameMechanics = function() { const on = physics && !editorMode, x = ball.posX, y = ball.posY; const r = g();
            if (on && physics) { window.__limStill = Math.hypot(ball.posX - x, ball.posY - y) < 0.05 ? window.__limStill + 1 : 0;
                window.__limTp = portalState.teleports.map(t => ({from: t.from, to: t.to})) }
            else if (on && !levelCompletedWindow && window.__limOff === null)
                window.__limOff = {frame: window.__l11Frames, last: [x, y], resetTo: [ball.posX, ball.posY]};
            return r } }"""
    place_and_start(page, info, src, segments, key, before_draw_js=still_js)
    n0 = page.evaluate("lines.length") - k
    (x1, y1), (x2, y2) = extra_line
    click(page, x1, y1)
    move(page, x2, y2)
    frames(page)
    click(page, x2, y2)
    frames(page)
    extra = page.evaluate("n0 => ({added: lines.length - n0, linesK, lineK: curLevel().lineK, pending: !!line})", n0)
    info['extraLine'] = extra
    page.wait_for_function("levelCompletedWindow || window.__limOff !== null || window.__limStill >= %d || window.__l11Frames >= %d"
                           % (LIMIT_STILL_FRAMES, max_frames), timeout=180000, polling=100)
    r = page.evaluate("""() => ({levelCompleted: levelCompletedWindow, winFrame: window.__l11Win, frames: window.__l11Frames,
        still: window.__limStill, off: window.__limOff, ball: [ball.posX, ball.posY], physics, linesK,
        teleports: window.__limTp})""")
    r['end'] = ('win' if r['levelCompleted'] else 'off' if r['off'] else 'still' if r['still'] >= LIMIT_STILL_FRAMES
                else 'max')
    info['play'] = r
    lim = {'lineK': extra['lineK'], 'acceptedAll': info['drawn']['added'] == k and info['drawn']['linesK'] == k,
           'extraRefused': extra['added'] == k and extra['linesK'] == k and not extra['pending'], 'end': r['end'],
           'frames': r['frames'], 'teleports': ','.join(t['from'] + t['to'] for t in r['teleports']) or '-'}
    lim['pass'] = bool(lim['lineK'] == k and lim['acceptedAll'] and lim['extraRefused'] and r['end'] in ('win', 'off', 'still'))
    info['limit'] = lim
    print('LEVEL%d_LIMIT' % src, json.dumps(lim, separators=(',', ':')))
    if not lim['pass']:
        raise RuntimeError('%s limit check failed: %s' % (key, lim))
    frames(page)


def sc_level33(page, info):
    # TASK-350: the win must NOT go through the pair (pred33), so no A->B teleport is required (via None)
    play_solution(page, info, 33, LEVEL33_LINES, LEVEL33_MAX_FRAMES, 'level33', via=None)
    if info['play']['teleports']:
        raise RuntimeError('level33 won through the portals: %s' % info['play']['teleports'][:3])


def sc_level34(page, info):
    # TASK-352: a win through the pair (A->B) down the player-built shaft (route predicate pred34)
    play_solution(page, info, 34, LEVEL34_LINES, LEVEL34_MAX_FRAMES, 'level34')


def sc_level35(page, info):
    # TASK-354: a win through the pair (A->B) off the player's backboard behind the flag (route predicate pred35)
    play_solution(page, info, 35, LEVEL35_LINES, LEVEL35_MAX_FRAMES, 'level35')


def sc_level36(page, info):
    # TASK-356: a win through the pair (A->B) after the ball bounced off A's back (route predicate pred36)
    play_solution(page, info, 36, LEVEL36_LINES, LEVEL36_MAX_FRAMES, 'level36')


def sc_level37(page, info):
    # TASK-358: a round trip through the pair (A->B, later B->A) before the win (route predicate pred37)
    play_solution(page, info, 37, LEVEL37_LINES, LEVEL37_MAX_FRAMES, 'level37')


def sc_level38(page, info):
    # TASK-360: the ball skips along one flat player line over the pit (route predicate pred38)
    play_solution(page, info, 38, LEVEL38_LINES, LEVEL38_MAX_FRAMES, 'level38')


def sc_level39(page, info):
    # TASK-362: the ball banks off two diagonal level walls onto the flag (route predicate pred39)
    play_solution(page, info, 39, LEVEL39_LINES, LEVEL39_MAX_FRAMES, 'level39')


def sc_level40(page, info):
    # TASK-364: a ceiling line over B knocks the rising ball down into the flag's bottle (route predicate pred40)
    play_solution(page, info, 40, LEVEL40_LINES, LEVEL40_MAX_FRAMES, 'level40')


def sc_level41(page, info):
    # TASK-390: off the wall behind A into A, so that B throws the ball to the left, onto the flag (route predicate pred41)
    play_solution(page, info, 41, LEVEL41_LINES, LEVEL41_MAX_FRAMES, 'level41')


def sc_level42(page, info):
    # TASK-368: the flag is next to the start; the ball goes to the far side of the field and back (route predicate pred42)
    play_solution(page, info, 42, LEVEL42_LINES, LEVEL42_MAX_FRAMES, 'level42')


def sc_level43(page, info):
    # TASK-370: the portals are a decoy; the ball flies over their tower and comes back to the flag (route predicate pred43),
    # so no A->B teleport is required (via None) and none may happen
    play_solution(page, info, 43, LEVEL43_LINES, LEVEL43_MAX_FRAMES, 'level43', via=None)
    if info['play']['teleports']:
        raise RuntimeError('level43 won through the portals: %s' % info['play']['teleports'][:3])


def sc_level44(page, info):
    # TASK-372: a long drop into A gives B's stream the speed to cross the pit (route predicate pred44)
    play_solution(page, info, 44, LEVEL44_LINES, LEVEL44_MAX_FRAMES, 'level44')


def sc_level45(page, info):
    # TASK-390: two parallel lines carry B's stream through the tunnel and up into the bell (route predicate pred45)
    play_solution(page, info, 45, LEVEL45_LINES, LEVEL45_MAX_FRAMES, 'level45')


def sc_level46(page, info):
    # TASK-376: away from A, into B, out of A to the flag (route predicate pred46)
    play_solution(page, info, 46, LEVEL46_LINES, LEVEL46_MAX_FRAMES, 'level46', via=('B', 'A'))


def sc_level47(page, info):
    # TASK-378: over the flag, beyond the deck's end and back under it (route predicate pred47)
    play_solution(page, info, 47, LEVEL47_LINES, LEVEL47_MAX_FRAMES, 'level47')


def sc_level48(page, info):
    # TASK-380: up from the player's ramp and over the wall (route predicate pred48)
    play_solution(page, info, 48, LEVEL48_LINES, LEVEL48_MAX_FRAMES, 'level48')


def sc_level49(page, info):
    # TASK-382: the ball turns round at each of the player's three lines (route predicate pred49)
    play_solution(page, info, 49, LEVEL49_LINES, LEVEL49_MAX_FRAMES, 'level49')


def sc_level50(page, info):
    # TASK-384: the ball rolls over portal B on line 1, then goes into A (route predicate pred50)
    play_solution(page, info, 50, LEVEL50_LINES, LEVEL50_MAX_FRAMES, 'level50')


def sc_level51(page, info):
    # TASK-386: the teleport lifts the ball to the upper floor (route predicate pred51)
    play_solution(page, info, 51, LEVEL51_LINES, LEVEL51_MAX_FRAMES, 'level51')


def sc_level52(page, info):
    # TASK-388: two player lines make a funnel over the tiny portal A (route predicate pred52)
    play_solution(page, info, 52, LEVEL52_LINES, LEVEL52_MAX_FRAMES, 'level52')


def sc_level31(page, info):
    # TASK-332: srcId 31 allows 3 lines; the real-player 3-line win (TASK-331) replaces TASK-328's limit check
    play_solution(page, info, 31, LEVEL31_LINES, LEVEL31_MAX_FRAMES, 'level31')


# TASK-164 rim trap: the level 19 lines from the bug video (artifacts/ball-physics-bug.mp4). Before the fix the ball
# landed on the BACK of portal A's host line (the shelf y=450) next to a rim and shuttled between the rims forever.
# The ball must not be trapped within L19_RIM_FRAMES game frames (it may win or lose; this is not a solution).
L19_RIM_LINES = [((40, 400), (295, 750)), ((295, 750), (980, 240))]
L19_RIM_FRAMES = 900
# Per-frame hook on the real game loop: the shared rim-trap detector (tests/portal/rimtrap.py TRAP_JS) and the
# ball path (one point per physics frame) for the path strip.
L19_RIM_WATCH_JS = """() => { window.__rt = null; window.__rtPath = [];
    const g = gameMechanics;
    gameMechanics = function() { const on = physics && !editorMode; const n0 = portalState.teleports.length;
        const r = g();
        if (on) { if (!window.__rt) window.__rt = window.__rimtrap.detector(currentPortals() || []);
            const tp = portalState.teleports.length > n0;
            window.__rt.frame(tp, window.__l11Frames);
            window.__rtPath.push([Math.round(ball.posX * 10) / 10, Math.round(ball.posY * 10) / 10, tp ? 1 : 0]) }
        return r } }"""


def path_strip(png, path, portals, out):
    # The screenshot with the ball path (blue -> red over time, teleports as yellow dots) and a strip below it:
    # x (blue) and y (orange) of the ball per frame, plus each portal's centre band (grey, +-h+r+2 around it in x).
    from PIL import Image, ImageDraw
    im = Image.open(png).convert('RGB')
    W, H = im.size
    sx, sy = W / 1280.0, H / 800.0
    sh = 200
    out_im = Image.new('RGB', (W, H + sh), (16, 20, 34))
    out_im.paste(im, (0, 0))
    d = ImageDraw.Draw(out_im)
    n = max(1, len(path) - 1)
    for i in range(1, len(path)):
        a, b = path[i - 1], path[i]
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) > 200:
            continue  # teleport / restart jump
        c = (int(255 * i / n), 80, int(255 * (1 - i / n)))
        d.line([(a[0] * sx, a[1] * sy), (b[0] * sx, b[1] * sy)], fill=c, width=2)
    for p in path:
        if p[2]:
            d.ellipse([p[0] * sx - 5, p[1] * sy - 5, p[0] * sx + 5, p[1] * sy + 5], outline=(255, 230, 0), width=2)
    y0 = H + 10
    for P in portals:  # x band of each portal around its centre
        for v in (P['x'] - P['h'] - 12, P['x'] + P['h'] + 12):
            yy = y0 + (sh - 20) * (1 - v / 1280.0)
            d.line([(0, yy), (W, yy)], fill=(90, 90, 90), width=1)
    for k, col, scale in ((0, (80, 160, 255), 1280.0), (1, (255, 160, 60), 800.0)):
        pts = [(W * i / n, y0 + (sh - 20) * (1 - p[k] / scale)) for i, p in enumerate(path)]
        if len(pts) > 1:
            d.line(pts, fill=col, width=2)
    d.text((6, H + 2), 'x (blue) / y (orange) per frame, %d frames; grey: portal x bands' % len(path), fill=(220, 220, 220))
    out_im.save(out)


def sc_l19_rim_backside(page, info, out_dir=None):
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'portal'))
    from rimtrap import install
    install(page)
    place_and_start(page, info, 19, L19_RIM_LINES, 'l19_rim_backside', before_draw_js=L19_RIM_WATCH_JS)
    # TASK-273: with elastic contacts (TASK-270) this ball leaves the map at ~frame 780 (a loss is allowed here); the
    # restart turns physics off, so the frame counter stops: end the wait there too (same rule as l24_center_entry)
    page.wait_for_function("levelCompletedWindow || (window.__rt && window.__rt.trapped) || window.__l11Frames >= %d"
                           " || (window.__l11Frames > 0 && !physics)" % L19_RIM_FRAMES, timeout=180000, polling=100)
    r = page.evaluate("""() => ({trapped: window.__rt.trapped, trapFrame: window.__rt.trapFrame, restarted: !physics,
        trapPortal: window.__rt.trapPortal, frames: window.__l11Frames, levelCompleted: levelCompletedWindow,
        winFrame: window.__l11Win, teleports: portalState.teleports.map(t => t.from + '->' + t.to),
        hostHits: portalState.hostHits, rimHits: portalState.rimHits, ball: [ball.posX, ball.posY],
        portals: (currentPortals() || []).map(P => ({name: P.name, x: P.x, y: P.y, h: P.h}))})""")
    info['rimtrap'] = r
    info['_path'] = page.evaluate("window.__rtPath")
    frames(page)
    if r['trapped']:
        raise RuntimeError('l19_rim_backside: ball TRAPPED at frame %s near portal %s' % (r['trapFrame'], r['trapPortal']))


# TASK-172 exit overlap: on level 24 the shelf (60,360)->(1240,360) starts at portal B's centre. A ball entering A
# within ~r of A's centre would leave B with its centre on the shelf and slide inside it ('stuck in textures').
# These real-input lines send the ball into A within 5 px of its centre; the exit must be refused (blocked,
# reason 'overlap') and the shared embedded detector (tests/portal/embed.py EMBED_JS) must not fire within
# L24_CENTER_FRAMES game frames (the ball may win, lose or bounce; this is not a solution).
# TASK-251 (new roof (478,630)-(560,690)): the old backboard lines no longer reach A's centre; a short tip ramp off
# the start pad now drops the ball onto A within 5 px of the centre (blocked, s = 3.6) and the roof throws it left.
# TASK-273: under the elastic contacts (TASK-270) that ramp no longer reaches A's centre (no blocked exit); the scene's
# setup line was re-found (artifacts/TASK-273/tools/l24_center_search.py, 715 variants of the old line, 14 meet the
# precondition): the ball enters A at s = 0.46, exit refused for 'overlap'. The check itself is unchanged.
L24_CENTER_LINES = [((240, 486), (388, 504))]
L24_CENTER_FRAMES = 600
# Per-frame hook on the real game loop: the embedded detector and the ball path (one point per physics frame,
# blocked exits marked like teleports) for the path strip.
# Blocked records are collected per frame (an off-map ball restarts the level: physics off, portalState cleared).
L24_CENTER_WATCH_JS = """() => { window.__em = null; window.__emPath = []; window.__emBlocked = []; window.__emTeleports = [];
    const g = gameMechanics;
    gameMechanics = function() { const on = physics && !editorMode;
        const t0 = portalState.teleports.length, b0 = portalState.blockedExits;
        const r = g();
        if (on) { if (!window.__em) window.__em = window.__embed.detector();
            const kept = portalState.blockedExits >= b0 && portalState.teleports.length >= t0;   // no restart this frame
            if (kept) { for (const b of portalState.blocked.slice(b0)) window.__emBlocked.push(b);
                        for (const t of portalState.teleports.slice(t0)) window.__emTeleports.push(t) }
            const tp = kept && portalState.teleports.length + portalState.blockedExits > t0 + b0;
            window.__em.frame(window.__l11Frames);
            window.__emPath.push([Math.round(ball.posX * 10) / 10, Math.round(ball.posY * 10) / 10, tp ? 1 : 0]) }
        return r } }"""


def sc_l24_center_entry(page, info):
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'portal'))
    from embed import install
    install(page)
    place_and_start(page, info, 24, L24_CENTER_LINES, 'l24_center_entry', before_draw_js=L24_CENTER_WATCH_JS)
    # ends on the win, after L24_CENTER_FRAMES frames, or when the ball left the map (the level restarted, physics off)
    page.wait_for_function("levelCompletedWindow || window.__l11Frames >= %d || (window.__l11Frames > 0 && !physics)"
                           % L24_CENTER_FRAMES, timeout=180000, polling=100)
    r = page.evaluate("""() => ({embedded: window.__em.embedded, embedFrame: window.__em.embedFrame,
        embedFrames: window.__em.count, maxRun: window.__em.maxRun, frames: window.__l11Frames,
        levelCompleted: levelCompletedWindow, winFrame: window.__l11Win, physics,
        end: levelCompletedWindow ? 'won' : physics ? 'frames' : 'offmap',
        blockedExits: window.__emBlocked.length,
        blocked: window.__emBlocked.map(b => ({step: b.step, from: b.from, to: b.to, s: b.s, kind: b.kind,
            reason: b.reason, before: b.before, after: b.after})),
        teleports: window.__emTeleports.map(t => ({step: t.step, from: t.from, to: t.to, s: t.s, after: t.after})),
        ball: [ball.posX, ball.posY],
        portals: (currentPortals() || []).map(P => ({name: P.name, x: P.x, y: P.y, h: P.h}))})""")
    info['embed'] = r
    info['_path'] = page.evaluate("window.__emPath")
    frames(page)
    first = r['blocked'][0] if r['blocked'] else None
    ok_block = r['blockedExits'] >= 1 and any(b['reason'] == 'overlap' for b in r['blocked'])
    centre = first is not None and first['from'] == 'A' and abs(first['s']) < 5
    if not (ok_block and centre):
        raise RuntimeError('l24_center_entry: no overlap-blocked A entry within 5 px of the centre: blockedExits=%s first=%s'
                           % (r['blockedExits'], first))
    if r['embedded']:
        raise RuntimeError('l24_center_entry: ball EMBEDDED at frame %s (%s frames)' % (r['embedFrame'], r['embedFrames']))


# TASK-180 route map (drawing only). map: no progress; map_progress: new levels 1-7 + the first two extra-branch
# levels solved through window.mapDebug. Both write their entry into state.json (MAP_STATE) in the task dir.
MAP_STATE = {}
MAP_STATE_JS = """() => { const M = ROUTEMAP, a = routeAssign(levels), s = window.mapState;
    const solved = i => levels[i].unlock == 2;
    const expectedCoral = M.hops.filter(h => a[h[0]] !== undefined && a[h[1]] !== undefined && solved(a[h[0]]) && solved(a[h[1]])).length;
    let expectedNext = levels.findIndex(l => l.unlock != 2) + 1;
    return {drawMap, nLevels: levels.length, solvedNumbers: levels.map((l, i) => l.unlock == 2 ? i + 1 : 0).filter(n => n),
        solvedSrcIds: progressSolved(), next: s.next, expectedNext, coralHops: s.coralHops, expectedCoralHops: expectedCoral,
        hops: s.hops, lamps: s.lamps, flags: s.flags, platforms: s.platforms, obstacles: s.obstacles,
        obstaclesInData: M.obstacles.length, portals: s.portals, ball: s.ball, builds: s.builds,
        menuIconVisible: drawMenuIcon, menuIconRect, slots: s.slots} }"""


def map_open(page, info, solved_js):
    solved = page.evaluate(solved_js)
    nxt = page.evaluate("ids => window.mapDebug(ids)", solved)
    frames(page, 4)
    st = page.evaluate(MAP_STATE_JS)
    st['hookNext'] = nxt
    info['mapstate'] = st


def sc_map(page, info):
    map_open(page, info, "[]")


def sc_map_progress(page, info):
    map_open(page, info, """(() => { const ids = levels.slice(0, 7).map(l => l.srcId);
        const extra = levels.map((l, i) => i).filter(i => routeBranch(levels, i) === 'extra').slice(0, 2);
        return ids.concat(extra.map(i => levels[i].srcId)) })()""")


# TASK-181 route map input. Each scenario writes <scenario>.json (compact) into the task dir; run_scenario adds
# the page's console error count and the final pass.
MAP_INPUT_FILES = {'map_open': 'map_open.json', 'map_play': 'map_play.json', 'map_touch': 'map_touch.json',
                   'map_close': 'map_close.json'}
MAP_UI_JS = """() => ({drawMap, drawMenu, drawMenuIcon, levelCompletedWindow, physics, thisLevel,
    srcId: levels[thisLevel].srcId, playtest: !!playtestLevel})"""
# counts the real DOM input events reaching the page (capture phase, before the game's handlers)
INPUT_COUNTER_JS = """() => { window.__inputs = {click: 0, mousedown: 0, touchstart: 0, touchend: 0};
    for (const t in window.__inputs) document.addEventListener(t, () => ++window.__inputs[t], true) }"""
# play-order index 7 = level 8 (srcId 16 at TASK-177's order; srcId 18 since TASK-247 removed srcId 11 and 14, TASK-248)
MAP_PLAY_INDEX = 7
MAP_PLAY_SRC = 17  # TASK-300: index 7 of the TASK-299 LEVEL_ORDER is srcId 17


def slot_info(page, i):
    return page.evaluate("""i => { const a = routeAssign(levels); const id = Object.keys(a).find(k => a[k] === i);
        return {index: i, number: i + 1, srcId: levels[i].srcId, slot: id || null, box: id ? routeSlotBox(id) : null,
            point: routeLevelPoint(levels, i), hitAtPoint: routeLevelAt(levels, ...routeLevelPoint(levels, i))} }""", i)


def sc_map_open(page, info):
    frames(page)
    page.evaluate(INPUT_COUNTER_JS)
    open_menu(page)
    menu = page.evaluate(MAP_UI_JS)
    btn = page.evaluate(LEVELS_BUTTON_JS)
    click(page, *btn)
    frames(page, 3)
    st = page.evaluate(MAP_UI_JS)
    ms = page.evaluate("window.mapState && {next: mapState.next, platforms: mapState.platforms, flags: mapState.flags}")
    d = {'menuOpened': menu, 'levelsButton': btn, 'state': st, 'mapState': ms, 'inputs': page.evaluate("window.__inputs"),
         'gridGone': page.evaluate("typeof drawLevels === 'undefined' && typeof levelsRectCollision === 'undefined'")}
    d['pass'] = bool(menu['drawMenu'] and st['drawMap'] and not st['drawMenu'] and st['drawMenuIcon'] and d['gridGone']
                     and ms and ms['platforms'] == page.evaluate("levels.length"))
    info['mapinput'] = d


def map_play_common(page, info, tap):
    frames(page)
    page.evaluate(INPUT_COUNTER_JS)
    before = page.evaluate(MAP_UI_JS)
    if tap:  # the whole flow by touch: tap the menu icon, tap 'Levels'
        for pt in (page.evaluate("[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]"), page.evaluate(LEVELS_BUTTON_JS)):
            page.touchscreen.tap(*to_client(page, *pt))
            frames(page)
        opened = page.evaluate("window.__inputs")
    else:
        open_map(page)
        opened = None
    onMap = page.evaluate(MAP_UI_JS)
    si = slot_info(page, MAP_PLAY_INDEX)
    page.evaluate("() => { window.__inputs = {click: 0, mousedown: 0, touchstart: 0, touchend: 0} }")
    # TASK-182: first tap / click selects (card shown, level not started), the second one on the same level starts it
    selected = None
    for k in range(2):
        if tap:
            page.touchscreen.tap(*to_client(page, *si['point']))
            frames(page)
        else:
            click(page, *si['point'])
        if k == 0:
            selected = page.evaluate("() => Object.assign((" + MAP_UI_JS + ")(), {mapSel, card: window.mapCard && window.mapCard.i})")
    frames(page, 3)
    after = page.evaluate(MAP_UI_JS)
    inputs = page.evaluate("window.__inputs")
    d = {'before': before, 'openInputs': opened, 'onMap': onMap, 'slot': si, 'selected': selected, 'after': after, 'inputs': inputs,
         'levelLoaded': page.evaluate("({ball: [ball.posX, ball.posY], start: [curLevel().ballX, curLevel().ballY], linesK, nLines: lines.length})")}
    ok = (onMap['drawMap'] and si['slot'] is not None and si['hitAtPoint'] == MAP_PLAY_INDEX
          and after['thisLevel'] == MAP_PLAY_INDEX and after['srcId'] == MAP_PLAY_SRC
          and not after['drawMap'] and not after['drawMenu'] and not after['levelCompletedWindow']
          and after['drawMenuIcon'] and not after['playtest']
          and selected['drawMap'] and selected['mapSel'] == MAP_PLAY_INDEX and selected['card'] == MAP_PLAY_INDEX
          and selected['thisLevel'] == before['thisLevel'])
    if tap:  # the tap went through the touch handlers (no mouse click event)
        ok = ok and inputs['touchstart'] == 2 and inputs['touchend'] == 2 and inputs['click'] == 0 and opened == {
            'click': 0, 'mousedown': 0, 'touchstart': 2, 'touchend': 2}
    else:
        ok = ok and inputs['click'] == 2 and inputs['touchstart'] == 0
    d['pass'] = bool(ok)
    info['mapinput'] = d


def sc_map_play(page, info):
    map_play_common(page, info, tap=False)


def sc_map_touch(page, info):
    map_play_common(page, info, tap=True)


def sc_map_close(page, info):
    frames(page)
    open_map(page)
    onMap = page.evaluate(MAP_UI_JS)
    # a click on empty map space (between slots) does nothing
    empty = [40, 40]
    emptyHit = page.evaluate("p => routeLevelAt(levels, p[0], p[1])", empty)
    click(page, *empty)
    afterEmpty = page.evaluate(MAP_UI_JS)
    icon = page.evaluate("[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]")
    click(page, *icon)
    frames(page, 2)
    after = page.evaluate(MAP_UI_JS)
    # and the menu's 'resume' still works afterwards
    click(page, *page.evaluate(PAUSE_RESUME_JS))
    resumed = page.evaluate(MAP_UI_JS)
    d = {'onMap': onMap, 'emptyClick': {'point': empty, 'hit': emptyHit, 'after': afterEmpty}, 'menuIcon': icon,
         'after': after, 'resumed': resumed}
    d['pass'] = bool(onMap['drawMap'] and emptyHit == -1 and afterEmpty['drawMap'] and afterEmpty['thisLevel'] == onMap['thisLevel']
                     and not after['drawMap'] and after['drawMenu'] and not after['drawMenuIcon']
                     and after['thisLevel'] == onMap['thisLevel']
                     and not resumed['drawMenu'] and not resumed['drawMap'] and resumed['drawMenuIcon'])
    info['mapinput'] = d


# TASK-182 preview card. map_card_portal / map_card_plain: real mouse hover over a portal / non-portal level writes
# card_hover.json; map_card_edge: hover over the levels nearest each screen edge and corner, boxes.json + a composite
# map_card_edge.png (one tile per case, the per-case shots in card_edge/); card_play: click flow -> card_play.json.
CARD_FILES = {'map_card_portal': 'card_hover.json', 'map_card_plain': 'card_hover.json', 'map_card_edge': 'boxes.json',
              'card_play': 'card_play.json'}
CARD_HOVER = {}
# drawn card + an independent in-page recheck of its rects (overlap / on-screen / pointer direction)
CARD_STATE_JS = """() => { const c = window.mapCard; if (!c) return null;
    const ov = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
    const avoid = {menuIcon: c.menuIcon, flag: c.flag}; if (c.nextFlag) avoid.nextFlag = c.nextFlag;
    const hits = []; for (const k in avoid) { if (ov(c.body, avoid[k])) hits.push('body:' + k); if (ov(c.ptr, avoid[k])) hits.push('pointer:' + k) }
    const A = c.all, F = c.flag, t = c.tip;
    const dist = Math.hypot(Math.max(F[0] - t[0], 0, t[0] - F[2]), Math.max(F[1] - t[1], 0, t[1] - F[3]));
    const dir = c.side === 'above' ? t[1] > c.body[3] && t[1] < F[1] : c.side === 'below' ? t[1] < c.body[1] && t[1] > F[3]
        : c.side === 'right' ? t[0] < c.body[0] && t[0] > F[2] : t[0] > c.body[2] && t[0] < F[0];
    const along = (c.side === 'above' || c.side === 'below') ? (t[0] > F[0] && t[0] < F[2]) : (t[1] > F[1] && t[1] < F[3]);
    return {i: c.i, n: c.n, srcId: c.srcId, slot: c.slot, side: c.side, card: c.body, pointer: {tip: t, base: c.base, box: c.ptr},
        cardWithPointer: A, menuIcon: c.menuIcon, flag: c.flag, nextSlot: c.nextSlot, nextFlag: c.nextFlag,
        overlaps: hits.length, overlapList: hits, layoutOverlaps: c.overlaps,
        onscreen: A[0] >= 0 && A[1] >= 0 && A[2] <= GAME_W && A[3] <= GAME_H,
        pointsAtFlag: dir && along && dist <= 4, tipToFlag: dist,
        mapSel, mapHover, cursor: canvas.style.cursor, info: window.mapCardInfo, drawMap, thisLevel} }"""


def hover_level(page, i):
    pt = page.evaluate(LEVEL_POINT_JS, i)
    move(page, *pt)
    frames(page, 3)
    return pt


def card_hover(page, info, want_portal):
    frames(page)
    open_map(page)
    i = page.evaluate("p => levels.findIndex((l, i) => i >= 2 && !!(l.portals && l.portals.length) === p)", want_portal)
    before = page.evaluate("({card: window.mapCard, cursor: canvas.style.cursor})")
    pt = hover_level(page, i)
    st = page.evaluate(CARD_STATE_JS)
    d = {'level': i, 'number': i + 1, 'portalLevel': want_portal, 'point': pt, 'beforeHover': before, 'card': st}
    d['pass'] = bool(before['card'] is None and st and st['i'] == i and st['info']['i'] == i
                     and st['info']['badge'] == want_portal and st['info']['glyphs'] == page.evaluate("i => levels[i].lineK", i)
                     and st['info']['thumb']['lines'] > 0 and st['overlaps'] == 0 and st['onscreen'] and st['pointsAtFlag']
                     and st['drawMap'] and st['thisLevel'] == 0 and st['mapSel'] == -1 and st['cursor'] == 'pointer')
    info['card'] = d


def sc_map_card_portal(page, info):
    card_hover(page, info, True)


def sc_map_card_plain(page, info):
    card_hover(page, info, False)


EDGE_JS = """() => { const a = routeAssign(levels), ids = Object.keys(a), S = ROUTEMAP.slots;
    const pick = (f, best) => ids.reduce((m, id) => (m === null || best(f(id), f(m))) ? id : m, null);
    const lt = (x, y) => x < y, gt = (x, y) => x > y, X = id => S[id][0], Y = id => S[id][1];
    const want = {left: pick(X, lt), right: pick(X, gt), top: pick(Y, lt), bottom: pick(Y, gt),
        topLeft: pick(id => X(id) + Y(id), lt), topRight: pick(id => X(id) - Y(id), gt),
        bottomLeft: pick(id => X(id) - Y(id), lt), bottomRight: pick(id => X(id) + Y(id), gt)};
    const out = {}; for (const k in want) { const id = want[k]; (out[id] = out[id] || {slot: id, i: a[id], edges: []}).edges.push(k) }
    return Object.values(out) }"""


def sc_map_card_edge(page, info):
    frames(page)
    open_map(page)
    cases = page.evaluate(EDGE_JS)
    edge_dir = os.path.join(OUT_DIR, 'card_edge')
    os.makedirs(edge_dir, exist_ok=True)
    shots = []
    for c in cases:
        move(page, 20, 400)  # leave the previous level first
        frames(page)
        c['point'] = hover_level(page, c['i'])
        c['state'] = page.evaluate(CARD_STATE_JS)
        f = os.path.join(edge_dir, 'edge_%s.png' % c['slot'])
        page.screenshot(path=f)
        shots.append((f, '%s n%d %s' % (c['slot'], c['i'] + 1, '/'.join(c['edges']))))
    # every level's card by the same rule (no hover), as a wider check
    allc = page.evaluate("() => mapCardCheck().map(c => ({i: c.i, slot: c.slot, side: c.side, overlaps: c.overlaps, onscreen: c.all[0] >= 0 && c.all[1] >= 0 && c.all[2] <= GAME_W && c.all[3] <= GAME_H}))")
    d = {'cases': cases, 'edgesCovered': sorted({e for c in cases for e in c['edges']}), 'allLevels': {
        'count': len(allc), 'maxOverlaps': max(c['overlaps'] for c in allc), 'allOnscreen': all(c['onscreen'] for c in allc),
        'sides': {k: sum(1 for c in allc if c['side'] == k) for k in ('above', 'right', 'left', 'below')}, 'levels': allc}}
    d['pass'] = bool(len(cases) >= 4 and len(d['edgesCovered']) == 8 and all(
        c['state'] and c['state']['i'] == c['i'] and c['state']['overlaps'] == 0 and c['state']['layoutOverlaps'] == 0
        and c['state']['onscreen'] and c['state']['pointsAtFlag'] for c in cases)
        and d['allLevels']['maxOverlaps'] == 0 and d['allLevels']['allOnscreen'] and len(allc) == page.evaluate("levels.length"))
    info['card'] = d
    info['_composite'] = shots


def composite(shots, out):
    from PIL import Image, ImageDraw
    tiles = [Image.open(f).convert('RGB') for f, _ in shots]
    tw, th = tiles[0].width // 2, tiles[0].height // 2
    cols = 2 if len(tiles) <= 4 else 3
    rows = (len(tiles) + cols - 1) // cols
    img = Image.new('RGB', (cols * tw, rows * th), (0, 0, 0))
    dr = ImageDraw.Draw(img)
    for k, (t, (_, label)) in enumerate(zip(tiles, shots)):
        x, y = (k % cols) * tw, (k // cols) * th
        img.paste(t.resize((tw, th)), (x, y))
        dr.rectangle([x, y, x + tw - 1, y + th - 1], outline=(90, 90, 90))
        dr.text((x + 8, y + th - 18), label, fill=(255, 255, 0))
    img.save(out)


def sc_card_play(page, info):
    frames(page)
    page.evaluate(INPUT_COUNTER_JS)
    j, k = MAP_PLAY_INDEX, MAP_PLAY_INDEX + 5
    ui = "() => Object.assign((" + MAP_UI_JS + ")(), {mapSel, card: window.mapCard && window.mapCard.i, play: window.mapCard && window.mapCard.play})"
    # A: first click selects (card, not started), then a click on the card's play button starts it
    open_map(page)
    a0 = page.evaluate(ui)
    pa = page.evaluate(LEVEL_POINT_JS, j)
    click(page, *pa)
    frames(page)
    a1 = page.evaluate(ui)
    cardA = page.evaluate(CARD_STATE_JS)
    move(page, a1['play'][0], a1['play'][1])  # travel to the play button: the card stays
    frames(page)
    a2 = page.evaluate(ui)
    a2['cursor'] = page.evaluate("canvas.style.cursor")
    click(page, a1['play'][0], a1['play'][1])
    frames(page, 3)
    a3 = page.evaluate(ui)
    # B: a first click selects level k, a second click on it starts it
    open_map(page)
    b0 = page.evaluate(ui)
    pb = page.evaluate(LEVEL_POINT_JS, k)
    click(page, *pb)
    frames(page)
    b1 = page.evaluate(ui)
    click(page, *pb)
    frames(page, 3)
    b2 = page.evaluate(ui)
    # C: a click on empty map space clears the selection without starting anything
    open_map(page)
    click(page, *page.evaluate(LEVEL_POINT_JS, j))
    c1 = page.evaluate(ui)
    click(page, 40, 40)
    c2 = page.evaluate(ui)
    d = {'playButton': {'level': j, 'point': pa, 'onMap': a0, 'afterFirstClick': a1, 'card': cardA, 'hoverPlay': a2, 'afterPlay': a3},
         'secondClick': {'level': k, 'point': pb, 'onMap': b0, 'afterFirstClick': b1, 'afterSecondClick': b2},
         'emptyClick': {'selected': c1, 'after': c2}, 'inputs': page.evaluate("window.__inputs")}
    d['firstClickShowsCardNotStarted'] = bool(a1['drawMap'] and a1['mapSel'] == j and a1['card'] == j and a1['thisLevel'] == a0['thisLevel'] == 0)
    d['playStarts'] = bool(a2['card'] == j and a2['cursor'] == 'pointer' and a3['thisLevel'] == j and not a3['drawMap'] and not a3['drawMenu'])
    d['secondClickFirstNotStarted'] = bool(b1['drawMap'] and b1['mapSel'] == k and b1['card'] == k and b1['thisLevel'] == j)
    d['secondClickStarts'] = bool(b2['thisLevel'] == k and not b2['drawMap'] and not b2['drawMenu'] and b2['srcId'] == page.evaluate("i => levels[i].srcId", k))
    d['emptyClears'] = bool(c1['mapSel'] == j and c2['mapSel'] == -1 and c2['drawMap'] and c2['thisLevel'] == k)
    d['pass'] = bool(d['firstClickShowsCardNotStarted'] and d['playStarts'] and d['secondClickFirstNotStarted']
                     and d['secondClickStarts'] and d['emptyClears'] and cardA and cardA['overlaps'] == 0)
    info['card'] = d


# TASK-185: the player's lines per level (js/linestore.js, key bp.lines.v1 through PLATFORM.storage).
# Each lines_* scenario puts one record (state dumps + pass) into LINES; run_scenario adds the page's console
# error count and rewrites lines.json (all records of this run) after every lines_* scenario.
LINES = {}
LINES_STATE_JS = """async () => { const L = levels[thisLevel];
    const stored = (await PLATFORM.storage.getMany([LINES_STORE]))[LINES_STORE];
    let entry = null; try { entry = JSON.parse(stored)[L.srcId] || null } catch (e) { entry = 'unparsable' }
    return {thisLevel, srcId: L.srcId, lineK: L.lineK, linesK, nLevelLines: L.lines.length,
        player: lines.filter(l => l.type == 'player').map(l => [l.posX, l.posY, l.posX2, l.posY2]),
        ball: [ball.posX, ball.posY], ballStart: [L.ballX, L.ballY], ballSpeed: [ball.speedX, ball.speedY],
        physics, levelStarted, levelCompletedWindow, drawMenu, drawMap, sha: levelGeometrySha(L), entry,
        platformId: PLATFORM.getPlatformId()} }"""
LINE_X = ((700, 600), (900, 640))   # level 1 (srcId 1): away from the ball's start (512, 125)
LINE_Y = ((300, 700), (460, 730))
LINE_L2 = ((700, 500), (900, 520))  # play-order level 2 (srcId 2; TASK-300: srcId 3 in the TASK-299 LEVEL_ORDER)
PLAY_ICON_JS = "[menuIconRect[0][0] - 73 + 31, menuIconRect[0][1] + 31]"


def lines_state(page):
    return page.evaluate(LINES_STATE_JS)


def draw_seg(page, seg):
    # one player line with real input (click, move, click); returns the lines the game placed
    (x1, y1), (x2, y2) = seg
    n0 = page.evaluate("lines.filter(l => l.type == 'player').length")
    click(page, x1, y1)
    move(page, x2, y2)
    frames(page)
    click(page, x2, y2)
    st = lines_state(page)
    if len(st['player']) != n0 + 1:
        raise RuntimeError('line %s not placed: %s' % (seg, st['player']))
    return st


def pause_if_running(page):
    if page.evaluate("physics"):
        click(page, *page.evaluate(PLAY_ICON_JS))  # the play box toggles physics off (no win, no off-map reset)


def same_lines(a, b, eps=1e-6):
    return len(a) == len(b) and all(abs(p - q) <= eps for u, v in zip(a, b) for p, q in zip(u, v))


def reload_page(page):
    page.reload()
    page.wait_for_load_state('load')
    page.wait_for_function(BOOT_JS)
    frames(page, 3)


def lines_out(info, name, data):
    info['lines'] = data
    LINES[name] = data


def sc_lines_draft_restore(page, info):
    pick_level(page, 0)
    drawn = draw_seg(page, LINE_X)
    pause_if_running(page)
    pick_level(page, 1)
    other = lines_state(page)
    pick_level(page, 0)
    back = lines_state(page)
    d = {'drawn': drawn, 'level2': other, 'back': back}
    d['pass'] = bool(drawn['srcId'] == 1 and other['srcId'] == 3 and other['player'] == [] and back['srcId'] == 1
                     and same_lines(back['player'], drawn['player']) and back['linesK'] == len(drawn['player']) == drawn['linesK']
                     and back['entry'] and same_lines(back['entry']['draft'], drawn['player']) and back['entry']['passed'] is None
                     and back['linesK'] <= back['lineK'])
    lines_out(info, 'lines_draft_restore', d)


def sc_lines_reload(page, info):
    pick_level(page, 0)
    drawn = draw_seg(page, LINE_X)
    pause_if_running(page)
    pick_level(page, 1)
    drawn2 = draw_seg(page, LINE_L2)
    pause_if_running(page)
    reload_page(page)
    boot = lines_state(page)  # boot opens level 1 (thisLevel 0) with its saved lines
    pick_level(page, 1)
    back2 = lines_state(page)
    d = {'drawn': drawn, 'drawnLevel2': drawn2, 'afterReload': boot, 'afterReloadLevel2': back2}
    d['pass'] = bool(boot['srcId'] == 1 and same_lines(boot['player'], drawn['player']) and boot['linesK'] == len(drawn['player'])
                     and back2['srcId'] == 3 and same_lines(back2['player'], drawn2['player'])
                     and back2['linesK'] == len(drawn2['player']) and not boot['physics'] and not boot['levelStarted'])
    lines_out(info, 'lines_reload', d)


def bin_click(page):
    # select the (only) player line by clicking its midpoint, then click the bin
    mid = page.evaluate("(() => { const l = lines.find(l => l.type == 'player'); return [(l.posX + l.posX2) / 2, (l.posY + l.posY2) / 2] })()")
    click(page, *mid)
    if page.evaluate("playerSel") is None:
        raise RuntimeError('player line not selected')
    click(page, *page.evaluate("binCenter(lines[playerSel])"))


def sc_lines_passed_restore(page, info):
    pick_level(page, 0)
    x = draw_seg(page, LINE_X)
    # real win through gameMechanics' flagCollision with line X on the field (as win_level_src)
    page.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0; physics = true }")
    page.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
    frames(page, 3)
    won = lines_state(page)
    # completion window 'restart': ball reset, line X kept and editable
    click(page, *page.evaluate(WIN_RESTART_JS))
    restarted = lines_state(page)
    bin_click(page)  # delete X
    deleted = lines_state(page)
    y = draw_seg(page, LINE_Y)  # change to Y, not won
    pause_if_running(page)
    changed = lines_state(page)
    pick_level(page, 1)
    pick_level(page, 0)
    back = lines_state(page)
    d = {'drawnX': x, 'won': won, 'restarted': restarted, 'deleted': deleted, 'drawnY': y, 'changed': changed, 'back': back}
    d['pass'] = bool(won['levelCompletedWindow'] and won['entry'] and same_lines(won['entry']['passed'], x['player'])
                     and same_lines(restarted['player'], x['player']) and deleted['player'] == [] and deleted['linesK'] == 0
                     and same_lines(deleted['entry']['draft'], []) and not changed['levelCompletedWindow']
                     and same_lines(changed['entry']['draft'], y['player']) and not same_lines(x['player'], y['player'])
                     and same_lines(back['player'], x['player']) and back['linesK'] == len(x['player']))
    lines_out(info, 'lines_passed_restore', d)


def sc_lines_restart_keeps(page, info):
    pick_level(page, 0)
    drawn = draw_seg(page, LINE_X)  # lineK 1: the last line starts the run
    frames(page, 20)
    running = lines_state(page)
    # HUD restart box (visible once a run started)
    r = page.evaluate("restartIconRect()")
    click(page, r[0] + r[2] / 2, r[1] + r[3] / 2)
    hud = lines_state(page)
    click(page, *page.evaluate(PLAY_ICON_JS))  # run again, then the pause menu 'restart' (i = 1)
    frames(page, 20)
    running2 = lines_state(page)
    open_menu(page)
    click(page, *page.evaluate(PAUSE_RESTART_JS))
    menu = lines_state(page)
    def ok(s):
        return (same_lines(s['player'], drawn['player']) and s['linesK'] == drawn['linesK'] and s['ball'] == s['ballStart']
                and s['ballSpeed'] == [0, 0] and not s['physics'] and not s['levelStarted'] and not s['drawMenu'])
    d = {'drawn': drawn, 'running': running, 'afterHudRestart': hud, 'running2': running2, 'afterMenuRestart': menu}
    d['pass'] = bool(running['ball'] != running['ballStart'] and running2['ball'] != running2['ballStart'] and ok(hud) and ok(menu))
    lines_out(info, 'lines_restart_keeps', d)


def sc_lines_sha_mismatch(page, info):
    pick_level(page, 0)
    drawn = draw_seg(page, LINE_X)
    pause_if_running(page)
    pick_level(page, 1)
    drawn2 = draw_seg(page, LINE_L2)
    pause_if_running(page)
    # tamper level 1's sha in storage (through the facade); level 2's entry stays valid
    tampered = page.evaluate("""async () => { const v = JSON.parse((await PLATFORM.storage.getMany([LINES_STORE]))[LINES_STORE]);
        v[1].sha = 'deadbeef'; await PLATFORM.storage.setMany({[LINES_STORE]: JSON.stringify(v)}); return v }""")
    reload_page(page)
    l1 = lines_state(page)
    pick_level(page, 1)
    l2 = lines_state(page)
    d = {'drawn': drawn, 'drawnLevel2': drawn2, 'tamperedStore': tampered, 'level1': l1, 'level2': l2}
    d['pass'] = bool(tampered['1']['sha'] == 'deadbeef' and l1['srcId'] == 1 and l1['entry']['sha'] != l1['sha']
                     and l1['player'] == [] and l1['linesK'] == 0
                     and l2['srcId'] == 3 and same_lines(l2['player'], drawn2['player']))
    lines_out(info, 'lines_sha_mismatch', d)


def sc_lines_storage_blocked(page, info):
    # the backend's setMany throws from now on (the facade falls back with a console.warn, never an error)
    page.evaluate("() => { PLATFORM_BACKEND.storage.setMany = function() { throw new Error('blocked by test') } }")
    probe = page.evaluate("() => { try { PLATFORM_BACKEND.storage.setMany({}); return 'no throw' } catch (e) { return 'throws: ' + e.message } }")
    pick_level(page, 0)
    drawn = draw_seg(page, LINE_X)
    pause_if_running(page)
    pick_level(page, 1)
    pick_level(page, 0)
    back = lines_state(page)  # in-memory copy still restores the lines this session
    page.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0; physics = true }")
    page.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
    won = lines_state(page)
    page.evaluate(LOOP_COUNTER_JS)
    frames(page, 10)
    f1 = page.evaluate("window.__loopFrames")
    d = {'backendProbe': probe, 'drawn': drawn, 'back': back, 'won': won, 'frameCount': [0, f1], 'gameRunning': f1 > 0}
    d['pass'] = bool(probe.startswith('throws') and same_lines(back['player'], drawn['player']) and won['levelCompletedWindow']
                     and d['gameRunning'])
    lines_out(info, 'lines_storage_blocked', d)


def lines_tag_rewriter(tb, backend):
    # one-argument handler (Playwright passes the request too when the handler takes two arguments)
    tag = tb.backend_tag(backend)

    def rewrite(route):
        resp = route.fetch()
        route.fulfill(response=resp, body=resp.text().replace(tb.LOCAL_TAG, tag))
    return rewrite


def sc_lines_backends(page, info):
    # every platform backend (tests/platform/test_backends.py tag rewrite over a local http server):
    # draw on level 1, reload, level 1 comes back with the line
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'platform'))
    import test_backends as tb
    from functools import partial
    from http.server import ThreadingHTTPServer
    from threading import Thread
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(tb.QuietHandler, directory=ROOT))
    Thread(target=server.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % server.server_port
    out = []
    try:
        for backend in tb.BACKENDS:
            ctx = page.context.browser.new_context(viewport=VIEWPORT)
            errors = []
            try:
                ctx.route('**/index.html', lines_tag_rewriter(tb, backend))
                p = ctx.new_page()
                p.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
                p.on('pageerror', lambda e: errors.append(str(e)))
                p.goto(url)
                p.wait_for_function(tb.READY, timeout=15000)
                frames(p)
                pick_level(p, 0)
                drawn = draw_seg(p, LINE_X)
                pause_if_running(p)
                reload_page(p)
                p.wait_for_function(tb.READY, timeout=15000)
                back = lines_state(p)
                r = {'backend': backend, 'platformId': back['platformId'], 'drawn': drawn['player'], 'restored': back['player'],
                     'linesK': back['linesK'], 'consoleErrors': len(errors), 'errors': errors}
            except Exception as e:
                r = {'backend': backend, 'exception': '%s: %s' % (type(e).__name__, str(e).splitlines()[0] if str(e) else ''),
                     'consoleErrors': len(errors), 'errors': errors}
            finally:
                ga_close.close_context(ctx)
            r['pass'] = bool('exception' not in r and r['platformId'] == backend and r['drawn']
                             and same_lines(r['restored'], r['drawn']) and r['linesK'] == len(r['drawn']) and not errors)
            out.append(r)
    finally:
        server.shutdown()
        server.server_close()
    d = {'backends': out, 'nPass': sum(r['pass'] for r in out)}
    d['pass'] = bool(len(out) == 5 and all(r['pass'] for r in out))
    lines_out(info, 'lines_backends', d)



# TASK-187: '3x speed' HUD box (UI + state; speed itself is TASK-188). speed_* scenarios add one record each to SPEED
# (written to speed.json by run_scenario with the page's final console error count).
SPEED = {}
SPEED_STATE_JS = """async () => ({speedMul, visible: speedIconVisible(), restartVisible: restartIconVisible(),
    rect: speedIconRect(), restartRect: restartIconRect(), levelStarted, physics, line: !!line,
    nPlayer: lines.filter(l => l.type == 'player').length, linesK,
    stored: (await PLATFORM.storage.getMany([SPEED_STORE]))[SPEED_STORE]})"""
# counts drawSpeedIcon calls (draw.js calls it through the global name every frame while visible)
SPEED_DRAW_COUNTER_JS = """() => { if (window.__speedDraws === undefined) { window.__speedDraws = 0; const f = drawSpeedIcon;
    drawSpeedIcon = function() { ++window.__speedDraws; return f.apply(this, arguments) } } return window.__speedDraws }"""


def speed_state(page):
    return page.evaluate(SPEED_STATE_JS)


def speed_run(page):
    # level 1 (srcId 1, lineK 1): one player line with real input, then the run (the last line starts it; the play box
    # is clicked only if it did not); a few frames so the ball is moving but still on the map
    if page.evaluate("levels[thisLevel].srcId") != 1:
        pick_level(page, page.evaluate("levelBySrc(1)"))
    draw_seg(page, LINE_X)
    if not page.evaluate("levelStarted"):
        click(page, *page.evaluate(PLAY_ICON_JS))
    frames(page, 4)
    st = speed_state(page)
    if not (st['levelStarted'] and st['visible']):
        raise RuntimeError('run not started / speed box hidden: %s' % st)
    return st


def speed_click(page):
    r = page.evaluate("speedIconRect()")
    click(page, r[0] + r[2] / 2, r[1] + r[3] / 2)
    return speed_state(page)


def speed_out(info, name, data):
    info['speed'] = data
    SPEED[name] = data


def sc_speed_off(page, info):
    st = speed_run(page)
    # '3x' label ink box in logical px (same font / anchor as drawSpeedIcon), excluded from the arrow bbox in centre.json
    label = page.evaluate("""() => { const r = speedIconRect(); ctx.save(); ctx.font = '23px ' + THEME.fontStack;
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; const m = ctx.measureText('3x'); ctx.restore();
        const x = r[0] + 48, y = r[1] + 49;
        return [x - m.actualBoundingBoxLeft, y - m.actualBoundingBoxAscent, x + m.actualBoundingBoxRight, y + m.actualBoundingBoxDescent] }""")
    speed_out(info, 'speed_off', {'state': st, 'label': label, 'pass': bool(st['speedMul'] == 1 and st['visible'])})


def sc_speed_on(page, info):
    speed_run(page)
    st = speed_click(page)
    speed_out(info, 'speed_on', {'state': st, 'pass': bool(st['speedMul'] == 3 and st['visible'] and st['stored'] == '3')})


def sc_speed_toggle(page, info):
    run = speed_run(page)
    r = run['rect']
    # TASK-188: 3x really runs 3x faster, so the level-1 ball would leave the map (run over, box hidden) before the
    # last tap; pause the run with the play box first (levelStarted stays true, the speed box stays visible)
    click(page, *page.evaluate(PLAY_ICON_JS))
    frames(page)
    if page.evaluate("physics") or not speed_state(page)['visible']:
        raise RuntimeError('speed_toggle: run not paused / speed box hidden')
    one = speed_click(page)   # mouse click: 1 -> 3
    two = speed_click(page)   # mouse click: 3 -> 1
    # the same with two touch taps (touchstart + touchend inside TAP_SLOP -> handleClick)
    tx, ty = to_client(page, r[0] + r[2] / 2, r[1] + r[3] / 2)
    page.touchscreen.tap(tx, ty)
    frames(page)
    tap1 = speed_state(page)
    page.touchscreen.tap(tx, ty)
    frames(page)
    tap2 = speed_state(page)
    seq = [run, one, two, tap1, tap2]
    d = {'mouse': [s['speedMul'] for s in seq[:3]], 'touch': [two['speedMul'], tap1['speedMul'], tap2['speedMul']],
         'nPlayer': [s['nPlayer'] for s in seq], 'lineStarted': [s['line'] for s in seq],
         'stored': [s['stored'] for s in seq], 'rect': r, 'restartRect': run['restartRect']}
    d['gapPx'] = run['restartRect'][0] - (r[0] + r[2])
    d['pass'] = bool(d['mouse'] == [1, 3, 1] and d['touch'] == [1, 3, 1] and len(set(d['nPlayer'])) == 1
                     and not any(d['lineStarted']) and d['stored'][1:] == ['3', '1', '3', '1']
                     and r[2] == r[3] == 63 and d['gapPx'] == 10 and r[0] == run['restartRect'][0] - 73)
    speed_out(info, 'speed_toggle', d)


def bright_count(page, rect):
    # screenshot of the rect (CSS px clip, device pixels in the PNG): pixels with every channel > 160
    from PIL import Image
    import io
    x1, y1 = to_client(page, rect[0] + 3, rect[1] + 3)
    x2, y2 = to_client(page, rect[0] + rect[2] - 3, rect[1] + rect[3] - 3)
    im = Image.open(io.BytesIO(page.screenshot(clip={'x': x1, 'y': y1, 'width': x2 - x1, 'height': y2 - y1}))).convert('RGB')
    return sum(1 for p in im.getdata() if min(p) > 160)


def sc_speed_hidden(page, info):
    if page.evaluate("levels[thisLevel].srcId") != 1:
        pick_level(page, page.evaluate("levelBySrc(1)"))
    page.evaluate(SPEED_DRAW_COUNTER_JS)
    frames(page, 3)
    before = speed_state(page)
    r = before['rect']
    draws0 = page.evaluate("window.__speedDraws")
    hiddenBright = bright_count(page, r)
    clicked = speed_click(page)  # before the run: no toggle (the box is not there)
    page.keyboard.press('Escape')
    page.evaluate("() => { line = false; bounce.cancel(); levelChoosed(thisLevel) }")  # drop a line the click may have started
    frames(page)
    shown = speed_run(page)
    page.evaluate("() => { window.__speedDraws = 0 }")
    frames(page, 3)
    draws1 = page.evaluate("window.__speedDraws")
    shownBright = bright_count(page, r)
    d = {'before': before, 'drawCallsHidden': draws0, 'brightHidden': hiddenBright, 'afterClickHidden': clicked,
         'shown': shown, 'drawCallsShown': draws1, 'brightShown': shownBright}
    d['pass'] = bool(not before['visible'] and not before['levelStarted'] and draws0 == 0 and hiddenBright == 0
                     and clicked['speedMul'] == 1 and clicked['stored'] is None
                     and shown['visible'] and draws1 > 0 and shownBright > 100)
    speed_out(info, 'speed_hidden', d)


def sc_speed_reload(page, info):
    speed_run(page)
    on = speed_click(page)
    reload_page(page)
    after = speed_state(page)
    d = {'set': on, 'afterReload': after}
    d['pass'] = bool(on['speedMul'] == 3 and on['stored'] == '3' and after['speedMul'] == 3 and after['stored'] == '3')
    speed_out(info, 'speed_reload', d)


# TASK-191: level telemetry (js/telemetry.js) with the none analytics backend. The scenario opens its own context on a
# local http server whose index.html has the GameAnalytics SDK tag dropped and the gameanalytics backend tag swapped for
# analytics/backends/none.js (tests/platform/test_analytics.py), plays the script in tests/visual/telemetry_expected_levels.json
# with real input, compares the filtered ANALYTICS.debugLog with the expected list, reloads and reads bp.stats.v1.
# Writes sequence_levels.json (TASK-192; was sequence.json) and counters.json (compact) next to the screenshots.
TELEMETRY_EXPECTED = os.path.join(ROOT, 'tests', 'visual', 'telemetry_expected_levels.json')
TELEMETRY_LOG_JS = """() => ANALYTICS.debugLog.filter(e => e.fn == 'addProgressionEvent'
    || (e.fn == 'addDesignEvent' && String(e.args[0]).startsWith('level:')))
    .map(e => e.fn == 'addProgressionEvent' ? [e.fn, e.args[0], e.args[1]] : [e.fn, e.args[0], e.args[1] ?? null])"""


def telemetry_match(actual, expected):
    if len(actual) != len(expected):
        return False
    for a, e in zip(actual, expected):
        if e[2] == 'time>0':
            if a[:2] != e[:2] or not (isinstance(a[2], (int, float)) and a[2] > 0):
                return False
        elif a != e:
            return False
    return True


def telemetry_run(p):
    # a run: the last line starts it, else the play box
    if not p.evaluate("levelStarted && physics"):
        click(p, *p.evaluate(PLAY_ICON_JS))
    if not p.evaluate("levelStarted && physics"):
        raise RuntimeError('run did not start')


# Full ANALYTICS.debugLog of each telemetry scenario ([fn, ...args]); telemetry_ui computes coverage.json from both
TELEMETRY_LOGS = {}
FULL_LOG_JS = "() => ANALYTICS.debugLog.map(e => [e.fn, ...e.args.map(a => a === undefined ? null : a)])"


# TASK-193: tests/platform/live_check.py sets these to run telemetry_ui with the committed gameanalytics backend
# (index.html unchanged) and js/buildinfo.js stamped with TELEMETRY_BUILD; the defaults keep the none backend
TELEMETRY_BACKEND = 'none'
TELEMETRY_BUILD = None
TELEMETRY_PAGE_HOOK = None  # called with the new page before the first load (live_check: request/response capture)
TELEMETRY_CLOSE_HOOK = None  # called with the page before its context closes (live_check: wait for the relay answers)
TELEMETRY_STEP_HOOK = None  # telemetry_ui / telemetry_editor: called with (page, step name) after each step (live_check: timed SDK sends)


@contextlib.contextmanager
def telemetry_page(page, errors, init=None, boot_timeout=15000, wait_boot=True, viewport=None, **ctx_options):
    # own context on a local http server; index.html with the GA SDK tag dropped and the none backend swapped in
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'platform'))
    import test_analytics as ta
    from functools import partial
    from http.server import ThreadingHTTPServer
    from threading import Thread
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(ta.QuietHandler, directory=ROOT))
    Thread(target=server.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % server.server_port

    def rewrite(route):
        resp = route.fetch()
        body = resp.text().replace(ta.SDK_TAG + '\n', '').replace(ta.GA_TAG, ta.NONE_TAG)
        route.fulfill(response=resp, body=body)

    def buildinfo(route):
        resp = route.fetch()
        route.fulfill(response=resp, body=ta.stamp_build.stamped(resp.text(), TELEMETRY_BUILD))
    ctx = page.context.browser.new_context(viewport=viewport or VIEWPORT, **ctx_options)  # TASK-338: viewport
    try:
        if TELEMETRY_BACKEND == 'none':
            ctx.route('**/index.html', rewrite)
        if TELEMETRY_BUILD:
            ctx.route('**/js/buildinfo.js', buildinfo)
        p = ctx.new_page()
        if TELEMETRY_PAGE_HOOK:
            TELEMETRY_PAGE_HOOK(p)
        p.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        p.on('pageerror', lambda e: errors.append(str(e)))
        if init:  # TASK-238: page.clock / CDP throttling before the first load
            init(p)
        p.goto(url)
        if wait_boot:  # TASK-240: False = the caller drives boot (a paused page.clock: no page rAF runs by itself)
            p.wait_for_function(BOOT_JS, timeout=boot_timeout)
            frames(p)
        yield p
        if TELEMETRY_CLOSE_HOOK:
            TELEMETRY_CLOSE_HOOK(p)
    finally:
        ga_close.close_context(ctx)  # TASK-284: pagehide flush, then the relay requests answer
        server.shutdown()
        server.server_close()


def sc_telemetry_levels(page, info):
    with open(TELEMETRY_EXPECTED) as f:
        want = json.load(f)
    errors, steps = [], []
    with telemetry_page(page, errors) as p:
        backend = p.evaluate("ANALYTICS_BACKEND.backendId")

        def step(name):
            steps.append({'step': name, 'srcId': p.evaluate("levels[thisLevel].srcId"),
                          'attempt': p.evaluate("TELEMETRY.attempt() && TELEMETRY.attempt().n")})
        step('boot')
        if p.evaluate("levels[thisLevel].srcId") != 1:
            raise RuntimeError('boot did not open srcId 1')
        draw_seg(p, LINE_X)  # line X is away from the ball: the ball falls off the map
        telemetry_run(p)
        step('run1')
        p.wait_for_function("TELEMETRY.attempt().n == 2 && !levelStarted", timeout=30000, polling=50)
        step('offmap')
        telemetry_run(p)
        frames(p, 3)
        r = p.evaluate("restartIconRect()")
        if not p.evaluate("restartIconVisible()"):
            raise RuntimeError('restart box hidden')
        click(p, r[0] + r[2] / 2, r[1] + r[3] / 2)
        step('restart')
        telemetry_run(p)
        # the run goes through gameMechanics' flagCollision: the ball is put on the flag (as win_level_src)
        p.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0 }")
        p.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
        step('win')
        click(p, *p.evaluate(WIN_RESTART_JS))  # completion window 'restart'
        step('winRestart')
        pick_level(p, 1)
        step('level2')
        open_map(p)
        step('map')
        actual = p.evaluate(TELEMETRY_LOG_JS)
        full = p.evaluate(FULL_LOG_JS)
        stats_before = p.evaluate("JSON.parse(JSON.stringify(TELEMETRY.stats()))")
        reload_page(p)
        after = p.evaluate(TELEMETRY_LOG_JS)
        stored = p.evaluate("async () => (await PLATFORM.storage.getMany([STATS_STORE]))[STATS_STORE]")
        mem = p.evaluate("JSON.parse(JSON.stringify(TELEMETRY.stats()))")
        backend_after = p.evaluate("ANALYTICS_BACKEND.backendId")
        full_after = p.evaluate(FULL_LOG_JS)
    TELEMETRY_LOGS['telemetry_levels'] = full + full_after
    seq = {'backend': [backend, backend_after], 'steps': steps, 'expected': want['events'], 'debugLog': actual,
           'expectedAfterReload': want['afterReload'], 'debugLogAfterReload': after, 'consoleErrors': len(errors), 'errors': errors}
    seq['matchExpected'] = telemetry_match(actual, want['events'])
    seq['matchAfterReload'] = telemetry_match(after, want['afterReload'])
    seq['pass'] = bool(seq['matchExpected'] and seq['matchAfterReload'] and backend == backend_after == 'none' and not errors)
    parsed = json.loads(stored) if stored else None
    rows = {}
    for sid, exp in want['counters'].items():
        got = (parsed or {}).get(sid, {})
        rows[sid] = {'expected': exp, 'stored': got, 'match': all(got.get(k) == v for k, v in exp.items()),
                     'secondsPositive': isinstance(got.get('seconds'), (int, float)) and got['seconds'] > 0}
    cnt = {'key': 'bp.stats.v1', 'storedRaw': stored, 'statsBeforeReload': stats_before, 'inMemoryAfterReload': mem,
           'note': 'read after the reload; the reload boot opens level 1 again (attempt 5 of srcId 1)', 'rows': rows}
    cnt['pass'] = bool(parsed is not None and all(r['match'] and r['secondsPositive'] for r in rows.values()))
    seq['fullLog'] = full
    seq['fullLogAfterReload'] = full_after
    # TASK-192: sequence.json is telemetry_ui's file now
    with open(os.path.join(OUT_DIR, 'sequence_levels.json'), 'w') as f:
        json.dump(seq, f, separators=(',', ':'))
    with open(os.path.join(OUT_DIR, 'counters.json'), 'w') as f:
        json.dump(cnt, f, separators=(',', ':'))
    info['telemetry'] = {'sequencePass': seq['pass'], 'countersPass': cnt['pass'], 'events': len(actual)}
    if not seq['pass']:
        raise RuntimeError('telemetry sequence mismatch (sequence_levels.json)')
    if not cnt['pass']:
        raise RuntimeError('telemetry counters mismatch (counters.json)')


# TASK-192: UI, line and session telemetry. Same page setup as telemetry_levels (none backend, own context, touch on).
# Real input for every button (mouse, plus one touch tap on the HUD menu icon); the play-time milestones are driven with
# TELEMETRY.tick (the game loop's own per-frame call, here with large steps), page hide with a visibilitychange to
# hidden and a pagehide event. ui:/lines:/session: events of ANALYTICS.debugLog must equal
# tests/visual/telemetry_expected_ui.json. Writes sequence.json; coverage.json (every event id of docs/telemetry.md
# seen in the telemetry_levels + telemetry_ui logs) when telemetry_levels ran first in the same shoot.py run.
TELEMETRY_UI_EXPECTED = os.path.join(ROOT, 'tests', 'visual', 'telemetry_expected_ui.json')
TELEMETRY_DOC = os.path.join(ROOT, 'docs', 'telemetry.md')
TELEMETRY_UI_LOG_JS = """() => ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent' && /^(ui|lines|session):/.test(String(e.args[0])))
    .map(e => [e.fn, e.args[0], e.args[1] ?? null])"""
MENU_ICON_JS = "[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]"
REJECT_POINT = (200, 400)


def box_centre(p, rect_js):
    r = p.evaluate(rect_js)
    return r[0] + r[2] / 2, r[1] + r[3] / 2


def telemetry_doc_ids():
    # first cell of every catalogue row: progression `S`, `L<srcId>` | facade `fn` | `design:id:<srcId>:<ctx>`
    rows = []
    with open(TELEMETRY_DOC) as f:
        for line in f:
            if not line.startswith('| ') or line.startswith('| event id') or line.startswith('|--'):
                continue
            cell = re.split(r'(?<!\\)\|', line)[1].strip().replace('\\|', '|')  # TASK-233: '\\|' inside a cell
            toks = re.findall(r'`([^`]+)`', cell)
            if not toks:
                continue
            if cell.startswith('progression'):
                rows.append({'row': cell, 'kind': 'progression', 'status': toks[0]})
            elif cell.startswith('facade'):
                rows.append({'row': cell, 'kind': 'facade', 'fn': toks[0]})
            elif ':' in toks[0]:
                ph = {'<srcId>': r'\d+',  # TASK-258: <ctx> new, <from> map
                      '<ctx>': r'(L\d+|map|new)', '<from>': '(menu|win|map)', '<h>': '[0-9a-f]{8}',
                      '<rctx>': r'(L\d+|map|editor)',  # TASK-338: ui:rotate_prompt
                      '<code>': '[a-z0-9_]{1,64}',  # TASK-232; TASK-234 <code>
                      # TASK-241: first-30 rows (load: / ctx: / f30:)
                      '<k>': '(new|ret)', '<step>': '(' + '|'.join(F30_STEPS + ['none']) + ')',
                      '<target>': '(' + '|'.join(F30_TARGETS) + ')', '<gx>': r'\d+', '<gy>': r'\d+',
                      '<s>': '(' + '|'.join(str(b) for b in F60_BEATS) + ')', '<platformId>': r'[A-Za-z0-9_.\-]{1,64}',
                      # TASK-312: f60:hb:<s>:hover:<htarget>, f60:pt:...:<x>_<y>
                      '<htarget>': '(' + '|'.join(F30_TARGETS + ['none']) + ')', '<x>': r'-?\d+', '<y>': r'-?\d+',
                      # TASK-311: lines:<srcId>:geo:<idx>:<x1>_<y1>_<x2>_<y2>
                      '<idx>': r'\d+', '<x1>': r'\d+', '<y1>': r'\d+', '<x2>': r'\d+', '<y2>': r'\d+'}
                # TASK-233: '<a|b|c>' = one of the listed words
                pat = ''.join(ph.get(x, '(' + x[1:-1] + ')' if x.startswith('<') and '|' in x else re.escape(x))
                              for x in re.split(r'(<[^>]+>)', toks[0]))
                rows.append({'row': cell, 'kind': 'design', 'regex': '^' + pat + '$'})
    return rows


def first30_row(r):
    # TASK-241: load: / ctx: / f30: rows (TASK-238..240), covered by the telemetry_first30 log
    # TASK-312: the rows are f60: now, covered by the telemetry_first60 log
    return r['row'].startswith(('`load:', '`ctx:', '`f60:'))


def gaps_row(r):
    # TASK-311: rows only the telemetry_gaps scenario hits (it injects the JS errors)
    return r['row'].startswith('`error:js') or (r['kind'] == 'facade' and r['fn'] == 'addErrorEvent')


def rotate_row(r):
    # TASK-338: ui:rotate_prompt needs a portrait phone context: covered by the portrait_prompt log only
    return r['row'].startswith('`ui:rotate_prompt')


def telemetry_coverage(logs, editor=False, first30=False):
    # TASK-232: editor: rows are covered by telemetry_editor's own log (editor=True), all other rows by levels + ui
    # TASK-236: editor=None = every catalogue row (editor:/edit: included) against all the logs given
    # TASK-241: first-30 rows only with first30=True (editor=None: every row incl. load:/ctx:/f30:; editor=True/False:
    # only those rows); without it they are left out, as before TASK-241
    rows = [r for r in telemetry_doc_ids() if first30_row(r) == bool(first30) or (first30 and editor is None)]
    # TASK-311: JS-error rows only against a run with the telemetry_gaps log (injected errors)
    if 'telemetry_gaps' not in logs:
        rows = [r for r in rows if not gaps_row(r)]
    if 'portrait_prompt' not in logs:
        rows = [r for r in rows if not rotate_row(r)]
    rows = [r for r in rows if first30_row(r) or editor is None or r['row'].startswith(('`editor:', '`edit:')) == editor]
    out = []
    for r in rows:
        hits = 0
        for name, log in logs.items():
            for e in log:
                if r['kind'] == 'progression':
                    ok = e[0] == 'addProgressionEvent' and e[1] == r['status']
                elif r['kind'] == 'facade':
                    ok = e[0] == r['fn']
                else:
                    ok = e[0] == 'addDesignEvent' and re.match(r['regex'], str(e[1])) is not None
                hits += ok
        out.append({'id': r['row'], 'hits': hits})
    uncovered = [r['id'] for r in out if r['hits'] == 0]
    return {'doc': 'docs/telemetry.md', 'logs': {k: len(v) for k, v in logs.items()}, 'rows': out,
            'catalogueRows': len(out), 'uncovered': uncovered, 'pass': bool(out and not uncovered)}


def write_coverage():
    """coverage.json once telemetry_levels and telemetry_ui have run: their rows (TASK-192); with telemetry_editor too
    (TASK-236) every catalogue row incl. editor:/edit: against all three logs. None before levels + ui."""
    if not {'telemetry_levels', 'telemetry_ui'} <= set(TELEMETRY_LOGS):
        return None
    full = 'telemetry_editor' in TELEMETRY_LOGS
    f30 = full and 'telemetry_first60' in TELEMETRY_LOGS  # TASK-241: + load:/ctx:/f30: rows vs the first30 log (TASK-312: f60)
    cov = telemetry_coverage(TELEMETRY_LOGS, editor=None if full else False, first30=f30)
    cov['scope'] = ('all rows, levels+ui+editor+first60 logs' if f30 else 'all rows except load:/ctx:/f60:, levels+ui+editor logs'
                    if full else 'non-editor rows, levels+ui logs')
    # TASK-314: the telemetry_gaps / telemetry_screens logs count too when they ran in the same shoot.py run
    extra = [k[len('telemetry_'):] for k in ('telemetry_gaps', 'telemetry_screens') if k in TELEMETRY_LOGS]
    if extra:
        cov['scope'] += ' + ' + '+'.join(extra) + ' logs'
    with open(os.path.join(OUT_DIR, 'coverage.json'), 'w') as f:
        json.dump(cov, f, separators=(',', ':'))
    return cov


def sc_telemetry_ui(page, info):
    with open(TELEMETRY_UI_EXPECTED) as f:
        want = json.load(f)
    errors, steps = [], []
    with telemetry_page(page, errors, has_touch=True) as p:
        backend = p.evaluate("ANALYTICS_BACKEND.backendId")
        p.evaluate("() => { window.__inputs = {click: 0, touchend: 0}; document.addEventListener('click', () => ++__inputs.click, true);"
                   " canvas.addEventListener('touchend', () => ++__inputs.touchend, true) }")

        def step(name):
            n = p.evaluate("ANALYTICS.debugLog.length")
            steps.append({'step': name, 'srcId': p.evaluate("levels[thisLevel].srcId"), 'logLength': n})
            if TELEMETRY_STEP_HOOK:
                TELEMETRY_STEP_HOOK(p, name)
        if p.evaluate("levels[thisLevel].srcId") != 1 or p.evaluate("curLevel().lineK") != 1:
            raise RuntimeError('boot did not open srcId 1 (lineK 1)')
        step('boot')
        draw_seg(p, LINE_X)  # the last line (lineK 1) starts the run
        click(p, *p.evaluate(PLAY_ICON_JS))  # pause
        if p.evaluate("physics") or not p.evaluate("speedIconVisible()"):
            raise RuntimeError('run not paused / speed box hidden')
        step('place+pause')
        click(p, *box_centre(p, "speedIconRect()"))
        click(p, *box_centre(p, "speedIconRect()"))
        step('speed on/off')
        click(p, *p.evaluate(PLAY_ICON_JS))  # run again
        click(p, *box_centre(p, "restartIconRect()"))
        if p.evaluate("levelStarted"):
            raise RuntimeError('HUD restart did not reset the run')
        step('run+restart')
        if p.evaluate("p => playerLineAt(p[0], p[1])", list(REJECT_POINT)) is not None:
            raise RuntimeError('reject point hits a player line')
        click(p, *REJECT_POINT)  # lineK reached: nothing starts
        if p.evaluate("!!line"):
            raise RuntimeError('a line started over the limit')
        step('reject_limit')
        end = p.evaluate("(() => { const l = lines.find(l => l.type == 'player'); return [l.posX2, l.posY2] })()")
        p.mouse.move(*to_client(p, *end))
        p.mouse.down()
        for k in range(1, 6):
            p.mouse.move(*to_client(p, end[0] + 10 * k, end[1] - 8 * k))
        p.mouse.up()
        frames(p)
        moved = p.evaluate("(() => { const l = lines.find(l => l.type == 'player'); return [l.posX2, l.posY2] })()")
        if moved == end:
            raise RuntimeError('drag did not move the end')
        step('drag')
        bin_click(p)
        if p.evaluate("lines.filter(l => l.type == 'player').length") != 0:
            raise RuntimeError('bin did not delete the line')
        step('bin')
        draw_seg(p, LINE_X)  # placed again (index 1 of this attempt), the run starts
        p.touchscreen.tap(*to_client(p, *p.evaluate(MENU_ICON_JS)))  # the touch tap
        frames(p)
        if not p.evaluate("drawMenu"):
            raise RuntimeError('touch tap on the menu icon did not open the menu')
        step('touch menu_open')
        click(p, *p.evaluate(PAUSE_RESUME_JS))  # resume
        step('resume')
        open_map(p)
        click(p, *p.evaluate(MENU_ICON_JS))  # map -> back to the pause menu
        if p.evaluate("drawMap") or not p.evaluate("drawMenu"):
            raise RuntimeError('map menu icon did not go back to the pause menu')
        step('map_close')
        click(p, *p.evaluate(LEVELS_BUTTON_JS))
        click(p, *p.evaluate(MAP_EDITOR_BTN_JS))  # TASK-258: the map's editor button (ui:map_editor:map), exit -> map
        if not p.evaluate("editorMode && editor.origin == 'map'"):
            raise RuntimeError('map editor button did not open the editor')
        editor_tool(p, 'exit')
        if not p.evaluate("drawMap && !editorMode"):
            raise RuntimeError('map editor exit did not go back to the map')
        step('map_editor')
        pt = p.evaluate(LEVEL_POINT_JS, 1)
        click(p, *pt)  # select level 2: card shown
        play = p.evaluate("mapCardLayout(1).play")
        move(p, play[0], play[1])
        frames(p)
        click(p, play[0], play[1])  # the card's play button
        # TASK-300: play-order level 2 is srcId 3 in the TASK-299 LEVEL_ORDER (was srcId 2)
        if p.evaluate("levels[thisLevel].srcId") != 3 or p.evaluate("drawMap"):
            raise RuntimeError('preview play did not start level 2 (srcId 3)')
        step('map_level+preview_play')
        telemetry_run(p)  # play box, no lines
        p.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0 }")
        p.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
        click(p, *p.evaluate(WIN_NEXT_JS))
        # TASK-300: play-order level 3 is srcId 18 in the TASK-299 LEVEL_ORDER (was srcId 12)
        if p.evaluate("thisLevel") != 2 or p.evaluate("levels[thisLevel].srcId") != 18:
            raise RuntimeError('next level did not open play-order level 3 (srcId 18)')
        step('next_level')
        before = p.evaluate("TELEMETRY.playSeconds()")
        if before >= 25:
            raise RuntimeError('real active play already %.1f s (milestone order not deterministic)' % before)
        for m in (30, 60, 120, 300, 600):
            p.evaluate("m => TELEMETRY.tick((m - TELEMETRY.playSeconds()) * 1000 + 500)", m)
        step('play_seconds')
        p.evaluate("() => { Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'hidden'});"
                   " Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});"
                   " document.dispatchEvent(new Event('visibilitychange'));"
                   " delete document.visibilityState; delete document.hidden;"
                   " document.dispatchEvent(new Event('visibilitychange')) }")
        step('hide')
        open_menu(p)  # TASK-260: pause-menu 'skip level' (play-order level 3 -> 4, srcId 18 -> 21 since TASK-299, no abandon)
        skip_from = p.evaluate("thisLevel")
        click(p, *p.evaluate(menu_btn_js('pause', 'skip level')))
        if p.evaluate("thisLevel") != skip_from + 1 or p.evaluate("drawMenu"):
            raise RuntimeError('skip level did not open the next play-order level')
        step('skip_level')
        open_menu(p)
        click(p, *p.evaluate(EDITOR_BUTTON_JS))
        if not p.evaluate("editorMode"):
            raise RuntimeError('editor button did not open the editor')
        step('editor_open')
        p.evaluate("() => window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: false}))")
        step('pagehide')
        actual = p.evaluate(TELEMETRY_UI_LOG_JS)
        full = p.evaluate(FULL_LOG_JS)
        inputs = p.evaluate("window.__inputs")
        play_secs = p.evaluate("TELEMETRY.playSeconds()")
    TELEMETRY_LOGS['telemetry_ui'] = full
    seq = {'backend': backend, 'steps': steps, 'expected': want['events'], 'debugLog': actual,
           'playSecondsBeforeTicks': before, 'playSecondsEnd': play_secs, 'inputs': inputs,
           'consoleErrors': len(errors), 'errors': errors, 'fullLog': full}
    seq['matchExpected'] = telemetry_match(actual, want['events'])
    seq['touchTap'] = bool(inputs['touchend'] >= 1)
    seq['pass'] = bool(seq['matchExpected'] and backend == TELEMETRY_BACKEND and not errors and seq['touchTap'])
    with open(os.path.join(OUT_DIR, 'sequence.json'), 'w') as f:
        json.dump(seq, f, separators=(',', ':'))
    cov = write_coverage()
    info['telemetry'] = {'sequencePass': seq['pass'], 'events': len(actual),
                         'coverage': None if cov is None else {'pass': cov['pass'], 'uncovered': cov['uncovered']}}
    if not seq['pass']:
        raise RuntimeError('telemetry ui sequence mismatch (sequence.json)')
    if cov is not None and not cov['pass']:
        raise RuntimeError('telemetry coverage: uncovered %s (coverage.json)' % cov['uncovered'])


# TASK-232: editor session and level summary telemetry (js/telemetry.js, editor:*). Same page setup as telemetry_levels
# (none backend, own context). Real clicks: editor from the pause menu, line tool + one line, play-test, the HUD 'edit'
# box back, export, exit; a win, the completion window's editor button, exit unchanged; the editor from the menu again and
# a pagehide (abandon). The editor: events of ANALYTICS.debugLog must equal tests/visual/telemetry_expected_editor.json
# ('time>0' = any number > 0). Writes sequence_editor.json and hash.json (levelHash checks + an independent Python FNV-1a).
TELEMETRY_EDITOR_EXPECTED = os.path.join(ROOT, 'tests', 'visual', 'telemetry_expected_editor.json')
TELEMETRY_EDITOR_LOG_JS = """() => ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent' && /^edit(or)?:/.test(String(e.args[0])))
    .map(e => [e.fn, e.args[0], e.args[1] ?? null])"""
EDITOR_LINE = ((300, 560), (520, 640))
GA_PART = re.compile(r'^[A-Za-z0-9 \-_.()!?]{1,64}$')


EDITOR_BTN_CENTRE_JS = "id => { const b = EDITOR_BUTTONS.find(b => b.id == id); return [b.x + b.w / 2, b.y + b.h / 2] }"


def editor_tool(p, bid):
    click(p, *p.evaluate(EDITOR_BTN_CENTRE_JS, bid))


def fnv1a(s):
    h = 0x811c9dc5
    for ch in s:
        h = ((h ^ ord(ch)) * 0x01000193) & 0xffffffff
    return '%08x' % h


def ga_design_id_ok(eid):
    parts = eid.split(':')
    return 1 <= len(parts) <= 5 and all(GA_PART.match(x) for x in parts)


# TASK-233: an editor session from the pause menu that clicks every toolbar button: select, snap on / off, ⟳ on the
# flag, new, lines - twice (the second clamped at 0), lines +, two level lines, a portal pair, ⟲ on the selected portal,
# size - / size + / size + (refused: portal B's line is too short for h 60), ⟳ on the selected line, the delete tool by a
# touch tap, a toolbar drag, export, import of the exported file / a non-JSON file / a version 1 file with portals, exit.
EDITOR_TB_LINE_A = ((150, 300), (650, 300))
EDITOR_IMPORT_WAIT_JS = """n => ANALYTICS.debugLog.slice(n).some(e => e.fn == 'addDesignEvent' && String(e.args[0]).startsWith('editor:import:'))"""


def toolbar_session(p, tb, step):
    open_menu(p)
    click(p, *p.evaluate(EDITOR_BUTTON_JS))
    if not p.evaluate("editorMode"):
        raise RuntimeError('menu editor button did not open the editor (toolbar session)')
    step('open menu toolbar')
    tb('select')
    tb('snap')
    tb('snap')
    if p.evaluate("editor.snap"):
        raise RuntimeError('snap is still on')
    tb('flagCW')  # nothing selected: the flag
    tb('revert')  # TASK-309: drops the L1 draft, the working copy is the original level 1 again
    if p.evaluate("editorLevelToJSON(editor.level) !== editorLevelToJSON(editorDraftOriginal('1')) || !!editorDrafts['1']"):
        raise RuntimeError('revert did not restore the original level 1')
    tb('new')
    if p.evaluate("editor.level.lines.length") != 0:
        raise RuntimeError('new did not empty the level')
    tb('linesDec')
    tb('linesDec')  # clamped at 0
    tb('linesInc')
    if p.evaluate("editor.level.lineK") != 1:
        raise RuntimeError('lineK not back at 1')
    step('new + lineK')
    r = p.evaluate("ball.radius")
    hmax = p.evaluate("EDITOR_PORTAL_H") + p.evaluate("EDITOR_PORTAL_H_STEP")
    lb = 2 * (hmax - 8 + r)  # fits h 45, not h 60
    line_b = ((150, 500), (150 + lb, 500))
    tb('line')
    for a, b in (EDITOR_TB_LINE_A, line_b):
        click(p, *a)
        click(p, *b)
    if p.evaluate("editor.level.lines.length") != 2:
        raise RuntimeError('line tool did not add two lines')
    tb('portal')
    click(p, 400, 290)
    click(p, 150 + lb / 2, 490)
    if p.evaluate("editor.level.portals.length") != 2:
        raise RuntimeError('portal tool did not place a pair')
    step('lines + portals')
    tb('select')
    click(p, *p.evaluate("(() => { const P = editorPortals()[0]; return [P.x, P.y] })()"))
    if not p.evaluate("!!editorSelectedPortal()"):
        raise RuntimeError('portal A not selected')
    tb('flagCCW')
    tb('portalSmaller')
    tb('portalBigger')
    tb('portalBigger')  # refused: portal does not fit on line B
    if p.evaluate("editor.level.portals[0].h") != hmax - p.evaluate("EDITOR_PORTAL_H_STEP"):
        raise RuntimeError('refused resize changed h')
    step('portal edits')
    click(p, 600, 300)
    if not p.evaluate("!!editorSelectedLine()"):
        raise RuntimeError('line A not selected')
    tb('flagCW')
    tb('delete', touch=True)
    if p.evaluate("editor.tool") != 'delete':
        raise RuntimeError('touch tap did not pick the delete tool')
    step('line rotate + delete tool (touch)')
    R = p.evaluate("editorBarRect()")
    gx, gy = R[0] + 3, R[1] + R[3] / 2  # left pad of the panel (no button)
    n = p.evaluate("ANALYTICS.debugLog.length")
    p.mouse.move(*to_client(p, gx, gy))
    p.mouse.down()
    p.mouse.move(*to_client(p, gx + 20, gy + 300), steps=5)
    p.mouse.up()
    frames(p)
    if p.evaluate("editorBarRect()")[1] == R[1]:
        raise RuntimeError('toolbar drag did not move the panel')
    toolbar_drag = p.evaluate("n => ANALYTICS.debugLog.slice(n).filter(e => e.fn == 'addDesignEvent').map(e => e.args[0])", n)
    step('toolbar drag')
    with p.expect_download() as dl:
        tb('export')
    files = {'ok': os.path.join(OUT_DIR, 'import_ok.json'), 'invalid': os.path.join(OUT_DIR, 'import_invalid.json'),
             'old_format': os.path.join(OUT_DIR, 'import_old_format.json')}
    dl.value.save_as(files['ok'])
    with open(files['invalid'], 'w') as f:
        f.write('this is not a level file')
    with open(files['old_format'], 'w') as f:
        json.dump({'version': 1, 'ballX': 200, 'ballY': 200, 'flagX': 1000, 'flagY': 600, 'flagRotate': 0, 'lineK': 1,
                   'lines': [[100, 300, 600, 300]], 'portals': [{'x': 300, 'y': 200, 'angle': 0}, {'x': 500, 'y': 200, 'angle': 0}]}, f)
    for kind in ('ok', 'invalid', 'old_format'):
        def pick(path=files[kind]):
            n = p.evaluate("ANALYTICS.debugLog.length")
            p.set_input_files('#editorImportFile', path)
            p.wait_for_function(EDITOR_IMPORT_WAIT_JS, arg=n, timeout=10000, polling=50)
        tb('import', after=pick)
    step('import x3')
    tb('exit')
    if p.evaluate("editorMode"):
        raise RuntimeError('exit did not close the editor (toolbar session)')
    step('exit toolbar')
    return toolbar_drag


# TASK-234: an editor session from the pause menu with every object event (mouse unless noted): new, line tool:
# cancel (2nd click on the pending point), lines C / D / E; portal tool: a click off the lines (error), A, B overlapping
# A (error), B; select tool: a press on line D that only selects (nothing sent), ball and flag drags, portal B moved
# (ok) and dropped on A (refused + error), line D moved, its end dragged by mouse, by touch (CDP touch events) and onto
# its other end (degenerate); line C's end dragged too close (refused + error); ⟳ on line E at the field edge (error);
# a seeded over-wide pair (h 400, unreachable from the UI: a line move keeps the length and the pair's u) for one
# refused line move; the delete tool on line D and on the pair; Delete key on the selected line E; exit.
EDITOR_OBJ = {'C': ((300, 250), (900, 250)), 'D': ((300, 450), (600, 450)), 'E': ((1240, 120), (1240, 680))}
EDITOR_EVENTS_SINCE_JS = """n => ANALYTICS.debugLog.slice(n).filter(e => e.fn == 'addDesignEvent' && String(e.args[0]).startsWith('editor:'))
    .map(e => [e.args[0], e.args[1] ?? null])"""


EDITOR_JS = os.path.join(ROOT, 'js', 'editor.js')
EDITOR_ERRORS_UNREACHABLE = {}  # message -> reason; every message is reachable from the UI today


def editor_error_messages():
    # every `grep -n editorShowError js/editor.js` call site with the message strings it can show: a literal argument,
    # or for a variable the string literals assigned to it in the enclosing function (ternaries over several lines) plus
    # the literals returned by editorLineEditError when the function calls it
    with open(EDITOR_JS) as f:
        src = f.read().split('\n')
    fn_start = [i for i, l in enumerate(src) if l.startswith('function ')]

    def body(i):
        a = max(x for x in fn_start if x <= i)
        b = min([x for x in fn_start if x > i] + [len(src)])
        return a, b

    def returns_of(name):
        i = next(k for k, l in enumerate(src) if l.startswith('function ' + name + '('))
        a, b = body(i)
        return [m for l in src[a:b] for m in re.findall(r"return '([^']+)'", l)]
    sites = []
    for i, l in enumerate(src):
        if 'editorShowError' not in l or l.startswith('function editorShowError'):
            continue
        m = re.search(r"editorShowError\('([^']+)'", l)
        if m:
            msgs = [m.group(1)]
        else:
            a, b = body(i)
            msgs = []
            # from the nearest `const|let ... err =` declaration before the call to the call (block-scoped err)
            a = max(k for k in range(a, i) if re.search(r'\b(const|let)\b.*\berr\s*=(?!=)', src[k]))
            for k in range(a, i):
                if re.search(r'\berr\s*=(?!=)', src[k]):
                    j = k
                    msgs += re.findall(r"'([^']+)'", src[j].split('err', 1)[1])
                    while src[j].rstrip().endswith((':', '?')):
                        j += 1
                        msgs += re.findall(r"'([^']+)'", src[j])
                    if 'editorLineEditError(' in src[k]:
                        msgs += returns_of('editorLineEditError')
        sites.append({'line': i + 1, 'text': l.strip(), 'messages': list(dict.fromkeys(msgs))})
    out = {}
    for st in sites:
        for msg in st['messages']:
            out.setdefault(msg, {'message': msg, 'callSites': []})['callSites'].append(st['line'])
    return list(out.values())


def editor_error_report(ids, slugs):
    import subprocess
    grep = subprocess.run(['grep', '-n', 'editorShowError', EDITOR_JS], capture_output=True, text=True).stdout.splitlines()
    rows = []
    for m in editor_error_messages():
        code = slugs[m['message']]
        n = sum(1 for i in ids if i.startswith('editor:error:') and i.split(':')[3] == code)
        rows.append(dict(m, slug=code, produced=n > 0, count=n, unreachable=EDITOR_ERRORS_UNREACHABLE.get(m['message'])))
    r = {'grep': grep, 'messages': rows,
         'notes': {'rotate line (editorRotateLine err)': 'its editorLineEditError messages cannot come from a rotation '
                   '(length and the pair u are kept); both messages are produced by drags (other call sites)'},
         'errorIdsInRun': sorted({i for i in ids if i.startswith('editor:error:')})}
    r['notProduced'] = [x['message'] for x in rows if not x['produced'] and not x['unreachable']]
    r['unknownCodes'] = sorted({i.split(':')[3] for i in r['errorIdsInRun']} - {x['slug'] for x in rows})
    r['pass'] = bool(rows and not r['notProduced'] and not r['unknownCodes'])
    return r


def drag(p, a, b, steps=6):
    p.mouse.move(*to_client(p, *a))
    p.mouse.down()
    p.mouse.move(*to_client(p, *b), steps=steps)
    p.mouse.up()
    frames(p)


def touch_drag(p, cdp, a, b, steps=6):
    # one finger: touchstart at a, touchmove in steps, touchend at b (Input.dispatchTouchEvent; real touch handlers)
    ax, ay = to_client(p, *a)
    bx, by = to_client(p, *b)
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': ax, 'y': ay}]})
    for i in range(1, steps + 1):
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [
            {'x': ax + (bx - ax) * i / steps, 'y': ay + (by - ay) * i / steps}]})
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    frames(p)


def objects_session(p, tb, step):
    open_menu(p)
    click(p, *p.evaluate(EDITOR_BUTTON_JS))
    if not p.evaluate("editorMode"):
        raise RuntimeError('menu editor button did not open the editor (objects session)')
    step('open menu objects')
    R = p.evaluate("editorBarRect()")
    pts = [q for ab in EDITOR_OBJ.values() for q in ab] + [(700, 200), (1100, 100)]
    if any(R[0] - 30 <= x <= R[0] + R[2] + 30 and R[1] - 30 <= y <= R[1] + R[3] + 30 for x, y in pts):
        raise RuntimeError('objects session point inside the toolbar %s' % R)
    out = {'events': {}}

    def act(name, fn):
        n = p.evaluate("ANALYTICS.debugLog.length")
        fn()
        ev = p.evaluate(EDITOR_EVENTS_SINCE_JS, n)
        out['events'][name] = ev
        return ev
    tb('new')
    tb('line')
    act('line cancel', lambda: (click(p, 700, 200), click(p, 700, 200)))
    for k in 'CDE':
        act('line add ' + k, lambda k=k: (click(p, *EDITOR_OBJ[k][0]), click(p, *EDITOR_OBJ[k][1])))
    if p.evaluate("editor.level.lines.length") != 3:
        raise RuntimeError('line tool did not add C, D, E')
    step('lines C D E')
    tb('portal')
    act('portal off lines', lambda: click(p, 1100, 100))
    act('portal a', lambda: click(p, 400, 240))
    act('portal b overlapping', lambda: click(p, 410, 240))
    act('portal b', lambda: click(p, 800, 240))
    if p.evaluate("editor.level.portals.length") != 2:
        raise RuntimeError('portal pair not placed')
    step('portals')
    tb('select')
    act('select only', lambda: (drag(p, (450, 450), (450, 450), steps=1), click(p, 450, 450)))
    if not p.evaluate("!!editorSelectedLine()"):
        raise RuntimeError('press on line D did not select it')
    act('ball', lambda: drag(p, (200, 200), (230, 170)))
    act('flag', lambda: drag(p, (1000, 600), (980, 650)))
    PB = lambda i: tuple(p.evaluate("i => { const P = editorPortals()[i]; return [P.x, P.y] }", i))
    act('portal move ok', lambda: drag(p, PB(1), (PB(1)[0] - 60, PB(1)[1])))
    act('portal move refused', lambda: drag(p, PB(1), PB(0)))
    act('line move ok', lambda: drag(p, (450, 450), (450, 500)))
    D2 = (600, 500)
    act('line end ok (mouse)', lambda: drag(p, D2, (650, 520)))
    cdp = p.context.new_cdp_session(p)
    tn = p.evaluate("() => { window.__tin = {touchstart: 0, touchmove: 0, touchend: 0, mousedown: 0};"
                    " for (const k of ['touchstart', 'touchmove', 'touchend', 'mousedown']) canvas.addEventListener(k, () => ++__tin[k], true) }")
    end_before = p.evaluate("[editor.level.lines[1].posX2, editor.level.lines[1].posY2]")
    act('line end ok (touch)', lambda: touch_drag(p, cdp, (650, 520), (620, 560)))
    end_after = p.evaluate("[editor.level.lines[1].posX2, editor.level.lines[1].posY2]")
    tin = p.evaluate("__tin")
    act('line end degenerate', lambda: drag(p, (620, 560), (300, 500)))
    act('line end refused', lambda: drag(p, EDITOR_OBJ['C'][1], (330, 250)))
    step('drags')
    act('line rotate off field', lambda: (click(p, 1240, 400), tb('flagCW')))
    # seeded state (not reachable from the UI): an over-wide pair on line C, so a real line move is refused
    hold = p.evaluate("() => { const h = editor.level.portals.map(P => P.h); editor.level.portals.forEach(P => P.h = 400); return h }")
    if p.evaluate("editorPickAt([350, 250])")[0] != 'line':
        raise RuntimeError('(350, 250) does not pick line C')
    act('line move refused (seeded h 400)', lambda: drag(p, (350, 250), (350, 300)))
    p.evaluate("h => editor.level.portals.forEach((P, i) => P.h = h[i])", hold)
    step('refused line move')
    tb('delete')
    dm = p.evaluate("(() => { const l = editor.level.lines[1]; return [(l.posX + l.posX2) / 2, (l.posY + l.posY2) / 2] })()")
    act('delete line D', lambda: click(p, *dm))
    # 10 px off the middle of portal A's opening, on the side away from line C: no line within 8 px, the opening within 12
    rim = p.evaluate("""(() => { const P = editorPortals()[0], r = portalRims(P), c = editor.level.lines[0]
        const mx = (r[0][0] + r[1][0]) / 2, my = (r[0][1] + r[1][1]) / 2
        const cand = [1, -1].map(s => [mx + s * 10 * Math.cos(P.angle), my + s * 10 * Math.sin(P.angle)])
        return cand.sort((a, b) => pointSegDist(b[0], b[1], c.posX, c.posY, c.posX2, c.posY2) -
                                   pointSegDist(a[0], a[1], c.posX, c.posY, c.posX2, c.posY2))[0] })()""")
    act('delete portals', lambda: click(p, *rim))
    if p.evaluate("editor.level.portals.length") != 0:
        raise RuntimeError('delete tool did not remove the pair')
    tb('select')
    click(p, 1240, 400)
    if not p.evaluate("!!editorSelectedLine()"):
        raise RuntimeError('line E not selected for the Delete key')
    act('delete key', lambda: (p.keyboard.press('Delete'), frames(p)))
    step('deletes')
    tb('exit')
    if p.evaluate("editorMode"):
        raise RuntimeError('exit did not close the editor (objects session)')
    step('exit objects')
    out['touch'] = {'events': out['events']['line end ok (touch)'], 'mouseEvents': out['events']['line end ok (mouse)'],
                    'endBefore': end_before, 'endAfter': end_after, 'inputs': tin}
    return out


# TASK-235: a play-test of a fresh level (edit:<h>:* events): editor from the menu, new, lines + x2 (lineK 3), line tool +
# one level line EDITOR_LINE, play
# (attempt 1), lines X and Y placed (line_place 1, 2), Y's end dragged (line_drag 1), Y deleted with the bin
# (line_delete), run (play box) + pause, speed on / off, HUD restart (attempt 2), run -> the ball falls off the map
# (offmap, attempt 3), run + the ball put on the flag (win), the completion window's 'editor' button (back), exit.
# isolation: the full log between 'play' and 'back' has no level: / lines: / ui: events and bp.stats.v1 (storage and
# TELEMETRY.stats()) is the same before and after.
PT_STATS_JS = """async () => ({stored: (await PLATFORM.storage.getMany([STATS_STORE]))[STATS_STORE] ?? null,
    mem: JSON.stringify(TELEMETRY.stats())})"""
PT_EVENTS_SINCE_JS = """n => ANALYTICS.debugLog.slice(n).filter(e => e.fn == 'addDesignEvent' && String(e.args[0]).startsWith('edit:'))
    .map(e => [e.args[0], e.args[1] ?? null])"""


def playtest_session(p, tb, step):
    open_menu(p)
    click(p, *p.evaluate(EDITOR_BUTTON_JS))
    if not p.evaluate("editorMode"):
        raise RuntimeError('menu editor button did not open the editor (play-test session)')
    step('open menu playtest')
    tb('new')
    tb('linesInc')
    tb('linesInc')
    R = p.evaluate("editorBarRect()")
    if any(R[0] - 30 <= x <= R[0] + R[2] + 30 and R[1] - 30 <= y <= R[1] + R[3] + 30 for x, y in EDITOR_LINE):
        raise RuntimeError('play-test session level line inside the toolbar %s' % R)
    tb('line')  # one level line (away from the ball's fall at x 200), so levels[thisLevel] keeps a line after exit
    click(p, *EDITOR_LINE[0])
    click(p, *EDITOR_LINE[1])
    if p.evaluate("editor.level.lineK") != 3 or p.evaluate("editor.level.lines.length") != 1:
        raise RuntimeError('lineK is not 3 (play-test session)')
    acts = {}
    stats0 = p.evaluate(PT_STATS_JS)
    n_play = p.evaluate("ANALYTICS.debugLog.length")

    def act(name, fn):
        n = p.evaluate("ANALYTICS.debugLog.length")
        fn()
        acts[name] = p.evaluate(PT_EVENTS_SINCE_JS, n)
    act('play', lambda: tb('play'))
    if p.evaluate("editorMode") or not p.evaluate("!!playtestLevel"):
        raise RuntimeError('play did not start a play-test (play-test session)')
    h = p.evaluate("TELEMETRY.levelHash(playtestLevel)")
    act('place X', lambda: draw_seg(p, LINE_X))
    act('place Y', lambda: draw_seg(p, LINE_Y))
    if p.evaluate("lines.filter(l => l.type == 'player').length") != 2 or p.evaluate("levelStarted"):
        raise RuntimeError('two player lines not placed (play-test session)')
    step('playtest 2 lines')

    def drag_y():
        end = p.evaluate("(() => { const l = lines.filter(l => l.type == 'player')[1]; return [l.posX2, l.posY2] })()")
        p.mouse.move(*to_client(p, *end))
        p.mouse.down()
        for k in range(1, 6):
            p.mouse.move(*to_client(p, end[0] + 6 * k, end[1] + 4 * k))
        p.mouse.up()
        frames(p)
        if p.evaluate("(() => { const l = lines.filter(l => l.type == 'player')[1]; return [l.posX2, l.posY2] })()") == end:
            raise RuntimeError('drag did not move line Y (play-test session)')
    act('drag Y', drag_y)

    def bin_y():
        mid = p.evaluate("(() => { const l = lines.filter(l => l.type == 'player')[1]; return [(l.posX + l.posX2) / 2, (l.posY + l.posY2) / 2] })()")
        click(p, *mid)
        if p.evaluate("playerSel") is None:
            raise RuntimeError('line Y not selected (play-test session)')
        click(p, *p.evaluate("binCenter(lines[playerSel])"))
        if p.evaluate("lines.filter(l => l.type == 'player').length") != 1:
            raise RuntimeError('bin did not delete line Y (play-test session)')
    act('delete Y', bin_y)
    step('playtest drag+delete')
    act('run+pause', lambda: (click(p, *p.evaluate(PLAY_ICON_JS)), click(p, *p.evaluate(PLAY_ICON_JS))))
    if p.evaluate("physics") or not p.evaluate("speedIconVisible()"):
        raise RuntimeError('run not paused / speed box hidden (play-test session)')
    act('speed on/off', lambda: (click(p, *box_centre(p, "speedIconRect()")), click(p, *box_centre(p, "speedIconRect()"))))
    act('restart', lambda: click(p, *box_centre(p, "restartIconRect()")))
    if p.evaluate("levelStarted"):
        raise RuntimeError('HUD restart did not reset the run (play-test session)')
    step('playtest restart')

    def offmap():
        telemetry_run(p)
        p.wait_for_function("!levelStarted", timeout=30000, polling=50)  # the ball left the map: automatic restart
    act('run+offmap', offmap)
    step('playtest offmap')

    def win():
        telemetry_run(p)
        p.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0 }")
        p.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
    act('run+win', win)
    step('playtest win')
    stats_win = p.evaluate(PT_STATS_JS)
    act('back', lambda: click(p, *p.evaluate(WIN_EDITOR_JS)))  # play-test: 'editor' returns to the editor
    if not p.evaluate("editorMode") or p.evaluate("!!playtestLevel"):
        raise RuntimeError('completion window editor button did not return to the editor (play-test session)')
    step('playtest back')
    window = p.evaluate("(a) => ANALYTICS.debugLog.slice(a).map(e => [e.fn, ...e.args.map(x => x === undefined ? null : x)])", n_play)
    stats1 = p.evaluate(PT_STATS_JS)
    tb('exit')
    if p.evaluate("editorMode"):
        raise RuntimeError('exit did not close the editor (play-test session)')
    step('exit playtest')
    design = [e for e in window if e[0] == 'addDesignEvent']
    count = {k: sum(1 for e in design if str(e[1]).startswith(k + ':')) for k in ('level', 'lines', 'ui', 'session', 'edit', 'editor')}
    iso = {'hash': h, 'window': 'ANALYTICS.debugLog from the play click to the back click (inclusive)', 'windowEvents': len(window),
           'counts': count, 'progression': sum(1 for e in window if e[0] == 'addProgressionEvent'),
           'statsBefore': stats0, 'statsAtWin': stats_win, 'statsAfter': stats1,
           'statsStoredIdentical': stats0['stored'] == stats_win['stored'] == stats1['stored'],
           'statsMemIdentical': stats0['mem'] == stats_win['mem'] == stats1['mem'], 'acts': acts, 'windowLog': window}
    iso['pass'] = bool(count['level'] == 0 and count['lines'] == 0 and count['ui'] == 0 and iso['progression'] == 0
                       and iso['statsStoredIdentical'] and iso['statsMemIdentical'] and count['edit'] > 0)
    return iso


def sc_telemetry_editor(page, info):
    with open(TELEMETRY_EDITOR_EXPECTED) as f:
        want = json.load(f)
    errors, steps = [], []
    buttons = {}  # TASK-233: toolbar button id -> editor: event ids its clicks produced
    with telemetry_page(page, errors, has_touch=True) as p:
        backend = p.evaluate("ANALYTICS_BACKEND.backendId")

        def step(name):
            steps.append({'step': name, 'editorMode': p.evaluate("editorMode"), 'playtest': p.evaluate("!!playtestLevel"),
                          'logLength': p.evaluate("ANALYTICS.debugLog.length")})
            if TELEMETRY_STEP_HOOK:
                TELEMETRY_STEP_HOOK(p, name)

        def tb(bid, touch=False, after=None):
            # one toolbar button click (or touch tap); after() runs before the events are collected (import: pick a file)
            n = p.evaluate("ANALYTICS.debugLog.length")
            if touch:
                p.touchscreen.tap(*to_client(p, *p.evaluate(EDITOR_BTN_CENTRE_JS, bid)))
                frames(p)
            else:
                editor_tool(p, bid)
            if after:
                after()
            new = p.evaluate("n => ANALYTICS.debugLog.slice(n).filter(e => e.fn == 'addDesignEvent' &&"
                             " String(e.args[0]).startsWith('editor:')).map(e => e.args[0])", n)
            buttons.setdefault(bid, []).extend(new)
            return new
        if p.evaluate("levels[thisLevel].srcId") != 1:
            raise RuntimeError('boot did not open srcId 1')
        step('boot')
        open_menu(p)
        click(p, *p.evaluate(EDITOR_BUTTON_JS))
        if not p.evaluate("editorMode"):
            raise RuntimeError('menu editor button did not open the editor')
        step('open menu')
        n0 = p.evaluate("editor.level.lines.length")
        tb('line')
        click(p, *EDITOR_LINE[0])
        click(p, *EDITOR_LINE[1])
        if p.evaluate("editor.level.lines.length") != n0 + 1:
            raise RuntimeError('line tool did not add a line')
        step('line')
        tb('play')
        if p.evaluate("editorMode") or not p.evaluate("!!playtestLevel"):
            raise RuntimeError('play did not start a play-test')
        frames(p, 10)
        step('playtest')
        click(p, *box_centre(p, "editIconRect()"))
        if not p.evaluate("editorMode") or p.evaluate("!!playtestLevel"):
            raise RuntimeError('edit box did not return to the editor')
        step('back')
        with p.expect_download() as dl:
            tb('export')
        exported = dl.value.suggested_filename
        step('export')
        level_json = p.evaluate("editorLevelToJSON(editor.level)")
        tb('exit')
        if p.evaluate("editorMode") or p.evaluate("levels[thisLevel].lines.length") != n0 + 1:
            raise RuntimeError('exit did not write the line back')
        step('exit')
        telemetry_run(p)
        p.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0 }")
        p.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
        step('win')
        click(p, *p.evaluate(WIN_EDITOR_JS))
        if not p.evaluate("editorMode"):
            raise RuntimeError('win window editor button did not open the editor')
        step('open win')
        tb('exit')
        if p.evaluate("editorMode"):
            raise RuntimeError('exit did not close the editor')
        step('exit unchanged')
        toolbar_drag = toolbar_session(p, tb, step)
        objects = objects_session(p, tb, step)  # TASK-234
        iso = playtest_session(p, tb, step)  # TASK-235
        open_menu(p)
        click(p, *p.evaluate(EDITOR_BUTTON_JS))
        if not p.evaluate("editorMode"):
            raise RuntimeError('menu editor button did not open the editor (2)')
        step('open menu 2')
        p.evaluate("() => window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: false}))")
        step('pagehide')
        actual = p.evaluate(TELEMETRY_EDITOR_LOG_JS)
        full = p.evaluate(FULL_LOG_JS)
        bspec = p.evaluate("EDITOR_BUTTONS.map(b => ({id: b.id, kind: b.kind}))")
        page_slugs = p.evaluate("ms => Object.fromEntries(ms.map(m => [m, TELEMETRY.editorErrorCode(m)]))",
                                [m['message'] for m in editor_error_messages()])
        hv = p.evaluate("""() => {
            const A = editorCloneLevel(levels[thisLevel]), B = editorCloneLevel(levels[thisLevel])
            const C = editorCloneLevel(levels[thisLevel]); C.lines[0].posX += 1
            return {a: TELEMETRY.levelHash(A), b: TELEMETRY.levelHash(B), moved: TELEMETRY.levelHash(C),
                    jsonA: editorLevelToJSON(A), jsonMoved: editorLevelToJSON(C)} }""")
    TELEMETRY_LOGS['telemetry_editor'] = full
    hx = re.compile(r'^[0-9a-f]{8}$')
    hj = {'level': 'levels[thisLevel] (srcId 1 after the editor exit)', 'cloneA': hv['a'], 'cloneB': hv['b'],
          'oneLineMoved1px': hv['moved'], 'pythonFnvA': fnv1a(hv['jsonA']), 'pythonFnvMoved': fnv1a(hv['jsonMoved']),
          'exportedLevelHashPython': fnv1a(level_json)}
    hj['sameForClones'] = hv['a'] == hv['b']
    hj['differsAfterMove'] = hv['moved'] != hv['a']
    hj['hexForm'] = all(hx.match(v) is not None for v in (hv['a'], hv['b'], hv['moved']))
    hj['matchesPython'] = hj['pythonFnvA'] == hv['a'] and hj['pythonFnvMoved'] == hv['moved']
    hj['pass'] = bool(hj['sameForClones'] and hj['differsAfterMove'] and hj['hexForm'] and hj['matchesPython'])
    ids = [e[1] for e in actual]
    seq = {'backend': backend, 'steps': steps, 'expected': want['events'], 'debugLog': actual, 'download': exported,
           'consoleErrors': len(errors), 'errors': errors,
           'gaIdsOk': all(ga_design_id_ok(i) for i in ids), 'badIds': [i for i in ids if not ga_design_id_ok(i)],
           'summaryHashPython': fnv1a(level_json),
           'summaryHashInLog': sorted({i.split(':')[3] for i in ids if i.startswith('editor:sum:')}), 'fullLog': full}
    seq['matchExpected'] = telemetry_match(actual, want['events'])
    seq['coverage'] = telemetry_coverage({'telemetry_editor': full}, editor=True)
    seq['pass'] = bool(seq['matchExpected'] and seq['gaIdsOk'] and backend == TELEMETRY_BACKEND and not errors
                       and seq['coverage']['pass'])
    allcov = write_coverage()  # TASK-236: all three logs when levels + ui ran before in this run
    if allcov is not None:
        info['telemetryCoverage'] = {'scope': allcov['scope'], 'pass': allcov['pass'], 'uncovered': allcov['uncovered']}
    with open(os.path.join(OUT_DIR, 'sequence_editor.json'), 'w') as f:
        json.dump(seq, f, separators=(',', ':'))
    with open(os.path.join(OUT_DIR, 'hash.json'), 'w') as f:
        json.dump(hj, f, separators=(',', ':'))
    # TASK-233: every EDITOR_BUTTONS id of kind tool / toggle / action with the editor: events its clicks produced
    ids_kinds = [(b['id'], b['kind']) for b in bspec]
    bj = {'source': 'EDITOR_BUTTONS (js/editor.js), kinds tool/toggle/action', 'toolbarDrag': toolbar_drag,
          'buttons': [{'id': i, 'kind': k, 'events': buttons.get(i, [])} for i, k in ids_kinds if k != 'value']}
    bj['zeroEvents'] = [b['id'] for b in bj['buttons'] if not b['events']]
    bj['importOutcomes'] = sorted({e.split(':')[3] for e in buttons.get('import', []) if e.startswith('editor:import:')})
    bj['refusedResize'] = [e for e in actual if e[1].startswith('editor:portal_size:') and e[2] == 0]
    bj['lineKClampAt0'] = [e for e in actual if e[1].startswith('editor:linek:') and e[1].endswith(':dec') and e[2] == 0]
    bj['rotateTargets'] = sorted({e.split(':')[4] for e in ids if e.startswith('editor:rotate:')})
    bj['pass'] = bool(bj['buttons'] and not bj['zeroEvents'] and bj['importOutcomes'] == ['invalid', 'ok', 'old_format']
                      and bj['refusedResize'] and len(bj['lineKClampAt0']) >= 2 and bj['rotateTargets'] == ['flag', 'line', 'portal']
                      and any(e.startswith('editor:bar_move:') for e in toolbar_drag))
    with open(os.path.join(OUT_DIR, 'buttons.json'), 'w') as f:
        json.dump(bj, f, separators=(',', ':'))
    # TASK-234: object events per scripted act, the error messages of editorShowError vs the run, the touch drag
    oj = {'acts': objects['events'], 'eventIds': sorted({e[1] for e in actual})}
    with open(os.path.join(OUT_DIR, 'objects.json'), 'w') as f:
        json.dump(oj, f, separators=(',', ':'))
    ej = editor_error_report(ids, page_slugs)
    with open(os.path.join(OUT_DIR, 'errors.json'), 'w') as f:
        json.dump(ej, f, separators=(',', ':'))
    t = objects['touch']
    tj = dict(t)
    tj['lineEndEvents'] = [e for e in t['events'] if e[0].startswith('editor:line_end:')]
    tj['mouseLineEndEvents'] = [e for e in t['mouseEvents'] if e[0].startswith('editor:line_end:')]
    tj['endMoved'] = t['endBefore'] != t['endAfter']
    tj['pass'] = bool(len(tj['lineEndEvents']) == 1 and len(tj['mouseLineEndEvents']) == 1 and
                      tj['lineEndEvents'][0][0] == tj['mouseLineEndEvents'][0][0] and tj['endMoved'] and
                      t['inputs']['touchstart'] == 1 and t['inputs']['touchend'] == 1 and t['inputs']['mousedown'] == 0)
    with open(os.path.join(OUT_DIR, 'touch.json'), 'w') as f:
        json.dump(tj, f, separators=(',', ':'))
    # TASK-235: every edit: hash equals an editor:sum hash sent at 'play' (the editor:sum events right after btn:play)
    play_hashes = []
    for i, e in enumerate(actual):
        if e[1].startswith('editor:btn:') and e[1].endswith(':play') and i + 1 < len(actual) and actual[i + 1][1].startswith('editor:sum:'):
            play_hashes.append(actual[i + 1][1].split(':')[3])
    edit_ids = [e[1] for e in actual if e[1].startswith('edit:')]
    iso['editHashes'] = sorted({i.split(':')[1] for i in edit_ids})
    iso['playSumHashes'] = play_hashes
    iso['editHashEqualsPlaySum'] = bool(edit_ids and set(iso['editHashes']) <= set(play_hashes) and iso['hash'] in play_hashes)
    iso['pass'] = bool(iso['pass'] and iso['editHashEqualsPlaySum'])
    with open(os.path.join(OUT_DIR, 'isolation.json'), 'w') as f:
        json.dump(iso, f, separators=(',', ':'))
    if not iso['pass']:
        raise RuntimeError('play-test isolation / hash check failed (isolation.json)')
    if not ej['pass']:
        raise RuntimeError('editor errors: not produced %s (errors.json)' % ej['notProduced'])
    if not tj['pass']:
        raise RuntimeError('touch line_end drag check failed (touch.json)')
    info['telemetry'] = {'sequencePass': seq['pass'], 'hashPass': hj['pass'], 'buttonsPass': bj['pass'], 'events': len(actual)}
    if not seq['pass']:
        raise RuntimeError('telemetry editor sequence mismatch (sequence_editor.json)')
    if not bj['pass']:
        raise RuntimeError('toolbar button coverage failed (buttons.json)')
    if not hj['pass']:
        raise RuntimeError('levelHash check failed (hash.json)')
    if allcov is not None and not allcov['pass']:
        raise RuntimeError('telemetry coverage: uncovered %s (coverage.json)' % allcov['uncovered'])


SPEED_CONCEPT = os.path.join(ROOT, 'artifacts', 'concepts', 'speed', '14-arrow-centre-big3x-v2.png')


def speed_centre(out_dir, page_dpr):
    # centre.json: bright-pixel bbox of the double arrow in speed_off.png, inside the box (3 px stroke margin)
    # and outside the measured '3x' label box; centre vs the box centre in logical px
    from PIL import Image
    d = SPEED.get('speed_off')
    if not d:
        return
    r = d['state']['rect']
    lab = d.get('label')
    k = page_dpr
    im = Image.open(os.path.join(out_dir, 'speed_off.png')).convert('RGB')
    xs, ys = [], []
    for py in range(int((r[1] + 3) * k), int((r[1] + r[3] - 3) * k)):
        for px in range(int((r[0] + 3) * k), int((r[0] + r[2] - 3) * k)):
            lx, ly = px / k, py / k
            if lab and lab[0] - 2 <= lx <= lab[2] + 2 and lab[1] - 2 <= ly <= lab[3] + 2:
                continue
            if min(im.getpixel((px, py))) > 200:
                xs.append(px); ys.append(py)
    bbox = [min(xs) / k, min(ys) / k, (max(xs) + 1) / k, (max(ys) + 1) / k]
    c = [(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2]
    box_c = [r[0] + r[2] / 2, r[1] + r[3] / 2]
    err = [abs(c[0] - box_c[0]), abs(c[1] - box_c[1])]
    out = {'dpr': k, 'rect': r, 'labelBox': lab, 'threshold': 'min(r,g,b)>200', 'nPixels': len(xs),
           'arrowBboxLogical': bbox, 'arrowCentre': c, 'boxCentre': box_c, 'errPx': err,
           'pass': bool(err[0] <= 1 and err[1] <= 1)}
    with open(os.path.join(out_dir, 'centre.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    return out


def speed_hud_compare(out_dir):
    # hud_compare.png: the real HUD row (2x crop 930..1270 x 10..96, scaled like the concept inset, k 1.45) in both
    # states on the left, the concept-14 inset block (both states) on the right
    from PIL import Image, ImageDraw
    try:
        off = Image.open(os.path.join(out_dir, 'speed_off.png')).convert('RGB')
        on = Image.open(os.path.join(out_dir, 'speed_on.png')).convert('RGB')
    except FileNotFoundError:
        return
    if not os.path.exists(SPEED_CONCEPT):  # gitignored artifacts/ absent (clean checkout): visual aid only
        print('hud_compare skipped: concept missing %s' % SPEED_CONCEPT)
        return
    con = Image.open(SPEED_CONCEPT).convert('RGB')
    k = off.width / 1280
    crop = lambda im, kk: im.crop((int(930 * kk), int(10 * kk), int(1270 * kk), int(96 * kk)))
    W, H = int(340 * 1.45 * 2), int(86 * 1.45 * 2)
    a, b = crop(off, k).resize((W, H)), crop(on, k).resize((W, H))
    ins = con.crop((755 * 2, 474 * 2, 1266 * 2, 790 * 2))
    hgt = max(2 * H + 120, ins.height + 60)
    out = Image.new('RGB', (W + ins.width + 60, hgt), (4, 14, 28))
    dr = ImageDraw.Draw(out)
    out.paste(a, (20, 40)); out.paste(b, (20, 80 + H))
    out.paste(ins, (W + 40, 40))
    dr.text((20, 10), 'game speed_off.png (1x)', fill=(200, 230, 255))
    dr.text((20, 50 + H), 'game speed_on.png (3x)', fill=(200, 230, 255))
    dr.text((W + 40, 10), 'concept 14-arrow-centre-big3x-v2.png inset (1x / 3x on)', fill=(200, 230, 255))
    out.save(os.path.join(out_dir, 'hud_compare.png'))

# TASK-238: first-30-seconds telemetry, load timing + session context (js/telemetry.js sendLoad, index.html boot marks).
# none backend, own context with clean storage, page.clock installed before navigation. The load:/ctx: ids of
# ANALYTICS.debugLog must equal tests/visual/telemetry_expected_first30.json 'events' in order; a reload in the same
# storage must give 'afterReload' (ctx:visitor:ret). Stage values: html <= dom <= boot <= platform <= storage <= fonts
# <= first_frame, all >= 0. Writes sequence_first60.json (TASK-312), visitor.json and throttle.json (informational: load:first_frame
# unthrottled vs. a CDP Slow 3G run; never fails the scenario).
# TASK-312: the first-60 window (f60:); the expected file is written by tests/visual/f60_expected.py from a run
TELEMETRY_FIRST30_EXPECTED = os.path.join(ROOT, 'tests', 'visual', 'telemetry_expected_first60.json')
TELEMETRY_FIRST30_LOG_JS = """() => ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent' && /^(load|ctx):/.test(String(e.args[0])))
    .map(e => [e.args[0], e.args[1] ?? null])"""
FIRST30_ORDER = ['html', 'dom', 'boot', 'platform', 'storage', 'fonts', 'first_frame']
# DevTools 'Slow 3G' preset (latency 400 ms x 5, 500 kbit/s x 0.8 down, 500 kbit/s x 0.8 up)
SLOW_3G = {'offline': False, 'latency': 2000, 'downloadThroughput': 500 * 1024 / 8 * 0.8,
           'uploadThroughput': 500 * 1024 / 8 * 0.8}


def first30_values(log):
    vals = {e[0][len('load:'):]: e[1] for e in log if e[0].startswith('load:')}
    seq = [vals.get(k) for k in FIRST30_ORDER]
    ok = all(isinstance(v, (int, float)) and v >= 0 for v in seq) and all(a <= b for a, b in zip(seq, seq[1:]))
    return vals, ok


# TASK-239: first-30 funnel ('f30:' ids, js/telemetry.js F30_STEPS). Each visitor opens its own clean context (touch on),
# boots with page.clock installed before navigation, then the clock is paused and every action happens at an exact
# fake time T (ms since t0, clock.run_for); no frames() / rAF waits while paused. Visitors (all 'new'):
#   A: one press (on the ball: no line starts) at 5 s, pagehide at 12 s, clock to 31 s (no 'end' after a pagehide)
#   B: point 1 only at 2 s; 'end' at 30 s; after the window (31 s+) point 2 + run, a hide and a pagehide send nothing
#   C: touch drag line (point1 / point2 / auto-run), off-map, play + HUD restart, bin, a mouse line (auto-run), win
#      (ball put on the flag as telemetry_levels does), end at 30 s; then a menu click at 31 s sends nothing
#   D: the steps A..C do not reach: reject_limit, line_drag, pause, menu_open, map_open, level_change, hidden (+ leave)
# TASK-240: the clock is paused before navigation and stepped to t0 (F30Visitor). Every visitor's f30:press /
# f30:hb ids are compared with the expected 'presses' / 'heartbeats' (tests/visual/f30_expected.py writes them from a
# run); B moves the mouse on a known path (F30_B_PATH -> F30_B_BEATS), C presses the completion window (other), D the
# speed box twice and stays hidden over one beat (visible 0), E taps (touch) at the points others press with the mouse.
# Writes targets.json and heartbeat.json besides funnel.json / window.json.
# TASK-312: the window is 60 s with the prefix 'f60:' (scenario telemetry_first60, alias telemetry_first30): visitors
# stay to 60 s (12 beats, each + hover), after-window actions at 61 s+; visitor F covers the detail inputs (keys, right
# click, wheel, pinch, resize / orientation, hover on HUD boxes); f60:pt / f60:run come from B-E's lines and runs.
# Every visitor's detail events are compared with the expected 'detail' (tests/visual/f60_expected.py), detail.json
# checks every kind. Writes sequence_first60.json (was sequence_first30.json).
TELEMETRY_F30_LOG_JS = """() => ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent' && String(e.args[0]).startsWith('f60:'))
    .map(e => [e.args[0], e.args[1] ?? null])"""
F30_STEPS = ['first_move', 'first_press', 'point1', 'point2', 'line_drag', 'line_delete', 'reject_limit', 'run', 'pause',
             'offmap', 'restart', 'win', 'menu_open', 'map_open', 'level_change', 'hidden']
# TASK-312: the window is 60 s (f60:), heartbeats every 5 s up to 60 s (12 beats)
F60_WINDOW = 60000
F60_BEATS = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60]
F60_KEYS = ['arrow', 'letter', 'digit', 'space', 'enter', 'escape', 'other']
F60_DETAIL = ('pt', 'run', 'key', 'rclick', 'resize', 'orient', 'wheel', 'pinch')
F30_HIDE_JS = """() => { Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'hidden'});
    Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
    document.dispatchEvent(new Event('visibilitychange'));
    delete document.visibilityState; delete document.hidden; document.dispatchEvent(new Event('visibilitychange')) }"""
# TASK-240: hidden across a heartbeat (visible 0), then visible again
F30_HIDE_ON_JS = """() => { Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'hidden'});
    Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
    document.dispatchEvent(new Event('visibilitychange')) }"""
F30_HIDE_OFF_JS = """() => { delete document.visibilityState; delete document.hidden;
    document.dispatchEvent(new Event('visibilitychange')) }"""
F30_PAGEHIDE_JS = "() => window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: false}))"


F30_T0_JS = "typeof TELEMETRY != 'undefined' && typeof bootComplete != 'undefined' && TELEMETRY.sinceT0() !== null"


def F30_CLOCK_INIT(p):
    # TASK-240: fake clock installed and paused before navigation; F30Visitor steps it to t0
    p.clock.install()
    p.clock.pause_at(time.time() + 1)


class F30Visitor:
    def __init__(self, p):
        self.p = p
        self.timeline = []
        self.presses = []
        # TASK-240: the page loads under a clock paused before navigation (F30_CLOCK_INIT) and boots in 16 ms fake
        # steps until t0, so t0 and every later frame sit on the fake clock's frame grid (no real-time lag: step
        # times found on frames, e.g. offmap / win, are exact in every run)
        t1 = time.time()
        while not p.evaluate(F30_T0_JS):
            if time.time() - t1 > 60:
                raise RuntimeError('f30 visitor: no t0 within 60 s of stepping the paused clock')
            p.clock.run_for(16)
        self.start = p.evaluate("TELEMETRY.sinceT0()")
        if self.start is None or not 0 <= self.start < 16:
            raise RuntimeError('t0 not inside the last 16 ms step: %r' % self.start)

    def now(self):
        return self.p.evaluate("TELEMETRY.sinceT0()")

    def at(self, t, label=None):
        d = t - self.now()
        if d < 0:
            raise RuntimeError('f30 visitor: %s at %d ms is already past (%d)' % (label, t, self.now()))
        if d:
            self.p.clock.run_for(d)
        if self.now() != t:
            raise RuntimeError('f30 visitor: clock at %d, wanted %d' % (self.now(), t))
        if label:
            self.timeline.append([t, label])

    def wait_for(self, js, limit, step=100, label=None):
        # advance in fixed steps until js holds (the game loop's frames run inside run_for)
        while not self.p.evaluate(js):
            if self.now() >= limit:
                raise RuntimeError('f30 visitor: %s not reached by %d ms' % (js, limit))
            self.p.clock.run_for(step)
        if label:
            self.timeline.append([self.now(), label])
        return self.now()

    # TASK-240: every press is recorded as [t, 'mouse' | 'touch', x, y] (logical px); the n-th press inside the
    # window must be the n-th f30:press event
    def press(self, kind, x, y):
        self.presses.append([self.now(), kind, x, y])

    def click(self, x, y):
        self.press('mouse', x, y)
        self.p.mouse.click(*to_client(self.p, x, y))

    def move(self, x, y):
        self.p.mouse.move(*to_client(self.p, x, y))

    def down(self, x, y):
        self.press('mouse', x, y)
        self.p.mouse.move(*to_client(self.p, x, y))
        self.p.mouse.down()

    def touch_start(self, cdp, x, y):
        self.press('touch', x, y)
        cx, cy = to_client(self.p, x, y)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': cx, 'y': cy}]})

    def tap(self, cdp, x, y):
        self.touch_start(cdp, x, y)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})

    def log(self):
        return self.p.evaluate(TELEMETRY_F30_LOG_JS)


def f30_next(t, step=1000):
    return (t // step + 1) * step


def f30_visitor_a(v):
    v.at(5000, 'press on the ball')
    v.click(*v.p.evaluate("[ball.posX, ball.posY]"))
    if v.p.evaluate("!!line"):
        raise RuntimeError('A: the press started a line')
    v.at(12000, 'pagehide')
    v.p.evaluate(F30_PAGEHIDE_JS)
    v.at(61000, 'clock past the window')


def f30_visitor_b(v):
    (x1, y1), (x2, y2) = LINE_X
    v.at(2000, 'point 1')
    v.click(x1, y1)
    if not v.p.evaluate("!!line"):
        raise RuntimeError('B: point 1 not set')
    # TASK-240: known pointer path for exact heartbeat moved / idle values (F30_B_BEATS)
    for t, label, act in F30_B_PATH:
        v.at(t, label)
        if act == 'key':
            v.p.keyboard.press('Shift')
        else:
            v.move(*act)
    v.at(60000, 'window end')
    v.at(61000, 'point 2 after the window (line placed, auto-run)')
    v.move(x2, y2)
    v.click(x2, y2)
    if not v.p.evaluate("levelStarted && physics"):
        raise RuntimeError('B: the line after the window did not start the run')
    v.at(61500, 'hide after the window')
    v.p.evaluate(F30_HIDE_JS)
    v.at(62000, 'pagehide after the window')
    v.p.evaluate(F30_PAGEHIDE_JS)


# TASK-240: visitor B after point 1 at (700, 600) 2 s: mouse moves (one mousemove each) and a key press
F30_B_PATH = [(7000, 'move 300 px right', (1000, 600)), (12000, 'move 400 px up', (1000, 200)),
              (17000, 'key press (Shift)', 'key'), (22000, 'move 500 px back to point 1', (700, 600))]
# hand-computed beats: [s, moved, idle, visible, step] (step 3 = point1); TASK-312: 12 beats up to 60 s (no input
# after 22 s: idle grows by 5000 per beat)
F30_B_BEATS = [[5, 0, 3000, 1, 3], [10, 300, 3000, 1, 3], [15, 400, 3000, 1, 3], [20, 0, 3000, 1, 3],
               [25, 500, 3000, 1, 3]] + [[s, 0, (s - 22) * 1000, 1, 3] for s in range(30, 61, 5)]


def f30_visitor_c(v, cdp):
    (x1, y1), (x2, y2) = LINE_X
    v.at(1000, 'mouse move')
    v.move(300, 650)
    # line 1 by touch: touchstart (point 1) at 2 s, moves, touchend (point 2, auto-run) at 3 s
    ax, ay = to_client(v.p, x1, y1)
    bx, by = to_client(v.p, x2, y2)
    v.at(2000, 'touchstart (line 1)')
    v.touch_start(cdp, x1, y1)
    if not v.p.evaluate("!!line"):
        raise RuntimeError('C: touch did not start a line')
    for i in range(1, 5):
        v.at(2000 + i * 200, 'touchmove')
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [
            {'x': ax + (bx - ax) * i / 4, 'y': ay + (by - ay) * i / 4}]})
    v.at(3000, 'touchend (line 1 placed, auto-run)')
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    if not v.p.evaluate("levelStarted && physics && lines.filter(l => l.type == 'player').length == 1"):
        raise RuntimeError('C: touch line not placed / run not started')
    t = v.wait_for("TELEMETRY.attempt().n == 2 && !levelStarted", 25000, label='off-map')
    t = f30_next(t)
    v.at(t, 'play box (run again)')
    v.click(*v.p.evaluate(PLAY_ICON_JS))
    v.at(t + 500, 'HUD restart box')
    if not v.p.evaluate("restartIconVisible()"):
        raise RuntimeError('C: restart box hidden')
    v.click(*box_centre(v.p, "restartIconRect()"))
    v.at(t + 1000, 'select line 1')
    mid = v.p.evaluate("(() => { const l = lines.find(l => l.type == 'player'); return [(l.posX + l.posX2) / 2, (l.posY + l.posY2) / 2] })()")
    v.click(*mid)
    if v.p.evaluate("playerSel") is None:
        raise RuntimeError('C: line 1 not selected')
    v.at(t + 1500, 'bin')
    v.click(*v.p.evaluate("binCenter(lines[playerSel])"))
    v.at(t + 2500, 'line 2 point 1 (mouse)')
    v.click(x1, y1)
    v.at(t + 3000, 'line 2 point 2 (auto-run)')
    v.move(x2, y2)
    v.click(x2, y2)
    if not v.p.evaluate("levelStarted && physics && lines.filter(l => l.type == 'player').length == 1"):
        raise RuntimeError('C: line 2 not placed / run not started')
    v.p.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0 }")
    w = v.wait_for("levelCompletedWindow", 29000, step=16, label='win')
    v.at(f30_next(w), 'press on the completion window (not a button): other')
    v.click(*v.p.evaluate("(() => { const P = menuLayout('win').panel; return [P[0] + 20, P[1] + 20] })()"))
    if not v.p.evaluate("levelCompletedWindow"):
        raise RuntimeError('C: the completion window closed')
    v.at(60000, 'window end')
    v.at(61000, 'completion-window restart after the window')
    v.click(*v.p.evaluate(WIN_RESTART_JS))
    return w


def f30_visitor_d(v):
    (x1, y1), (x2, y2) = LINE_X
    v.at(1000, 'line point 1')
    v.click(x1, y1)
    v.at(1500, 'line point 2 (auto-run)')
    v.move(x2, y2)
    v.click(x2, y2)
    t = f30_next(v.wait_for("TELEMETRY.attempt().n == 2 && !levelStarted", 20000, label='off-map'))
    v.at(t, 'field click at the line limit')
    v.click(300, 700)
    v.at(t + 1000, 'drag the line end')
    v.down(x2, y2)
    v.at(t + 1200)
    v.p.mouse.move(*to_client(v.p, x2 - 60, y2 + 20), steps=4)
    v.at(t + 1400)
    v.p.mouse.up()
    v.at(t + 2000, 'play box (run)')
    v.click(*v.p.evaluate(PLAY_ICON_JS))
    v.at(t + 2500, 'play box (pause)')
    v.click(*v.p.evaluate(PLAY_ICON_JS))
    # TASK-240: speed box on / off while paused (no physics runs at 3x)
    v.at(t + 2700, 'HUD speed box (3x on)')
    v.click(*box_centre(v.p, "speedIconRect()"))
    v.at(t + 2800, 'HUD speed box (3x off)')
    v.click(*box_centre(v.p, "speedIconRect()"))
    if v.p.evaluate("speedMul") != 1:
        raise RuntimeError('D: speed box toggles did not return to 1x')
    v.at(t + 3000, 'menu icon')
    v.click(*v.p.evaluate("[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]"))
    v.at(t + 3500, 'Levels (map)')
    v.click(*v.p.evaluate(LEVELS_BUTTON_JS))
    pt = v.p.evaluate(LEVEL_POINT_JS, 1)
    v.at(t + 4000, 'map: select level 2')
    v.click(*pt)
    v.at(t + 4500, 'map: start level 2')
    v.click(*pt)
    if v.p.evaluate("drawMap || levels[thisLevel].srcId == 1"):
        raise RuntimeError('D: level 2 not started from the map')
    v.at(t + 5500, 'tab hidden (stays hidden over the next beat: visible 0)')
    v.p.evaluate(F30_HIDE_ON_JS)
    v.at(f30_next(t + 5500, 5000) + 1000, 'tab visible again')
    v.p.evaluate(F30_HIDE_OFF_JS)
    v.at(60000, 'window end')
    v.at(61000, 'menu icon after the window')
    v.click(*v.p.evaluate("[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]"))


# TASK-240: visitor E, touch presses on the targets other visitors press with the mouse at the same logical point
# (ball, flag, HUD menu box, pause menu 'Levels', a route-map level slot) plus mouse presses on the ball and the flag
F30_FLAG_JS = """(() => { const L = curLevel(), t = [flag[2], flag[3], flag[4]];
    return [L.flagX + (t[0][0] + t[1][0] + t[2][0]) / 3, L.flagY + (t[0][1] + t[1][1] + t[2][1]) / 3] })()"""


def f30_visitor_e(v, cdp):
    ball = v.p.evaluate("[ball.posX, ball.posY]")
    v.at(1000, 'touch tap on the ball')
    v.tap(cdp, *ball)
    v.at(1500, 'mouse press on the ball (same point)')
    v.click(*ball)
    fl = v.p.evaluate(F30_FLAG_JS)
    v.at(2000, 'mouse press on the flag (a line starts there)')
    v.click(*fl)
    v.at(3000, 'touch tap on the flag (same point; the line is placed, auto-run)')
    v.tap(cdp, *fl)
    menu = v.p.evaluate("[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]")
    v.at(3500, 'touch tap on the HUD menu box')
    v.tap(cdp, *menu)
    if not v.p.evaluate("drawMenu"):
        raise RuntimeError('E: the pause menu did not open')
    v.at(4000, 'touch tap on Levels (map)')
    v.tap(cdp, *v.p.evaluate(LEVELS_BUTTON_JS))
    if not v.p.evaluate("drawMap"):
        raise RuntimeError('E: the route map did not open')
    v.at(4500, 'touch tap on the level 2 slot')
    v.tap(cdp, *v.p.evaluate(LEVEL_POINT_JS, 1))
    v.at(60000, 'window end')
    v.at(61000, 'clock past the window (60 s beat and end fire just after t0 + 60 s)')


# TASK-312: visitor F, the first-60 detail inputs: one key of each category, a right click, a wheel, a ctrl+wheel
# (trackpad pinch) and a two-finger touch (pinch), the mouse resting on HUD boxes over beats (hover), a portrait resize
# and back (resize + orient); stays past 60 s (12 beats). Events from the browser's own event loop (resize, the
# orientation media query, wheel) are waited for in real time while the fake clock stays where it is.
F60_F_KEYS = [('ArrowLeft', 'arrow'), ('a', 'letter'), ('7', 'digit'), (' ', 'space'), ('Enter', 'enter'),
              ('Escape', 'escape'), ('Shift', 'other')]


def f60_wait_real(v, js, label, timeout=10):
    t1 = time.time()
    while not v.p.evaluate(js):
        if time.time() - t1 > timeout:
            raise RuntimeError('F: %s not seen within %d s (real time)' % (label, timeout))
        time.sleep(0.05)


def f60_count_js(prefix):
    return "ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent' && String(e.args[0]).startsWith(%s)).length" % json.dumps(prefix)


def f60_visitor_f(v, cdp):
    t = 1000
    for key, cat in F60_F_KEYS:
        v.at(t, 'key %r (%s)' % (key, cat))
        v.p.keyboard.press(key)
        t += 100
    if v.p.evaluate("drawMenu || drawMap || editorMode"):
        raise RuntimeError('F: a key press changed the game screen')
    v.at(2000, 'right click on the field')
    v.press('mouse', 640, 400)
    v.p.mouse.click(*to_client(v.p, 640, 400), button='right')
    if v.p.evaluate("!!line"):
        raise RuntimeError('F: the right click started a line')
    v.at(3000, 'wheel')
    v.p.mouse.wheel(0, 120)
    f60_wait_real(v, f60_count_js('f60:wheel') + ' >= 1', 'f60:wheel')
    v.at(3500, 'ctrl + wheel (trackpad pinch)')
    v.p.keyboard.down('Control')
    v.p.mouse.wheel(0, -120)
    v.p.keyboard.up('Control')
    f60_wait_real(v, f60_count_js('f60:pinch') + ' >= 1', 'f60:pinch (ctrl wheel)')
    # two fingers down at once on the field (both presses recorded as 'pinch' input), then lifted
    v.at(4000, 'two-finger touch (pinch)')
    a, b = (400, 500), (560, 500)
    v.press('pinch', *a)
    v.press('pinch', *b)
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [
        dict(zip(('x', 'y'), to_client(v.p, *a))), dict(zip(('x', 'y'), to_client(v.p, *b)))]})
    v.at(4200, 'fingers lifted')
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    v.at(4500, 'mouse rests on the HUD play box (hover at 5 s)')
    v.move(*v.p.evaluate(PLAY_ICON_JS))
    v.at(9000, 'mouse rests on the HUD menu box (hover at 10 s)')
    v.move(*v.p.evaluate("[menuIconRect[0][0] + 31, menuIconRect[0][1] + 31]"))
    v.at(14000, 'mouse rests on the ball (hover at 15 s)')
    v.move(*v.p.evaluate("[ball.posX, ball.posY]"))
    v.at(20000, 'portrait viewport 600x900 (resize + orient)')
    v.p.set_viewport_size({'width': 600, 'height': 900})
    f60_wait_real(v, f60_count_js('f60:orient:portrait') + ' >= 1 && ' + f60_count_js('f60:resize:') + ' >= 1',
                  'resize + orient portrait')
    v.at(25000, 'landscape viewport 1280x800 again')
    v.p.set_viewport_size(VIEWPORT)
    f60_wait_real(v, f60_count_js('f60:orient:landscape') + ' >= 1 && ' + f60_count_js('f60:resize:') + ' >= 2',
                  'resize + orient landscape')
    v.at(60000, 'window end')
    v.at(61000, 'key press after the window')
    v.p.keyboard.press('b')


F30_TARGETS = ['hud_play', 'hud_menu', 'hud_restart', 'hud_speed', 'bin', 'line_end', 'line', 'ball', 'flag', 'field',
               'menu', 'map', 'other']


def f30_split(log):
    # TASK-240: funnel steps (f60:<new|ret>:...), presses (f60:press:...) and heartbeats (f60:hb:...)
    # TASK-312: + the detail events (f60:pt / run / key / rclick / resize / orient / wheel / pinch)
    kind = lambda e: e[0].split(':')[1]
    return ([e for e in log if kind(e) in ('new', 'ret')], [e for e in log if kind(e) == 'press'],
            [e for e in log if kind(e) == 'hb'], [e for e in log if kind(e) in F60_DETAIL])


def f30_beats(hb):
    # [[s, moved, idle, visible, step, hover], ...] in send order (TASK-312: + hover, the 5th part)
    out = {}
    for e in hb:
        _, _, sec, field = e[0].split(':', 3)
        if field.startswith('hover:'):
            out.setdefault(int(sec), {})['hover'] = field[len('hover:'):]
        else:
            out.setdefault(int(sec), {})[field] = e[1]
    return [[sec, b.get('moved'), b.get('idle'), b.get('visible'), b.get('step'), b.get('hover')] for sec, b in out.items()]


def f30_funnel(log):
    sent = {e[0].split(':')[2]: e[1] for e in log if len(e[0].split(':')) == 3}
    steps = [s for s in F30_STEPS if s in sent]
    leave_step = [e[0].split(':')[3] for e in log if e[0].split(':')[2:3] == ['leave_step']]
    return {'steps': steps, 'times': {s: sent[s] for s in steps},
            'furthest': max([F30_STEPS.index(s) + 1 for s in steps] or [0]),
            'end': sent.get('end'), 'leave': sent.get('leave'), 'leave_step': leave_step[0] if leave_step else None}


def f30_run_visitors(page):
    out = {}
    for name in ('A', 'B', 'C', 'D', 'E', 'F'):
        out[name] = f30_run_visitor(page, name)
    return out


def f30_run_visitor(page, name):
    errors = []
    t1 = time.time()
    with telemetry_page(page, errors, init=F30_CLOCK_INIT, wait_boot=False, has_touch=True) as p:
        v = F30Visitor(p)
        cdp = p.context.new_cdp_session(p) if name in ('C', 'E', 'F') else None
        {'A': f30_visitor_a, 'B': f30_visitor_b, 'C': lambda v: f30_visitor_c(v, cdp), 'D': f30_visitor_d,
         'E': lambda v: f30_visitor_e(v, cdp), 'F': lambda v: f60_visitor_f(v, cdp)}[name](v)
        full = v.log()
        debug_full = p.evaluate(FULL_LOG_JS)  # TASK-241: coverage of the load:/ctx:/f30: rows
        log, press, hb, detail = f30_split(full)
        state = p.evaluate("TELEMETRY.f60State()")
        visitor = p.evaluate("TELEMETRY.firstVisitor()")
        debug_all = p.evaluate("ANALYTICS.debugLog.length")
    return {'visitor': visitor, 'startMs': v.start, 'timeline': v.timeline, 'log': log, 'state': state,
            'press': press, 'hb': hb, 'detail': detail, 'presses': v.presses, 'full': full, 'debugFull': debug_full,
            'debugLogLen': debug_all, 'errors': errors, 'seconds': round(time.time() - t1, 1)}


# TASK-312: detail.json, the f60: detail events of all visitors: every kind present (pt point1 / point2 / drag, run
# win / offmap / restart / abandon, every key category, rclick, resize, orient portrait + landscape, wheel, pinch by
# touch and by ctrl+wheel), GameAnalytics form, values numeric, pt cells = the exact px / 40, nothing after 60 s
F60_DETAIL_RE = {
    'pt': r'^f60:pt:(point1|point2|drag):(\d+)_(\d+):(-?\d+)_(-?\d+)$',
    'run': r'^f60:run:(win|offmap|restart|abandon):(\d+)_(\d+)$',
    'key': r'^f60:key:(' + '|'.join(F60_KEYS) + r')$',
    'rclick': r'^f60:rclick:(\d+)_(\d+)$',
    'resize': r'^f60:resize:(lt480|lt768|lt1024|lt1440|ge1440)$',
    'orient': r'^f60:orient:(portrait|landscape)$',
    'wheel': r'^f60:wheel$', 'pinch': r'^f60:pinch$'}


def f60_detail_check(vis_runs):
    out = {'visitors': {}, 'kinds': {}}
    allev = []
    for n, r in vis_runs.items():
        out['visitors'][n] = r['detail']
        allev += [[n] + e for e in r['detail']]
    seen = {}
    bad = []
    for n, eid, val in allev:
        kind = eid.split(':')[1]
        m = re.match(F60_DETAIL_RE.get(kind, '^$'), eid)
        if not m or not isinstance(val, (int, float)) or val < 0:
            bad.append([n, eid, val])
            continue
        sub = m.group(1) if m.groups() and kind in ('pt', 'run', 'key', 'resize', 'orient') else kind
        seen.setdefault(kind, {}).setdefault(sub, 0)
        seen[kind][sub] += 1
        if kind == 'pt':
            gx, gy, x, y = (int(v) for v in m.groups()[1:])
            if (min(31, max(0, x // 40)), min(19, max(0, y // 40))) != (gx, gy):
                bad.append([n, eid, val, 'cell != px / 40'])
    out['kinds'] = seen
    out['bad'] = bad
    fpin = [e for e in vis_runs['F']['detail'] if e[0] == 'f60:pinch']
    out['checks'] = {
        'pt_point1_point2_drag': set(seen.get('pt', {})) == {'point1', 'point2', 'drag'},
        'run_every_outcome': set(seen.get('run', {})) == {'win', 'offmap', 'restart', 'abandon'},
        'key_every_category': set(seen.get('key', {})) == set(F60_KEYS),
        'rclick': seen.get('rclick', {}).get('rclick', 0) >= 1,
        'resize': sum(seen.get('resize', {}).values()) >= 2,
        'orient_both': set(seen.get('orient', {})) == {'portrait', 'landscape'},
        'wheel': seen.get('wheel', {}).get('wheel', 0) >= 1,
        'pinch_touch_and_ctrl_wheel': len(fpin) == 2,
        'well_formed': not bad,
        'none_after_60s': all(e[1] <= F60_WINDOW for r in vis_runs.values() for e in r['detail'] if e[0].split(':')[1] != 'run'),
        'B_after_window_none': [e[0] for e in vis_runs['B']['detail']] == ['f60:pt:point1:17_15:700_600', 'f60:key:other']}
    out['pass'] = all(out['checks'].values())
    return out


def sc_telemetry_first60(page, info):
    # TASK-312: was sc_telemetry_first30 (scenario name telemetry_first30 stays an alias)
    with open(TELEMETRY_FIRST30_EXPECTED) as f:
        want = json.load(f)
    errors = []
    t_start = time.time()
    with telemetry_page(page, errors, init=lambda p: p.clock.install()) as p:
        backend = p.evaluate("ANALYTICS_BACKEND.backendId")
        frames(p, 3)
        actual = p.evaluate(TELEMETRY_FIRST30_LOG_JS)
        full_first = p.evaluate(FULL_LOG_JS)  # TASK-241: the first (new visitor) load, for coverage
        first = {'visitor': p.evaluate("TELEMETRY.firstVisitor()"),
                 'stored': p.evaluate("async () => (await PLATFORM.storage.getMany([FIRST_STORE]))[FIRST_STORE]")}
        reload_page(p)
        frames(p, 3)
        after = p.evaluate(TELEMETRY_FIRST30_LOG_JS)
        second = {'visitor': p.evaluate("TELEMETRY.firstVisitor()"),
                  'stored': p.evaluate("async () => (await PLATFORM.storage.getMany([FIRST_STORE]))[FIRST_STORE]")}
        full = p.evaluate(FULL_LOG_JS)
    TELEMETRY_LOGS['telemetry_first60'] = full_first + full
    ids, ids_after = [e[0] for e in actual], [e[0] for e in after]
    vals, order_ok = first30_values(actual)
    vals_after, order_ok_after = first30_values(after)
    seq = {'backend': backend, 'clock': 'page.clock.install() before navigation', 'expected': want['events'],
           'ids': ids, 'debugLog': actual, 'matchExpected': ids == want['events'],
           'expectedAfterReload': want['afterReload'], 'idsAfterReload': ids_after, 'debugLogAfterReload': after,
           'matchAfterReload': ids_after == want['afterReload'], 'order': FIRST30_ORDER,
           'values': {k: vals.get(k) for k in FIRST30_ORDER}, 'orderOk': order_ok,
           'valuesAfterReload': {k: vals_after.get(k) for k in FIRST30_ORDER}, 'orderOkAfterReload': order_ok_after,
           'consoleErrors': len(errors), 'errors': errors}
    seq['pass'] = bool(seq['matchExpected'] and seq['matchAfterReload'] and order_ok and order_ok_after
                       and backend == TELEMETRY_BACKEND and not errors)  # TASK-316: live_check runs it with gameanalytics
    # the new code reads / writes bp.first.v1 only through PLATFORM.storage: no localStorage in js/telemetry.js,
    # nor on the index.html lines that mention FIRST_STORE / loadMark / firstFrame
    src = open(os.path.join(ROOT, 'js', 'telemetry.js')).read()
    html_lines = [l for l in open(os.path.join(ROOT, 'index.html')).read().splitlines()
                  if re.search(r'FIRST_STORE|loadMark|firstFrame', l)]
    vis = {'key': 'bp.first.v1', 'first': {**first, 'ctx': [i for i in ids if i.startswith('ctx:visitor:')]},
           'reload': {**second, 'ctx': [i for i in ids_after if i.startswith('ctx:visitor:')]},
           'localStorageInTelemetryJs': src.count('localStorage'),
           'indexHtmlNewLines': html_lines, 'localStorageInIndexHtmlNewLines': sum('localStorage' in l for l in html_lines),
           'storageCalls': re.findall(r'PLATFORM\.storage\.\w+\(\{ \[FIRST_STORE\]', src)}
    vis['pass'] = bool(vis['first']['ctx'] == ['ctx:visitor:new'] and vis['first']['visitor'] == 'new'
                       and vis['reload']['ctx'] == ['ctx:visitor:ret'] and vis['reload']['visitor'] == 'ret'
                       and first['stored'] and second['stored'] == first['stored']
                       and vis['localStorageInTelemetryJs'] == 0 and vis['localStorageInIndexHtmlNewLines'] == 0
                       and vis['storageCalls'])
    seq['seconds'] = round(time.time() - t_start, 1)
    # informational: the same first load under CDP Slow 3G (own clean context)
    thr = {'preset': 'Slow 3G (DevTools)', 'conditions': SLOW_3G, 'unthrottled': {k: vals.get(k) for k in FIRST30_ORDER}}
    terr = []
    try:
        t1 = time.time()

        def slow(p):
            p.clock.install()
            cdp = p.context.new_cdp_session(p)
            cdp.send('Network.enable')
            cdp.send('Network.emulateNetworkConditions', SLOW_3G)
        with telemetry_page(page, terr, init=slow, boot_timeout=300000) as p:
            frames(p, 3)
            tl = p.evaluate(TELEMETRY_FIRST30_LOG_JS)
        tv, tok = first30_values(tl)
        thr.update({'throttled': {k: tv.get(k) for k in FIRST30_ORDER}, 'throttledAll': dict(tl),
                    'throttledOrderOk': tok, 'wallSeconds': round(time.time() - t1, 1), 'errors': terr})
        uf, tf = vals.get('first_frame'), tv.get('first_frame')
        thr['firstFrameMs'] = {'unthrottled': uf, 'throttled': tf}
        thr['slowdown'] = round(tf / uf, 1) if uf and tf else None
    except Exception as e:
        thr['error'] = '%s: %s' % (type(e).__name__, str(e).splitlines()[0] if str(e) else '')
    # TASK-239: first-30 funnel visitors A..D (f30: ids) against want['visitors'] ([id, value] pairs, exact)
    vis_runs = f30_run_visitors(page)
    want_v = want.get('visitors', {})
    seq['visitors'] = {n: {'expected': want_v.get(n), 'actual': r['log'], 'match': r['log'] == want_v.get(n),
                           'timeline': r['timeline'], 'startMs': r['startMs'], 'errors': r['errors'],
                           'timerLatencyMs': r['state']['input']['beats'], 't0': r['state']['t0'],
                           'seconds': r['seconds']} for n, r in vis_runs.items()}
    # TASK-240: f30:press / f30:hb ids and values against want['presses'] / want['heartbeats'] (exact)
    # TASK-312: f60: ids; + the detail events against want['detail'] (exact)
    want_p, want_h, want_d = want.get('presses', {}), want.get('heartbeats', {}), want.get('detail', {})
    for n, r in vis_runs.items():
        seq['visitors'][n].update({'expectedPresses': want_p.get(n), 'presses': r['press'],
                                   'matchPresses': r['press'] == want_p.get(n), 'expectedHeartbeats': want_h.get(n),
                                   'heartbeats': r['hb'], 'matchHeartbeats': r['hb'] == want_h.get(n),
                                   'expectedDetail': want_d.get(n), 'detail': r['detail'],
                                   'matchDetail': r['detail'] == want_d.get(n)})
    seq['visitorsPass'] = all(x['match'] and x['matchPresses'] and x['matchHeartbeats'] and x['matchDetail']
                              and not x['errors'] for x in seq['visitors'].values())
    ga = re.compile(r'^[A-Za-z0-9_.\-]{1,64}$')
    seq['gaForm'] = all(1 <= len(e[0].split(':')) <= 5 and all(ga.match(x) for x in e[0].split(':'))
                        and (e[1] is None or isinstance(e[1], (int, float)))
                        for r in vis_runs.values() for e in r['full'])
    seq['visitorsPass'] = bool(seq['visitorsPass'] and seq['gaForm'])
    # targets.json: the n-th recorded press inside the window is the n-th f30:press event (value = its time, cell =
    # floor(x / 40)_floor(y / 40)); every target at least once; a touch press = the mouse presses at the same point
    tg = {'targets': F30_TARGETS, 'visitors': {}, 'touch': []}
    rows = []
    for n, r in vis_runs.items():
        closed_at = min([x[0] for x in r['timeline'] if x[1] == 'pagehide'] or [F60_WINDOW])
        rec = [x for x in r['presses'] if x[0] <= min(F60_WINDOW, closed_at)]
        vr = []
        for i, (t, kind, x, y) in enumerate(rec):
            ev = r['press'][i] if i < len(r['press']) else None
            parts = ev[0].split(':') if ev else [None] * 4
            cell = '%d_%d' % (min(31, max(0, int(x // 40))), min(19, max(0, int(y // 40))))
            row = {'visitor': n, 't': t, 'input': kind, 'x': round(x, 2), 'y': round(y, 2), 'id': ev and ev[0],
                   'value': ev and ev[1], 'target': parts[2], 'cell': parts[3], 'cellExpected': cell,
                   'ok': bool(ev and ev[1] == t and parts[3] == cell and parts[2] in F30_TARGETS)}
            vr.append(row)
        tg['visitors'][n] = {'recordedInWindow': len(rec), 'pressEvents': len(r['press']),
                             'afterWindowPresses': len(r['presses']) - len(rec), 'presses': vr,
                             'ok': len(rec) == len(r['press']) and all(x['ok'] for x in vr)}
        rows += vr
    count = {t: sum(1 for x in rows if x['target'] == t) for t in F30_TARGETS}
    for x in rows:
        if x['input'] != 'touch':
            continue
        mice = [m for m in rows if m['input'] == 'mouse' and abs(m['x'] - x['x']) < 0.01 and abs(m['y'] - x['y']) < 0.01]
        tg['touch'].append({'visitor': x['visitor'], 't': x['t'], 'x': x['x'], 'y': x['y'], 'target': x['target'],
                            'cell': x['cell'], 'mouse': [[m['visitor'], m['t'], m['target'], m['cell']] for m in mice],
                            'same': bool(mice) and all(m['target'] == x['target'] and m['cell'] == x['cell'] for m in mice)})
    tg['count'] = count
    tg['checks'] = {'every_target': all(count.values()), 'presses_match_events': all(v['ok'] for v in tg['visitors'].values()),
                    'touch_presses': len(tg['touch']) >= 5,
                    'touch_targets': sorted({x['target'] for x in tg['touch']}),
                    'touch_same_as_mouse': all(x['same'] for x in tg['touch']),
                    'no_press_after_window': all(not any(e[1] > F60_WINDOW for e in r['press']) for r in vis_runs.values())}
    tg['pass'] = all(v for k, v in tg['checks'].items() if k != 'touch_targets')
    # heartbeat.json: beats per visitor; B exact against the hand-computed F30_B_BEATS; A (pagehide 12 s) 5 and 10 s
    # TASK-312: 12 beats (5..60 s), 5 events each (+ hover: the press target at the last pointer position)
    hbj = {'beatsSeconds': F60_BEATS, 'B_expected': F30_B_BEATS, 'B_path': F30_B_PATH, 'visitors': {}}
    for n, r in vis_runs.items():
        hbj['visitors'][n] = {'beats': f30_beats(r['hb']), 'events': len(r['hb'])}
    vb = hbj['visitors']
    hover_ok = set(F30_TARGETS + ['none'])
    hbj['checks'] = {'B_twelve_beats_exact': [b[:5] for b in vb['B']['beats']] == F30_B_BEATS,
                     'A_only_5_10': [b[0] for b in vb['A']['beats']] == [5, 10],
                     'full_visitors_twelve_beats': all([b[0] for b in vb[n]['beats']] == F60_BEATS for n in 'BCDEF'),
                     'five_events_per_beat': all(v['events'] == 5 * len(v['beats']) for v in vb.values()),
                     'hover_every_beat': all(b[5] in hover_ok for v in vb.values() for b in v['beats']),
                     'F_hover_hud': [b[5] for b in vb['F']['beats'][:3]] == ['hud_play', 'hud_menu', 'ball'],
                     'D_hidden_beat_visible_0': [b[3] for b in vb['D']['beats']].count(0) == 1,
                     'beats_after_end_none': all(int(e[0].split(':')[2]) in F60_BEATS
                                                 for r in vis_runs.values() for e in r['hb'])}
    hbj['pass'] = all(hbj['checks'].values())
    fun = {n: dict(f30_funnel(r['log']), visitor=r['visitor']) for n, r in vis_runs.items()}
    reached = {s for f in fun.values() for s in f['steps']}
    reached_abc = {s for n in 'ABC' for s in fun[n]['steps']}
    funnel = {'steps': F30_STEPS, 'visitors': fun,
              'notReachedInABC': [s for s in F30_STEPS if s not in reached_abc],
              'notReached': [s for s in F30_STEPS if s not in reached],
              'checks': {'A_leave_step_first_press': fun['A']['leave_step'] == 'first_press',
                         'A_leave_12000': fun['A']['leave'] == 12000, 'A_no_end': fun['A']['end'] is None,
                         'B_end_index_point1': fun['B']['end'] == F30_STEPS.index('point1') + 1,
                         'C_reaches_win': 'win' in fun['C']['steps'],
                         'C_end': fun['C']['end'] == fun['C']['furthest'],
                         'D_end': fun['D']['end'] == fun['D']['furthest'],
                         'all_new': all(f['visitor'] == 'new' for f in fun.values())}}
    funnel['checks']['every_step_reached'] = not funnel['notReached']
    funnel['pass'] = all(funnel['checks'].values())
    # window: after t0+30 s nothing f30: (visitor timelines name the after-window actions); each id at most once
    win = {'windowMs': F60_WINDOW, 'visitors': {}}
    for n, r in vis_runs.items():
        ids = [e[0] for e in r['log']]
        late = [e for e in r['log'] if e[1] is not None and e[1] > F60_WINDOW and ':end' not in e[0]]
        after_actions = [x for x in r['timeline'] if x[0] > 30000]
        win['visitors'][n] = {'afterWindowActions': after_actions, 'f30After30s': late,
                              'duplicates': sorted({i for i in ids if ids.count(i) > 1}),
                              'endValue': fun[n]['end'], 'sentOncePerStep': len(ids) == len(set(ids))}
    win['checks'] = {'B_after_window_actions': len(win['visitors']['B']['afterWindowActions']) >= 3,
                     'C_after_window_action': len(win['visitors']['C']['afterWindowActions']) >= 1,
                     'no_f60_after_60s': all(not w['f30After30s'] for w in win['visitors'].values()),
                     'B_no_point2_run_leave': not any(i[0].split(':')[2] in ('point2', 'run', 'leave', 'hidden')
                                                      for i in vis_runs['B']['log']),
                     'C_repeats_once': all(sum(1 for e in vis_runs['C']['log'] if e[0] == 'f60:new:' + s) == 1
                                           for s in ('point1', 'point2', 'run')),
                     'once_per_step': all(w['sentOncePerStep'] for w in win['visitors'].values())}
    win['pass'] = all(win['checks'].values())
    seq['pass'] = bool(seq['pass'] and seq['visitorsPass'])
    # TASK-241: the scenario's log = both loads + every visitor's debug log; first-30 rows covered by it alone
    TELEMETRY_LOGS['telemetry_first60'] = full_first + full + [e for r in vis_runs.values() for e in r['debugFull']]
    seq['coverage'] = telemetry_coverage({'telemetry_first60': TELEMETRY_LOGS['telemetry_first60']}, editor=True, first30=True)
    allcov = write_coverage()
    info['telemetryCoverage'] = None if allcov is None else {'scope': allcov['scope'], 'pass': allcov['pass'],
                                                             'uncovered': allcov['uncovered']}
    det = f60_detail_check(vis_runs)
    for name, d in (('funnel.json', funnel), ('window.json', win), ('targets.json', tg), ('heartbeat.json', hbj),
                    ('detail.json', det)):
        with open(os.path.join(OUT_DIR, name), 'w') as f:
            json.dump(d, f, separators=(',', ':'))
    for name, d in (('sequence_first60.json', seq), ('visitor.json', vis), ('throttle.json', thr)):
        with open(os.path.join(OUT_DIR, name), 'w') as f:
            json.dump(d, f, separators=(',', ':'))
    info['telemetry'] = {'sequencePass': seq['pass'], 'visitorPass': vis['pass'], 'events': len(actual),
                         'throttledFirstFrame': thr.get('firstFrameMs')}
    info['telemetry'].update({'visitorsPass': seq['visitorsPass'], 'funnelPass': funnel['pass'], 'windowPass': win['pass'],
                              'targetsPass': tg['pass'], 'heartbeatPass': hbj['pass'], 'detailPass': det['pass']})
    if not seq['pass']:
        raise RuntimeError('first60 load/ctx or f60 visitor sequence mismatch (sequence_first60.json)')
    if not seq['coverage']['pass']:
        raise RuntimeError('first60 coverage: uncovered %s (sequence_first60.json)' % seq['coverage']['uncovered'])
    if not det['pass']:
        raise RuntimeError('first60 detail check failed (detail.json): %s' % [k for k, v in det['checks'].items() if not v])
    if allcov is not None and not allcov['pass']:
        raise RuntimeError('telemetry coverage: uncovered %s (coverage.json)' % allcov['uncovered'])
    if not funnel['pass']:
        raise RuntimeError('first30 funnel check failed (funnel.json)')
    if not win['pass']:
        raise RuntimeError('first30 window check failed (window.json)')
    if not vis['pass']:
        raise RuntimeError('first30 visitor check failed (visitor.json)')
    if not tg['pass']:
        raise RuntimeError('first30 press target check failed (targets.json)')
    if not hbj['pass']:
        raise RuntimeError('first30 heartbeat check failed (heartbeat.json)')


# TASK-255 / TASK-256: one centred menu layout (menuLayout, js/menu.js). layout.json: menuLayout of the pause menu
# and of the three completion window variants, each read in the real state (a real win: normal srcId 1, the last
# level, a play-test of srcId 1 started from the editor), with centre / order / overlap checks; clicks.json: each
# button of each variant clicked once with real input from a fresh win in a fresh page (own context, none telemetry
# backend), with the resulting state, the ui: events and every analytics event after the click (a won attempt is
# closed: no abandon / Fail after it). pause.png, win.png, win_last.png, win_playtest.png: the four windows.
# TASK-260: pause order resume / restart / skip level / Levels / editor; pauseLast (the last level in play order) and
# pausePlaytest (a play-test of srcId 1) drop the skip row (layout only, pause_last.png / pause_playtest.png); skip.json:
# 'skip level' from srcId 1 with one placed line (next level, not solved, draft kept, map lamp, skip telemetry).
# TASK-337: layout_check's vertical check is gapTop (tab top) == gapBottom (800 - panel bottom) +-1 px, x centre 640 +-0.5.
MENU_IDS = {'pause': ['resume', 'restart', 'skip level', 'Levels', 'editor'],
            'pauseLast': ['resume', 'restart', 'Levels', 'editor'],
            'pausePlaytest': ['resume', 'restart', 'Levels', 'editor'],
            'win': ['next level', 'restart', 'editor', 'Levels'],
            'winLast': ['restart', 'editor', 'Levels'],  # 'Thanks for playing!' takes the next-level slot
            'winPlaytest': ['restart', 'editor', 'Levels']}  # 'editor' = back to the editor (editorEndPlaytest)
MENU_LABELS = {'pause': [], 'pauseLast': [], 'pausePlaytest': [], 'win': ['Level completed!'], 'winLast': ['Level completed!', 'Thanks for playing!'],
               'winPlaytest': ['Level completed!']}
MENU_PNG = {'pauseLast': 'pause_last.png', 'pausePlaytest': 'pause_playtest.png', 'win': 'win.png', 'winLast': 'win_last.png', 'winPlaytest': 'win_playtest.png'}
MENU_STATE_JS = """() => ({drawMenu, levelCompletedWindow, editorMode, drawMap, physics, levelStarted, thisLevel,
    srcId: levels[thisLevel].srcId, playtest: !!playtestLevel, playerLines: lines.filter(l => l.type == 'player').length,
    ball: [ball.posX, ball.posY], ballStart: [curLevel().ballX, curLevel().ballY]})"""
MENU_UI_JS = """n => ANALYTICS.debugLog.slice(n).filter(e => e.fn == 'addDesignEvent' && /^ui:/.test(String(e.args[0]))).map(e => e.args[0])"""
MENU_EVENTS_JS = """n => ANALYTICS.debugLog.slice(n).map(e => [e.fn, ...e.args.map(a => a === undefined ? null : a)])"""


def rects_overlap(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def layout_check(L, want_ids, want_labels=None):
    P = L['panel']
    c = [P[0] + P[2] / 2, P[1] + P[3] / 2]
    ids = [b['id'] for b in L['buttons']]
    rs = [b['rect'] for b in L['buttons']]
    overlaps = [[ids[i], ids[j]] for i in range(len(rs)) for j in range(i + 1, len(rs)) if rects_overlap(rs[i], rs[j])]
    logo = [i for i, r in zip(ids, rs) if rects_overlap(r, L['logo'])]
    inside = all(P[0] <= r[0] and r[0] + r[2] <= P[0] + P[2] and P[1] <= r[1] and r[1] + r[3] <= P[1] + P[3] for r in rs + [L['logo']])
    sizes = sorted({(r[2], r[3]) for r in rs})
    steps = sorted({rs[i + 1][1] - rs[i][1] for i in range(len(rs) - 1)})
    labels = [t['text'] for t in L['labels']]
    # TASK-337: the block from the tab's top to the panel's bottom is centred in the 800 px field height
    gap_top = L['tab'][1]
    gap_bottom = 800 - (P[1] + P[3])
    ok = (abs(c[0] - 640) <= 0.5 and abs(gap_top - gap_bottom) <= 1 and ids == want_ids and not overlaps and not logo
          and inside and sizes == [(250, 50)] and steps == [85] and (want_labels is None or labels == want_labels))
    return {'centre': c, 'gapTop': gap_top, 'gapBottom': gap_bottom, 'ids': ids, 'labels': labels, 'overlaps': overlaps,
            'logoOverlaps': logo, 'insidePanel': inside, 'sizes': sizes, 'steps': steps, 'pass': bool(ok)}


def menu_win_now(p):
    # real win through gameMechanics' flagCollision: the running ball is put on the pennant edge (TASK-213)
    telemetry_run(p)
    p.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0 }")
    p.wait_for_function("levelCompletedWindow", timeout=30000, polling=50)
    frames(p)


def menu_page_setup(p, kind):
    # srcId 1 (lineK 1): one player line (it starts the run), then pause (play box) and the menu icon, or a win;
    # winLast: the last level picked on the route map, one line, a run (play box), a win; winPlaytest: pause menu 'editor',
    # toolbar 'play' (a play-test of srcId 1), one line (starts the run), a win
    if p.evaluate("levels[thisLevel].srcId") != 1:
        raise RuntimeError('boot did not open srcId 1')
    if kind in ('pause', 'pauseLast', 'pausePlaytest'):
        if kind == 'pauseLast':
            last = p.evaluate("levels.length - 1")
            pick_level(p, last)
            if p.evaluate("thisLevel") != last or p.evaluate("drawMap"):
                raise RuntimeError('last level not started from the map')
        elif kind == 'pausePlaytest':
            open_menu(p)
            click(p, *p.evaluate(EDITOR_BUTTON_JS))
            if not p.evaluate("editorMode"):
                raise RuntimeError('pause menu editor button did not open the editor')
            editor_tool(p, 'play')
            if p.evaluate("editorMode") or not p.evaluate("!!playtestLevel"):
                raise RuntimeError('toolbar play did not start a play-test')
        draw_seg(p, LINE_X)
        if kind == 'pauseLast' and not p.evaluate("levelStarted"):
            click(p, *p.evaluate(PLAY_ICON_JS))  # the last level's line does not start the run by itself
        click(p, *p.evaluate(PLAY_ICON_JS))  # pause the run
        open_menu(p)
        if not p.evaluate("drawMenu"):
            raise RuntimeError('pause menu did not open (%s)' % kind)
        if kind == 'pausePlaytest' and not p.evaluate("!!playtestLevel"):
            raise RuntimeError('pause menu left the play-test')
        return
    if kind == 'win':
        draw_seg(p, LINE_X)
    elif kind == 'winLast':
        last = p.evaluate("levels.length - 1")
        pick_level(p, last)
        if p.evaluate("thisLevel") != last or p.evaluate("drawMap"):
            raise RuntimeError('last level not started from the map')
        draw_seg(p, LINE_X)  # a player line for 'restart' to keep (the play box then starts the run)
    else:
        open_menu(p)
        click(p, *p.evaluate(EDITOR_BUTTON_JS))
        if not p.evaluate("editorMode"):
            raise RuntimeError('pause menu editor button did not open the editor')
        editor_tool(p, 'play')
        if p.evaluate("editorMode") or not p.evaluate("!!playtestLevel"):
            raise RuntimeError('toolbar play did not start a play-test')
        draw_seg(p, LINE_X)
    menu_win_now(p)
    if kind == 'winPlaytest' and not p.evaluate("!!playtestLevel"):
        raise RuntimeError('play-test win left the play-test')


def menu_click_ok(kind, bid, before, after, ui, events):
    ctx = 'L%s' % before['srcId']
    if kind == 'pause':
        want_ui = {'resume': ['resume'], 'restart': ['restart'], 'editor': ['editor_open'], 'Levels': ['map_open'],
                   'skip level': ['skip_level']}[bid]
        want_ui = ['ui:%s:%s' % (u, ctx) for u in want_ui] + ['ui:menu_close:%s' % ctx]
    elif kind == 'winPlaytest':
        want_ui = []  # play-tests send no ui: events (TELEMETRY uiActive, docs/telemetry.md)
    else:
        want_ui = ['ui:%s:%s' % ({'next level': 'next_level', 'restart': 'restart', 'editor': 'editor_open', 'Levels': 'map_open'}[bid], ctx)]
    closed = not after['drawMenu'] and not after['levelCompletedWindow']
    if bid == 'resume':
        st = closed and not after['editorMode'] and not after['drawMap'] and after['playerLines'] == before['playerLines']
    elif bid == 'restart':
        st = (closed and not after['levelStarted'] and not after['physics'] and after['playerLines'] == before['playerLines'] >= 1
              and after['ball'] == after['ballStart'] and after['thisLevel'] == before['thisLevel']
              and after['playtest'] == before['playtest'])
    elif bid == 'editor':
        st = closed and after['editorMode'] is True and not after['playtest']
    elif bid == 'Levels':
        st = closed and after['drawMap'] is True and not after['editorMode']
    else:  # next level, skip level (pause)
        st = closed and after['thisLevel'] == before['thisLevel'] + 1 and not after['drawMap']
    r = {'wantUi': want_ui, 'uiOk': ui == want_ui, 'stateOk': bool(st)}
    if kind != 'pause':  # the win closed the attempt: nothing after it may abandon or fail it
        bad = [e for e in events if ':abandon' in ' '.join(str(a) for a in e[1:2]) or (e[0] == 'addProgressionEvent' and 'Fail' in str(e[1:]))]
        r['abandonAfterWin'] = bad
        r['noAbandonOk'] = not bad
    return r


MENU_SKIP_STATE_JS = """() => ({thisLevel, srcId: levels[thisLevel].srcId, drawMenu, drawMap,
    solved: progressSolved(), mapNext: mapLevelStates().next, mapSt: mapLevelStates().st.slice(0, 3)})"""


def menu_skip_check(page):
    # TASK-260: pause-menu 'skip level' from srcId 1 (play-order index 0) with one placed line, own fresh context
    errs = []
    with telemetry_page(page, errs) as p:
        menu_page_setup(p, 'pause')
        placed = p.evaluate("playerLineCoords()")
        before = p.evaluate(MENU_SKIP_STATE_JS)
        n = p.evaluate("ANALYTICS.debugLog.length")
        pt = p.evaluate(menu_btn_js('pause', 'skip level'))
        click(p, *pt)
        frames(p)
        after = p.evaluate(MENU_SKIP_STATE_JS)
        stored = p.evaluate("async () => PLATFORM.storage.getMany([PROGRESS_STORE, LINES_STORE, STATS_STORE])")
        events = p.evaluate(MENU_EVENTS_JS, n)
        lamp = p.evaluate("(() => { const s = mapLevelStates(); return {next: s.next, nextSrcId: levels[s.next].srcId, st0: s.st[0]} })()")
        playOrderNext = before['thisLevel'] + 1
    sid = before['srcId']
    prog = json.loads(stored.get('bp.progress.v1') or '{"solved":[]}')
    lines_store = json.loads(stored.get('bp.lines.v1') or '{}')
    stats = json.loads(stored.get('bp.stats.v1') or '{}')
    draft = (lines_store.get(str(sid)) or {}).get('draft')
    design = [e[1] for e in events if e[0] == 'addDesignEvent']
    sk = 'level:%s:' % sid
    checks = {
        'nextPlayOrder': after['thisLevel'] == playOrderNext and after['srcId'] != sid,
        'menuClosed': not after['drawMenu'] and not after['drawMap'],
        'notSolvedMemory': sid not in after['solved'],
        'notSolvedStored': sid not in (prog.get('solved') or []),
        'draftIsPlacedLine': bool(placed) and len(placed) == 1 and draft == placed,
        'lampOnSkipped': lamp['next'] == before['thisLevel'] and lamp['nextSrcId'] == sid and lamp['st0'] == 'next',
        'uiSkip': 'ui:skip_level:L%s' % sid in design,
        'levelSkip': sk + 'skip' in design,
        'noAbandon': sk + 'abandon' not in design,
        'skipsCounter': (stats.get(str(sid)) or {}).get('skips') == 1 and (stats.get(str(sid)) or {}).get('abandons') == 0,
        'nextStarted': ['addProgressionEvent', 'Start', 'L%s' % after['srcId']] in [e[:3] for e in events],
        'noConsoleErrors': not errs,
    }
    return {'skippedSrcId': sid, 'click': pt, 'placedLine': placed, 'before': before, 'after': after, 'progress': prog,
            'draft': draft, 'stats': stats.get(str(sid)), 'lamp': lamp, 'designEvents': design, 'events': events,
            'consoleErrors': errs, 'checks': checks, 'pass': all(checks.values())}


def sc_menu_layout(page, info):
    frames(page)
    open_menu(page)
    if not page.evaluate("drawMenu"):
        raise RuntimeError('pause menu did not open')
    frames(page)
    page.screenshot(path=os.path.join(OUT_DIR, 'pause.png'))
    pause = page.evaluate("menuLayout('pause')")
    lay = {'pause': pause, 'pauseCheck': layout_check(pause, MENU_IDS['pause'], MENU_LABELS['pause'])}
    click(page, *page.evaluate(menu_btn_js('pause', 'resume')))
    frames(page)
    for kind in ('pauseLast', 'pausePlaytest', 'win', 'winLast', 'winPlaytest'):  # each variant in its real state
        errs = []
        with telemetry_page(page, errs) as p:
            menu_page_setup(p, kind)
            frames(p)
            p.screenshot(path=os.path.join(OUT_DIR, MENU_PNG[kind]))
            L = p.evaluate("menuLayout('%s')" % ('pause' if kind.startswith('pause') else 'win'))
            st = p.evaluate(MENU_STATE_JS)
        lay[kind] = L
        lay[kind + 'Check'] = layout_check(L, MENU_IDS[kind], MENU_LABELS[kind])
        lay[kind + 'Check'].update({'srcId': st['srcId'], 'playtest': st['playtest'], 'consoleErrors': errs})
        if errs:
            lay[kind + 'Check']['pass'] = False
    for kind in MENU_IDS:  # panel inside the 1280x800 field
        P = lay[kind]['panel']
        lay[kind + 'Check']['panelInField'] = inf = P[0] >= 0 and P[1] >= 0 and P[0] + P[2] <= 1280 and P[1] + P[3] <= 800
        lay[kind + 'Check']['pass'] = bool(lay[kind + 'Check']['pass'] and inf)
    lay['pass'] = all(lay[k + 'Check']['pass'] for k in MENU_IDS)
    with open(os.path.join(OUT_DIR, 'layout.json'), 'w') as f:
        json.dump(lay, f, separators=(',', ':'))
    skip = menu_skip_check(page)
    with open(os.path.join(OUT_DIR, 'skip.json'), 'w') as f:
        json.dump(skip, f, separators=(',', ':'))
    clicks = {}
    for kind, ids in MENU_IDS.items():
        if kind in ('pauseLast', 'pausePlaytest'):
            continue  # layout-only variants (their buttons are the pause buttons clicked below)
        for bid in ids:
            errs = []
            with telemetry_page(page, errs) as p:
                menu_page_setup(p, kind)
                before = p.evaluate(MENU_STATE_JS)
                pt = p.evaluate(menu_btn_js('win' if kind != 'pause' else 'pause', bid))
                n = p.evaluate("ANALYTICS.debugLog.length")
                click(p, *pt)
                frames(p)
                after = p.evaluate(MENU_STATE_JS)
                ui = p.evaluate(MENU_UI_JS, n)
                events = p.evaluate(MENU_EVENTS_JS, n)
            r = {'click': pt, 'before': before, 'after': after, 'ui': ui, 'events': events, 'consoleErrors': errs}
            r.update(menu_click_ok(kind, bid, before, after, ui, events))
            r['pass'] = bool(r['uiOk'] and r['stateOk'] and r.get('noAbandonOk', True) and not errs)
            clicks['%s:%s' % (kind, bid)] = r
    clicks_out = {'clicks': clicks, 'pass': all(c['pass'] for c in clicks.values())}
    with open(os.path.join(OUT_DIR, 'clicks.json'), 'w') as f:
        json.dump(clicks_out, f, separators=(',', ':'))
    info['menuLayout'] = {'layout': lay['pass'], 'skip': skip['pass'], 'clicks': {k: c['pass'] for k, c in clicks.items()}}
    if not skip['pass']:
        raise RuntimeError('skip level check failed (skip.json): %s' % skip['checks'])
    if not lay['pass']:
        raise RuntimeError('menu layout check failed: %s' % {k: v for k, v in lay.items() if k.endswith('Check')})
    if not clicks_out['pass']:
        raise RuntimeError('menu click check failed: %s' % [k for k, c in clicks.items() if not c['pass']])


# TASK-258: the route map's 'editor' button after the last level (routeEditorButton, js/routemap.js). Own none-backend
# context (telemetry_page): open the map (map.png), check the button rect against the last level's slot box, the field,
# the used flags / platforms, every preview card and the menu icon (plus tests/visual/map_check.mjs's own editorButton
# check); click it -> editor on a blank level (editorBlankLevel), editor.origin 'map'; line tool + one line; play-test and
# the HUD 'edit' box back; export (download = the working copy); import (a changed copy replaces it); exit -> the map, with
# levels[] (sha256 of JSON.stringify) and thisLevel unchanged. A second context taps (touch) menu icon, 'Levels' and the
# button. Writes map_editor.json, levels_unchanged.json, telemetry.json (+ map.png, export_level.json, import_level.json).
MAP_EDITOR_STATE_JS = """() => ({drawMap, drawMenu, editorMode, thisLevel, srcId: levels[thisLevel].srcId, playtest: !!playtestLevel,
    origin: editor.origin, working: editor.level ? editorLevelToJSON(editor.level) : null, physics, levelCompletedWindow})"""
MAP_EDITOR_RECTS_JS = """() => {
    const b = routeEditorButton(levels), A = routeAssign(levels), last = routeSlotOf(levels, levels.length - 1)
    const hit = (a, c) => a[0] < c[2] && c[0] < a[2] && a[1] < c[3] && c[1] < a[3], R = b.rect, over = []
    for (const id in A) { if (hit(R, routeSlotBox(id))) over.push(['slotBox', id]); if (hit(R, routeFlagRect(id))) over.push(['flagRect', id]) }
    for (const c of mapCardCheck()) if (hit(R, c.all)) over.push(['card', c.srcId])
    if (hit(R, mapMenuIconBox())) over.push(['menuIcon'])
    return {button: b, drawn: window.mapEditorBtn, lastIndex: levels.length - 1, lastSrcId: levels[levels.length - 1].srcId,
        lastSlot: last, lastSlotBox: routeSlotBox(last), field: [GAME_W, GAME_H], cards: mapCardCheck().length, overlaps: over} }"""
MAP_EDITOR_EVENTS_JS = "() => ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent').map(e => [e.args[0], e.args[1] ?? null])"


def map_editor_levels_sha(p):
    import hashlib
    return hashlib.sha256(p.evaluate("JSON.stringify(levels)").encode('utf-8')).hexdigest()


def sc_map_editor(page, info):
    import subprocess
    errors = []
    d = {}
    with telemetry_page(page, errors) as p:
        backend = p.evaluate("ANALYTICS_BACKEND.backendId")
        tb = lambda bid: editor_tool(p, bid)
        open_map(p)
        frames(p, 3)
        p.screenshot(path=os.path.join(OUT_DIR, 'map.png'))
        rects = p.evaluate(MAP_EDITOR_RECTS_JS)
        R, LB = rects['button']['rect'], rects['lastSlotBox']
        mc = json.loads(subprocess.run(['node', os.path.join(ROOT, 'tests', 'visual', 'map_check.mjs')], capture_output=True,
                                       text=True, cwd=ROOT).stdout)
        rects.update({'rightOfLastSlot': R[0] >= LB[2], 'insideField': R[0] >= 0 and R[1] >= 0 and R[2] <= 1280 and R[3] <= 800,
                      'drawnMatches': rects['drawn'] == rects['button'],
                      'mapCheck': {'pass': mc['pass'], 'editorButton': mc['editorButton'], 'editorButtonOverlaps': mc['editorButtonOverlaps']}})
        d['button'] = rects
        before = p.evaluate(MAP_EDITOR_STATE_JS)
        sha0 = map_editor_levels_sha(p)
        click(p, *p.evaluate(MAP_EDITOR_BTN_JS))
        opened = p.evaluate(MAP_EDITOR_STATE_JS)
        blank = p.evaluate("editorLevelToJSON(editorBlankLevel())")
        opened['workingIsBlank'] = opened['working'] == blank
        p.screenshot(path=os.path.join(OUT_DIR, 'editor_open.png'))
        tb('line')
        click(p, *EDITOR_LINE[0])
        click(p, *EDITOR_LINE[1])
        line_added = p.evaluate("editor.level.lines.length")
        tb('play')
        playtest = p.evaluate(MAP_EDITOR_STATE_JS)
        frames(p, 10)
        click(p, *box_centre(p, "editIconRect()"))
        back = p.evaluate(MAP_EDITOR_STATE_JS)
        with p.expect_download() as dl:
            tb('export')
        exp_path = os.path.join(OUT_DIR, 'export_level.json')
        dl.value.save_as(exp_path)
        with open(exp_path) as f:
            exported = f.read()
        working = p.evaluate("editorLevelToJSON(editor.level)")
        imp = json.loads(exported)
        imp['ballX'] = 420
        imp_path = os.path.join(OUT_DIR, 'import_level.json')
        with open(imp_path, 'w') as f:
            json.dump(imp, f, separators=(',', ':'))

        def pick():
            n = p.evaluate("ANALYTICS.debugLog.length")
            p.set_input_files('#editorImportFile', imp_path)
            p.wait_for_function(EDITOR_IMPORT_WAIT_JS, arg=n, timeout=10000, polling=50)
        tb('import')
        pick()
        imported = p.evaluate(MAP_EDITOR_STATE_JS)
        tb('exit')
        frames(p, 3)
        after = p.evaluate(MAP_EDITOR_STATE_JS)
        sha1 = map_editor_levels_sha(p)
        p.screenshot(path=os.path.join(OUT_DIR, 'map_after_exit.png'))
        events = p.evaluate(MAP_EDITOR_EVENTS_JS)
    errs_touch = []
    with telemetry_page(page, errs_touch, has_touch=True) as t:
        for pt in (t.evaluate(MENU_ICON_JS), t.evaluate(LEVELS_BUTTON_JS), t.evaluate(MAP_EDITOR_BTN_JS)):
            t.touchscreen.tap(*to_client(t, *pt))
            frames(t)
        touch_open = t.evaluate(MAP_EDITOR_STATE_JS)
        touch_open['workingIsBlank'] = touch_open['working'] == t.evaluate("editorLevelToJSON(editorBlankLevel())")
        t.touchscreen.tap(*to_client(t, *t.evaluate(EDITOR_BTN_CENTRE_JS, 'exit')))
        frames(t, 3)
        touch_after = t.evaluate(MAP_EDITOR_STATE_JS)
        touch_events = t.evaluate(MAP_EDITOR_EVENTS_JS)
    ids = [e[0] for e in events]
    d.update({
        'before': before, 'opened': opened, 'lineAdded': line_added, 'playtest': playtest, 'back': back,
        'export': {'file': exported, 'equalsWorking': exported == working, 'lines': len(imp['lines'])},
        'imported': {'ballX': json.loads(imported['working'])['ballX'], 'replaced': json.loads(imported['working']) == {**json.loads(working), 'ballX': 420}},
        'after': after,
        'touch': {'opened': touch_open, 'after': touch_after, 'consoleErrors': errs_touch,
                  'events': [e for e in touch_events if e[0].startswith(('ui:map', 'editor:open', 'editor:exit'))]},
        'consoleErrors': errors})
    checks = {
        'buttonRightOfLastSlot': rects['rightOfLastSlot'], 'buttonInsideField': rects['insideField'],
        'buttonOverlaps0': not rects['overlaps'] and mc['editorButtonOverlaps'] == 0 and mc['pass'], 'buttonDrawn': rects['drawnMatches'],
        'mapBefore': before['drawMap'] and not before['editorMode'],
        'openEditorMode': opened['editorMode'] and not opened['drawMap'], 'openBlank': opened['workingIsBlank'], 'openOriginMap': opened['origin'] == 'map',
        'lineAdded': line_added == 1, 'playtestStarted': playtest['playtest'] and not playtest['editorMode'],
        'playtestBack': back['editorMode'] and not back['playtest'] and back['working'] == working,
        'exportIsWorking': exported == working and len(imp['lines']) == 1,
        'importReplaced': d['imported']['replaced'],
        'exitDrawMap': after['drawMap'] and not after['editorMode'] and after['origin'] is None and not after['playtest'],
        'thisLevelUnchanged': after['thisLevel'] == before['thisLevel'],
        'touchOpens': touch_open['editorMode'] and touch_open['origin'] == 'map' and touch_open['workingIsBlank'],
        'touchExitMap': touch_after['drawMap'] and not touch_after['editorMode'],
        'noConsoleErrors': not errors and not errs_touch}
    d['checks'] = checks
    d['pass'] = all(checks.values())
    with open(os.path.join(OUT_DIR, 'map_editor.json'), 'w') as f:
        json.dump(d, f, separators=(',', ':'))
    lv = {'before': sha0, 'after': sha1, 'equal': sha0 == sha1, 'thisLevelBefore': before['thisLevel'], 'thisLevelAfter': after['thisLevel']}
    lv['pass'] = lv['equal'] and lv['thisLevelBefore'] == lv['thisLevelAfter']
    with open(os.path.join(OUT_DIR, 'levels_unchanged.json'), 'w') as f:
        json.dump(lv, f, separators=(',', ':'))
    tel = {'backend': backend, 'events': [e for e in events if e[0].startswith(('ui:map', 'editor:', 'edit:'))],
           'touchEvents': d['touch']['events']}
    tel['checks'] = {
        'backendNone': backend == 'none',
        'uiMapEditor': ['ui:map_editor:map', None] in events,
        'editorOpenMap': ['editor:open:new:map', None] in events,
        'uiBeforeOpen': 'ui:map_editor:map' in ids and 'editor:open:new:map' in ids and ids.index('ui:map_editor:map') < ids.index('editor:open:new:map'),
        'sessionCtxNew': all(':new' in e[0] for e in events if e[0].startswith('editor:') and not e[0].startswith('editor:open:new')) and
                          any(e[0] == 'editor:exit:new' for e in events),
        'touchUiMapEditor': ['ui:map_editor:map', None] in touch_events and ['editor:open:new:map', None] in touch_events}
    tel['pass'] = all(tel['checks'].values())
    with open(os.path.join(OUT_DIR, 'telemetry.json'), 'w') as f:
        json.dump(tel, f, separators=(',', ':'))
    info['mapEditor'] = {'pass': d['pass'], 'levelsUnchanged': lv['pass'], 'telemetry': tel['pass']}
    open_map(page)  # the scenario's own screenshot (map_editor.png) shows the map with the button
    frames(page, 3)
    if not (d['pass'] and lv['pass'] and tel['pass']):
        raise RuntimeError('map_editor check failed: %s %s %s' % ([k for k, v in checks.items() if not v], lv, [k for k, v in tel['checks'].items() if not v]))


# TASK-263: text fit of every game-screen label after the Finger Paint switch. A fillText hook on the game ctx records
# each label drawn while __fitOn (text, ctx.font, measureText width, the ink + advance box mapped through the current
# transform into logical 1280x800 coordinates) and the drawing function from the call stack. Rows (one per site +
# text, worst position over every state it was drawn in) get their box: menu buttons -> the menuLayout button rect,
# the logo title and the win-window labels -> the panel, the '3x' label -> speedIconRect(), the rest -> the field.
# ok = textWidth <= boxWidth - 8, inside the box and the field (x and y), size >= 14 px, family Finger Paint;
# fit_overlaps: no two static labels of one state intersect.
# States: level 1 at boot (guide hints, start marker), the line being drawn (newline readout), a placed line
# (dimension / angle labels), the run (trail labels, live readout, 3x box), the pause menu, every level at its start
# (portal labels, angle callouts, target leaders), the win window and the last-level win window ('Thanks for playing!').
# Writes fit.json and level1.png, pause.png, win.png, win_last.png, portal.png.
# TASK-264 adds the in-game selection UI ('delete', drag / lock hints at the edges), the route map (the cached map
# layer is recorded too: flag numbers boxed by their disc), the preview card (number cell), the map's editor button and
# the editor (toolbar labels boxed by their button, 'h = NN', selected-line readouts, every error message boxed by
# editorErrorRect, the play-test 'edit' box): fit.json 'mapEditor' + map.png, card.png, editor.png (never overwritten).
# The map has no title text and the editor no tooltips (nothing to fit there).
FIT_HOOK_JS = r"""() => {
    if (window.__fitHook) return
    window.__fitHook = true; window.__fit = []; window.__fitOn = false; window.__fitTag = ''
    const P = CanvasRenderingContext2D.prototype, orig = P.fillText
    const skip = /^(menuLabel|annotText)$|fillText/
    P.fillText = function(t, x, y) {
        const onMap = typeof mapCanvas !== 'undefined' && mapCanvas && this.canvas === mapCanvas
        // TASK-265: the logo title is drawn on the logo cache canvas (js/logo.js), blitted at logoCache.x/y
        const onLogo = typeof logoCache !== 'undefined' && logoCache.canvas && this.canvas === logoCache.canvas
        if ((this === ctx || onMap || onLogo) && window.__fitOn) {
            const names = (new Error().stack || '').split('\n').slice(1)
                .map(l => (l.match(/at (?:Object\.|window\.)?([\w$.]+) \(/) || [])[1]).filter(n => n && !skip.test(n))
            const m = this.measureText(t), T = this.getTransform(), k = VIEW.k
            const al = this.textAlign, w = m.width
            const lx = al == 'center' ? x - w / 2 : (al == 'right' || al == 'end') ? x - w : x
            const ix0 = Math.min(lx, x - m.actualBoundingBoxLeft), ix1 = Math.max(lx + w, x + m.actualBoundingBoxRight)
            const iy0 = y - m.actualBoundingBoxAscent, iy1 = y + m.actualBoundingBoxDescent
            // TASK-335: ctx and the map layer carry the VIEW offset in T; the logo cache canvas does not
            const ox = onLogo ? logoCache.x : -VIEW.ox / k, oy = onLogo ? logoCache.y : -VIEW.oy / k
            const pts = [[ix0, iy0], [ix1, iy0], [ix1, iy1], [ix0, iy1]].map(([u, v]) =>
                [ox + (T.a * u + T.c * v + T.e) / k, oy + (T.b * u + T.d * v + T.f) / k])
            const xs = pts.map(p => p[0]), ys = pts.map(p => p[1])
            const r = {tag: window.__fitTag, fn: names[0] || '?', text: String(t), font: this.font, align: al,
                textWidth: w * Math.hypot(T.a, T.b) / k, sizeScale: onLogo ? Math.hypot(T.a, T.b) / k : 1, x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys)}
            const R4 = q => [q[0], q[1], q[0] + q[2], q[1] + q[3]]
            const cx = (r.x0 + r.x1) / 2
            if (r.fn == 'menuButton' && drawMap && r.text == 'editor') {
                r.box = routeEditorButton(levels).rect.slice()  // TASK-264: the map's editor button ([x0, y0, x1, y1])
            } else if (r.fn == 'mapFlag') {  // the flag's number disc (square around it)
                r.box = null
                for (const [scx, top, , s] of Object.values(ROUTEMAP.slots)) {
                    const px = scx + 12 * s / 0.62
                    if (Math.abs(px - x) > 0.01) continue
                    const d = mapFlagDisc(this, px, top, s, t)
                    if (Math.abs(d.y + 1 - y) < 0.01) r.box = [px - d.r, d.y - d.r, px + d.r, d.y + d.r]
                }
                r.box = r.box || [0, 0, 0, 0]
            } else if (r.fn == 'mapCardDraw') {  // header cell: card edge .. left ink of the first line glyph
                const c = window.mapCard, C = MAP_CARD
                r.box = [c.x, c.y + C.pad, c.x + C.pad + C.numW - 14 * 0.8 - 3.5 * 0.8, c.y + C.pad + C.head]
            } else if (r.fn == 'editorDrawToolbar') {  // the button under the label (flag: up to the rotate arrow)
                const b = EDITOR_BUTTONS.find(b => (b.label == r.text || (b.kind == 'value' && String(editor.level.lineK) == r.text))
                    && b.x <= cx && cx <= b.x + b.w)
                r.box = b ? [b.x, b.y, b.id == 'flagCCW' || b.id == 'flagCW' ? b.x + b.w / 2 + EDITOR_FLAG_ICON_DX - 7 : b.x + b.w, b.y + b.h]
                    : [0, 0, 0, 0]
            } else if (r.fn == 'drawEditIcon') {
                r.box = R4(editIconRect())
            } else if (r.fn == 'editorDrawError') {
                r.box = R4(editorErrorRect())
            } else if (r.fn == 'menuButton' || r.fn == 'drawMenuLayout' || r.fn == 'logoTitle') {
                const L = menuLayout(drawMenu ? 'pause' : 'win'), b = L.buttons.find(b => b.id == r.text)
                r.box = r.fn == 'menuButton' && b ? [b.rect[0], b.rect[1], b.rect[0] + b.rect[2], b.rect[1] + b.rect[3]]
                    : [L.panel[0], L.panel[1], L.panel[0] + L.panel[2], L.panel[1] + L.panel[3]]
            } else if (r.fn == 'drawMenuTab') {  // TASK-306: the 'level N' tab, its narrow (top) width between the slants
                const t = menuLayout(drawMenu ? 'pause' : 'win').tab
                r.box = [t[0] + MENU_TAB_SLANT, t[1], t[0] + t[2] - MENU_TAB_SLANT, t[1] + t[3]]
            } else if (r.fn == 'drawSpeedIcon') {
                const s = speedIconRect(); r.box = [s[0], s[1], s[0] + s[2], s[1] + s[3]]
            } else
                r.box = [0, 0, GAME_W, GAME_H]
            const key = [r.tag, r.fn, r.text, Math.round(r.x0), Math.round(r.y0)].join('|')
            if (!window.__fitSeen) window.__fitSeen = new Set()
            if (!window.__fitSeen.has(key)) { window.__fitSeen.add(key); window.__fit.push(r) }
        }
        return orig.apply(this, arguments)
    }
}"""
FIT_WHERE = {'menuButton': 'menu_button', 'logoTitle': 'logo_title', 'drawMenuLayout': 'menu_label', 'drawMenuTab': 'menu_tab', 'drawSpeedIcon': 'speed_box',
             'guide': 'guide_hint', 'drawStartMarker': 'start_marker', 'drawPortal': 'portal_label', 'drawNewLine': 'newline_readout',
             'drawAngleCallout': 'angle_callout', 'drawTargetLeader': 'target_leader', 'drawDimension': 'dimension_label',
             'drawPlayerAngle': 'player_angle',
             # TASK-264: route map, editor and the in-game selection UI
             'mapFlag': 'map_flag_number', 'mapCardDraw': 'map_card_number', 'editorDrawToolbar': 'editor_toolbar',
             'editorDrawPortalSize': 'editor_portal_h', 'editorDrawError': 'editor_error', 'drawEditIcon': 'editor_edit_box',
             'drawSelection': 'select_delete', 'drawDragHint': 'drag_hint', 'drawLockHint': 'lock_hint'}
# sites whose text changes from frame to frame (numbers): one row per site and state, the worst label of that state
FIT_NUMERIC = ('trail_arrow', 'trail_live', 'newline_readout', 'dimension_label', 'player_angle', 'angle_callout')
FIT_SITES = ('menu_button', 'logo_title', 'menu_label', 'menu_tab', 'speed_box', 'guide_hint', 'start_marker', 'portal_label', 'newline_readout',
             'angle_callout', 'target_leader', 'dimension_label', 'player_angle', 'trail_arrow', 'trail_live',
             'select_delete', 'drag_hint', 'lock_hint',
             'map_flag_number', 'map_card_number', 'map_editor_button',
             'editor_toolbar', 'editor_portal_h', 'editor_error', 'editor_edit_box')
FIT_MAP_EDITOR_SITES = FIT_SITES[FIT_SITES.index('select_delete'):]  # TASK-264 rows


def fit_capture(p, tag, n=2):
    # TASK-265: the logo cache was built before the capture: drop it so the title is drawn (and recorded) again
    p.evaluate("t => { window.__fitTag = t; window.__fitOn = true; if (typeof logoCache !== 'undefined') logoCache.key = '' }", tag)
    frames(p, n)
    p.evaluate("() => { window.__fitOn = false }")


def fit_where(r):
    if r['fn'] == 'trailAnnotate':
        return 'trail_live' if r['text'].startswith('v = ') else 'trail_arrow'
    if r['fn'] == 'menuButton' and r['tag'].startswith('map'):
        return 'map_editor_button'
    return FIT_WHERE.get(r['fn'], r['fn'])


def fit_rows(recs):
    rows = {}
    for r in recs:
        where = fit_where(r)
        key = (where, r['tag']) if where in FIT_NUMERIC else (where, r['text'])
        m = re.match(r'(\d+(?:\.\d+)?)px (.*)$', r['font'])
        size, family = (float(m.group(1)), m.group(2)) if m else (0, r['font'])
        size = round(size * r.get('sizeScale', 1), 2)  # TASK-265: logo title drawn scaled on the logo cache canvas
        bx0, by0, bx1, by1 = r['box']
        bw = bx1 - bx0
        margin = min(r['x0'] - bx0, bx1 - r['x1'], r['y0'] - by0, by1 - r['y1'])
        cur = rows.get(key)
        if cur is None or r['textWidth'] - bw > cur['textWidth'] - cur['boxWidth'] or margin < cur['_margin']:
            rows[key] = cur = {'where': where, 'text': r['text'], 'font': r['font'], 'size': size, 'textWidth': round(r['textWidth'], 2),
                               'boxWidth': bw, 'box': [round(v, 1) for v in r['box']], 'x0': round(r['x0'], 2), 'x1': round(r['x1'], 2),
                               'y0': round(r['y0'], 2), 'y1': round(r['y1'], 2), '_margin': margin, 'states': (cur or {}).get('states', [])}
        if r['tag'] not in cur['states']:
            cur['states'].append(r['tag'])
        cur['familyOk'] = '"Finger Paint"' in family
    out = []
    for row in rows.values():
        bx0, by0, bx1, by1 = row['box']
        row['checks'] = {
            'width': row['textWidth'] <= row['boxWidth'] - 8,
            'inBox': row['x0'] >= bx0 and row['x1'] <= bx1 and row['y0'] >= by0 and row['y1'] <= by1,
            'inField': row['x0'] >= 0 and row['x1'] <= 1280 and row['y0'] >= 0 and row['y1'] <= 800,
            'size': row['size'] >= 14, 'family': row.pop('familyOk')}
        row['margin'] = round(row.pop('_margin'), 2)
        row['ok'] = all(row['checks'].values())
        out.append(row)
    out.sort(key=lambda r: (FIT_SITES.index(r['where']) if r['where'] in FIT_SITES else 99, r['text']))
    return out


# static labels of one state whose boxes intersect (trail labels move with the ball every frame and the menus' own
# labels are compared only with each other: the field behind the panel is dimmed and covered)
FIT_MENU_SITES = ('menu_button', 'logo_title', 'menu_label', 'menu_tab')


def fit_overlaps(recs):
    out = []
    by_tag = {}
    for r in recs:
        w = fit_where(r)
        if w in ('trail_arrow', 'trail_live'):
            continue
        # the preview card is an opaque panel over the map's flags: its number is compared with the card layer only
        layer = 'menu' if w in FIT_MENU_SITES else 'card' if w == 'map_card_number' else 'field'
        if r['tag'] in ('pause', 'win', 'winLast') and layer == 'field':
            continue
        by_tag.setdefault((r['tag'], layer), []).append((w, r))
    for (tag, _), rs in by_tag.items():
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                (wa, a), (wb, b) = rs[i], rs[j]
                if (wa, a['text'], round(a['x0']), round(a['y0'])) == (wb, b['text'], round(b['x0']), round(b['y0'])):
                    continue
                if a['x0'] < b['x1'] and b['x0'] < a['x1'] and a['y0'] < b['y1'] and b['y0'] < a['y1']:
                    out.append({'state': tag, 'a': [wa, a['text'], [round(a['x0']), round(a['y0']), round(a['x1']), round(a['y1'])]],
                                'b': [wb, b['text'], [round(b['x0']), round(b['y0']), round(b['x1']), round(b['y1'])]]})
    return out


def fit_win(page, kind, png, errs):
    with telemetry_page(page, errs) as p:
        p.evaluate(FIT_HOOK_JS)
        menu_page_setup(p, kind)
        frames(p)
        fit_capture(p, kind)
        p.screenshot(path=os.path.join(OUT_DIR, png))
        return p.evaluate("window.__fit")


def fit_shot(page, name):
    # TASK-264: never overwrite an image (another scenario of the same run may have written <name>.png): -v2, -v3, ...
    path, k = os.path.join(OUT_DIR, name + '.png'), 1
    while os.path.exists(path):
        k += 1
        path = os.path.join(OUT_DIR, '%s-v%d.png' % (name, k))
    page.screenshot(path=path)
    return os.path.basename(path)


def fit_select_ui(page):
    # TASK-264: in-game selection UI on level 1 with the placed player line: the 'delete' bin label of the selected
    # line, the rejected-drop hint and the locked-after-run hint (both also pushed against the right / bottom / top edge)
    li = page.evaluate("lines.findIndex(l => l.type == 'player')")
    if li < 0 or not page.evaluate("selectionEditable()"):
        raise RuntimeError('level 1: no editable player line for the selection UI')
    page.evaluate("i => { playerSel = i }", li)
    frames(page)
    fit_capture(page, 'select')
    for tag, (x, y) in (('select_hint', (640, 400)), ('select_hint_right', (1275, 400)), ('select_hint_top', (1275, 5)),
                        ('select_hint_bottom', (5, 795))):
        page.evaluate("([x, y]) => { playerSel = null; dragHint = {text: 'too close to the ball', x: x, y: y, until: performance.now() + 60000};"
                      " lockHint = null }", [x, y])
        frames(page)
        fit_capture(page, tag + '_drag')
        page.evaluate("([x, y]) => { dragHint = null; lockHint = {x: x, y: y, t0: performance.now() + 60000} }", [x, y])
        frames(page)
        fit_capture(page, tag + '_lock')
    page.evaluate("() => { dragHint = null; lockHint = null; playerSel = null }")
    frames(page)


def fit_map_editor(page):
    # TASK-264: the route map (cached layer rebuilt while the hook records), the preview card of the first, a middle
    # and the last level, the map's editor button, then the editor opened from that button by a real click: toolbar,
    # three lines (one at the right edge), a portal pair, the selected portal ('h = NN'), a selected line (dimension +
    # angle readouts), every editor error message and the play-test 'edit' box. Writes map.png, card.png, editor.png.
    out = {'shots': {}}
    page.evaluate("() => mapOpen()")
    frames(page)
    if not page.evaluate("drawMap"):
        raise RuntimeError('map did not open')
    page.evaluate("() => { window.__fitTag = 'map'; window.__fitOn = true; mapKey = '' }")  # rebuild the cached layer
    frames(page)
    page.evaluate("() => { window.__fitOn = false }")
    out['mapBuilds'] = page.evaluate("mapState.builds")
    out['fontReady'] = page.evaluate("document.fonts.check(MAP_FLAG_FONT + 'px ' + THEME.fontStack)")
    out['shots']['map'] = fit_shot(page, 'map')
    n = page.evaluate("levels.length")
    out['cards'] = []
    for i in (0, n // 2, n - 1):
        page.mouse.move(*to_client(page, *page.evaluate("i => routeLevelPoint(levels, i)", i)))
        frames(page)
        if page.evaluate("!window.mapCard || mapCard.i") != i:
            raise RuntimeError('no preview card for level %d' % i)
        fit_capture(page, 'card%d' % (i + 1))
        out['cards'].append(i + 1)
    out['shots']['card'] = fit_shot(page, 'card')
    page.mouse.move(*to_client(page, 640, 20))
    frames(page)
    b = page.evaluate("routeEditorButton(levels)")
    click(page, b['x'] + b['w'] / 2, b['y'] + b['h'] / 2)
    if not page.evaluate("editorMode"):
        raise RuntimeError('map editor button did not open the editor')
    frames(page)
    fit_capture(page, 'editor')
    tb = lambda bid: editor_tool(page, bid)
    tb('line')
    for k in 'CDE':
        click(page, *EDITOR_OBJ[k][0])
        click(page, *EDITOR_OBJ[k][1])
    tb('portal')
    click(page, 400, 240)
    click(page, 800, 240)
    if page.evaluate("editor.level.lines.length") != 3 or page.evaluate("editor.level.portals.length") != 2:
        raise RuntimeError('editor lines / portal pair not placed')
    tb('select')
    for j in range(2):
        click(page, *page.evaluate("i => { const P = editorPortals()[i]; return [P.x, P.y] }", j))
        frames(page)
        if page.evaluate("JSON.stringify(editor.selected)") != '{"kind":"portal","i":%d}' % j:
            raise RuntimeError('portal %d not selected' % j)
        fit_capture(page, 'editor_portal%d' % j)
    click(page, *EDITOR_OBJ['E'][0][:1], 400)  # line E at the right edge
    frames(page)
    if not page.evaluate("!!editorSelectedLine()"):
        raise RuntimeError('line E not selected')
    fit_capture(page, 'editor_line_edge')
    click(page, 450, 450)  # line D
    frames(page)
    if page.evaluate("JSON.stringify(editor.selected)") != '{"kind":"line","i":1}':
        raise RuntimeError('line D not selected')
    fit_capture(page, 'editor_line')
    out['shots']['editor'] = fit_shot(page, 'editor')
    out['editorReadouts'] = [r['text'] for r in page.evaluate("window.__fit") if r['tag'] == 'editor_line'
                             and r['fn'] in ('drawDimension', 'drawPlayerAngle')]
    out['errors'] = [m['message'] for m in editor_error_messages()]
    for k, msg in enumerate(out['errors']):
        page.evaluate("m => editorShowError(m, 60000)", msg)
        frames(page)
        fit_capture(page, 'editor_error%d' % k)
    page.evaluate("() => { editor.error = null }")
    tb('play')
    frames(page)
    if not page.evaluate("!!playtestLevel"):
        raise RuntimeError('play-test did not start')
    fit_capture(page, 'playtest')
    out['pass'] = bool(out['fontReady'] and len(out['editorReadouts']) == 2 and out['errors'])
    return out


def sc_font_fit(page, info):
    page.evaluate(FIT_HOOK_JS)
    if page.evaluate("levels[thisLevel].srcId") != 1:
        raise RuntimeError('boot did not open srcId 1')
    frames(page)
    fit_capture(page, 'level1')
    (x1, y1), (x2, y2) = LINE_X
    click(page, x1, y1)
    move(page, x2, y2)
    frames(page)
    fit_capture(page, 'newline')
    # a second readout near the right edge (the readout is left-aligned at x2 + 14)
    move(page, 1180, 640)
    frames(page)
    fit_capture(page, 'newline_right')
    move(page, 1250, 790)
    frames(page)
    fit_capture(page, 'newline_corner')
    move(page, x2, y2)
    frames(page)
    click(page, x2, y2)  # level 1 has lineK 1: the line starts the run
    if not page.evaluate("levelStarted && physics"):
        raise RuntimeError('the level-1 line did not start the run')
    for i in range(8):  # trail arrows, live readout and the 3x box over the run
        page.wait_for_timeout(120)
        fit_capture(page, 'run', 1)
    click(page, *page.evaluate(PLAY_ICON_JS))  # pause: line, dimension, angle labels stay
    frames(page)
    fit_capture(page, 'run_paused')
    page.evaluate("() => { physics = false; levelChoosed(thisLevel) }")  # level 1 again, the placed line kept
    frames(page)
    fit_capture(page, 'level1_line')
    page.screenshot(path=os.path.join(OUT_DIR, 'level1.png'))
    fit_select_ui(page)
    open_menu(page)
    if not page.evaluate("drawMenu"):
        raise RuntimeError('pause menu did not open')
    frames(page)
    fit_capture(page, 'pause')
    page.screenshot(path=os.path.join(OUT_DIR, 'pause.png'))
    click(page, *page.evaluate(PAUSE_RESUME_JS))
    frames(page)
    portal_shot = None
    for i in range(page.evaluate("levels.length")):  # every level at its start
        sid = page.evaluate("i => { physics = false; thisLevel = i; levelChoosed(i); return levels[i].srcId }", i)
        frames(page)
        fit_capture(page, 'L%s' % sid)
        if portal_shot is None and page.evaluate("!!(currentPortals() && currentPortals().length)"):
            portal_shot = sid
            page.screenshot(path=os.path.join(OUT_DIR, 'portal.png'))
    page.evaluate("() => { thisLevel = 0; levelChoosed(0) }")
    frames(page)
    map_editor = fit_map_editor(page)
    recs = page.evaluate("window.__fit")
    errs = []
    recs += fit_win(page, 'win', 'win.png', errs)
    recs += fit_win(page, 'winLast', 'win_last.png', errs)
    rows = fit_rows(recs)
    missing = [s for s in FIT_SITES if not any(r['where'] == s for r in rows)]
    unknown = sorted({r['where'] for r in rows if r['where'] not in FIT_SITES})
    bad = [r for r in rows if not r['ok']]
    overlaps = fit_overlaps(recs)
    me_rows = [r for r in rows if r['where'] in FIT_MAP_EDITOR_SITES or any(t.startswith(('map', 'card', 'editor', 'playtest', 'select'))
                                                                             for t in r['states'])]
    map_editor['rows'] = len(me_rows)
    map_editor['notOk'] = sum(not r['ok'] for r in me_rows)
    map_editor['minSize'] = min((r['size'] for r in me_rows), default=0)
    out = {'overlaps': overlaps, 'rows': rows, 'nRows': len(rows), 'sites': {s: sum(r['where'] == s for r in rows) for s in FIT_SITES},
           'mapEditor': map_editor,
           'missingSites': missing, 'unknownSites': unknown, 'notOk': len(bad), 'portalShotSrcId': portal_shot,
           'minSize': min(r['size'] for r in rows), 'consoleErrors': errs,
           'hudLines': 'drawLinesK draws one line glyph per allowed line, no text: no fit row'}
    out['pass'] = bool(rows and not bad and not overlaps and not missing and not unknown and not errs and portal_shot is not None
                       and map_editor['pass'])
    with open(os.path.join(OUT_DIR, 'fit.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    info['fontFit'] = {'rows': len(rows), 'notOk': len(bad), 'overlaps': len(overlaps), 'missing': missing, 'unknown': unknown, 'pass': out['pass']}
    if not out['pass']:
        raise RuntimeError('font fit failed: %s' % (['%s:%s w=%s box=%s x=%s..%s %s' % (r['where'], r['text'], r['textWidth'], r['boxWidth'],
                           r['x0'], r['x1'], [k for k, v in r['checks'].items() if not v]) for r in bad][:12] + overlaps[:6] + missing + unknown + errs,))


# TASK-286: a queue of >200 events at page close goes out only by fetch(keepalive) (<= 60000 bytes, each body signed on
# its own), the rest stays in the SDK store and goes out on the reopened page (tests/visual/bigclose.py; the committed
# gameanalytics backend pointed at a local relay stub). Writes bigclose.json.
def sc_telemetry_bigclose(page, info):
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'platform'))
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'visual'))
    import bigclose
    import test_analytics as ta
    out = bigclose.run(page.context.browser, VIEWPORT, OUT_DIR, ta.QuietHandler)
    info['bigclose'] = {'pass': out['pass'], 'counts': {k: out['counts'][k] for k in (
        'xhrEventsAfterPagehide', 'keepaliveAtClose', 'keepaliveBytesAfterPagehide', 'sentAtClose', 'leftover', 'queued',
        'sentOnReopen', 'duplicates', 'hmacBad')}}
    if not out['pass']:
        raise RuntimeError('telemetry bigclose failed: %s' % [k for k, v in out['checks'].items() if not v])



# TASK-290: the hide flush keepalive cut by the relay stub without an answer (fetch rejects -> NoResponse): its rows go
# back to the SDK store and its next timed send delivers them, once each (tests/visual/hidedrop.py). Writes hidedrop.json.
def sc_telemetry_hidedrop(page, info):
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'platform'))
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'visual'))
    import hidedrop
    import test_analytics as ta
    out = hidedrop.run(page.context.browser, VIEWPORT, OUT_DIR, ta.QuietHandler)
    info['hidedrop'] = {'pass': out['pass'], 'counts': out['counts']}
    if not out['pass']:
        raise RuntimeError('telemetry hidedrop failed: %s' % [k for k, v in out['checks'].items() if not v])

# TASK-302 hud_linesk: the line-count glyph row is right-aligned (last glyph box ends at GAME_W - 20) and grows to
# the left. For lineK 1, 3, 4, 6 and used 0..lineK, in the game (run paused: play, restart, speed and menu boxes
# drawn) and in an editor play-test (+ the 'edit' box): every glyph box from linesKGlyphs (the function drawLinesK
# draws from) inside x 0..1280, rightmost box right edge GAME_W - 20 (+-1), no overlap with a visible HUD box, the
# used glyphs coral and the rest cyan in the pixels, and the ink (pixels that differ strongly from the lineK 0 frame)
# inside the glyph boxes. linesk.json + linesk_<mode>_k<K>_u<U>.png.
LINESK_KS = (1, 3, 4, 6)
LINESK_SET_JS = """([mode, k, used]) => {
    if (mode == 'playtest') { playtestLevel = Object.assign({}, levels[thisLevel], {lineK: k}) }
    else { playtestLevel = null; levels[thisLevel].lineK = k }
    levelStarted = true; physics = false; drawMenu = false; levelCompletedWindow = false; drawMenuIcon = true
    linesK = used }"""
LINESK_STATE_JS = """() => { const hex = c => { const g = document.createElement('canvas').getContext('2d'); g.fillStyle = c; return g.fillStyle };
    const x = menuIconRect[0][0], y = menuIconRect[0][1], w = menuIconRect[1][0], h = menuIconRect[1][1];
    const hud = {menu: [x, y, x + w, y + h], play: [x - 73, y, x - 73 + w, y + h]};
    if (restartIconVisible()) { const r = restartIconRect(); hud.restart = [r[0], r[1], r[0] + r[2], r[1] + r[3]] }
    if (speedIconVisible()) { const r = speedIconRect(); hud.speed = [r[0], r[1], r[0] + r[2], r[1] + r[3]] }
    if (playtestLevel) { const r = editIconRect(); hud.edit = [r[0], r[1], r[0] + r[2], r[1] + r[3]] }
    return {lineK: curLevel().lineK, linesK, gameW: GAME_W, hud, coral: hex(THEME.coral), cyan: hex(THEME.cyan),
        glyphs: linesKGlyphs(curLevel().lineK).map(g => ({x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2, box: g.box}))} }"""


def _hex_rgb(h):
    """'#rrggbb' or 'rgba(r, g, b, a)' (canvas-normalised colour) -> (r, g, b)"""
    if h.startswith('#'):
        return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(int(float(v)) for v in re.findall(r'[\d.]+', h)[:3])


def sc_hud_linesk(page, info):
    from PIL import Image, ImageChops
    import io
    dpr = page.evaluate("devicePixelRatio")
    if page.evaluate("logicalToClient(GAME_W, 0)[0] - logicalToClient(0, 0)[0]") != 1280 or dpr != 1:
        raise RuntimeError('hud_linesk needs the 1280x800 viewport at dpr 1')
    out = {'cases': [], 'pass': True}
    for mode in ('game', 'playtest'):
        page.evaluate(LINESK_SET_JS, [mode, 0, 0])
        frames(page, 3)
        base = Image.open(io.BytesIO(page.screenshot())).convert('RGB')
        for k in LINESK_KS:
            for used in range(k + 1):
                page.evaluate(LINESK_SET_JS, [mode, k, used])
                frames(page, 3)
                st = page.evaluate(LINESK_STATE_JS)
                name = 'linesk_%s_k%d_u%d.png' % (mode, k, used)
                png = page.screenshot()
                with open(os.path.join(OUT_DIR, name), 'wb') as f:
                    f.write(png)
                im = Image.open(io.BytesIO(png)).convert('RGB')
                G, W = st['glyphs'], st['gameW']
                fails = []
                if len(G) != k:
                    fails.append('glyph count %d' % len(G))
                for i, g in enumerate(G):
                    b = g['box']
                    if b[0] < 0 or b[2] > W:
                        fails.append('glyph %d outside 0..%d: %s' % (i, W, b))
                    for hn, h in st['hud'].items():
                        if b[0] < h[2] and h[0] < b[2] and b[1] < h[3] and h[1] < b[3]:
                            fails.append('glyph %d overlaps %s' % (i, hn))
                right = G[-1]['box'][2]
                if abs(right - (W - 20)) > 1:
                    fails.append('rightmost glyph ends at %s, want %d' % (right, W - 20))
                # ink: pixels that differ from the lineK 0 frame by > 90 in some channel, in the glyph band
                band = (0, int(G[0]['box'][1]) - 12, W, int(G[0]['box'][3]) + 12)
                d = ImageChops.difference(im.crop(band), base.crop(band)).point(lambda v: 255 if v > 90 else 0)
                bb = d.convert('L').getbbox()
                ink = [bb[0] + band[0], bb[1] + band[1], bb[2] + band[0], bb[3] + band[1]] if bb else None
                if ink is None or ink[0] < G[0]['box'][0] - 2 or ink[2] > right + 2:
                    fails.append('ink bbox %s outside glyph boxes %s..%s' % (ink, G[0]['box'][0], right))
                # colour of each glyph: the brightest pixel near its centre segment, nearest to coral or cyan
                colours = []
                coral, cyan = _hex_rgb(st['coral']), _hex_rgb(st['cyan'])
                for g in G:
                    best = None
                    for t in (0.35, 0.5, 0.65):
                        cx, cy = g['x1'] + (g['x2'] - g['x1']) * t, g['y1'] + (g['y2'] - g['y1']) * t
                        for dx in (-1, 0, 1):
                            for dy in (-1, 0, 1):
                                px = im.getpixel((int(round(cx)) + dx, int(round(cy)) + dy))
                                if best is None or sum(px) > sum(best):
                                    best = px
                    dc = sum((a - b) ** 2 for a, b in zip(best, coral))
                    dy_ = sum((a - b) ** 2 for a, b in zip(best, cyan))
                    colours.append('coral' if dc < dy_ else 'cyan')
                want = ['coral'] * used + ['cyan'] * (k - used)
                if colours != want:
                    fails.append('colours %s want %s' % (colours, want))
                case = {'mode': mode, 'lineK': k, 'used': used, 'png': name, 'rightmost': right,
                        'boxes': [g['box'] for g in G], 'hud': st['hud'], 'ink': ink, 'colours': colours,
                        'pass': not fails, 'fails': fails}
                out['cases'].append(case)
                out['pass'] = out['pass'] and not fails
    with open(os.path.join(OUT_DIR, 'linesk.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    info['linesk'] = {'pass': out['pass'], 'cases': len(out['cases']),
                      'failed': [c['png'] for c in out['cases'] if not c['pass']]}
    if not out['pass']:
        raise RuntimeError('hud_linesk failed: %s' % info['linesk']['failed'])



# TASK-315: the normal win window's 'next level' label is MENU_HIGHLIGHT too; the pause menu's 'skip level' stays ink.
# TASK-304 red_labels: the 'editor' label of the last-level ('Thanks for playing!') win window and the editor toolbar
# 'play' label are drawn in MENU_HIGHLIGHT (THEME.coral); every other label keeps THEME.ink (pause menu, normal win,
# play-test win, route-map 'editor', other toolbar labels). Dominant label colour = per-channel median of the pixels inside
# the button (inset 4 px, clear of the outline) whose distance from the button's median (background) pixel is >= 60 % of
# the largest distance there. Pass: within 30 per channel of the expected colour. Writes labels.json, win_last.png,
# editor_toolbar.png (+ red_pause.png, red_win.png, red_win_playtest.png, red_map.png).
RED_LABELS_TOL = 30
RED_LABELS_TOOLBAR = ('play', 'export', 'import', 'new', 'exit', 'line', 'delete')


def _label_colour(im, rect, inset=4):
    x1, y1, x2, y2 = (int(round(v)) for v in (rect[0] + inset, rect[1] + inset, rect[2] - inset, rect[3] - inset))
    px = list(im.crop((x1, y1, x2, y2)).getdata())
    bg = [sorted(c[i] for c in px)[len(px) // 2] for i in range(3)]
    dist = [sum((a - b) ** 2 for a, b in zip(c, bg)) ** 0.5 for c in px]
    top = max(dist)
    ink = [c for c, d in zip(px, dist) if d >= 0.6 * top]
    med = [sorted(c[i] for c in ink)[len(ink) // 2] for i in range(3)]
    return {'colour': med, 'background': bg, 'inkPixels': len(ink), 'maxDist': round(top, 1)}


def _label_case(im, rect, want_name, want, prev=None):
    c = _label_colour(im, rect)
    dev = max(abs(a - b) for a, b in zip(c['colour'], want))
    c.update({'rect': [round(v, 1) for v in rect], 'want': want_name, 'wantRgb': list(want), 'maxChannelDev': dev,
              'pass': dev <= RED_LABELS_TOL and c['inkPixels'] >= 20})
    if prev is not None:
        c['previous'] = prev
    return c


def sc_red_labels(page, info):
    from PIL import Image
    import io
    th = page.evaluate("({ink: THEME.ink, coral: THEME.coral, highlight: MENU_HIGHLIGHT})")
    red, ink = _hex_rgb(th['highlight']), _hex_rgb(th['ink'])
    out = {'theme': th, 'tolerance': RED_LABELS_TOL, 'menus': {}, 'toolbar': {}, 'map': {}}
    if th['highlight'] != th['coral']:
        raise RuntimeError('MENU_HIGHLIGHT is not THEME.coral')
    pngs = {'pause': 'red_pause.png', 'win': 'red_win.png', 'winLast': 'win_last.png', 'winPlaytest': 'red_win_playtest.png'}
    for kind in ('pause', 'win', 'winLast', 'winPlaytest'):
        errs = []
        with telemetry_page(page, errs) as p:
            menu_page_setup(p, kind)
            frames(p, 3)
            png = p.screenshot()
            L = p.evaluate("menuLayout('%s')" % ('pause' if kind == 'pause' else 'win'))
            st = p.evaluate(MENU_STATE_JS)
            last = p.evaluate("thisLevel == levels.length - 1")
        with open(os.path.join(OUT_DIR, pngs[kind]), 'wb') as f:
            f.write(png)
        im = Image.open(io.BytesIO(png)).convert('RGB')
        rows = {}
        for b in L['buttons']:
            r = b['rect']
            hi = (kind == 'winLast' and b['id'] == 'editor') or (kind == 'win' and b['id'] == 'next level')  # TASK-315
            rows[b['id']] = _label_case(im, [r[0], r[1], r[0] + r[2], r[1] + r[3]], 'red' if hi else 'ink', red if hi else ink)
            rows[b['id']]['layoutColor'] = b['color']
        thanks = any(t['text'] == 'Thanks for playing!' for t in L['labels'])
        ok = all(v['pass'] for v in rows.values()) and not errs and thanks == (kind == 'winLast') and 'editor' in rows \
            and ('next level' in rows) == (kind == 'win') and ('skip level' in rows) == (kind == 'pause')  # TASK-315
        out['menus'][kind] = {'png': pngs[kind], 'srcId': st['srcId'], 'lastLevel': last, 'playtest': st['playtest'],
                              'thanksForPlaying': thanks, 'buttons': rows, 'consoleErrors': errs, 'pass': bool(ok)}
    # editor toolbar: pause menu 'editor' -> the editor (select tool active by default)
    open_menu(page)
    click(page, *page.evaluate(EDITOR_BUTTON_JS))
    if not page.evaluate("editorMode"):
        raise RuntimeError('pause menu editor button did not open the editor')
    frames(page, 3)
    png = page.screenshot()
    with open(os.path.join(OUT_DIR, 'editor_toolbar.png'), 'wb') as f:
        f.write(png)
    im = Image.open(io.BytesIO(png)).convert('RGB')
    B = {b['id']: b for b in page.evaluate("EDITOR_BUTTONS.map(b => ({id: b.id, x: b.x, y: b.y, w: b.w, h: b.h}))")}
    tool = page.evaluate("editor.tool")
    for bid in RED_LABELS_TOOLBAR:
        b = B[bid]
        hi = bid == 'play'
        out['toolbar'][bid] = _label_case(im, [b['x'], b['y'], b['x'] + b['w'], b['y'] + b['h']], 'red' if hi else 'ink',
                                          red if hi else ink)
    out['toolbar']['_activeTool'] = tool
    tb_ok = all(v['pass'] for k, v in out['toolbar'].items() if not k.startswith('_')) and tool not in RED_LABELS_TOOLBAR
    # route-map 'editor' button keeps THEME.ink
    errs = []
    with telemetry_page(page, errs) as p:
        open_map(p)
        frames(p, 3)
        png = p.screenshot()
        b = p.evaluate("routeEditorButton(levels)")
    with open(os.path.join(OUT_DIR, 'red_map.png'), 'wb') as f:
        f.write(png)
    out['map'] = _label_case(Image.open(io.BytesIO(png)).convert('RGB'), b['rect'], 'ink', ink)
    out['map'].update({'png': 'red_map.png', 'consoleErrors': errs})
    out['map']['pass'] = bool(out['map']['pass'] and not errs)
    out['toolbarPass'] = bool(tb_ok)
    out['pass'] = bool(all(m['pass'] for m in out['menus'].values()) and tb_ok and out['map']['pass'])
    with open(os.path.join(OUT_DIR, 'labels.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    info['redLabels'] = {'pass': out['pass'], 'winLastEditor': out['menus']['winLast']['buttons']['editor']['colour'],
                         'winNextLevel': out['menus']['win']['buttons']['next level']['colour'],
                         'toolbarPlay': out['toolbar']['play']['colour']}
    if not out['pass']:
        bad = [k for k, m in out['menus'].items() if not m['pass']] + ([] if tb_ok else ['toolbar']) + \
              ([] if out['map']['pass'] else ['map'])
        raise RuntimeError('red_labels failed: %s' % bad)

# TASK-306 menu_tab: the 'level N' tab (concept levelmenu/02-tab) on the pause menu and the win window. For each case
# (pause / win on level 1 and on the last level, pause in an editor play-test) record menuLayout's tab rect, label and
# panel rect and check: tab centred on the panel (+-1 px), bottom edge 4 px below the panel top, y >= 0, label
# 'level N' (N = thisLevel + 1) or 'test level', no overlap with hudRects() or the logo box, the tab outline drawn
# (cyan pixel on its top edge). Writes tab.json, click.json (click at the tab centre in the level-1 pause menu changes
# no state) and pause_l1.png, pause_last.png, win_l1.png, win_last.png, pause_playtest.png.
MENU_TAB_CASES = [('pause_l1', 'pause', 'pause'), ('pause_last', 'pauseLast', 'pause'), ('win_l1', 'win', 'win'),
                  ('win_last', 'winLast', 'win'), ('pause_playtest', 'pausePlaytest', 'pause')]


def _rect_overlap(a, b):  # [x1, y1, x2, y2], open intervals (touching edges do not overlap)
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def sc_menu_tab(page, info):
    from PIL import Image
    import io
    n = page.evaluate("levels.length")
    want = {'pause_l1': 'level 1', 'pause_last': 'level %d' % n, 'win_l1': 'level 1', 'win_last': 'level %d' % n,
            'pause_playtest': 'test level'}
    out = {'levels': n, 'cases': {}}
    for name, setup, kind in MENU_TAB_CASES:
        errs = []
        with telemetry_page(page, errs) as p:
            menu_page_setup(p, setup)
            frames(p, 3)
            png = p.screenshot()
            L = p.evaluate("menuLayout('%s')" % kind)
            hud = p.evaluate("hudRects()")
            st = p.evaluate(MENU_STATE_JS)
            open_ok = p.evaluate("drawMenu" if kind == 'pause' else "levelCompletedWindow")
        with open(os.path.join(OUT_DIR, name + '.png'), 'wb') as f:
            f.write(png)
        tx, ty, tw, th = L['tab']
        px, py, pw, ph = L['panel']
        tab = [tx, ty, tx + tw, ty + th]
        lg = L['logo']
        logo = [lg[0], lg[1], lg[0] + lg[2], lg[1] + lg[3]]
        overlaps = [['hud', h] for h in hud if _rect_overlap(tab, h)] + ([['logo', logo]] if _rect_overlap(tab, logo) else [])
        im = Image.open(io.BytesIO(png)).convert('RGB')
        edge = max((im.getpixel((int(tx + tw / 2) + dx, int(round(ty)) + dy)) for dx in range(-3, 4) for dy in range(-1, 2)),
                   key=lambda c: c[2])
        centre_dev = abs((tx + tw / 2) - (px + pw / 2))
        bottom_dev = (ty + th) - py
        ok = (centre_dev <= 1 and abs(bottom_dev - 4) < 1e-6 and ty >= 0 and [tw, th] == [160, 38]
              and L['tabLabel'] == want[name] and not overlaps and open_ok and edge[2] >= 150 and edge[2] > edge[0] + 40
              and not errs)
        out['cases'][name] = {'png': name + '.png', 'kind': kind, 'srcId': st['srcId'], 'thisLevel': st['thisLevel'],
                              'playtest': st['playtest'], 'tab': L['tab'], 'label': L['tabLabel'], 'wantLabel': want[name],
                              'panel': L['panel'], 'logo': L['logo'], 'hud': hud, 'centreDev': centre_dev,
                              'bottomBelowPanelTop': bottom_dev, 'overlaps': overlaps, 'outlinePixel': list(edge),
                              'consoleErrors': errs, 'pass': bool(ok)}
    out['overlapCount'] = sum(len(c['overlaps']) for c in out['cases'].values())
    out['pass'] = bool(all(c['pass'] for c in out['cases'].values()))
    with open(os.path.join(OUT_DIR, 'tab.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    # click at the tab centre in the level-1 pause menu: decoration only, nothing changes
    errs = []
    with telemetry_page(page, errs) as p:
        menu_page_setup(p, 'pause')
        frames(p, 3)
        t = p.evaluate("menuLayout('pause').tab")
        cx, cy = t[0] + t[2] / 2, t[1] + t[3] / 2
        before = p.evaluate(MENU_STATE_JS)
        hit = p.evaluate("c => menuButtonAt('pause', c)", [cx, cy])
        click(p, cx, cy)
        frames(p, 5)
        after = p.evaluate(MENU_STATE_JS)
    ck = {'point': [cx, cy], 'buttonAt': hit, 'before': before, 'after': after, 'consoleErrors': errs,
          'pass': bool(before == after and after['drawMenu'] and hit is None and not errs)}
    with open(os.path.join(OUT_DIR, 'click.json'), 'w') as f:
        json.dump(ck, f, separators=(',', ':'))
    info['menuTab'] = {'pass': out['pass'], 'clickPass': ck['pass'], 'overlaps': out['overlapCount'],
                       'labels': {k: c['label'] for k, c in out['cases'].items()}}
    if not (out['pass'] and ck['pass']):
        raise RuntimeError('menu_tab failed: %s click=%s' % ([k for k, c in out['cases'].items() if not c['pass']], ck['pass']))


# TASK-303 guide_l1: level-1 hint layout. Text boxes come from ctx.measureText (actualBoundingBox*, the real font);
# the arrow shaft is padded by half its widest pass (width * 1.15 / 2) + half the jitter, the head is its filled
# triangle, a ring is its outer circle (ringR + ringW / 2). Every text box must keep >= 8 px from every arrow shaft,
# head and ring; the ring centres must be the click points (790, 206) and (300, 450); each arrow tip must be within
# 20 px of its ring centre and the arrow direction within 30 deg of tip -> ring centre. The old (pre-TASK-303) layout
# is measured the same way for comparison. guide.json + guide.png.
GUIDE_RINGS = [[790, 206], [300, 450]]
GUIDE_OLD = {'texts': [['Click here', 34, 800, 156], ['and here', 34, 262, 482], ['to draw a line', 30, 262, 514]],
             'arrows': [[808, 168, 794, 192], [340, 478, 316, 462]], 'rings': GUIDE_RINGS}
GUIDE_MEASURE_JS = """texts => { ctx.save(); ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
    const out = texts.map(([t, size, x, y]) => { ctx.font = size + 'px ' + THEME.fontStack; const m = ctx.measureText(t);
        return {text: t, size, x, y, box: [x - m.actualBoundingBoxLeft, y - m.actualBoundingBoxAscent,
            x + m.actualBoundingBoxRight, y + m.actualBoundingBoxDescent]} });
    ctx.restore(); return {texts: out, fontLoaded: document.fonts.check('34px ' + THEME.fontStack), font: THEME.fontStack} }"""


def _pt_box(px, py, b):
    dx = max(b[0] - px, 0, px - b[2])
    dy = max(b[1] - py, 0, py - b[3])
    return (dx * dx + dy * dy) ** .5


def _seg_box(x1, y1, x2, y2, b, step=.25):
    n = max(1, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** .5 / step))
    return min(_pt_box(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n, b) for i in range(n + 1))


def _in_tri(px, py, t):
    (ax, ay), (bx, by), (cx, cy) = t
    d1 = (px - bx) * (ay - by) - (ax - bx) * (py - by)
    d2 = (px - cx) * (by - cy) - (bx - cx) * (py - cy)
    d3 = (px - ax) * (cy - ay) - (cx - ax) * (py - ay)
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


def guide_geometry(texts, layout, P):
    import math
    pad = P['arrowWidth'] * 1.15 / 2 + P['jitter'] / 2
    ring_r = P['ringR'] + P['ringW'] / 2
    s = P['arrowHead']
    hints = []
    for i, (a, r) in enumerate(zip(layout['arrows'], layout['rings'])):
        x1, y1, x2, y2 = a
        ang = math.atan2(y2 - y1, x2 - x1)
        c, sn = math.cos(ang), math.sin(ang)
        tri = [(x2, y2), (x2 - s * c + s * .5 * sn, y2 - s * sn - s * .5 * c), (x2 - s * c - s * .5 * sn, y2 - s * sn + s * .5 * c)]
        tip_d = math.hypot(r[0] - x2, r[1] - y2)
        to_ring = math.atan2(r[1] - y2, r[0] - x2)
        dang = abs((math.degrees(to_ring - ang) + 180) % 360 - 180)
        hints.append({'arrow': a, 'head': [[round(x, 2), round(y, 2)] for x, y in tri], 'ring': r, 'ringOuterR': ring_r,
                      'tipToRingCentre': round(tip_d, 2), 'angleToRingDeg': round(dang, 2)})
    dists = []
    for t in texts:
        b = t['box']
        for i, h in enumerate(hints):
            x1, y1, x2, y2 = h['arrow']
            tri = h['head']
            d_shaft = _seg_box(x1, y1, x2, y2, b) - pad
            corners = [(b[0], b[1]), (b[2], b[1]), (b[0], b[3]), (b[2], b[3])]
            d_head = 0 if (any(_in_tri(px, py, tri) for px, py in corners) or any(_pt_box(px, py, b) == 0 for px, py in tri)) \
                else min(_seg_box(*tri[k], *tri[(k + 1) % 3], b) for k in range(3))
            d_ring = max(0, _pt_box(h['ring'][0], h['ring'][1], b) - ring_r)
            dists.append({'text': t['text'], 'hint': i, 'shaft': round(d_shaft, 2), 'head': round(d_head, 2), 'ring': round(d_ring, 2)})
    return hints, dists, pad


def sc_guide_l1(page, info):
    if page.evaluate("thisLevel") != 0:
        raise RuntimeError('guide_l1 expects level 1 at start')
    frames(page, 3)
    L = page.evaluate("GUIDE_LAYOUT")
    P = {k: L[k] for k in ('arrowWidth', 'arrowHead', 'jitter', 'ringR', 'ringW')}
    out = {'params': P, 'minGap': 8, 'pass': True, 'fails': []}
    for key, lay in (('new', L), ('old', GUIDE_OLD)):
        m = page.evaluate(GUIDE_MEASURE_JS, lay['texts'])
        hints, dists, pad = guide_geometry(m['texts'], lay, P)
        mins = {'shaft': min(d['shaft'] for d in dists), 'head': min(d['head'] for d in dists),
                'ring': min(d['ring'] for d in dists)}
        out[key] = {'texts': m['texts'], 'hints': hints, 'distances': dists, 'min': mins, 'shaftPad': pad}
        out['fontLoaded'], out['font'] = m['fontLoaded'], m['font']
    n = out['new']
    f = out['fails']
    if not out['fontLoaded']:
        f.append('font not loaded')
    if L['rings'] != GUIDE_RINGS:
        f.append('ring centres %s != %s' % (L['rings'], GUIDE_RINGS))
    for k, v in n['min'].items():
        if v < 8:
            f.append('min text-%s gap %.2f < 8' % (k, v))
    for i, h in enumerate(n['hints']):
        if h['tipToRingCentre'] > 20:
            f.append('arrow %d tip %.2f px from ring' % (i, h['tipToRingCentre']))
        if h['angleToRingDeg'] > 30:
            f.append('arrow %d points %.1f deg off its ring' % (i, h['angleToRingDeg']))
    # arrow starts beside its text: the start point is the nearest arrow point to the hint's first text box
    for i, (h, ti) in enumerate(zip(n['hints'], (0, 1))):
        b = n['texts'][ti]['box']
        ds, de = _pt_box(h['arrow'][0], h['arrow'][1], b), _pt_box(h['arrow'][2], h['arrow'][3], b)
        h['startToText'], h['endToText'] = round(ds, 2), round(de, 2)
        if not (ds < de and ds <= 30):
            f.append('arrow %d does not start beside its text (start %.1f, end %.1f)' % (i, ds, de))
    out['ringsUnchanged'] = L['rings'] == GUIDE_RINGS
    out['pass'] = not f
    page.screenshot(path=os.path.join(OUT_DIR, 'guide.png'))
    with open(os.path.join(OUT_DIR, 'guide.json'), 'w') as fh:
        json.dump(out, fh, separators=(',', ':'))
    info['guide'] = {'pass': out['pass'], 'min': n['min'], 'oldMin': out['old']['min'], 'fails': f}
    if f:
        raise RuntimeError('guide_l1 failed: %s' % f)


# TASK-309 editor_drafts: the editor's working copy is kept per session in bp.editorDrafts.v1 (PLATFORM.storage).
# (a) level 1: add a line, exit, reopen -> the draft (restored copy) equals the edited copy; (b) add a second line,
# reload the page -> levels[] level 1 is the original (sha256 of editorLevelToJSON) and the stored draft holds the edit,
# reopen -> restored; (c) route-map blank session: add a line, exit to the map, reopen from the map -> restored;
# (d) revert (map session and level 1): the draft is gone and the copy equals the original / blank level, reopening
# restores nothing; (e) storage blocked (localStorage throws): drafts in memory, no console errors.
# Writes drafts.json and telemetry.json (editor:open / editor:draft_restore / editor:btn events of every page in order).
DRAFTS_STATE_JS = """async () => { const raw = (await PLATFORM.storage.getMany([EDITOR_DRAFTS_STORE]))[EDITOR_DRAFTS_STORE]
    let stored = null; try { stored = raw === null ? null : JSON.parse(raw) } catch (e) { stored = 'UNPARSABLE' }
    return {editorMode, drawMap, origin: editor.origin, draftKey: editor.draftKey, thisLevel, srcId: levels[thisLevel].srcId,
        working: editor.level ? editorLevelToJSON(editor.level) : null, memory: JSON.parse(JSON.stringify(editorDrafts)), stored,
        level1: editorLevelToJSON(editorCloneLevel(levels[levelBySrc(1)])),
        original1: editorLevelToJSON(editorDraftOriginal('1')), blank: editorLevelToJSON(editorBlankLevel())} }"""
DRAFTS_EVENTS_JS = """() => ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent' && /^editor:(open|draft_restore|btn):/.test(e.args[0]))
    .map(e => e.args[0])"""
DRAFT_LINES = (((300, 560), (520, 640)), ((700, 300), (900, 380)), ((400, 300), (640, 420)))


def sha256_text(t):
    import hashlib
    return hashlib.sha256(t.encode()).hexdigest()


def drafts_add_line(p, seg):
    editor_tool(p, 'line')
    click(p, *seg[0])
    click(p, *seg[1])
    frames(p, 3)  # editorDraftTick saves on the next frames


def drafts_open_level(p):
    open_menu(p)
    click(p, *p.evaluate(EDITOR_BUTTON_JS))
    frames(p)
    if not p.evaluate("editorMode"):
        raise RuntimeError('menu editor button did not open the editor')
    return p.evaluate(DRAFTS_STATE_JS)


def drafts_exit(p):
    editor_tool(p, 'exit')
    frames(p, 3)
    if p.evaluate("editorMode"):
        raise RuntimeError('exit did not close the editor')


def drafts_map_pick(p, i):
    pt = p.evaluate(LEVEL_POINT_JS, i)
    click(p, *pt)
    click(p, *pt)
    frames(p)
    if p.evaluate("drawMap") or p.evaluate("thisLevel") != i:
        raise RuntimeError('map pick of level %s failed' % i)


def sc_editor_drafts(page, info):
    errors, events, out = [], [], {'cases': {}}
    C = out['cases']
    with telemetry_page(page, errors) as p:
        if p.evaluate("levels[thisLevel].srcId") != 1:
            raise RuntimeError('editor_drafts expects level 1 (srcId 1) at start')
        st0 = p.evaluate(DRAFTS_STATE_JS)
        out['original1Sha256'] = sha256_text(st0['level1'])
        out['initialStored'] = st0['stored']
        # (a) open, add a line, exit, reopen
        o1 = drafts_open_level(p)
        drafts_add_line(p, DRAFT_LINES[0])
        edited_a = p.evaluate(DRAFTS_STATE_JS)
        drafts_exit(p)
        after_exit = p.evaluate(DRAFTS_STATE_JS)
        o2 = drafts_open_level(p)
        ev_a = p.evaluate(DRAFTS_EVENTS_JS)
        a = {'openedWorking': o1['working'], 'editedWorking': edited_a['working'], 'storedAfterExit': after_exit['stored'],
             'reopenedWorking': o2['working'], 'events': ev_a}
        a['pass'] = bool(o1['working'] == st0['level1'] and edited_a['working'] != o1['working']
                         and (after_exit['stored'] or {}).get('1', {}).get('level') == edited_a['working']
                         and o2['working'] == edited_a['working']
                         and ev_a[-2:] == ['editor:open:L1:menu', 'editor:draft_restore:L1'])
        C['a'] = a
        # (b) add a second line, reload, reopen
        drafts_add_line(p, DRAFT_LINES[1])
        edited_b = p.evaluate(DRAFTS_STATE_JS)
        events += [['page1', e] for e in p.evaluate(DRAFTS_EVENTS_JS)]
        reload_page(p)
        rl = p.evaluate(DRAFTS_STATE_JS)
        o3 = drafts_open_level(p)
        ev_b = p.evaluate(DRAFTS_EVENTS_JS)
        b = {'editedWorking': edited_b['working'], 'afterReloadLevel1Sha256': sha256_text(rl['level1']),
             'afterReloadStored1': (rl['stored'] or {}).get('1', {}).get('level'), 'afterReloadEditorMode': rl['editorMode'],
             'reopenedWorking': o3['working'], 'events': ev_b}
        b['level1Unchanged'] = b['afterReloadLevel1Sha256'] == out['original1Sha256']
        b['storedHoldsEdit'] = b['afterReloadStored1'] == edited_b['working']
        b['pass'] = bool(edited_b['working'] != edited_a['working'] and b['level1Unchanged'] and b['storedHoldsEdit']
                         and not rl['editorMode'] and o3['working'] == edited_b['working']
                         and ev_b == ['editor:open:L1:menu', 'editor:draft_restore:L1'])
        C['b'] = b
        drafts_exit(p)
        # (c) route-map blank session: add a line, exit to the map, reopen from the map
        open_map(p)
        click(p, *p.evaluate(MAP_EDITOR_BTN_JS))
        frames(p)
        m1 = p.evaluate(DRAFTS_STATE_JS)
        drafts_add_line(p, DRAFT_LINES[2])
        edited_c = p.evaluate(DRAFTS_STATE_JS)
        drafts_exit(p)
        back_map = p.evaluate(DRAFTS_STATE_JS)
        click(p, *p.evaluate(MAP_EDITOR_BTN_JS))
        frames(p)
        m2 = p.evaluate(DRAFTS_STATE_JS)
        p.screenshot(path=os.path.join(OUT_DIR, 'editor_drafts_map_restored.png'))
        ev_c = p.evaluate(DRAFTS_EVENTS_JS)
        c = {'openedWorking': m1['working'], 'editedWorking': edited_c['working'], 'drawMapAfterExit': back_map['drawMap'],
             'storedNew': (back_map['stored'] or {}).get('new', {}).get('level'), 'reopenedWorking': m2['working'],
             'events': ev_c}
        c['pass'] = bool(m1['origin'] == 'map' and m1['draftKey'] == 'new' and m1['working'] == m1['blank']
                         and edited_c['working'] != m1['blank'] and back_map['drawMap'] and not back_map['editorMode']
                         and c['storedNew'] == edited_c['working'] and m2['working'] == edited_c['working']
                         and ev_c[-2:] == ['editor:open:new:map', 'editor:draft_restore:new'])
        C['c'] = c
        # (d) revert: map session, then level 1
        editor_tool(p, 'revert')
        frames(p, 3)
        r_map = p.evaluate(DRAFTS_STATE_JS)
        drafts_exit(p)
        click(p, *p.evaluate(MAP_EDITOR_BTN_JS))
        frames(p)
        r_map_re = p.evaluate(DRAFTS_STATE_JS)
        drafts_exit(p)
        drafts_map_pick(p, p.evaluate("levelBySrc(1)"))
        o4 = drafts_open_level(p)
        editor_tool(p, 'revert')
        frames(p, 3)
        r_l1 = p.evaluate(DRAFTS_STATE_JS)
        p.screenshot(path=os.path.join(OUT_DIR, 'editor_drafts_reverted.png'))
        n_rev = len(p.evaluate(DRAFTS_EVENTS_JS))
        drafts_exit(p)
        o5 = drafts_open_level(p)
        ev_d = p.evaluate(DRAFTS_EVENTS_JS)
        after_rev = ev_d[n_rev:]
        drafts_exit(p)
        fin = p.evaluate(DRAFTS_STATE_JS)
        d = {'map': {'workingAfterRevert': r_map['working'], 'blank': r_map['blank'], 'memoryNew': r_map['memory'].get('new'),
                     'storedNew': (r_map['stored'] or {}).get('new'), 'reopenedWorking': r_map_re['working']},
             'level1': {'openedWorking': o4['working'], 'workingAfterRevert': r_l1['working'], 'original1': r_l1['original1'],
                        'workingSha256': sha256_text(r_l1['working']), 'memory1': r_l1['memory'].get('1'),
                        'stored1': (r_l1['stored'] or {}).get('1'), 'reopenedWorking': o5['working']},
             'eventsAfterRevert': after_rev, 'finalStored': fin['stored'], 'finalLevel1Sha256': sha256_text(fin['level1'])}
        dm, dl = d['map'], d['level1']
        d['pass'] = bool(dm['workingAfterRevert'] == dm['blank'] and dm['memoryNew'] is None and dm['storedNew'] is None
                         and dm['reopenedWorking'] == dm['blank']
                         and o4['working'] == edited_b['working'] and dl['workingAfterRevert'] == dl['original1']
                         and dl['workingSha256'] == out['original1Sha256'] and dl['memory1'] is None and dl['stored1'] is None
                         and dl['reopenedWorking'] == dl['original1']
                         and not any(e.startswith('editor:draft_restore:') for e in after_rev)
                         and 'editor:btn:L1:revert' in ev_d and d['finalLevel1Sha256'] == out['original1Sha256']
                         and fin['stored'] == {})
        C['d'] = d
        events += [['page2', e] for e in p.evaluate(DRAFTS_EVENTS_JS)]
    out['page1Errors'] = list(errors)
    # (e) storage blocked: localStorage throws; drafts in memory only, no console errors
    errs_e = []
    with telemetry_page(page, errs_e, init=lambda q: q.add_init_script(STORAGE_THROW_JS)) as q:
        probe = q.evaluate("() => { try { localStorage.getItem('x'); return 'no throw' } catch (e) { return 'throws: ' + e.name } }")
        e1 = drafts_open_level(q)
        drafts_add_line(q, DRAFT_LINES[0])
        edited_e = q.evaluate(DRAFTS_STATE_JS)
        drafts_exit(q)
        e2 = drafts_open_level(q)
        editor_tool(q, 'revert')
        frames(q, 3)
        e3 = q.evaluate(DRAFTS_STATE_JS)
        drafts_exit(q)
        q.evaluate("() => window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: false}))")
        frames(q, 3)
        ev_e = q.evaluate(DRAFTS_EVENTS_JS)
        events += [['blocked', e] for e in ev_e]
    e = {'storageProbe': probe, 'openedWorking': e1['working'], 'editedWorking': edited_e['working'],
         'memory1': (edited_e['memory'].get('1') or {}).get('level'), 'stored': edited_e['stored'], 'reopenedWorking': e2['working'],
         'afterRevertWorking': e3['working'], 'events': ev_e, 'consoleErrors': len(errs_e), 'errors': errs_e}
    e['pass'] = bool(probe.startswith('throws') and e['memory1'] == edited_e['working'] and e2['working'] == edited_e['working']
                     and e3['working'] == e3['original1'] and not errs_e)
    C['e'] = e
    out['consoleErrors'] = len(errors) + len(errs_e)
    out['pass'] = bool(all(c['pass'] for c in C.values()) and not errors)
    info['drafts'] = {k: v['pass'] for k, v in C.items()}
    with open(os.path.join(OUT_DIR, 'drafts.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    restores = [x for x in events if x[1].startswith('editor:draft_restore:')]
    tj = {'source': 'ANALYTICS.debugLog (none backend) editor:open / editor:draft_restore / editor:btn, per page in order',
          'events': events, 'restoreEvents': restores,
          'restoreA': C['a']['events'][-1:] == ['editor:draft_restore:L1'],
          'restoreB': C['b']['events'][-1:] == ['editor:draft_restore:L1'],
          'restoreC': C['c']['events'][-1:] == ['editor:draft_restore:new'],
          'noRestoreAfterRevert': not any(x.startswith('editor:draft_restore:') for x in C['d']['eventsAfterRevert'])}
    tj['pass'] = bool(tj['restoreA'] and tj['restoreB'] and tj['restoreC'] and tj['noRestoreAfterRevert'])
    with open(os.path.join(OUT_DIR, 'telemetry.json'), 'w') as f:
        json.dump(tj, f, separators=(',', ':'))
    if not (out['pass'] and tj['pass']):
        raise RuntimeError('editor_drafts failed: %s telemetry=%s errors=%s' % (info['drafts'], tj['pass'], errors + errs_e))


# TASK-311: telemetry gaps. Part 1 (one page, none backend, page.clock paused before navigation, F30Visitor steps it):
# attempt durations (offmap from the physics, restart 4.00 s / skip 3.00 s / abandon 5.00 s scripted from the attempt's
# start, win from the physics), line geometry (a placed line and an accepted drag, mouse), a 1300+ s session
# (TELEMETRY.tick through the game loop, page.clock.fast_forward 900 ms frames, a 60 s pause-menu stretch that must not
# count), injected JS errors (4 identical window errors: the 4th suppressed; 1 unhandled rejection), then a synthetic
# pagehide (+ a second one: nothing more). A second page throws 105 distinct errors (100 sent, 5 suppressed).
# Part 2 (real clock): session_end per facade session id across a reload, a navigation away + back (bfcache if the
# browser keeps the page), a synthetic bfcache hide/show, a duplicate pagehide and a normal close (runBeforeUnload);
# the none backend's startSession / endSession are recorded with ANALYTICS.sessionId() into localStorage by an init
# script, read back with context.storage_state() after every page closed. Writes gaps.json and session_end.json.
GAPS_LOG_JS = "() => ANALYTICS.debugLog.map(e => [e.t, e.sid, e.fn, ...e.args.map(a => a === undefined ? null : a)])"
GAPS_ATTEMPT_START_JS = "Math.round(TELEMETRY.attempt().t0 - performance.now() + TELEMETRY.sinceT0())"
GAPS_LINE_JS = "(() => { const l = lines.filter(l => l.type == 'player'); return l.map(l => [l.posX, l.posY, l.posX2, l.posY2, l.telemetryIdx ?? null]) })()"
GAPS_SESSIONS_KEY = '__gaps_sessions'
GAPS_SESSION_INIT = """(() => {
    const KEY = '%s'
    function rec(kind, extra) {
        try {
            const L = JSON.parse(localStorage.getItem(KEY) || '[]')
            const nav = (performance.getEntriesByType('navigation')[0] || {}).type || null
            L.push(Object.assign({kind, sid: typeof ANALYTICS == 'undefined' ? null : ANALYTICS.sessionId(), nav, t: Date.now()}, extra || {}))
            localStorage.setItem(KEY, JSON.stringify(L))
        } catch (e) {}
    }
    window.addEventListener('pageshow', e => rec('pageshow', {persisted: e.persisted}), true)
    window.addEventListener('pagehide', e => rec('pagehide', {persisted: e.persisted}), true)
    let backend
    Object.defineProperty(window, 'ANALYTICS_BACKEND', {configurable: true, get: () => backend, set(b) {
        backend = b
        const s = b.startSession, e = b.endSession
        b.startSession = function() { rec('startSession'); return s.apply(this, arguments) }
        b.endSession = function() { rec('endSession'); return e.apply(this, arguments) }
    }})
})()""" % GAPS_SESSIONS_KEY


def gaps_wait_log(p, js, limit=5.0):
    t1 = time.time()
    while not p.evaluate(js):
        if time.time() - t1 > limit:
            raise RuntimeError('gaps: %s not reached in %.0f s' % (js, limit))
        p.clock.run_for(1)
        time.sleep(0.02)


def gaps_design(log, prefix):
    return [e for e in log if e[2] == 'addDesignEvent' and str(e[3]).startswith(prefix)]


def gaps_part1(page, errors):
    out = {'timeline': None}
    with telemetry_page(page, errors, init=F30_CLOCK_INIT, wait_boot=False, has_touch=True) as p:
        v = F30Visitor(p)
        if p.evaluate("levels[thisLevel].srcId") != 1:
            raise RuntimeError('gaps: boot did not open srcId 1')
        (x1, y1), (x2, y2) = LINE_X
        a1 = p.evaluate(GAPS_ATTEMPT_START_JS)
        v.at(1000, 'line point 1')
        v.click(x1, y1)
        v.at(1500, 'line point 2 (auto-run)')
        v.move(x2, y2)
        v.click(x2, y2)
        placed = p.evaluate(GAPS_LINE_JS)
        v.wait_for("TELEMETRY.attempt().n == 2 && !levelStarted", 30000, step=16, label='off-map')
        a2 = p.evaluate(GAPS_ATTEMPT_START_JS)
        v.at(a2 + 3500, 'play box (run)')
        v.click(*p.evaluate(PLAY_ICON_JS))
        v.at(a2 + 4000, 'HUD restart (4.00 s into attempt 2)')
        if not p.evaluate("restartIconVisible()"):
            raise RuntimeError('gaps: restart box hidden')
        v.click(*box_centre(p, "restartIconRect()"))
        a3 = p.evaluate(GAPS_ATTEMPT_START_JS)
        if a3 != a2 + 4000:
            raise RuntimeError('gaps: attempt 3 did not start at the restart click (%s)' % a3)
        v.at(a3 + 1000, 'drag the line end')
        v.down(x2, y2)
        v.at(a3 + 1200)
        p.mouse.move(*to_client(p, x2 - 60, y2 + 20), steps=4)
        v.at(a3 + 1400, 'drop')
        p.mouse.up()
        dragged = p.evaluate(GAPS_LINE_JS)
        v.at(a3 + 2000, 'menu icon')
        v.click(*p.evaluate(MENU_ICON_JS))
        v.at(a3 + 3000, "'skip level' (3.00 s into attempt 3)")
        v.click(*p.evaluate(menu_btn_js('pause', 'skip level')))
        if p.evaluate("levels[thisLevel].srcId") != 3 or p.evaluate("drawMenu"):
            raise RuntimeError('gaps: skip level did not open srcId 3')
        a4 = p.evaluate(GAPS_ATTEMPT_START_JS)
        v.at(a4 + 4000, 'menu icon')
        v.click(*p.evaluate(MENU_ICON_JS))
        v.at(a4 + 5000, "'Levels' (abandon, 5.00 s into attempt 4)")
        v.click(*p.evaluate(LEVELS_BUTTON_JS))
        if not p.evaluate("drawMap"):
            raise RuntimeError('gaps: map not open')
        t = v.now()
        v.at(t + 500, 'map slot level 1 (select)')
        v.click(*p.evaluate(LEVEL_POINT_JS, 0))
        play = p.evaluate("mapCardLayout(0).play")
        v.at(t + 1000)
        v.move(play[0], play[1])
        v.at(t + 1500, 'card play (level 1)')
        v.click(play[0], play[1])
        if p.evaluate("drawMap") or p.evaluate("levels[thisLevel].srcId") != 1:
            raise RuntimeError('gaps: card play did not open srcId 1')
        a5 = p.evaluate(GAPS_ATTEMPT_START_JS)
        v.at(a5 + 2000, 'play box (run), ball on the flag')
        v.click(*p.evaluate(PLAY_ICON_JS))
        p.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0 }")
        w = v.wait_for("levelCompletedWindow", a5 + 30000, step=16, label='win')
        v.at(f30_next(w), 'completion window restart')
        v.click(*p.evaluate(WIN_RESTART_JS))
        if p.evaluate("levelCompletedWindow"):
            raise RuntimeError('gaps: completion window restart did not close it')
        # long session: 900 ms fast-forward frames (TELEMETRY.tick counts one frame up to 1 s)
        ff = {'frames': 0, 'menuFrames': 0}
        t_long = v.now()
        v.timeline.append([t_long, 'long play: fast_forward 900 ms frames'])
        while p.evaluate("TELEMETRY.playSeconds()") < 640:
            p.clock.fast_forward(900)
            ff['frames'] += 1
        v.timeline.append([v.now(), 'menu icon (60 s in the pause menu)'])
        v.click(*p.evaluate(MENU_ICON_JS))
        if not p.evaluate("drawMenu"):
            raise RuntimeError('gaps: pause menu not open')
        play_in_menu = p.evaluate("TELEMETRY.playSeconds()")
        for _ in range(67):
            p.clock.fast_forward(900)
            ff['menuFrames'] += 1
        play_after_menu = p.evaluate("TELEMETRY.playSeconds()")
        v.timeline.append([v.now(), "'resume'"])
        v.click(*p.evaluate(PAUSE_RESUME_JS))
        while p.evaluate("TELEMETRY.playSeconds()") < 1250:
            p.clock.fast_forward(900)
            ff['frames'] += 1
        while v.now() < 1300000:
            p.clock.fast_forward(900)
            ff['frames'] += 1
        v.timeline.append([v.now(), 'session past 1300 s'])
        # injected errors: a served script gaps_inject.js throws at its line 2 (4 times: 3 sent, the 4th suppressed);
        # gaps_reject.js leaves an unhandled rejection created at its line 2. Script tags run as real tasks (a throw
        # from a fake-clock timer is rethrown by the clock instead of reaching window 'error').
        p.route('**/gaps_inject.js*', lambda route: route.fulfill(content_type='text/javascript',
                body="// TASK-311 injected error\nthrow new Error('gaps injected error')\n"))
        p.route('**/gaps_reject.js*', lambda route: route.fulfill(content_type='text/javascript',
                body="// TASK-311 injected rejection\nPromise.reject(new Error('gaps injected rejection'))\n"))
        for i in range(4):
            try:
                p.add_script_tag(url='gaps_inject.js?n=%d' % i)
            except Exception:
                pass
            gaps_wait_log(p, "() => TELEMETRY.jsErrors().sent + TELEMETRY.jsErrors().suppressed >= %d" % (i + 1))
        p.add_script_tag(url='gaps_reject.js')
        gaps_wait_log(p, "() => TELEMETRY.jsErrors().sent + TELEMETRY.jsErrors().suppressed >= 5")
        play_before_hide = p.evaluate("TELEMETRY.playSeconds()")
        v.timeline.append([v.now(), 'pagehide (synthetic)'])
        # debugLog keeps 500 entries: count per fn in the page around each pagehide
        count_js = "() => { const c = {}; for (const e of ANALYTICS.debugLog) c[e.fn] = (c[e.fn] || 0) + 1; return [ANALYTICS.debugLog.length, ANALYTICS.debugLog[ANALYTICS.debugLog.length - 1].t, c] }"
        c0 = p.evaluate(count_js)
        p.evaluate(F30_PAGEHIDE_JS)
        c1 = p.evaluate(count_js)
        p.evaluate(F30_PAGEHIDE_JS)
        c2 = p.evaluate(count_js)
        out.update({
            'log': p.evaluate(GAPS_LOG_JS), 'hideCounts': [c0, c1, c2],
            'attemptStarts': {'a1': a1, 'a2': a2, 'a3': a3, 'a4': a4, 'a5': a5}, 'win': w,
            'linesPlaced': placed, 'linesDragged': dragged, 'drawn': {'place': [x1, y1, x2, y2], 'drag': [x1, y1, x2 - 60, y2 + 20]},
            'playInMenu': play_in_menu, 'playAfterMenu': play_after_menu, 'playBeforeHide': play_before_hide,
            'sinceT0End': v.now(), 'ff': ff, 'timeline': v.timeline, 'jsErrors': p.evaluate("TELEMETRY.jsErrors()"),
            'longStart': t_long})
    return out


def gaps_cap(page, errors):
    with telemetry_page(page, errors) as p:
        p.add_script_tag(content="window.__gapsThrowN = function(i) { throw new Error('gaps distinct error ' + i) }")
        for i in range(105):
            try:
                p.add_script_tag(content="__gapsThrowN(%d)" % i)
            except Exception:
                pass
        p.wait_for_function("TELEMETRY.jsErrors().sent + TELEMETRY.jsErrors().suppressed >= 105", timeout=15000, polling=50)
        if TELEMETRY_STEP_HOOK:  # TASK-316: live_check lets the SDK's timer send the 200 error rows (over one keepalive batch)
            TELEMETRY_STEP_HOOK(p, 'cap thrown')
        p.evaluate(F30_PAGEHIDE_JS)
        log = p.evaluate(GAPS_LOG_JS)
        errs = p.evaluate("TELEMETRY.jsErrors()")
    ev = gaps_design(log, 'error:js:')
    sup = [e for e in log if e[2] == 'addDesignEvent' and e[3] == 'error:js:suppressed']
    res = {'thrown': 105, 'sent': errs['sent'], 'suppressed': errs['suppressed'],
           'errorJsEvents': len([e for e in ev if e[3] == 'error:js:error']),
           'addErrorEvent': len([e for e in log if e[2] == 'addErrorEvent']),
           'suppressedEvent': sup[0][4] if sup else None}
    res['pass'] = res['sent'] == res['errorJsEvents'] == res['addErrorEvent'] == 100 and res['suppressed'] == 5 == res['suppressedEvent']
    return res


def gaps_check(r, cap):
    log = r['log']
    checks = {}
    # play time
    ms = [e[4] for e in log if e[2] == 'addDesignEvent' and e[3] == 'session:play_seconds']
    total = [e[4] for e in log if e[2] == 'addDesignEvent' and e[3] == 'session:play_total']
    # active time from the script: t0..pagehide minus the non-play stretches (pause menu, map, completion window),
    # each measured at the script's own action times (sinceT0); frames quantize each edge by <= 16 ms
    tl = {label: t for t, label in r['timeline']}
    menu_stretch = r['playAfterMenu'] - r['playInMenu']
    play = {'milestones': ms, 'milestonesExpected': [30, 60, 120, 300, 600, 1200], 'playTotal': total,
            'playSecondsAtHide': r['playBeforeHide'], 'menuStretchCounted': menu_stretch,
            'sessionSeconds': r['sinceT0End'] / 1000}
    non_play = []
    a3, a4, a5 = r['attemptStarts']['a3'], r['attemptStarts']['a4'], r['attemptStarts']['a5']
    non_play.append(['pause menu before skip', a3 + 2000, a3 + 3000])
    non_play.append(['pause menu + map before card play', a4 + 4000, a5])
    non_play.append(['completion window', r['win'], f30_next(r['win'])])
    t_menu = [t for t, l in r['timeline'] if l.startswith('menu icon (60 s')][0]
    t_res = [t for t, l in r['timeline'] if l == "'resume'"][0]
    non_play.append(['pause menu 60 s', t_menu, t_res])
    t_hide = [t for t, l in r['timeline'] if l.startswith('pagehide')][0]
    active = (t_hide - sum(b - a for _, a, b in non_play)) / 1000
    play['nonPlay'] = non_play
    play['activeExpected'] = round(active, 2)
    play['tolerance'] = 0.02 * (2 * len(non_play) + 1)
    checks['milestones'] = ms == play['milestonesExpected']
    checks['playTotalOnce'] = len(total) == 1
    checks['playTotalEqualsActive'] = bool(total) and abs(total[0] - active) <= play['tolerance'] and abs(total[0] - round(r['playBeforeHide'], 2)) < 0.006
    checks['menuNotCounted'] = menu_stretch == 0
    checks['session1300'] = r['sinceT0End'] >= 1300000
    # end reasons
    def first(id_, after=0):
        for i, e in enumerate(log):
            if i >= after and e[2] == 'addDesignEvent' and e[3] == id_:
                return i, e
        return None, None
    starts = [i for i, e in enumerate(log) if e[2] == 'addProgressionEvent' and e[3] == 'Start']
    st = r['attemptStarts']
    want = {'offmap': ('level:1:fail:offmap', None), 'restart': ('level:1:restart', 4.0), 'skip': ('level:1:skip', 3.0),
            'abandon': ('level:3:abandon', 5.0), 'win': ('level:1:win', None)}
    ends = {}
    for reason, (rid, scripted) in want.items():
        i, e = first(rid)
        sid = rid.split(':')[1]
        j, es = first('level:%s:end_seconds:%s' % (sid, reason))
        # the attempt's Start: the last progression Start of this srcId before the reason event
        k = max([s for s in starts if s < (i if i is not None else 0) and log[s][4] == 'L' + sid] or [None], key=lambda x: -1 if x is None else x)
        by_log = round((log[i][0] - log[k][0]) / 1000, 2) if None not in (i, k) else None
        ends[reason] = {'event': e, 'endSeconds': es, 'scripted': scripted, 'fromLogTimes': by_log}
        exp = scripted if scripted is not None else by_log
        val_ok = es is not None and exp is not None and abs(es[4] - exp) < 0.011
        if reason != 'win':
            val_ok = val_ok and e is not None and e[4] == es[4]
        if scripted is not None:
            val_ok = val_ok and by_log is not None and abs(by_log - scripted) < 0.011
        ends[reason]['pass'] = bool(val_ok)
    checks['endReasons'] = all(x['pass'] for x in ends.values())
    end_counts = {}
    for e in log:
        if e[2] == 'addDesignEvent' and ':end_seconds:' in str(e[3]):
            end_counts[e[3]] = end_counts.get(e[3], 0) + 1
    # geo
    geo = [e for e in log if e[2] == 'addDesignEvent' and re.match(r'^lines:\d+:geo:', str(e[3]))]
    pl, dr = r['drawn']['place'], r['drawn']['drag']
    gw = [('lines:1:geo:1:%d_%d_%d_%d' % tuple(pl), round(math.hypot(pl[2] - pl[0], pl[3] - pl[1]), 2)),
          ('lines:1:geo:1:%d_%d_%d_%d' % tuple(dr), round(math.hypot(dr[2] - dr[0], dr[3] - dr[1]), 2))]
    game = [r['linesPlaced'][0][:4], r['linesDragged'][0][:4]]
    checks['geo'] = [[e[3], e[4]] for e in geo[:2]] == [list(x) for x in gw] and [[round(c) for c in g] for g in game] == [pl, dr]
    geo_res = {'events': geo, 'expectedFromDrawn': gw, 'gameLines': game}
    # errors
    errs = [e for e in log if e[2] == 'addErrorEvent']
    js = [e for e in log if e[2] == 'addDesignEvent' and str(e[3]).startswith('error:js:')]
    msgs = [e[4] for e in errs]
    checks['errorReported'] = msgs.count('Error: gaps injected error @ gaps_inject.js:2') == 3
    checks['rejectionReported'] = msgs.count('Error: gaps injected rejection @ gaps_reject.js:2') == 1
    checks['errorJsEvents'] = [[e[3], e[4]] for e in js if e[3] != 'error:js:suppressed'] == [
        ['error:js:error', 1], ['error:js:error', 2], ['error:js:error', 3], ['error:js:promise', 4]]
    checks['fourthSuppressed'] = [[e[3], e[4]] for e in js if e[3] == 'error:js:suppressed'] == [['error:js:suppressed', 1]] and r['jsErrors']['suppressed'] == 1
    checks['errorMessagesMax200'] = all(len(m) <= 200 for m in msgs)
    checks['errorCap100'] = cap['pass']
    # pagehide: once per session
    c0, c1, c2 = r['hideCounts']
    # the 1st pagehide ends the session once; the 2nd (same session) adds no endSession and no game event (only the
    # facade flush, which ends nothing)
    second = {k: c2[2].get(k, 0) - c1[2].get(k, 0) for k in set(c1[2]) | set(c2[2])}
    checks['pagehideOnce'] = (c1[2].get('endSession', 0) - c0[2].get('endSession', 0) == 1
                              and all(v == 0 for k, v in second.items() if k != 'flush'))
    # ids GA-safe
    bad = [e[3] for e in log if e[2] == 'addDesignEvent' and not (len(str(e[3]).split(':')) <= 5 and all(
        re.match(r'^[A-Za-z0-9_.-]{1,64}$', s) for s in str(e[3]).split(':')) and (e[4] is None or isinstance(e[4], (int, float))))]
    checks['idsGaSafe'] = not bad
    return {'pass': all(checks.values()), 'checks': checks, 'play': play, 'ends': ends, 'endSecondsCounts': end_counts,
            'geo': geo_res, 'errors': {'addErrorEvent': errs, 'errorJs': js, 'state': r['jsErrors'], 'cap': cap},
            'badIds': bad, 'pagehideCounts': {'before': c0[2], 'afterFirst': c1[2], 'secondAdded': second}, 'timeline': r['timeline'], 'attemptStarts': r['attemptStarts'], 'ff': r['ff']}


def gaps_live_step(p):
    # TASK-316: live_check (gameanalytics backend) waits here until the SDK's init answered: a page unloaded before
    # that loses its queued events (they are kept in memory until the SDK is ready)
    if TELEMETRY_STEP_HOOK:
        TELEMETRY_STEP_HOOK(p, 'sessions load')


def gaps_sessions(page, errors):
    res = {'steps': []}
    with telemetry_page(page, errors) as p:
        ctx = p.context
        ctx.add_init_script(GAPS_SESSION_INIT)
        p.evaluate("k => localStorage.removeItem(k)", GAPS_SESSIONS_KEY)
        gaps_live_step(p)
        reload_page(p)  # the first load ran without the init script (records nothing): the next load has it
        res['steps'].append(['reload (first instrumented load)', p.evaluate("ANALYTICS.sessionId()")])
        gaps_live_step(p)
        reload_page(p)
        res['steps'].append(['reload', p.evaluate("ANALYTICS.sessionId()")])
        other = p.url.replace('index.html', 'README.md')
        p.evaluate("() => { window.__gapsMark = 1 }")  # survives only a real back/forward-cache restore
        gaps_live_step(p)
        p.goto(other)
        p.go_back()
        p.wait_for_function(BOOT_JS)
        frames(p, 3)
        res['realBfcacheRestore'] = p.evaluate("window.__gapsMark === 1")
        gaps_live_step(p)
        res['steps'].append(['navigate away + back (%s)' % ('bfcache restore' if res['realBfcacheRestore'] else 'fresh load: the browser did not keep the page'),
                             p.evaluate("ANALYTICS.sessionId()")])
        p.evaluate("() => { window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}));"
                   " window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true})) }")
        res['steps'].append(['synthetic bfcache hide + restore', p.evaluate("ANALYTICS.sessionId()")])
        p.evaluate(F30_PAGEHIDE_JS)
        res['steps'].append(['synthetic pagehide', p.evaluate("ANALYTICS.sessionId()")])
        p.evaluate(F30_PAGEHIDE_JS)
        res['steps'].append(['second synthetic pagehide (same session)', p.evaluate("ANALYTICS.sessionId()")])
        p.evaluate("() => window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))")
        res['steps'].append(['synthetic bfcache restore after the end', p.evaluate("ANALYTICS.sessionId()")])
        ga_close.close_page(p)
        res['steps'].append(['normal close (runBeforeUnload)', None])
        state = ctx.storage_state()
    rec = []
    for o in state.get('origins', []):
        for item in o.get('localStorage', []):
            if item['name'] == GAPS_SESSIONS_KEY:
                rec = json.loads(item['value'])
    per = {}
    for e in rec:
        if e['kind'] in ('startSession', 'endSession'):
            d = per.setdefault(e['sid'], {'startSession': 0, 'endSession': 0})
            d[e['kind']] += 1
    res['records'] = rec
    res['perSession'] = per
    res['persistedPageshows'] = len([e for e in rec if e['kind'] == 'pageshow' and e.get('persisted')])  # incl. synthetic
    res['navTypes'] = sorted({e['nav'] for e in rec if e['nav']})
    res['sessions'] = len(per)
    res['pass'] = bool(per) and len(per) >= 5 and all(d == {'startSession': 1, 'endSession': 1} for d in per.values()) \
        and None not in per
    return res


def sc_telemetry_gaps(page, info):
    errors = []
    t1 = time.time()
    r = gaps_part1(page, errors)
    injected = [e for e in errors if 'gaps injected' in e]
    other = [e for e in errors if 'gaps injected' not in e]
    cap_errors = []
    cap = gaps_cap(page, cap_errors)
    cap['pageErrors'] = len([e for e in cap_errors if 'gaps distinct error' in e])
    cap_other = [e for e in cap_errors if 'gaps distinct error' not in e]
    gaps = gaps_check(r, cap)
    gaps['injectedPageErrors'] = injected
    gaps['otherErrors'] = other + cap_other
    gaps['checks']['noOtherErrors'] = not gaps['otherErrors']
    gaps['pass'] = all(gaps['checks'].values())
    gaps['fullLog'] = r['log']
    gaps['seconds'] = round(time.time() - t1, 1)
    TELEMETRY_LOGS['telemetry_gaps'] = [[e[2]] + e[3:] for e in r['log']]
    s_errors = []
    sess = gaps_sessions(page, s_errors)
    sess['errors'] = s_errors
    sess['pass'] = sess['pass'] and not s_errors
    with open(os.path.join(OUT_DIR, 'gaps.json'), 'w') as f:
        json.dump(gaps, f, separators=(',', ':'))
    with open(os.path.join(OUT_DIR, 'session_end.json'), 'w') as f:
        json.dump(sess, f, separators=(',', ':'))
    info['telemetry'] = {'gapsPass': gaps['pass'], 'checks': gaps['checks'], 'sessionEndPass': sess['pass'],
                         'sessions': sess['perSession']}
    cov = write_coverage()  # TASK-314: + the error:js rows when levels + ui ran before in this run
    if cov is not None:
        info['telemetryCoverage'] = {'scope': cov['scope'], 'pass': cov['pass'], 'uncovered': cov['uncovered']}
    if not gaps['pass']:
        raise RuntimeError('telemetry gaps failed: %s (gaps.json)' % [k for k, v in gaps['checks'].items() if not v])
    if not sess['pass']:
        raise RuntimeError('session_end failed (session_end.json): %s' % sess['perSession'])
    if cov is not None and not cov['pass']:
        raise RuntimeError('telemetry coverage: uncovered %s (coverage.json)' % cov['uncovered'])


# TASK-313: screen time (js/telemetry.js screenUpdate). none backend, own context, page.clock installed and paused before
# navigation (F30Visitor steps it to t0); every action at an exact fake time T (ms since t0). Script: pause menu 4 s
# (resume), pause menu 0.5 s ('Levels'), route map 7 s visible (a level selected: preview card; the tab hidden 10 s in
# between, not counted), the map starts the selected level, play box + ball on the flag -> completion window 3 s,
# 'editor' -> editor 5 s, 'exit' -> play, pause menu 2 s, then pagehide while on it. Every screen:<name>:<ctx> value
# must equal its scripted duration (+-0.05 s), the session:screen_total:<k> values the sums (play = the rest of the
# visible time since the first tracked frame). Writes screens.json.
SCREENS_LOG_JS = """() => ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent' && /^(screen:|session:screen_total:)/.test(String(e.args[0])))
    .map(e => [e.args[0], e.args[1] ?? null])"""
SCREEN_TOL = 0.05


def sc_telemetry_screens(page, info):
    errors = []
    with telemetry_page(page, errors, init=F30_CLOCK_INIT, wait_boot=False) as p:
        v = F30Visitor(p)
        visits = []  # [name, ctx, start ms, end ms, hidden ms]

        def visit(name, start, end, hidden=0):
            visits.append({'name': name, 'ctx': 'L%d' % p.evaluate("levels[thisLevel].srcId") if name != 'map' else ctx_map,
                           'start': start, 'end': end, 'hiddenMs': hidden, 'scripted': round((end - start - hidden) / 1000, 2)})

        def screen():
            return p.evaluate("TELEMETRY.screenVisit() && TELEMETRY.screenVisit().name")
        v.at(500)
        if screen() != 'play':
            raise RuntimeError('screens: no play visit at 0.5 s (%r)' % screen())
        start_play = 16  # the first tracked frame (TELEMETRY.tick from the 2nd game-loop frame)
        v.at(1000, 'menu icon (pause opens)')
        v.click(*p.evaluate(MENU_ICON_JS))
        v.at(1100)
        if screen() != 'pause':
            raise RuntimeError('screens: pause menu not tracked')
        v.at(5000, 'resume')
        v.click(*p.evaluate(PAUSE_RESUME_JS))
        visit('pause', 1000, 5000)
        v.at(6000, 'menu icon')
        v.click(*p.evaluate(MENU_ICON_JS))
        v.at(6500, "'Levels' (map opens)")
        v.click(*p.evaluate(LEVELS_BUTTON_JS))
        visit('pause', 6000, 6500)
        ctx_map = 'L%d' % p.evaluate("levels[thisLevel].srcId")
        pt = p.evaluate(LEVEL_POINT_JS, 1)
        v.at(8000, 'map: select level 2 (preview card)')
        v.click(*pt)
        v.at(8100)
        card = p.evaluate("!!window.mapCard")
        if screen() != 'map' or not p.evaluate("drawMap"):
            raise RuntimeError('screens: map not tracked')
        v.at(9500, 'tab hidden')
        p.evaluate(F30_HIDE_ON_JS)
        v.at(14500)
        paused_mid = p.evaluate("TELEMETRY.screenVisit()")
        v.at(19500, 'tab visible')
        p.evaluate(F30_HIDE_OFF_JS)
        v.at(23500, 'map: start level 2')
        v.click(*pt)
        if p.evaluate("drawMap"):
            raise RuntimeError('screens: level 2 not started from the map')
        visit('map', 6500, 23500, 10000)
        v.at(24500, 'play box (run)')
        v.click(*p.evaluate(PLAY_ICON_JS))
        p.evaluate("() => { const L = curLevel(); ball.posX = L.flagX + (flag[2][0] + flag[3][0]) / 2; ball.posY = L.flagY + (flag[2][1] + flag[3][1]) / 2; ball.speedX = ball.speedY = 0 }")
        w = v.wait_for("levelCompletedWindow", 30000, step=16, label='win')
        v.at(w + 3000, "completion window 'editor'")
        v.click(*p.evaluate(WIN_EDITOR_JS))
        if not p.evaluate("editorMode"):
            raise RuntimeError('screens: editor not opened from the completion window')
        visit('win', w, w + 3000)
        v.at(w + 8000, "editor 'exit'")
        v.click(*p.evaluate(EDITOR_BTN_CENTRE_JS, 'exit'))
        if p.evaluate("editorMode"):
            raise RuntimeError('screens: editor did not exit')
        visit('editor', w + 3000, w + 8000)
        v.at(w + 10000, 'menu icon')
        v.click(*p.evaluate(MENU_ICON_JS))
        v.at(w + 12000, 'pagehide on the pause menu')
        p.evaluate(F30_PAGEHIDE_JS)
        visit('pause', w + 10000, w + 12000)
        end = w + 12000
        log = p.evaluate(SCREENS_LOG_JS)
        full = p.evaluate(FULL_LOG_JS)
    TELEMETRY_LOGS['telemetry_screens'] = full
    hidden_total = 10000
    sent = [e for e in log if e[0].startswith('screen:')]
    totals = {e[0].split(':')[2]: e[1] for e in log if e[0].startswith('session:screen_total:')}
    checks = {}
    rows = []
    for i, x in enumerate(visits):
        e = sent[i] if i < len(sent) else None
        want_id = 'screen:%s:%s' % (x['name'], x['ctx'])
        ok = e is not None and e[0] == want_id and isinstance(e[1], (int, float)) and abs(e[1] - x['scripted']) <= SCREEN_TOL
        rows.append(dict(x, id=want_id, event=e, diff=None if e is None or e[1] is None else round(e[1] - x['scripted'], 3), pass_=ok))
    checks['visits'] = len(sent) == len(visits) and all(r['pass_'] for r in rows)
    m = [r for r in rows if r['name'] == 'map'][0]
    checks['hiddenExcluded'] = bool(m['event'] and abs(m['event'][1] - 7.0) <= SCREEN_TOL and paused_mid and paused_mid['paused']
                                    and paused_mid['name'] == 'map')
    checks['previewCard'] = card
    sums = {k: round(sum(e[1] for e in sent if e[0].split(':')[1] == k), 2) for k in ('pause', 'map', 'win', 'editor')}
    visible = (end - start_play - hidden_total) / 1000
    scripted_play = round(visible - sum(x['scripted'] for x in visits), 2)
    tot_rows = {}
    for k in ('pause', 'map', 'win', 'editor', 'play'):
        want = sums[k] if k != 'play' else scripted_play
        tot_rows[k] = {'value': totals.get(k), 'expected': want,
                       'pass': isinstance(totals.get(k), (int, float)) and abs(totals[k] - want) <= SCREEN_TOL}
    checks['totals'] = list(totals) == ['pause', 'map', 'win', 'editor', 'play'] and all(t['pass'] for t in tot_rows.values())
    checks['totalsEqualSums'] = all(abs(totals.get(k, -1) - sums[k]) <= 0.011 for k in sums)
    bad = [e[0] for e in full if e[0] == 'addDesignEvent' and not (len(str(e[1]).split(':')) <= 5 and all(
        re.match(r'^[A-Za-z0-9_.-]{1,64}$', s) for s in str(e[1]).split(':')) and (e[2] is None or isinstance(e[2], (int, float))))]
    checks['idsGaSafe'] = not bad
    checks['noPageErrors'] = not errors
    res = {'pass': all(checks.values()), 'checks': checks, 'visits': rows, 'totals': tot_rows, 'sumsOfVisits': sums,
           'visibleSeconds': visible, 'hiddenMs': hidden_total, 'tolerance': SCREEN_TOL, 'mapPausedWhileHidden': paused_mid,
           'log': log, 'timeline': v.timeline, 'errors': errors, 'badIds': bad,
           'clock': 'page.clock.install() + pause before navigation, run_for steps (F30Visitor)'}
    with open(os.path.join(OUT_DIR, 'screens.json'), 'w') as f:
        json.dump(res, f, separators=(',', ':'))
    info['telemetry'] = {'screensPass': res['pass'], 'checks': checks}
    cov = write_coverage()  # TASK-314: the screen rows against the telemetry_screens log too
    if cov is not None:
        info['telemetryCoverage'] = {'scope': cov['scope'], 'pass': cov['pass'], 'uncovered': cov['uncovered']}
    if not res['pass']:
        raise RuntimeError('telemetry screens failed: %s (screens.json)' % [k for k, v in checks.items() if not v])
    if cov is not None and not cov['pass']:
        raise RuntimeError('telemetry coverage: uncovered %s (coverage.json)' % cov['uncovered'])


# TASK-338: portrait phones get the rotate prompt (index.html updateOrientation, port of grapnelninja's #rotate-prompt).
# Phone context (has_touch + is_mobile, none telemetry backend as telemetry_ui): boots in portrait 390x844 (prompt, canvas
# hidden + inert, the level on screen paused, taps at the resume button and on the field do nothing), landscape 844x390
# (prompt hidden, pause menu shown; resume, a tap-tap line starts the run), portrait again during the run (pause menu
# again), landscape, route map, portrait (ctx map, no pause menu). Every show sends exactly one ui:rotate_prompt:<rctx>.
# A desktop context 800x1200 (no touch) gets no prompt and places a line with the mouse.
# Writes portrait.json, portrait.png, landscape.png, desktop_tall.json, desktop_tall.png, telemetry.json.
ROTATE_TEXT = 'Rotate your phone to landscape to play. Your game is paused.'
ROTATE_STATE_JS = """() => { const el = document.getElementById('rotate-prompt'), cs = getComputedStyle(el),
    cc = getComputedStyle(canvas), r = el.getBoundingClientRect();
    return {inner: [innerWidth, innerHeight], touchFirst: isTouchFirstDevice(), rotated: isViewRotated(),
        touchPhoneClass: document.documentElement.classList.contains('touch-phone'),
        coarse: matchMedia('(pointer: coarse)').matches, shown: rotatePromptShown,
        promptDisplay: cs.display, promptVisible: cs.display != 'none' && cs.visibility == 'visible' && r.width > 0 && r.height > 0,
        promptRect: [r.x, r.y, r.width, r.height], promptText: el.textContent, promptBg: cs.backgroundColor,
        canvasVisibility: cc.visibility, canvasInert: !!canvas.inert,
        drawMenu, drawMap, physics, levelStarted, line: !!line, linesK,
        playerLines: lines.filter(l => l.type == 'player').length, srcId: levels[thisLevel].srcId} }"""
ROTATE_LOG_JS = "() => ANALYTICS.debugLog.filter(e => e.fn == 'addDesignEvent' && /^ui:/.test(String(e.args[0]))).map(e => e.args[0])"


def sc_portrait_prompt(page, info):
    errors = []
    out = {'steps': []}
    portrait, landscape = {'width': 390, 'height': 844}, {'width': 844, 'height': 390}

    def snap(p, name):
        frames(p, 3)
        st = p.evaluate(ROTATE_STATE_JS)
        st['step'] = name
        st['rotateEvents'] = [e for e in p.evaluate(ROTATE_LOG_JS) if e.startswith('ui:rotate_prompt')]
        out['steps'].append(st)
        return st

    def tap(p, x, y):
        p.touchscreen.tap(*to_client(p, x, y))
        frames(p, 2)

    checks = {}
    with telemetry_page(page, errors, viewport=portrait, has_touch=True, is_mobile=True) as p:
        boot = snap(p, 'boot portrait 390x844')
        checks['bootPrompt'] = (boot['promptVisible'] and boot['promptText'] == ROTATE_TEXT and boot['canvasVisibility'] == 'hidden'
                                and boot['canvasInert'] and boot['drawMenu'] and boot['touchFirst'])
        # taps while portrait: the resume button (would close the menu) and a field point (would start a line)
        tap(p, *p.evaluate(PAUSE_RESUME_JS))
        tap(p, *LINE_X[0])
        t = snap(p, 'portrait taps (resume button, field)')
        checks['portraitTapsIgnored'] = t['drawMenu'] and not t['line'] and t['linesK'] == 0 and t['playerLines'] == 0
        p.set_viewport_size(landscape)
        ls = snap(p, 'landscape 844x390')
        checks['landscapeMenu'] = (not ls['promptVisible'] and ls['canvasVisibility'] == 'visible' and not ls['canvasInert']
                                   and ls['drawMenu'] and not ls['rotated'])
        p.screenshot(path=os.path.join(OUT_DIR, 'landscape.png'))
        tap(p, *p.evaluate(PAUSE_RESUME_JS))
        tap(p, *LINE_X[0])
        tap(p, *LINE_X[1])
        run = snap(p, 'landscape: resume + tap-tap line (run started)')
        checks['landscapePlays'] = not run['drawMenu'] and run['playerLines'] == 1 and run['levelStarted'] and run['physics']
        p.set_viewport_size(portrait)
        pr = snap(p, 'portrait during the run')
        checks['runPaused'] = (pr['promptVisible'] and pr['promptText'] == ROTATE_TEXT and pr['canvasVisibility'] == 'hidden'
                               and pr['canvasInert'] and pr['drawMenu'] and not pr['physics'] and pr['levelStarted'])
        p.screenshot(path=os.path.join(OUT_DIR, 'portrait.png'))
        tap(p, *p.evaluate(PAUSE_RESUME_JS))
        t2 = snap(p, 'portrait tap on resume during the run')
        checks['portraitTapIgnored2'] = t2['drawMenu'] and not t2['physics']
        p.set_viewport_size(landscape)
        snap(p, 'landscape again')
        click(p, *p.evaluate(LEVELS_BUTTON_JS))  # the pause menu is still open: 'Levels' -> route map
        p.set_viewport_size(portrait)
        mp = snap(p, 'portrait on the route map')
        checks['mapPrompt'] = mp['promptVisible'] and mp['drawMap'] and not mp['drawMenu']
        p.set_viewport_size(landscape)
        snap(p, 'landscape on the route map')
        log = p.evaluate(FULL_LOG_JS)
        build = p.evaluate("ANALYTICS_BACKEND.backendId") , p.evaluate("typeof BUILD_CONFIG === 'object' ? BUILD_CONFIG.build : null")
        analytics_build = p.evaluate("analyticsBuild()")
    TELEMETRY_LOGS['portrait_prompt'] = log
    shows = sum(1 for a, b in zip(out['steps'], out['steps'][1:]) if b['shown'] and not a['shown']) + bool(out['steps'][0]['shown'])
    rot = [e for e in log if e[0] == 'addDesignEvent' and str(e[1]).startswith('ui:rotate_prompt')]
    tel = {'backend': build[0], 'build': analytics_build, 'testBuild': analytics_build.startswith('test-'),
           'promptShows': shows, 'rotatePromptEvents': rot, 'count': len(rot),
           'expected': ['ui:rotate_prompt:L1', 'ui:rotate_prompt:L1', 'ui:rotate_prompt:map'],
           'menuOpenEvents': [e[1] for e in log if e[0] == 'addDesignEvent' and str(e[1]).startswith('ui:menu_open')],
           'idsGaValid': all(ga_design_id_ok(e[1]) for e in rot)}
    tel['pass'] = bool(tel['count'] == shows == 3 and [e[1] for e in rot] == tel['expected'] and tel['testBuild']
                       and tel['idsGaValid'] and not tel['menuOpenEvents'])
    out['checks'] = checks
    out['errors'] = errors
    out['pass'] = bool(all(checks.values()) and not errors)

    # desktop window taller than wide: no prompt, plays
    derr = []
    ctx = page.context.browser.new_context(viewport={'width': 800, 'height': 1200})
    try:
        d = ctx.new_page()
        d.on('console', lambda m: derr.append(m.text) if m.type == 'error' else None)
        d.on('pageerror', lambda e: derr.append(str(e)))
        d.goto(URL)
        d.wait_for_function(BOOT_JS)
        before = d.evaluate(ROTATE_STATE_JS)
        st = draw_seg(d, LINE_X)
        frames(d, 3)
        after = d.evaluate(ROTATE_STATE_JS)
        d.screenshot(path=os.path.join(OUT_DIR, 'desktop_tall.png'))
    finally:
        ga_close.close_context(ctx)
    desk = {'viewport': [800, 1200], 'before': before, 'after': after, 'placed': st['player'], 'errors': derr}
    desk['pass'] = bool(not before['promptVisible'] and before['promptDisplay'] == 'none' and not before['touchFirst']
                        and before['canvasVisibility'] == 'visible' and not before['canvasInert'] and not before['drawMenu']
                        and after['playerLines'] == 1 and not after['promptVisible'] and not derr)
    for name, data in (('portrait.json', out), ('telemetry.json', tel), ('desktop_tall.json', desk)):
        with open(os.path.join(OUT_DIR, name), 'w') as f:
            json.dump(data, f, separators=(',', ':'))
    info['portrait'] = {'pass': out['pass'], 'checks': checks, 'telemetry': tel['pass'], 'desktopTall': desk['pass']}
    if not (out['pass'] and tel['pass'] and desk['pass']):
        raise RuntimeError('portrait_prompt failed: %s' % json.dumps(info['portrait']))


# TASK-339: viewport coverage after TASK-335..338 (full-window canvas, margins painted, centred menu block, rotate prompt).
# One fresh page per window size (desktop context, dpr 1): game screen (level 1 on boot), pause menu, route map
# ('Levels'), each screenshotted to <out>/viewports/<WxH>_<screen>.png. Checks per viewport:
#   canvas: canvas CSS rect = [0, 0, innerWidth, innerHeight], backing = window, no page scroll, no rotate prompt;
#   margins (TASK-343: game + pause strips show the red sketch hatch, hatch_strips >= 200 reddish px each; the grid check
#     below and 0 reddish margin px run on the map shot, which has no hatch);
#   margins (TASK-336): every margin strip outside the field (VIEW ox/oy) of the map screenshot shows the engineering
#     grid (detrended column/row profile peaks): major lines at the 40.5/30.5 + 80n logical phase (>= 2 when the strip holds 2, else >= 1), >= 2 minor
#     (16n) lines, stddev > 0 (not a flat colour); a viewport with no margins (exact 16:10) has nothing to check;
#   menu (TASK-337): layout_check(menuLayout('pause')) in logical px, and on screen (logicalToClient) the tab top ..
#     panel bottom block has |gapTop - gapBottom| <= k + 0.5 (1 logical px) and its x centre within 1 px of innerWidth / 2.
# Writes <out>/viewports/viewports.json (per viewport pass/fail of the three checks).
VIEWPORT_SIZES = [(1920, 1080), (2560, 1080), (1366, 768), (1280, 1024), (1024, 768), (844, 390)]
VIEWPORT_CANVAS_JS = """() => { const r = canvas.getBoundingClientRect(), pr = document.getElementById('rotate-prompt');
    return {inner: [innerWidth, innerHeight], rect: [r.left, r.top, r.width, r.height], backing: [canvas.width, canvas.height],
        scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight], dpr: devicePixelRatio,
        view: {k: VIEW.k, ox: VIEW.ox, oy: VIEW.oy}, rotatePrompt: getComputedStyle(pr).display != 'none',
        canvasVisibility: getComputedStyle(canvas).visibility, drawMenu, drawMap} }"""
VIEWPORT_MENU_JS = """() => { const L = menuLayout('pause'), P = L.panel, t = logicalToClient(P[0], L.tab[1]),
    b = logicalToClient(P[0] + P[2], P[1] + P[3]);
    return {layout: L, clientTop: t[1], clientBottom: b[1], clientLeft: t[0], clientRight: b[0], inner: [innerWidth, innerHeight]} }"""


def margin_strips(png, view):
    """TASK-336 margin check on one screenshot (dpr 1: backing px = screenshot px)."""
    import numpy as np
    from PIL import Image
    k, ox, oy = view['k'], view['ox'], view['oy']
    a = np.asarray(Image.open(png).convert('L'), dtype=float)
    fw, fh = round(1280 * k), round(800 * k)
    strips = []
    if ox > 0:
        strips += [('left', a[:, :ox], 0), ('right', a[:, ox + fw:], ox + fw)]
    if oy > 0:
        strips += [('top', a[:oy, :], 0), ('bottom', a[oy + fh:, :], oy + fh)]
    res = {}
    for name, s, off in strips:
        vertical = name in ('left', 'right')
        prof = s.mean(axis=0) if vertical else s.mean(axis=1)
        # detrended (running median of 7) so the vignette / pause eclipse slope does not hide lines; a peak stands
        # > max(0.5, 4 * MAD) above it (dimmed minor lines under the pause eclipse are ~+0.8 grey levels, grain ~0.1)
        pad = np.pad(prof, 3, mode='edge')
        res_ = prof - np.array([np.median(pad[i:i + 7]) for i in range(len(prof))])
        thr = max(0.5, 4 * float(np.median(np.abs(res_))))
        peaks = [i for i in range(1, len(prof) - 1) if prof[i] >= prof[i - 1] and prof[i] > prof[i + 1] and res_[i] > thr]
        base, o = (40.5, ox) if vertical else (30.5, oy)
        majors = [m for m in (round(o + (base + 80 * n) * k) - off for n in range(-60, 60)) if 0 <= m < len(prof)]
        hit = sorted({m for m in majors for p in peaks if abs(p - m) <= 2})
        minors = [m for m in (round(o + (base + 16 * n) * k) - off for n in range(-300, 300)) if 0 <= m < len(prof)]
        mhit = sorted({m for m in minors for p in peaks if abs(p - m) <= 1})
        std = float(s.std())
        good = len(hit) >= max(1, min(2, len(majors))) and len(mhit) >= 2 and std > 0
        res[name] = {'px': list(s.shape), 'stddev': round(std, 2), 'peakThreshold': round(thr, 2), 'expectedMajors': len(majors),
                     'majorPeaks': len(hit), 'expectedMinors': len(minors), 'minorPeaks': len(mhit), 'pass': bool(good)}
    return {'strips': res, 'pass': all(r['pass'] for r in res.values())}


HATCH_RED = 'R > 150, G < 110, 60 <= B <= 140'


def hatch_strips(png, view, dimmed=False):
    """TASK-343 margin hatch check on one screenshot (dpr 1): per margin strip the count of reddish (#ff2d55 hatch /
    pencil edge) pixels. Play screen: R > 150, G < 110, 60 <= B <= 140 (HATCH_RED). Under the pause eclipse (dimmed)
    the strokes are darker, so there: R > G + 40 and R > B + 15 (reddish hue; the navy background is B > R)."""
    import numpy as np
    from PIL import Image
    k, ox, oy = view['k'], view['ox'], view['oy']
    a = np.asarray(Image.open(png).convert('RGB'), dtype=int)
    fw, fh = round(1280 * k), round(800 * k)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    if dimmed:
        red = (r > g + 40) & (r > b + 15)
    else:
        red = (r > 150) & (g < 110) & (b >= 60) & (b <= 140)
    strips = []
    if ox > 0:
        strips += [('left', red[:, :ox]), ('right', red[:, ox + fw:])]
    if oy > 0:
        strips += [('top', red[:oy, :]), ('bottom', red[oy + fh:, :])]
    res = {name: {'px': list(m.shape), 'redPixels': int(m.sum())} for name, m in strips}
    return {'strips': res, 'redPixels': int(sum(v['redPixels'] for v in res.values())), 'dimmed': dimmed}


def sc_viewports(page, info):
    vdir = os.path.join(OUT_DIR, 'viewports')
    os.makedirs(vdir, exist_ok=True)
    out = {}
    for w, h in VIEWPORT_SIZES:
        tag = '%dx%d' % (w, h)
        errs = []
        r = {'viewport': [w, h]}
        p = page.context.browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=1)
        p.on('console', lambda m, e=errs: e.append(m.text) if m.type == 'error' else None)
        p.on('pageerror', lambda x, e=errs: e.append(str(x)))
        try:
            p.goto(URL)
            p.wait_for_function(BOOT_JS)
            frames(p, 3)
            shots = {}
            cv = p.evaluate(VIEWPORT_CANVAS_JS)
            shots['game'] = (os.path.join(vdir, tag + '_game.png'), cv['view'])
            p.screenshot(path=shots['game'][0])
            open_menu(p)
            frames(p, 3)
            if not p.evaluate("drawMenu"):
                raise RuntimeError('pause menu did not open at ' + tag)
            shots['pause'] = (os.path.join(vdir, tag + '_pause.png'), p.evaluate(VIEWPORT_CANVAS_JS)['view'])
            p.screenshot(path=shots['pause'][0])
            m = p.evaluate(VIEWPORT_MENU_JS)
            click(p, *p.evaluate(LEVELS_BUTTON_JS))
            frames(p, 4)
            cvm = p.evaluate(VIEWPORT_CANVAS_JS)
            if not cvm['drawMap']:
                raise RuntimeError('route map did not open at ' + tag)
            shots['map'] = (os.path.join(vdir, tag + '_map.png'), cvm['view'])
            p.screenshot(path=shots['map'][0])
            canvas_ok = all(c['inner'] == [w, h] and c['rect'] == [0, 0, w, h] and c['backing'] == [w, h]
                            and c['scroll'] == [w, h] and not c['rotatePrompt'] and c['canvasVisibility'] == 'visible'
                            for c in (cv, cvm))
            r['canvas'] = {'game': cv, 'map': cvm, 'pass': bool(canvas_ok)}
            # TASK-343: the grid check runs on the route map (no hatch there); game / pause margins show the red
            # sketch hatch (>= 200 reddish px in every strip), the map margins none
            mg = {'map': margin_strips(*shots['map'])}
            for s in ('game', 'pause'):
                hs = hatch_strips(*shots[s], dimmed=(s == 'pause'))
                hs['pass'] = all(v['redPixels'] >= 200 for v in hs['strips'].values())
                mg[s] = hs
            hm = hatch_strips(*shots['map'])
            hm['pass'] = hm['redPixels'] == 0
            mg['map']['hatch'] = hm
            mg['map']['pass'] = bool(mg['map']['pass'] and hm['pass'])
            r['margins'] = {'screens': mg, 'hasMargins': bool(cv['view']['ox'] > 0 or cv['view']['oy'] > 0),
                            'pass': all(x['pass'] for x in mg.values())}
            lc = layout_check(m['layout'], MENU_IDS['pause'], MENU_LABELS['pause'])
            gt, gb = m['clientTop'], h - m['clientBottom']
            cx = (m['clientLeft'] + m['clientRight']) / 2
            # the logical gaps may differ by 1 px (31/30, integer layout), i.e. k client px; + 0.5 for VIEW rounding
            k = cv['view']['k']
            client_ok = abs(gt - gb) <= k + 0.5 and abs(cx - w / 2) <= 1
            r['menu'] = {'logical': lc, 'client': {'gapTop': gt, 'gapBottom': gb, 'gapTolerance': k + 0.5, 'centreX': cx, 'windowCentreX': w / 2,
                                                   'pass': bool(client_ok)},
                         'pass': bool(lc['pass'] and client_ok)}
        except Exception as e:
            errs.append('exception: %s: %s' % (type(e).__name__, str(e).splitlines()[0] if str(e) else ''))
        finally:
            ga_close.close_page(p)
        r['consoleErrors'] = errs
        r['pass'] = bool(not errs and all(r.get(c, {}).get('pass') for c in ('canvas', 'margins', 'menu')))
        out[tag] = r
    out['pass'] = all(v['pass'] for k, v in out.items() if k != 'pass')
    with open(os.path.join(vdir, 'viewports.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    info['viewports'] = {k: ({c: v.get(c, {}).get('pass') for c in ('canvas', 'margins', 'menu')} if k != 'pass' else v)
                         for k, v in out.items()}
    if not out['pass']:
        raise RuntimeError('viewports failed: %s' % json.dumps(info['viewports']))


# TASK-344: no player line point outside the field. Real mouse clicks / touch taps at 1920x1080 (field at x 96..1824):
# (a) a press in the left margin starts nothing (no Line, linesK 0, no point1 / reject_limit telemetry);
# (b) a line from logical (1200,400) finished by a press at screen (1900,300) (right margin) ends at x == GAME_W,
#     the preview end / bounce request while the pointer is in the margin are clamped too;
# (c) a line finished inside the field keeps the clicked coords. Each case on a fresh page (mouse, then hasTouch).
MARGIN_VIEWPORT = {'width': 1920, 'height': 1080}
MARGIN_SPY_JS = """() => { window.__ml = {f60: [], f60Pt: [], reject: 0, req: []}
    const T = TELEMETRY, f = T.f60, fp = T.f60Pt, rj = T.lineRejectLimit, rq = bounce.request
    T.f60 = function(k) { __ml.f60.push(k); return f.apply(this, arguments) }
    T.f60Pt = function(k) { __ml.f60Pt.push(k); return fp.apply(this, arguments) }
    T.lineRejectLimit = function() { __ml.reject++; return rj.apply(this, arguments) }
    bounce.request = function(c) { __ml.req.push([c[0], c[1]]); return rq.apply(this, arguments) }
    return ANALYTICS.debugLog.length }"""
MARGIN_STATE_JS = """(n0) => ({linesK, line: line ? [line.posX, line.posY, line.posX2, line.posY2] : null,
    nLines: lines.length, playerLines: lines.filter(l => l.type == 'player').map(l => [l.posX, l.posY, l.posX2, l.posY2]),
    lineK: curLevel().lineK, thisLevel, drawMenu, spy: JSON.parse(JSON.stringify(__ml)),
    bounceJobX2: bounce.job && !bounce.job.idle ? [bounce.job.x2, bounce.job.y2] : null,
    events: ANALYTICS.debugLog.slice(n0).filter(e => e.fn == 'addDesignEvent').map(e => String(e.args[0]))})"""


def sc_margin_lines(page, info):
    errors = []
    out = {'viewport': [MARGIN_VIEWPORT['width'], MARGIN_VIEWPORT['height']]}
    left, right, inner = (40, 540), (1900, 300), (1000, 600)
    bad_ev = re.compile(r'point1|reject_limit')

    def ctx(mode):
        return telemetry_page(page, errors, viewport=MARGIN_VIEWPORT, **({'has_touch': True} if mode == 'touch' else {}))

    def press(p, mode, cx, cy):
        if mode == 'mouse':
            p.mouse.click(cx, cy)
        else:
            p.touchscreen.tap(cx, cy)
        frames(p, 3)

    def start_line(p, mode):
        press(p, mode, *to_client(p, 1200, 400))
        return p.evaluate(MARGIN_STATE_JS, 0)

    for mode in ('mouse', 'touch'):
        r = {}
        # (a) a press in the left margin
        with ctx(mode) as p:
            view = p.evaluate("[VIEW.ox, VIEW.oy, VIEW.k]")
            n0 = p.evaluate(MARGIN_SPY_JS)
            before = p.evaluate(MARGIN_STATE_JS, n0)
            press(p, mode, *left)
            after = p.evaluate(MARGIN_STATE_JS, n0)
            logical = p.evaluate("([x, y]) => clientToLogical(x, y)", list(left))
            bad = [e for e in after['events'] if bad_ev.search(e)]
            r['a'] = {'screen': list(left), 'logical': logical, 'view': view, 'before': before, 'after': after,
                      'eventsQueued': after['events'], 'badEvents': bad,
                      'pass': bool(logical[0] < 0 and after['linesK'] == 0 and after['line'] is None and not after['playerLines']
                                   and after['nLines'] == before['nLines'] and 'point1' not in after['spy']['f60'] and not after['spy']['f60Pt']
                                   and after['spy']['reject'] == 0 and not bad)}
        # (b) a line finished in the right margin
        with ctx(mode) as p:
            p.evaluate(MARGIN_SPY_JS)
            st = start_line(p, mode)
            if mode == 'mouse':
                p.mouse.move(*right)
                frames(p, 3)
                prev = p.evaluate(MARGIN_STATE_JS, 0)
                p.mouse.click(*right)
            else:
                # one finger pressed in the margin and moved there (touchmove previews), lifted -> finishes the line
                cdp = p.context.new_cdp_session(p)
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': right[0], 'y': right[1]}]})
                frames(p, 2)
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': right[0] + 15, 'y': right[1]}]})
                frames(p, 3)
                prev = p.evaluate(MARGIN_STATE_JS, 0)
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
            frames(p, 3)
            fin = p.evaluate(MARGIN_STATE_JS, 0)
            pl = fin['playerLines'][-1] if fin['playerLines'] else None
            reqs = prev['spy']['req']
            r['b'] = {'started': st['line'], 'previewWhileInMargin': prev['line'], 'bounceRequests': reqs[-3:],
                      'bounceJobEnd': prev['bounceJobX2'], 'finished': pl, 'state': {k: fin[k] for k in ('linesK', 'nLines', 'line')},
                      'pass': bool(st['line'] and abs(st['line'][0] - 1200) < 1 and abs(st['line'][1] - 400) < 1
                                   and prev['line'] and prev['line'][2] == 1280 and 0 <= prev['line'][3] <= 800
                                   and reqs and all(0 <= q[0] <= 1280 and 0 <= q[1] <= 800 for q in reqs) and reqs[-1][0] == 1280
                                   and (prev['bounceJobX2'] is None or prev['bounceJobX2'][0] == 1280)
                                   and pl and pl[2] == 1280 and 0 <= pl[3] <= 800 and fin['linesK'] == 1)}
        # (c) a line finished inside the field: the clicked coords
        with ctx(mode) as p:
            p.evaluate(MARGIN_SPY_JS)
            st = start_line(p, mode)
            c = to_client(p, *inner)
            want = p.evaluate("([x, y]) => clientToLogical(x, y)", c)
            press(p, mode, *c)
            fin = p.evaluate(MARGIN_STATE_JS, 0)
            pl = fin['playerLines'][-1] if fin['playerLines'] else None
            r['c'] = {'clickedLogical': want, 'started': st['line'], 'finished': pl,
                      'pass': bool(pl and abs(pl[0] - st['line'][0]) < 1e-9 and abs(pl[2] - want[0]) < 1e-9 and abs(pl[3] - want[1]) < 1e-9)}
        r['pass'] = all(r[k]['pass'] for k in 'abc')
        out[mode] = r
    out['consoleErrors'] = errors
    out['pass'] = bool(not errors and out['mouse']['pass'] and out['touch']['pass'])
    with open(os.path.join(OUT_DIR, 'margin_lines.json'), 'w') as f:
        json.dump(out, f, indent=1)
    info['margin_lines'] = {m: {k: out[m][k]['pass'] for k in 'abc'} for m in ('mouse', 'touch')}
    if not out['pass']:
        raise RuntimeError('margin_lines failed: %s' % json.dumps(info['margin_lines']))



# TASK-346: finger-sized touch targets. Phone context 844x390 (has_touch, is_mobile, DPR 3; VIEW.k / devicePixelRatio =
# 0.4875 CSS px per logical px), real touches through CDP Input.dispatchTouchEvent at client coords from the page's
# logicalToClient; the same probes with the mouse at 1280x800 (DPR 1) keep today's logical radii (END_HIT 12, SEL_HIT 8).
# Level srcId 26 (lineK 4). Base line (600,300)-(800,300) drawn by a touch / mouse drag. Between probes the base line,
# selection, line in progress and linesK are put back (page state, not input).
TT_PHONE = {'viewport': {'width': 844, 'height': 390}, 'has_touch': True, 'is_mobile': True, 'device_scale_factor': 3}
TT_DESKTOP = {'viewport': {'width': 1280, 'height': 800}}
TT_LINE = (600, 300, 800, 300)
TT_STATE_JS = """(n0) => ({linesK, lineK: curLevel().lineK, playerSel, line: line ? [line.posX, line.posY, line.posX2, line.posY2] : null,
    levelStarted, physics, playerLines: lines.map((l, i) => [i, l.type, l.posX, l.posY, l.posX2, l.posY2]).filter(l => l[1] == 'player'),
    reject: __ml.reject, events: ANALYTICS.debugLog.slice(n0).filter(e => e.fn == 'addDesignEvent').map(e => String(e.args[0]))})"""
TT_RESET_JS = """([li, k]) => { const l = lines[li]; l.posX = 600; l.posY = 300; l.posX2 = 800; l.posY2 = 300
    playerSel = null; line = false; linesK = k; endDrag = null; dragHint = null; bounce.cancel(); bounce.positions = [] }"""


def tt_client(p, x, y):
    return p.evaluate("([x, y]) => logicalToClient(x, y)", [x, y])


class TTInput:
    """press / move / release at client coords with one finger (CDP touch) or the left mouse button."""
    def __init__(self, p, mode):
        self.p, self.mode = p, mode
        self.cdp = p.context.new_cdp_session(p) if mode == 'touch' else None

    def down(self, cx, cy):
        if self.cdp:
            self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': cx, 'y': cy}]})
        else:
            self.p.mouse.move(cx, cy)
            self.p.mouse.down()
        frames(self.p, 2)

    def move(self, cx, cy):
        if self.cdp:
            self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': cx, 'y': cy}]})
        else:
            self.p.mouse.move(cx, cy)
        frames(self.p, 1)

    def up(self, cx, cy):
        if self.cdp:
            self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        else:
            self.p.mouse.move(cx, cy)
            self.p.mouse.up()
        frames(self.p, 3)

    def drag(self, a, b, steps=6):
        self.down(*a)
        for i in range(1, steps + 1):
            self.move(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
        self.up(*b)

    def tap(self, cx, cy):
        self.down(cx, cy)
        self.up(cx, cy)


def tt_draw(p, inp, x1, y1, x2, y2):
    a, b = tt_client(p, x1, y1), tt_client(p, x2, y2)
    if inp.mode == 'touch':
        inp.drag(a, b)  # touchstart starts the line, touchend finishes it
    else:
        inp.tap(*a)
        inp.tap(*b)


def sc_touch_targets(page, info):
    errors = []
    out = {'lineLogical': list(TT_LINE)}
    for mode in ('touch', 'mouse'):
        r = {}
        with telemetry_page(page, errors, **(TT_PHONE if mode == 'touch' else TT_DESKTOP)) as p:
            pick_level(p, p.evaluate("levelBySrc(26)"))
            n0 = p.evaluate(MARGIN_SPY_JS)
            view = p.evaluate("({k: VIEW.k, b: VIEW.b, dpr: devicePixelRatio, inner: [innerWidth, innerHeight]})")
            css = view['k'] / view['b']  # CSS px per logical px
            r['view'] = dict(view, cssPerLogical=css, radiiLogical=p.evaluate(
                "k => ({end: hitRadius(END_HIT, TOUCH_END_CSS, k), line: hitRadius(SEL_HIT, TOUCH_SEL_CSS, k),"
                " bin: hitRadius(BIN_R, TOUCH_BIN_CSS, k), tapSlop: k == 'touch' ? tapSlop() : TAP_SLOP})", mode))
            r['level'] = p.evaluate("({srcId: curLevel().srcId, lineK: curLevel().lineK})")
            inp = TTInput(p, mode)
            tt_draw(p, inp, *TT_LINE)
            st = p.evaluate(TT_STATE_JS, n0)
            base = [l for l in st['playerLines'] if all(abs(l[2 + j] - TT_LINE[j]) < 1e-6 for j in range(4))]
            r['baseLine'] = {'state': st, 'pass': bool(len(base) == 1 and st['linesK'] == 1 and st['line'] is None)}
            if not base:
                raise RuntimeError('touch_targets: base line not drawn (%s): %s' % (mode, json.dumps(st)))
            li = base[0][0]

            def reset(k=1):
                p.evaluate(TT_RESET_JS, [li, k])
                frames(p, 2)
                return p.evaluate(TT_STATE_JS, n0)

            def today(d_css, radius_logical):  # mouse: today's logical radius decides
                return d_css / css <= radius_logical + 1e-9

            # (a) drags from 0 / 8 / 15 / 24 CSS px beyond the end (800,300), 100 logical px down
            r['a'] = []
            for d in (0, 8, 15, 24):
                before = reset()
                ex, ey = tt_client(p, 800, 300)
                start = (ex + d, ey)
                end = (start[0], start[1] + 100 * css)
                inp.drag(start, end)
                after = p.evaluate(TT_STATE_JS, n0)
                ln = [l for l in after['playerLines'] if l[0] == li][0]
                moved = abs(ln[5] - 400) < 1.5 and abs(ln[4] - 800) < 1.5 and abs(ln[2] - 600) < 1e-6 and abs(ln[3] - 300) < 1e-6
                same_k = after['linesK'] == before['linesK'] and after['line'] is None
                want = True if mode == 'touch' else today(d, 12)
                row = {'offsetCss': d, 'offsetLogical': d / css, 'line': ln[2:], 'linesKBefore': before['linesK'],
                       'linesKAfter': after['linesK'], 'lineInProgress': after['line'], 'endMoved': bool(moved),
                       'expectedEndMoved': want, 'rejectLimit': after['reject'] - before['reject']}
                row['pass'] = bool(moved == want and (same_k if want else True))
                r['a'].append(row)
            # (b) taps 0 / 5 / 10 / 20 CSS px below the line middle (700,300)
            r['b'] = []
            for d in (0, 5, 10, 20):
                before = reset()
                mx, my = tt_client(p, 700, 300)
                inp.tap(mx, my + d)
                after = p.evaluate(TT_STATE_JS, n0)
                sel = after['playerSel'] == li
                want = True if mode == 'touch' else today(d, 8)
                row = {'offsetCss': d, 'offsetLogical': d / css, 'playerSel': after['playerSel'], 'lineIndex': li,
                       'linesKBefore': before['linesK'], 'linesKAfter': after['linesK'], 'lineInProgress': after['line'],
                       'selected': sel, 'expectedSelected': want, 'rejectLimit': after['reject'] - before['reject']}
                row['pass'] = bool(sel == want and (after['linesK'] == before['linesK'] and after['line'] is None if want
                                                    else after['line'] is not None))
                r['b'].append(row)
            # (c) control: a tap 60 CSS px below the middle (away from every player line) starts a line
            before = reset()
            mx, my = tt_client(p, 700, 300)
            inp.tap(mx, my + 60)
            after = p.evaluate(TT_STATE_JS, n0)
            r['c'] = {'offsetCss': 60, 'offsetLogical': 60 / css, 'linesKBefore': before['linesK'], 'linesKAfter': after['linesK'],
                      'lineInProgress': after['line'], 'playerSel': after['playerSel'],
                      'pass': bool(after['line'] is not None and after['linesK'] == before['linesK'] + 1 and after['playerSel'] is None)}
            if mode == 'touch':
                # (e) enlarged bin vs the selected line: a tap 5 / 10 CSS px above the selected line keeps it (the
                # bin only counts on its own side); a tap 20 CSS px from the bin centre deletes the line
                r['e'] = []
                for d in (5, 10):
                    reset()
                    p.evaluate("li => { playerSel = li }", li)
                    mx, my = tt_client(p, 700, 300)
                    inp.tap(mx, my - d)
                    st = p.evaluate(TT_STATE_JS, n0)
                    r['e'].append({'tapAboveCss': d, 'playerSel': st['playerSel'], 'nPlayerLines': len(st['playerLines']),
                                   'pass': bool(st['playerSel'] == li and len(st['playerLines']) == 1)})
                reset()
                p.evaluate("li => { playerSel = li }", li)
                bc = p.evaluate("li => binCenter(lines[li])", li)
                cx, cy = tt_client(p, *bc)
                inp.tap(cx + 20, cy)
                st = p.evaluate(TT_STATE_JS, n0)
                r['e'].append({'binCentre': bc, 'tapFromBinCentreCss': 20, 'nPlayerLines': len(st['playerLines']), 'linesK': st['linesK'],
                               'pass': bool(len(st['playerLines']) == 0 and st['linesK'] == 0)})
                # redraw the base line for (d)
                tt_draw(p, inp, *TT_LINE)
                li = [l for l in p.evaluate(TT_STATE_JS, n0)['playerLines']][0][0]
                # (d) every line used (linesK == lineK): 3 more lines (the 4th starts the run), restart (HUD tap) keeps the
                # lines editable; a tap 10 CSS px off the base line selects it, no lines:*:reject_limit queued
                reset()
                for seg in ((300, 650, 450, 650), (900, 200, 1000, 200), (900, 650, 1000, 600)):
                    tt_draw(p, inp, *seg)
                ran = p.evaluate(TT_STATE_JS, n0)
                rr = p.evaluate("restartIconRect()")
                inp.tap(*tt_client(p, rr[0] + rr[2] / 2, rr[1] + rr[3] / 2))
                before = p.evaluate(TT_STATE_JS, n0)
                mx, my = tt_client(p, 700, 300)
                inp.tap(mx, my + 10)
                after = p.evaluate(TT_STATE_JS, n0)
                new_ev = after['events'][len(before['events']):]
                rej = [e for e in new_ev if 'reject_limit' in e]
                # control: a tap far from every line now is a reject_limit (the counter works)
                p.evaluate("playerSel = null")
                inp.tap(*tt_client(p, 640, 760))
                ctl = p.evaluate(TT_STATE_JS, n0)
                r['d'] = {'afterFourthLine': {k: ran[k] for k in ('linesK', 'lineK', 'levelStarted', 'physics')},
                          'afterRestart': {k: before[k] for k in ('linesK', 'lineK', 'levelStarted', 'physics', 'playerSel')},
                          'tap10css': {'playerSel': after['playerSel'], 'lineIndex': li, 'linesK': after['linesK'], 'line': after['line'],
                                       'eventsQueued': new_ev, 'rejectLimitEvents': rej, 'rejectCalls': after['reject'] - before['reject']},
                          'controlFarTap': {'rejectCalls': ctl['reject'] - after['reject'],
                                            'events': [e for e in ctl['events'][len(after['events']):] if 'reject_limit' in e]},
                          'pass': bool(ran['linesK'] == 4 and ran['levelStarted'] and not before['levelStarted'] and before['linesK'] == 4
                                       and after['playerSel'] == li and after['linesK'] == 4 and after['line'] is None
                                       and not rej and after['reject'] == before['reject'])}
            r['pass'] = bool(r['baseLine']['pass'] and all(x['pass'] for x in r['a'] + r['b']) and r['c']['pass']
                             and (mode != 'touch' or (r['d']['pass'] and all(x['pass'] for x in r['e']))))
        out[mode] = r
    out['consoleErrors'] = errors
    out['pass'] = bool(not errors and out['touch']['pass'] and out['mouse']['pass'])
    with open(os.path.join(OUT_DIR, 'touch_targets.json'), 'w') as f:
        json.dump(out, f, indent=1)
    info['touch_targets'] = {m: {'a': [x['pass'] for x in out[m]['a']], 'b': [x['pass'] for x in out[m]['b']], 'c': out[m]['c']['pass'],
                                 **({'d': out[m]['d']['pass'], 'e': [x['pass'] for x in out[m]['e']]} if 'd' in out[m] else {})}
                             for m in ('touch', 'mouse')}
    if not out['pass']:
        raise RuntimeError('touch_targets failed: %s' % json.dumps(info['touch_targets']))

# TASK-347: aim the second point with the finger. Phone context (TT_PHONE, CDP touches), level srcId 26 (lineK 4).
# With a line in progress a touchStart moves the second point under the finger and requests the trail preview at
# once; touchMove follows; touchEnd places the line where the finger lifts (a still touch too). The single-gesture
# flow (press, drag, lift) keeps working. bounce.startJob is spied: every preview job's end point and its path.
TA_SPY_JS = """() => { window.__ta = {req: [], jobs: []}
    const rq = bounce.request, sj = bounce.startJob
    bounce.request = function(c) { __ta.req.push([c[0], c[1]]); return rq.apply(this, arguments) }
    bounce.startJob = function(c) { const r = sj.apply(this, arguments)
        if (this.job && !this.job.idle) __ta.jobs.push([this.job.x2, this.job.y2]); return r }
    return true }"""
TA_STATE_JS = """() => ({linesK, lineK: curLevel().lineK, line: line ? [line.posX, line.posY, line.posX2, line.posY2] : null,
    levelStarted, playerLines: lines.filter(l => l.type == 'player').map(l => [l.posX, l.posY, l.posX2, l.posY2]),
    bounce: {lastRequest: __ta.req.length ? __ta.req[__ta.req.length - 1] : null, nRequests: __ta.req.length,
             lastJobEnd: __ta.jobs.length ? __ta.jobs[__ta.jobs.length - 1] : null, nJobs: __ta.jobs.length,
             jobRunning: !!(bounce.job && !bounce.job.idle), idleJob: !!(bounce.job && bounce.job.idle), drawEnable: bounce.drawEnable,
             pathLength: bounce.positions.length, pathFirst: bounce.positions[0] || null,
             pathLast: bounce.positions.length ? bounce.positions[bounce.positions.length - 1] : null}})"""


def sc_touch_aim(page, info):
    errors = []
    out = {}

    def near(a, b, tol=1.0):
        return a is not None and b is not None and all(abs(a[i] - b[i]) <= tol for i in range(len(b)))

    def preview_at(st, pt):  # an active (non-idle) preview for the end point pt with a non-empty path
        b = st['bounce']
        return bool(near(b['lastRequest'], pt) and near(b['lastJobEnd'], pt) and b['pathLength'] > 0 and not b['idleJob'])

    def setup(p):
        pick_level(p, p.evaluate("levelBySrc(26)"))
        p.evaluate(TA_SPY_JS)
        frames(p, 3)
        return TTInput(p, 'touch')

    # (a) tap (300,500) starts a line; a second touchStart at (500,600) (no move) puts the end there with the
    # preview; 5 moves to (600,600); lift places [300,500,600,600]
    with telemetry_page(page, errors, **TT_PHONE) as p:
        inp = setup(p)
        out['view'] = p.evaluate("({k: VIEW.k, b: VIEW.b, dpr: devicePixelRatio, inner: [innerWidth, innerHeight]})")
        out['level'] = p.evaluate("({srcId: curLevel().srcId, lineK: curLevel().lineK})")
        inp.tap(*tt_client(p, 300, 500))
        started = p.evaluate(TA_STATE_JS)
        a0 = tt_client(p, 500, 600)
        inp.down(*a0)
        frames(p, 10)
        down = p.evaluate(TA_STATE_JS)
        p.screenshot(path=os.path.join(OUT_DIR, 'aim_down.png'))
        a1 = tt_client(p, 600, 600)
        for i in range(1, 6):
            inp.move(a0[0] + (a1[0] - a0[0]) * i / 5, a0[1] + (a1[1] - a0[1]) * i / 5)
        frames(p, 10)
        moved = p.evaluate(TA_STATE_JS)
        p.screenshot(path=os.path.join(OUT_DIR, 'aim_moved.png'))
        inp.up(*a1)
        placed = p.evaluate(TA_STATE_JS)
        out['a'] = {
            'tap': {'logical': [300, 500], 'state': started,
                    'pass': bool(started['line'] is not None and near(started['line'][:2], [300, 500]) and started['linesK'] == 1)},
            'down': {'logical': [500, 600], 'client': a0, 'state': down,
                     'pass': bool(down['line'] is not None and near(down['line'][2:], [500, 600]) and preview_at(down, [500, 600]))},
            'moved': {'logical': [600, 600], 'steps': 5, 'state': moved,
                      'pass': bool(moved['line'] is not None and near(moved['line'][2:], [600, 600]) and preview_at(moved, [600, 600])
                                   and moved['bounce']['nJobs'] > down['bounce']['nJobs'])},
            'lifted': {'state': placed,
                       'pass': bool(placed['line'] is None and placed['linesK'] == 1 and len(placed['playerLines']) == 1
                                    and near(placed['playerLines'][0], [300, 500, 600, 600]))}}
        out['a']['pass'] = all(out['a'][k]['pass'] for k in ('tap', 'down', 'moved', 'lifted'))
    # (b) still touch (touchStart + touchEnd, no move) with a line in progress places the line at the touch point
    with telemetry_page(page, errors, **TT_PHONE) as p:
        inp = setup(p)
        inp.tap(*tt_client(p, 300, 500))
        started = p.evaluate(TA_STATE_JS)
        c = tt_client(p, 500, 650)
        want = p.evaluate("([x, y]) => clientToLogical(x, y)", c)
        inp.down(*c)
        frames(p, 6)
        down = p.evaluate(TA_STATE_JS)
        inp.up(*c)
        placed = p.evaluate(TA_STATE_JS)
        out['b'] = {'touchLogical': want, 'started': started['line'], 'whileDown': down, 'placed': placed,
                    'pass': bool(started['line'] is not None and started['linesK'] == 1 and preview_at(down, want)
                                 and placed['line'] is None and placed['linesK'] == 1 and len(placed['playerLines']) == 1
                                 and near(placed['playerLines'][0], [300, 500] + list(want)))}
    # (c) single gesture: press (700,300), drag to (900,350), lift; the preview is active mid-drag
    with telemetry_page(page, errors, **TT_PHONE) as p:
        inp = setup(p)
        a, b = tt_client(p, 700, 300), tt_client(p, 900, 350)
        inp.down(*a)
        st0 = p.evaluate(TA_STATE_JS)
        for i in range(1, 7):
            inp.move(a[0] + (b[0] - a[0]) * i / 6, a[1] + (b[1] - a[1]) * i / 6)
            if i == 3:
                frames(p, 8)
                mid = p.evaluate(TA_STATE_JS)
                midWant = mid['line'][2:] if mid['line'] else None
        inp.up(*b)
        placed = p.evaluate(TA_STATE_JS)
        out['c'] = {'pressState': st0, 'midDrag': mid, 'placed': placed,
                    'pass': bool(st0['line'] is not None and near(st0['line'][:2], [700, 300]) and midWant is not None
                                 and preview_at(mid, midWant) and 700 < midWant[0] < 900
                                 and placed['line'] is None and placed['linesK'] == 1 and len(placed['playerLines']) == 1
                                 and near(placed['playerLines'][0], [700, 300, 900, 350]))}
    # (d) supplementary, visible trail: on srcId 26 the ball rests in its start box (the path is 300 points at the
    # ball), so the same aim is shot on srcId 1 (ball falls onto the line): the first point on its solution line
    # (537,248), finger down at (83,689) (no move), then moved to (250,720); the path must change with the aim
    with telemetry_page(page, errors, **TT_PHONE) as p:
        pick_level(p, p.evaluate("levelBySrc(1)"))
        p.evaluate(TA_SPY_JS)
        frames(p, 3)
        inp = TTInput(p, 'touch')
        inp.tap(*tt_client(p, 537, 248))
        a0, a1 = tt_client(p, 83, 689), tt_client(p, 250, 720)
        inp.down(*a0)
        frames(p, 20)
        d_down = p.evaluate(TA_STATE_JS)
        path0 = p.evaluate("bounce.positions.map(q => [q.x, q.y])")
        p.screenshot(path=os.path.join(OUT_DIR, 'aim_down_trail.png'))
        for i in range(1, 6):
            inp.move(a0[0] + (a1[0] - a0[0]) * i / 5, a0[1] + (a1[1] - a0[1]) * i / 5)
        frames(p, 20)
        d_moved = p.evaluate(TA_STATE_JS)
        path1 = p.evaluate("bounce.positions.map(q => [q.x, q.y])")
        p.screenshot(path=os.path.join(OUT_DIR, 'aim_moved_trail.png'))
        inp.up(*a1)
        fin = p.evaluate(TA_STATE_JS)
        spread = lambda path: max(math.hypot(q[0] - path[0][0], q[1] - path[0][1]) for q in path) if path else 0
        diff = max((math.hypot(u[0] - v[0], u[1] - v[1]) for u, v in zip(path0, path1)), default=0)
        out['d'] = {'level': 1, 'whileDown': d_down, 'whileMoved': d_moved, 'placed': fin['playerLines'],
                    'pathSpreadDown': spread(path0), 'pathSpreadMoved': spread(path1), 'maxPointDiffDownVsMoved': diff,
                    'pass': bool(d_down['line'] and near(d_down['line'][2:], [83, 689]) and preview_at(d_down, [83, 689])
                                 and near(d_moved['line'][2:], [250, 720]) and preview_at(d_moved, [250, 720])
                                 and spread(path0) > 100 and diff > 20 and fin['playerLines'] and near(fin['playerLines'][-1], [537, 248, 250, 720]))}
    out['consoleErrors'] = errors
    out['pass'] = bool(not errors and out['a']['pass'] and out['b']['pass'] and out['c']['pass'] and out['d']['pass'])
    with open(os.path.join(OUT_DIR, 'touch_aim.json'), 'w') as f:
        json.dump(out, f, indent=1)
    info['touch_aim'] = {'a': {k: out['a'][k]['pass'] for k in ('tap', 'down', 'moved', 'lifted')}, 'b': out['b']['pass'], 'c': out['c']['pass'], 'd': out['d']['pass']}
    if not out['pass']:
        raise RuntimeError('touch_aim failed: %s' % json.dumps(info['touch_aim']))

SCENARIOS = {
    'start': sc_start,
    'portrait_prompt': sc_portrait_prompt,  # TASK-338
    'viewports': sc_viewports,  # TASK-339
    'margin_lines': sc_margin_lines,  # TASK-344
    'touch_targets': sc_touch_targets,  # TASK-346
    'touch_aim': sc_touch_aim,  # TASK-347
    'level3_open': sc_level3,  # level 3 opened, no lines (was 'level3' before TASK-202)
    'drawing': sc_drawing,
    'placed': sc_placed,
    'running': sc_running,
    'menu': sc_menu,
    'complete': sc_complete,
    'menu_restart': sc_menu_restart,
    'menu_level': sc_menu_level,
    'complete_next': sc_complete_next,
    'complete_last': sc_complete_last,
    'next_level_order': sc_next_level_order,
    'resized': sc_resized,
    'editor': sc_editor,
    'trail': sc_trail,
    'touch_line': sc_touch_line,
    'level1': sc_level1,
    'level2': sc_level2,
    'level3': sc_level3_win,  # TASK-202: the srcId 3 reference win, like every other levelNN
    'level4': sc_level4,
    'level5': sc_level5,
    'level6': sc_level6,
    'level9': sc_level9,
    'level10': sc_level10,
    'level12': sc_level12,
    'level13': sc_level13,
    'level15': sc_level15,
    'level16': sc_level16,
    'level17': sc_level17,
    'level18': sc_level18,
    'level19': sc_level19,
    'level20': sc_level20,
    'level21': sc_level21,
    'level22': sc_level22,
    'level23': sc_level23,
    'level24': sc_level24,
    'level26': sc_level26,
    'level31': sc_level31,
    'level33': sc_level33,  # TASK-350
    'level34': sc_level34,  # TASK-352
    'level35': sc_level35,  # TASK-354
    'level36': sc_level36,  # TASK-356
    'level37': sc_level37,  # TASK-358
    'level38': sc_level38,  # TASK-360
    'level39': sc_level39,  # TASK-362
    'level40': sc_level40,  # TASK-364
    'level41': sc_level41,  # TASK-366
    'level42': sc_level42,  # TASK-368
    'level43': sc_level43,  # TASK-370
    'level44': sc_level44,  # TASK-372
    'level45': sc_level45,  # TASK-374
    'level46': sc_level46,  # TASK-376
    'level47': sc_level47,  # TASK-378
    'level48': sc_level48,  # TASK-380
    'level49': sc_level49,  # TASK-382
    'level50': sc_level50,  # TASK-384
    'level51': sc_level51,  # TASK-386
    'level52': sc_level52,  # TASK-388
    'l19_rim_backside': sc_l19_rim_backside,
    'l24_center_entry': sc_l24_center_entry,
    'progress_reload': sc_progress_reload,
    'progress_storage_blocked': sc_progress_storage_blocked,
    'progress_garbage': sc_progress_garbage,
    'removed_levels_saved': sc_removed_levels_saved,
    'map': sc_map,
    'map_progress': sc_map_progress,
    'map_open': sc_map_open,
    'map_play': sc_map_play,
    'map_touch': sc_map_touch,
    'map_close': sc_map_close,
    'map_card_portal': sc_map_card_portal,
    'map_card_plain': sc_map_card_plain,
    'map_card_edge': sc_map_card_edge,
    'card_play': sc_card_play,
    'lines_draft_restore': sc_lines_draft_restore,
    'lines_reload': sc_lines_reload,
    'lines_passed_restore': sc_lines_passed_restore,
    'lines_restart_keeps': sc_lines_restart_keeps,
    'lines_sha_mismatch': sc_lines_sha_mismatch,
    'lines_storage_blocked': sc_lines_storage_blocked,
    'lines_backends': sc_lines_backends,
    'speed_off': sc_speed_off,
    'speed_on': sc_speed_on,
    'speed_toggle': sc_speed_toggle,
    'speed_hidden': sc_speed_hidden,
    'speed_reload': sc_speed_reload,
    'telemetry_levels': sc_telemetry_levels,
    'telemetry_ui': sc_telemetry_ui,
    'telemetry_editor': sc_telemetry_editor,
    'telemetry_first60': sc_telemetry_first60,  # TASK-312 (was telemetry_first30, still accepted: SCENARIO_ALIASES)
    'telemetry_bigclose': sc_telemetry_bigclose,  # TASK-286
    'telemetry_hidedrop': sc_telemetry_hidedrop,  # TASK-290
    'telemetry_gaps': sc_telemetry_gaps,  # TASK-311
    'telemetry_screens': sc_telemetry_screens,  # TASK-313
    'menu_layout': sc_menu_layout,
    'map_editor': sc_map_editor,  # TASK-258
    'font_fit': sc_font_fit,  # TASK-263
    'hud_linesk': sc_hud_linesk,  # TASK-302
    'guide_l1': sc_guide_l1,  # TASK-303
    'red_labels': sc_red_labels,  # TASK-304
    'menu_tab': sc_menu_tab,  # TASK-306
    'editor_drafts': sc_editor_drafts,  # TASK-309
}

# Extra browser.new_page() options per scenario (the viewport stays the default/--viewport one).
PAGE_OPTIONS = {
    'touch_line': {'has_touch': True},
    'map_touch': {'has_touch': True},
    'speed_toggle': {'has_touch': True},
}
# Scripts added with page.add_init_script() before the first load (they run before every page script).
PAGE_INIT = {
    'progress_storage_blocked': STORAGE_THROW_JS,
    'progress_garbage': "localStorage.setItem('bp.progress.v1', '{solved: [1, 2,')",
    'removed_levels_saved': REMOVED_SAVED_INIT,
}
OUT_DIR = None
# Screenshot file name when it differs from the scenario name
SHOT_NAME = {'map': 'map_fresh'}


def run_scenario(browser, name, out_dir, eval_js, viewport=VIEWPORT, dpr=1):
    errors = []
    info = {}
    page = browser.new_page(viewport=viewport, device_scale_factor=dpr, **PAGE_OPTIONS.get(name, {}))
    page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append('pageerror: ' + str(e)))
    entry = {'errors': errors}
    try:
        if name in PAGE_INIT:
            page.add_init_script(PAGE_INIT[name])
        page.goto(URL)
        page.wait_for_load_state('load')
        page.wait_for_function(BOOT_JS)
        frames(page)
        SCENARIOS[name](page, info)
        if eval_js:
            entry['eval'] = page.evaluate(
                "async js => JSON.parse(JSON.stringify(await (0, eval)(js)) ?? 'null')", eval_js)
            frames(page)
        entry['state'] = page.evaluate(STATE_JS)
        page.screenshot(path=os.path.join(out_dir, SHOT_NAME.get(name, name) + '.png'))
        if '_path' in info:  # path strip next to the screenshot (TASK-164)
            path_strip(os.path.join(out_dir, name + '.png'), info.pop('_path'), (info.get('rimtrap') or info['embed'])['portals'],
                       os.path.join(out_dir, name + '_path.png'))
    except Exception as e:  # recorded as an error -> non-zero exit
        errors.append('exception: %s: %s' % (type(e).__name__, str(e).splitlines()[0] if str(e) else ''))
    finally:
        ga_close.close_page(page)  # TASK-284: runBeforeUnload close, the relay requests answer
    entry.update(info)
    if name in PROGRESS_FILES and 'progress' in info:  # final error count of the whole page lifetime
        d = info['progress']
        d['consoleErrors'] = len(errors)
        d['errors'] = list(errors)
        if name == 'progress_storage_blocked':
            d['pass'] = bool(not errors and d['storageProbe'].startswith('throws') and d['won']['levelCompletedWindow']
                             and d['gameRunning'] and d['before']['solved'] == [])
        elif name == 'progress_garbage':
            d['pass'] = bool(not errors and d['solvedCount'] == 0 and d['completedCount'] == 0 and d['gameRunning']
                             and d['storedRaw'] not in (None, 'THROWS'))
        else:
            d['pass'] = bool(d['pass'] and not errors)
        with open(os.path.join(out_dir, PROGRESS_FILES[name]), 'w') as f:
            json.dump(d, f, separators=(',', ':'))
        if not d['pass']:
            errors.append('progress check failed: %s' % PROGRESS_FILES[name])
    if name in MAP_INPUT_FILES and 'mapinput' in info:  # TASK-181: map input + the page's final console error count
        d = info['mapinput']
        d['consoleErrors'] = len(errors)
        d['errors'] = list(errors)
        d['pass'] = bool(d['pass'] and not errors)
        with open(os.path.join(out_dir, MAP_INPUT_FILES[name]), 'w') as f:
            json.dump(d, f, separators=(',', ':'))
        if not d['pass']:
            errors.append('map input check failed: %s' % MAP_INPUT_FILES[name])
    elif name in MAP_INPUT_FILES:
        errors.append('map input scenario wrote no data: %s' % name)
    if name.startswith('lines_'):  # TASK-185: one record per scenario + the page's final console error count
        d = info.get('lines')
        if d is None:
            d = LINES[name] = {'pass': False}
            errors.append('lines scenario wrote no data: %s' % name)
        d['consoleErrors'] = len(errors)
        d['errors'] = list(errors)
        d['pass'] = bool(d['pass'] and not errors)
        with open(os.path.join(out_dir, 'lines.json'), 'w') as f:
            json.dump(LINES, f, separators=(',', ':'))
        if not d['pass']:
            errors.append('lines check failed: %s' % name)
    if name.startswith('speed_'):  # TASK-187: one record per scenario + the page's final console error count
        d = info.get('speed')
        if d is None:
            d = SPEED[name] = {'pass': False}
            errors.append('speed scenario wrote no data: %s' % name)
        d['consoleErrors'] = len(errors)
        d['errors'] = list(errors)
        d['pass'] = bool(d['pass'] and not errors)
        with open(os.path.join(out_dir, 'speed.json'), 'w') as f:
            json.dump(SPEED, f, separators=(',', ':'))
        if not d['pass']:
            errors.append('speed check failed: %s' % name)
        try:
            if name == 'speed_off' and d['pass']:
                c = speed_centre(out_dir, dpr)
                if not (c and c['pass']):
                    errors.append('centre check failed: %s' % c)
            if name in ('speed_off', 'speed_on'):
                speed_hud_compare(out_dir)
        except Exception as e:
            errors.append('speed evidence: %s: %s' % (type(e).__name__, e))
    if '_composite' in info:  # TASK-182 map_card_edge: one tile per hovered edge case
        composite(info.pop('_composite'), os.path.join(out_dir, 'map_card_edge.png'))
    if name in CARD_FILES:  # TASK-182 card checks + the page's final console error count
        d = info.get('card')
        if d is None:
            errors.append('card scenario wrote no data: %s' % name)
        else:
            d['consoleErrors'] = len(errors)
            d['errors'] = list(errors)
            d['pass'] = bool(d['pass'] and not errors)
            if CARD_FILES[name] == 'card_hover.json':
                CARD_HOVER[name] = d
                d = CARD_HOVER
            with open(os.path.join(out_dir, CARD_FILES[name]), 'w') as f:
                json.dump(d, f, separators=(',', ':'))
            if not info['card']['pass']:
                errors.append('card check failed: %s' % name)
    if 'mapstate' in info:  # TASK-180: route map state + the page's final console error count
        d = info['mapstate']
        d['consoleErrors'] = len(errors)
        d['errors'] = list(errors)
        want_next = 8 if name == 'map_progress' else 1
        d['pass'] = bool(not errors and d['next'] == want_next == d['expectedNext'] == d['hookNext']
                         and d['coralHops'] == d['expectedCoralHops'] and d['lamps'] == 1 and d['drawMap']
                         and d['obstacles'] == d['obstaclesInData'] and d['portals'] == 2 and d['ball'] is not None
                         and d['platforms'] == d['nLevels'])
        MAP_STATE[name] = d
        with open(os.path.join(out_dir, 'state.json'), 'w') as f:
            json.dump(MAP_STATE, f, separators=(',', ':'))
        if not d['pass']:
            errors.append('map state check failed: %s' % name)
    return entry


# TASK-312: old scenario names still accepted on the command line
SCENARIO_ALIASES = {'telemetry_first30': 'telemetry_first60'}


def current_task():
    # TASK-346: the task being worked on = the first task in artifacts/tasks.json that is pending or to-verify
    with open(os.path.join(ROOT, 'artifacts', 'tasks.json')) as f:
        for t in json.load(f):
            if t.get('status') in ('pending', 'to-verify'):
                return t['id']
    raise SystemExit('shoot.py: no --task given and no pending / to-verify task in artifacts/tasks.json')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--task', help='output dir artifacts/<task> (default: the first pending / to-verify task in artifacts/tasks.json)')
    ap.add_argument('names', nargs='*', help='scenario names (TASK-346: same as --scenarios a,b)')
    ap.add_argument('--scenarios', default=None, help='default: every scenario')
    ap.add_argument('--eval', dest='eval_js')
    ap.add_argument('--viewport', default='%dx%d' % (VIEWPORT['width'], VIEWPORT['height']),
                    help='browser viewport WxH (default 1280x800)')
    ap.add_argument('--dpr', type=float, default=1, help='device_scale_factor (default 1)')
    args = ap.parse_args()
    vw, vh = (int(v) for v in args.viewport.lower().split('x'))
    viewport = {'width': vw, 'height': vh}

    if args.task is None:
        args.task = current_task()
        print('--task %s (first pending / to-verify task in artifacts/tasks.json)' % args.task)
    spec = ','.join(filter(None, [args.scenarios] + args.names)) or ','.join(SCENARIOS)
    names = [SCENARIO_ALIASES.get(s.strip(), s.strip()) for s in spec.split(',') if s.strip()]
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        print('unknown scenarios: %s (known: %s)' % (unknown, ','.join(SCENARIOS)))
        return 2

    out_dir = os.path.join(ROOT, 'artifacts', args.task)
    os.makedirs(out_dir, exist_ok=True)
    global OUT_DIR
    OUT_DIR = out_dir

    result = {}
    with sync_playwright() as p:
        browser = ga_close.launch(p.chromium)
        for name in names:
            entry = run_scenario(browser, name, out_dir, args.eval_js, viewport, args.dpr)
            result[name] = entry
            print('%-9s errors=%d state=%s%s' % (
                name, len(entry['errors']), json.dumps(entry.get('state'), separators=(',', ':')),
                (' eval=' + json.dumps(entry['eval'], separators=(',', ':'))[:300]) if 'eval' in entry else ''))
            if 'play' in entry:  # play_solution scenarios: win frame and teleports of the real-input run
                pl = entry['play']
                print('    play levelCompleted=%s winFrame=%s frames=%s teleports=%s' % (
                    pl['levelCompleted'], pl['winFrame'], pl['frames'],
                    ','.join(t['from'] + '->' + t['to'] for t in pl['teleports']) or '-'))
            if 'rimtrap' in entry:  # l19_rim_backside: rim-trap detector on the real game loop
                rt = entry['rimtrap']
                print('    rimtrap trapped=%s trapFrame=%s frames=%s levelCompleted=%s teleports=%s hostHits=%s rimHits=%s' % (
                    str(rt['trapped']).lower(), rt['trapFrame'], rt['frames'], rt['levelCompleted'],
                    ','.join(rt['teleports']) or '-', rt['hostHits'], rt['rimHits']))
            if 'embed' in entry:  # l24_center_entry: blocked exit (reason) + embedded detector on the real game loop
                em = entry['embed']
                print('    embed embedded=%s embedFrame=%s maxRun=%s frames=%s end=%s blockedExits=%s blocked=%s teleports=%s' % (
                    str(em['embedded']).lower(), em['embedFrame'], em['maxRun'], em['frames'], em['end'],
                    em['blockedExits'], ','.join('%s->%s:%s:s=%.2f' % (b['from'], b['to'], b['reason'], b['s']) for b in em['blocked']) or '-',
                    ','.join(t['from'] + '->' + t['to'] for t in em['teleports']) or '-'))
            for e in entry['errors']:
                print('   ', e)
        ga_close.close_browser(browser)

    with open(os.path.join(out_dir, 'run.json'), 'w') as f:
        json.dump(result, f, separators=(',', ':'))

    failed = [n for n, e in result.items() if e['errors']]
    print('FAILED: ' + ','.join(failed) if failed else 'OK: %d scenarios' % len(result))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
