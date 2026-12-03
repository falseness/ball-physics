"""Live delivery check through the GameAnalytics relay (TASK-193).

Plays the telemetry_ui (default) or telemetry_editor (--scenario, TASK-237) script of tests/visual/shoot.py headless with the committed gameanalytics backend (index.html
as committed; js/buildinfo.js served stamped with 'live-<YYYYMMDD>', so an automated browser sends build
'test-live-<YYYYMMDD>'), waits for every relay answer, then reads the relay tap's raw copy
(/var/lib/ga-tap/events-<game key>-<UTC day>.jsonl, split per key since TASK-194; the tap names a file by its own
UTC write time, so every day file from the day at start through the day after the run is read - a run that crosses
UTC midnight finds its later events in the next day's file, TASK-230): lines whose path holds the ball-physics game key and whose body events carry
this build. The design + progression events in the tap must equal the ones the browser sent (ANALYTICS.debugLog).

With --scenario telemetry_first30 (TASK-242) a real-clock first-30 session is played instead of shoot's page.clock
script (the SDK's send timer needs real time): visitor 1 (new) presses / moves / draws a line by mouse and taps by touch
and stays past t0 + 60 s (TASK-312: f60 window) (heartbeats + end), then pagehide; visitor 2 (ret, visitor 1's localStorage carried over) presses once and
leaves at ~4 s (leave + leave_step). live.json 'first30' = the load:/ctx:/f60: design ids sent vs found in the tap
(ids and counts, not values: the clock is real).

With --scenario telemetry_gaps|telemetry_first60|telemetry_screens (TASK-316) shoot's own scenario runs (page.clock where it
uses one) with the gameanalytics backend. These scenarios reload, open several pages and send more than debugLog's 500
rows, so 'sent' is every addDesignEvent / addProgressionEvent the facade delegated on any page, captured as it happens
(analytics.js served with a debugLog.push wrapper that calls the page binding __liveSent), not one page's final debugLog.
A call made while the facade session is closed (after a pagehide's sessionEnd, e.g. the real close's session:hide
after the scenario's synthetic pagehide) is not delivered by the gameanalytics backend (nothing is sent after
endSession until startSession): such calls are listed in live.json 'sent.afterSessionEnd' and not counted as sent.

Usage: python3 tests/platform/live_check.py --out DIR [--scenario telemetry_ui|telemetry_editor|telemetry_first30|telemetry_gaps|telemetry_first60|telemetry_screens] [--build NAME] [--tap-dir DIR]
  --build  stamped build (default 'live-<YYYYMMDD>' UTC); a preview uses e.g. 'livepre-<YYYYMMDD>' so its events
           stay out of the proof build's count
Writes DIR/live.json and DIR/live_excerpt.jsonl (5 tap lines as recorded), DIR/sequence.json (telemetry_ui) or
DIR/sequence_editor.json + the other telemetry_editor files (telemetry_editor). With telemetry_editor live.json also
holds 'editor': the editor:/edit: design ids the browser sent vs the ones found in the tap (counted from the tap file).
Shutdown (TASK-284, tests/platform/ga_close.py): every page closes with runBeforeUnload (pagehide: the game flushes),
then every request to the relay, keepalive ones included (seen in the browser's NetLog), answers or fails (10 s cap,
pending ones logged) before the browser closes; live.json 'gaClose' has the counts, check closeNothingPending.
Exit 0 only when every check passes.
"""
import argparse
import collections
import datetime
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'visual'))
import shoot  # noqa: E402
import ga_close  # noqa: E402  (tests/platform, on the path through shoot)
from playwright.sync_api import sync_playwright  # noqa: E402

RELAY = 'stats.playdiplomacy.online'
KEYS = '/root/credentials/ball-physics/gameanalytics.json'
GAME_CATEGORIES = ('design', 'progression')
WAIT_STEPS = {'telemetry_ui': ('touch menu_open', 'map_close'),
              # editor open, nothing running: the SDK's timer sends the batch so far
              'telemetry_editor': ('export', 'import x3', 'portals'),
              'telemetry_first30': (),  # the first visitor's 60 s window already spans several SDK send timers
              # TASK-316: the cap page's 100 error:js + 100 error rows are more than one 60000-byte keepalive close batch
              # can take (the rest would stay in that origin's store for a next visit that never comes): wait for the
              # SDK's timed sends first
              'telemetry_gaps': ('cap thrown',), 'telemetry_first60': (), 'telemetry_screens': ()}
STEP_WAIT_MS = {'cap thrown': 30000}
# TASK-316: telemetry_gaps reloads / navigates its sessions page right after boot: wait for the SDK to be ready first
READY_STEPS = {'telemetry_gaps': ('sessions load',)}
SDK_READY_JS = ("() => typeof gameanalytics === 'object' && !!gameanalytics.GameAnalytics"
                " && !!gameanalytics.GameAnalytics.isRemoteConfigsReady()")
# TASK-316: scenarios whose sent events are captured on every page by the __liveSent binding (CAPTURE_JS)
CAPTURED = ('telemetry_gaps', 'telemetry_first60', 'telemetry_screens')
CAPTURE_JS = ("\n;(function () { const L = ANALYTICS.debugLog, push = L.push;"
              " L.push = function (...xs) { for (const x of xs) { if ((x.fn === 'addDesignEvent' || x.fn === 'addProgressionEvent')"
              " && typeof window.__liveSent === 'function') window.__liveSent([ANALYTICS.sessionOpen(), x.fn, ...x.args.map(a => a === undefined ? null : a)]) }"
              " return push.apply(this, xs) } })();\n")
EDITOR_PREFIXES = ('editor:', 'edit:')
FIRST30_PREFIXES = ('load:', 'ctx:', 'f60:')


def sc_first30_live(page, info):
    """TASK-242: real-clock first-30 session (two visitors) for the live relay check; writes sequence_first30_live.json."""
    errors, logs, vis = [], [], {}
    since = "TELEMETRY.sinceT0()"

    def wait_t(p, ms):
        p.wait_for_function("t => TELEMETRY.sinceT0() !== null && TELEMETRY.sinceT0() >= t", arg=ms, timeout=ms + 30000, polling=100)

    (x1, y1), (x2, y2) = shoot.LINE_X
    with shoot.telemetry_page(page, errors, has_touch=True) as p:
        wait_t(p, 0)
        shoot.move(p, 300, 650)
        wait_t(p, 1000)
        shoot.click(p, *p.evaluate("[ball.posX, ball.posY]"))  # press on the ball
        wait_t(p, 2000)
        shoot.click(p, x1, y1)  # point 1
        wait_t(p, 3000)
        shoot.move(p, x2, y2)
        shoot.click(p, x2, y2)  # point 2: the line is placed, auto-run
        cdp = p.context.new_cdp_session(p)
        cx, cy = shoot.to_client(p, 300, 700)
        wait_t(p, 4000)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': cx, 'y': cy}]})
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        wait_t(p, 61500)  # past the 60 s beat and 'end' (TASK-312)
        p.evaluate(shoot.F30_PAGEHIDE_JS)
        vis['1'] = {'visitor': p.evaluate("TELEMETRY.firstVisitor()"), 'sinceT0': p.evaluate(since)}
        logs.append(p.evaluate(shoot.FULL_LOG_JS))
        # each telemetry_page serves on its own port (own origin): carry visitor 1's localStorage (bp.first.v1 via
        # PLATFORM.storage, the SDK's user id) into visitor 2's origin before its first load
        stored = p.evaluate("() => Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")

    def carry(p):
        p.add_init_script("(s => { if (!sessionStorage.getItem('__carried')) { for (const k in s) localStorage.setItem(k, s[k]);"
                          " sessionStorage.setItem('__carried', '1') } })(%s)" % json.dumps(stored))
    with shoot.telemetry_page(page, errors, has_touch=True, init=carry) as p:
        wait_t(p, 1000)
        shoot.click(p, 300, 700)  # field press
        wait_t(p, 4000)
        p.evaluate(shoot.F30_PAGEHIDE_JS)  # leave inside the window
        vis['2'] = {'visitor': p.evaluate("TELEMETRY.firstVisitor()"), 'sinceT0': p.evaluate(since)}
        logs.append(p.evaluate(shoot.FULL_LOG_JS))
    shoot.TELEMETRY_LOGS['telemetry_first60'] = logs[0] + logs[1]
    ids = [[str(e[1]) for e in lg if e[0] == 'addDesignEvent' and str(e[1]).startswith(FIRST30_PREFIXES)] for lg in logs]
    seq = {'visitors': vis, 'ids': ids, 'errors': errors, 'clock': 'real'}
    need = {'1': ['ctx:visitor:new', 'f60:new:first_press', 'f60:new:point1', 'f60:new:point2', 'f60:new:run', 'f60:new:end',
                  'f60:hb:60:step'],
            '2': ['ctx:visitor:ret', 'f60:ret:first_press', 'f60:ret:leave']}
    seq['checks'] = {'visitors': vis['1']['visitor'] == 'new' and vis['2']['visitor'] == 'ret',
                     'steps': all(i in ids[int(n) - 1] for n, l in need.items() for i in l),
                     'touchPress': any(i.startswith('f60:press:field:') for i in ids[0][ids[0].index('f60:new:run'):])
                     if 'f60:new:run' in ids[0] else False,
                     'leaveStep': any(i.startswith('f60:ret:leave_step:') for i in ids[1]),
                     'noConsoleErrors': not errors}
    seq['pass'] = all(seq['checks'].values())
    with open(os.path.join(shoot.OUT_DIR, 'sequence_first30_live.json'), 'w') as f:
        json.dump(seq, f, separators=(',', ':'))
    if not seq['pass']:
        raise RuntimeError('first30 live session: %s' % [k for k, v in seq['checks'].items() if not v])


SCENARIOS = {'telemetry_ui': shoot.sc_telemetry_ui, 'telemetry_editor': shoot.sc_telemetry_editor,
             'telemetry_first30': sc_first30_live, 'telemetry_gaps': shoot.sc_telemetry_gaps,
             'telemetry_first60': shoot.sc_telemetry_first60, 'telemetry_screens': shoot.sc_telemetry_screens}
SEQ_FILES = {'telemetry_ui': 'sequence.json', 'telemetry_editor': 'sequence_editor.json',
             'telemetry_first30': 'sequence_first30_live.json', 'telemetry_gaps': 'gaps.json',
             'telemetry_first60': 'sequence_first60.json', 'telemetry_screens': 'screens.json'}


def tap_lines(tap_file, key, build):
    out = []
    if not os.path.exists(tap_file):
        return out
    with open(tap_file) as f:
        for raw in f:
            if key not in raw or build not in raw:
                continue
            try:
                rec = json.loads(raw)
            except ValueError:
                continue
            body = rec.get('body')
            if key in rec.get('path', '') and isinstance(body, list) and any(
                    isinstance(e, dict) and e.get('build') == build for e in body):
                out.append((raw.rstrip('\n'), rec))
    return out


def tap_files(tap_dir, key, start, end):
    """Tap files of every UTC day from start's day through end's day, and at least the day after start."""
    d, last = start.date(), max(end.date(), start.date() + datetime.timedelta(days=1))
    out = []
    while d <= last:
        out.append(os.path.join(tap_dir, 'events-%s-%s.jsonl' % (key, d.strftime('%Y-%m-%d'))))
        d += datetime.timedelta(days=1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    day = datetime.datetime.now(datetime.timezone.utc)
    ap.add_argument('--build', default='live-' + day.strftime('%Y%m%d'))
    ap.add_argument('--tap-dir', default='/var/lib/ga-tap')
    ap.add_argument('--scenario', default='telemetry_ui', choices=sorted(SCENARIOS))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    key = json.load(open(KEYS))['gameKey']
    with open(os.path.join(ROOT, 'analytics', 'backends', 'gameanalytics.js')) as f:
        committed_key = key in f.read()
    want_build = 'test-' + args.build
    before_counts = {f: len(tap_lines(f, key, want_build)) for f in tap_files(args.tap_dir, key, day, day)}
    before = sum(before_counts.values())

    requests, responses, captured = [], [], []

    def analytics_js(route):
        resp = route.fetch()
        route.fulfill(response=resp, body=resp.text() + CAPTURE_JS)

    def opened(p):
        if args.scenario in CAPTURED:
            p.expose_function('__liveSent', lambda e: captured.append(e))
            p.route('**/analytics.js', analytics_js)
        p.on('request', lambda r: RELAY in r.url and requests.append({'method': r.method, 'url': r.url}))
        p.on('response', lambda r: RELAY in r.url and responses.append({'url': r.url, 'status': r.status}))
        p.on('requestfailed', lambda r: RELAY in r.url and responses.append(
            {'url': r.url, 'status': 0, 'failure': r.failure}))

    def closing(p):
        if p.is_closed():  # TASK-316: telemetry_gaps closes its session page itself (ga_close.close_page)
            return
        # every relay request answered and quiet for 3 s (keepalive /e POSTs of the pagehide flush), 60 s at most
        t0 = time.time()
        last = (len(requests), len(responses))
        quiet = time.time()
        while time.time() - t0 < 60:
            p.wait_for_timeout(250)
            now = (len(requests), len(responses))
            if now != last:
                last, quiet = now, time.time()
            if now[0] == now[1] and time.time() - quiet >= 3:
                break

    def step(p, name):
        # menu / map open (no active play time): wait past the SDK's 8 s send timer so the events of the run
        # reach the relay in several batches, not only in the pagehide flush
        if name in WAIT_STEPS[args.scenario]:
            p.wait_for_timeout(STEP_WAIT_MS.get(name, 9000))
        if name in READY_STEPS.get(args.scenario, ()):
            # TASK-316: the SDK's init answered (events before it wait in memory and die with an unloading page)
            p.wait_for_function(SDK_READY_JS, timeout=30000, polling=100)
            p.wait_for_timeout(500)

    shoot.TELEMETRY_STEP_HOOK = step
    shoot.TELEMETRY_BACKEND = 'gameanalytics'
    shoot.TELEMETRY_BUILD = args.build
    shoot.TELEMETRY_PAGE_HOOK = opened
    shoot.TELEMETRY_CLOSE_HOOK = closing
    shoot.OUT_DIR = args.out
    info, error = {}, None
    t0 = time.time()
    with sync_playwright() as pw:
        browser = ga_close.launch(pw.chromium)
        page = browser.new_page(viewport=shoot.VIEWPORT)
        netlog = ga_close._WATCH.get(id(browser))  # TASK-316: the network side of every relay request (keepalive too)
        try:
            SCENARIOS[args.scenario](page, info)
        except Exception as e:
            error = '%s: %s' % (type(e).__name__, e)
        # TASK-284: every page closed with runBeforeUnload and its relay requests (keepalive ones too, from the
        # browser's NetLog) answered or failed before the browser closes; pending ones at the 10 s cap are logged
        ga_close.close_browser(browser)
    run_seconds = round(time.time() - t0, 1)
    if netlog:
        netlog.poll()
    net = [{'method': r['method'], 'status': r['status'], 'error': r['error'], 'url': r['url']}
           for r in (netlog.done + list(netlog.alive.values()) if netlog else [])]
    # posts only: a CORS preflight (OPTIONS) is answered 204
    net_posts = [r for r in net if r['method'] != 'OPTIONS']
    # CANCELLED after a status was read: the relay had answered, the unloading page stopped reading the body
    net_ok = bool(net_posts) and all(r['status'] in (200, 201) and r['error'] in (None, 'CANCELLED') for r in net_posts) \
        and not (netlog and netlog.alive)

    after_end = [e[1:] for e in captured if not e[0]]
    full = [e[1:] for e in captured if e[0]] if args.scenario in CAPTURED else shoot.TELEMETRY_LOGS.get(args.scenario, [])
    sent = [e for e in full if e[0] in ('addDesignEvent', 'addProgressionEvent')]
    sent_counts = {'design': sum(e[0] == 'addDesignEvent' for e in sent),
                   'progression': sum(e[0] == 'addProgressionEvent' for e in sent)}

    # the tap writes as the relay answers; give it a moment, then read
    time.sleep(2)
    files = tap_files(args.tap_dir, key, day, datetime.datetime.now(datetime.timezone.utc))
    new_lines = [ln for f in files for ln in tap_lines(f, key, want_build)[before_counts.get(f, 0):]]
    events = [e for _, rec in new_lines for e in rec['body'] if isinstance(e, dict) and e.get('build') == want_build]
    game = [e for e in events if e.get('category') in GAME_CATEGORIES]
    uuids = [e.get('event_uuid') for e in game]
    tap_counts = {c: sum(e.get('category') == c for e in game) for c in GAME_CATEGORIES}
    # the tap's design ids in order vs the browser's (progression ids are 'Start:L1' etc.)
    tap_design = sorted(e.get('event_id') for e in game if e.get('category') == 'design')
    sent_design = sorted(str(e[1]) for e in sent if e[0] == 'addDesignEvent')
    statuses = sorted({r['status'] for r in responses})
    tap_statuses = sorted({rec.get('status') for _, rec in new_lines})
    builds = sorted({e.get('build') for e in events})
    users = sorted({e.get('user_id') for e in events})
    with open(os.path.join(args.out, 'live_excerpt.jsonl'), 'w') as f:
        for raw, _ in new_lines[:5]:
            f.write(raw + '\n')
    checks = {
        'scenarioOk': error is None,
        'committedKey': committed_key,
        'relayOnly': bool(requests) and all(RELAY in r['url'] for r in requests),
        # TASK-316: a keepalive POST of a page that reloads / navigates is reported to the page as net::ERR_ABORTED
        # while the browser's network side still delivers it; accepted only when the NetLog shows every relay POST
        # answered 200/201 (and the tap holds every sent event: tapCountEqualsSent)
        'responsesAll200or201': bool(responses) and all(r['status'] in (200, 201) or (
            r['status'] == 0 and r.get('failure') == 'net::ERR_ABORTED' and net_ok) for r in responses),
        # a request of an unloading document may get no page-side response/failure event at all: then the NetLog decides
        'requestsAnswered': len(requests) == len(responses) or net_ok,
        'netlogAll200or201': net_ok,
        'tapLinesFound': len(new_lines) > 0,
        'tapStatusesAll200or201': bool(new_lines) and all(s in (200, 201) for s in tap_statuses),
        'tapCountEqualsSent': len(game) == len(sent) and tap_counts == sent_counts,
        'tapNoDuplicateUuid': len(set(uuids)) == len(uuids),
        'tapDesignIdsEqualSent': tap_design == sent_design,
        'tapMarkedTest': bool(new_lines) and all(rec.get('test') is True for _, rec in new_lines),
        'buildOnly': builds == [want_build],
        'excerpt5': min(5, len(new_lines)) == 5,
        'closeNothingPending': ga_close.STATS['capHits'] == 0 and ga_close.STATS['noNetlog'] == 0,
    }
    editor = None
    if args.scenario == 'telemetry_editor':
        # TASK-237: the editor:/edit: design ids, counted from the tap file (not from debugLog)
        sent_ed = sorted(i for i in sent_design if i.startswith(EDITOR_PREFIXES))
        tap_ed = sorted(i for i in tap_design if i.startswith(EDITOR_PREFIXES))
        editor = {'sent': len(sent_ed), 'tap': len(tap_ed), 'sentEditor': sum(i.startswith('editor:') for i in sent_ed),
                  'sentEdit': sum(i.startswith('edit:') for i in sent_ed),
                  'tapEditor': sum(i.startswith('editor:') for i in tap_ed), 'tapEdit': sum(i.startswith('edit:') for i in tap_ed),
                  'missingInTap': sorted(set(sent_ed) - set(tap_ed)), 'source': 'tap file body events, category design'}
        checks['editorSent'] = editor['sentEditor'] > 0 and editor['sentEdit'] > 0
        checks['editorTapEqualsSent'] = tap_ed == sent_ed
    first30 = None
    if args.scenario == 'telemetry_first30':
        # TASK-242: the load:/ctx:/f60: design ids, counted from the tap file (not from debugLog)
        sent_f = sorted(i for i in sent_design if i.startswith(FIRST30_PREFIXES))
        tap_f = sorted(i for i in tap_design if i.startswith(FIRST30_PREFIXES))
        first30 = {'sent': len(sent_f), 'tap': len(tap_f),
                   **{'sent_' + p[:-1]: sum(i.startswith(p) for i in sent_f) for p in FIRST30_PREFIXES},
                   **{'tap_' + p[:-1]: sum(i.startswith(p) for i in tap_f) for p in FIRST30_PREFIXES},
                   'missingInTap': sorted(set(sent_f) - set(tap_f)), 'extraInTap': sorted(set(tap_f) - set(sent_f)),
                   'source': 'tap file body events, category design', 'sentIds': sent_f}
        checks['first30Sent'] = all(first30['sent_' + p[:-1]] > 0 for p in FIRST30_PREFIXES)
        checks['first30TapEqualsSent'] = tap_f == sent_f
    seq_file = SEQ_FILES[args.scenario]
    try:
        with open(os.path.join(args.out, seq_file)) as f:
            seq_pass = json.load(f).get('pass')
    except (OSError, ValueError):
        seq_pass = None
    res = {
        'scenario': args.scenario, 'build': want_build, 'gameKey': key, 'tapFiles': files, 'runSeconds': run_seconds, 'error': error,
        'sent': {'total': len(sent), **sent_counts, 'afterSessionEnd': after_end, 'source': ('every page: debugLog.push -> __liveSent (%s)' if args.scenario in CAPTURED
                                                               else 'ANALYTICS.debugLog (%s)') % args.scenario},
        'editor': editor,
        'first30': first30,
        'tap': {'linesBefore': before, 'lines': len(new_lines), 'events': len(events), 'gameEvents': len(game),
                **tap_counts, 'uniqueUuids': len(set(uuids)), 'statuses': tap_statuses,
                'testFlags': sorted({rec.get('test') for _, rec in new_lines}, key=str),
                'categories': sorted({e.get('category') for e in events}), 'userIds': users,
                'designIds': tap_design},
        'netlog': {'requests': len(net), 'posts': len(net_posts),
                   'statuses': dict(collections.Counter('%s %s%s' % (r['method'], r['status'], '' if r['error'] is None else ' ' + str(r['error']))
                                                        for r in net)),
                   'pageAborted': sum(1 for r in responses if r['status'] == 0)},
        'browser': {'requests': len(requests), 'responses': len(responses), 'statuses': statuses,
                    'responseList': responses},
        # TASK-316: design ids sent but not in the tap, or in the tap but not sent (with multiplicity)
        'designDiff': {'missingInTap': sorted((collections.Counter(sent_design) - collections.Counter(tap_design)).elements()),
                       'extraInTap': sorted((collections.Counter(tap_design) - collections.Counter(sent_design)).elements())},
        'sequencePass': seq_pass,
        'gaClose': dict(ga_close.STATS),
        'checks': checks,
    }
    res['pass'] = all(checks.values())
    with open(os.path.join(args.out, 'live.json'), 'w') as f:
        json.dump(res, f, separators=(',', ':'))
    if editor:
        print('editor: sent=%d tap=%d (editor: %d/%d, edit: %d/%d)' % (editor['sent'], editor['tap'], editor['sentEditor'],
              editor['tapEditor'], editor['sentEdit'], editor['tapEdit']))
    if first30:
        print('first30: sent=%d tap=%d (load %d/%d, ctx %d/%d, f60 %d/%d)' % (first30['sent'], first30['tap'],
              first30['sent_load'], first30['tap_load'], first30['sent_ctx'], first30['tap_ctx'], first30['sent_f60'], first30['tap_f60']))
    print('build=%s sent=%s tap=%s lines=%d statuses=%s tapStatuses=%s pass=%s (%.0fs)' % (
        want_build, sent_counts, tap_counts, len(new_lines), statuses, tap_statuses, res['pass'], run_seconds))
    for k, v in checks.items():
        if not v:
            print('  FAIL', k)
    if error:
        print('  error:', error)
    return 0 if res['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
