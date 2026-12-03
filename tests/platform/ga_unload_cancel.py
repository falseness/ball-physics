#!/usr/bin/env python3
"""ga_unload_cancel (TASK-325): a beforeunload with NO pagehide after it (a canceled or download navigation).

TASK-322: index.html's beforeunload listener closes the analytics session (the gameanalytics backend's endAtUnload():
the session_end set is saved and the bulk sent) and sets endedAtUnload; when no pagehide follows, the next
pointerdown/keydown (reopenAfterUnload) opens a new session (ANALYTICS.sessionStart + TELEMETRY.sessionRestarted) and
the backend's restart() leaves the old session's end set to the SDK timer. The committed gameanalytics backend
(navigator.webdriver = a 'test-' build) is pointed at a local relay stub (tests/visual/bigclose.py's Stub, INIT_JS and
backend rewrite, as tests/platform/ga_endcap.py does); no network, no credentials beyond bigclose.keys().
Scenario: boot, click, synthetic window.dispatchEvent(new Event('beforeunload')), 3 s, click, 20 s (SDK timer sends),
then the page is closed with bigclose.close (pagehide: phase 'close').
Assertions (each printed as 'ok|FAIL <name>: ...'): sessionClosedAtBeforeunload, reopenedOnInput, newSessionId,
s1SessionEndOnce, s1LevelsSeenOnce, s1PlayTotalOnce (each received exactly once over the whole run),
s2SessionEndOnceAtClose, noDuplicateUuids, everyEventsBodyHmacOk, noPageErrors.
Prints PASS / FAIL last; exit 0 = PASS. --out DIR: unload_cancel.json (compact).
"""
import argparse
import collections
import json
import os
import sys
import threading
from functools import partial
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'platform'))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'visual'))
import bigclose  # noqa: E402
import test_analytics as ta  # noqa: E402

SID_JS = "gameanalytics.state.GAState.getSessionId()"


def run(out_dir):
    from playwright.sync_api import sync_playwright
    game_key, secret = bigclose.keys()
    stub = bigclose.Stub(game_key, secret)
    static = ThreadingHTTPServer(('127.0.0.1', 0), partial(ta.QuietHandler, directory=ROOT))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % static.server_port
    errors, notes = [], {}

    def backend(route):
        resp = route.fetch()
        body = resp.text()
        if not bigclose.HOST_RE.search(body):
            errors.append('GA_COLLECTOR_HOST line not found in the served backend')
        body = bigclose.PROTO_JS + bigclose.HOST_RE.sub("var GA_COLLECTOR_HOST = '127.0.0.1:%d'" % stub.port, body)
        route.fulfill(response=resp, body=body)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            ctx = browser.new_context(viewport={'width': 1280, 'height': 720})
            ctx.route('**/analytics/backends/gameanalytics.js', backend)
            ctx.add_init_script(bigclose.INIT_JS % {'port': stub.port, 'key': game_key})
            p = ctx.new_page()
            p.on('pageerror', lambda e: errors.append('pageerror: %s' % e))
            p.goto(url)
            p.wait_for_function(bigclose.BOOT_JS, timeout=20000)
            p.wait_for_function("ANALYTICS_BACKEND.backendId === 'gameanalytics' && "
                                "gameanalytics.state.GAState.sessionIsStarted()", timeout=20000)
            p.wait_for_function("gameanalytics.GameAnalytics.isRemoteConfigsReady()", timeout=20000)
            p.wait_for_timeout(1000)
            p.mouse.click(640, 360)
            p.wait_for_timeout(500)
            notes['s1'] = p.evaluate(SID_JS)
            notes['openBeforeBeforeunload'] = p.evaluate("ANALYTICS.sessionOpen()")
            p.evaluate("window.dispatchEvent(new Event('beforeunload'))")
            notes['openAfterBeforeunload'] = p.evaluate("ANALYTICS.sessionOpen()")
            p.wait_for_timeout(3000)
            p.mouse.click(640, 360)
            p.wait_for_timeout(500)
            notes['openAfterInput'] = p.evaluate("ANALYTICS.sessionOpen()")
            notes['s2'] = p.evaluate(SID_JS)
            p.wait_for_timeout(20000)  # the SDK timer sends the s1 end set
            notes['close'] = bigclose.close(p, stub, 'close')
            ctx.close()
        finally:
            browser.close()
            static.shutdown()
            stub.server.shutdown()

    ev = [r for r in stub.records if r['events']]
    uu = collections.Counter(u for r in ev for u in (r.get('uuids') or []))
    rows = []  # [session, kind, phase]
    for r in ev:
        for cat, eid, sid in r.get('evs') or []:
            if cat == 'session_end' or eid in ('session:levels_seen', 'session:play_total'):
                rows.append([sid, 'session_end' if cat == 'session_end' else eid, r['phase']])
    s1, s2 = notes['s1'], notes['s2']

    def count(sid, kind, phase=None):
        return sum(1 for s, k, ph in rows if s == sid and k == kind and (phase is None or ph == phase))

    dup = sum(1 for v in uu.values() if v > 1)
    received = {'s1SessionEnd': count(s1, 'session_end'), 's1LevelsSeen': count(s1, 'session:levels_seen'),
                's1PlayTotal': count(s1, 'session:play_total'), 's2SessionEnd': count(s2, 'session_end'),
                's2SessionEndAtClose': count(s2, 'session_end', 'close')}
    checks = [
        ('sessionClosedAtBeforeunload', notes['openBeforeBeforeunload'] is True and notes['openAfterBeforeunload'] is False,
         'open before %s, after dispatch %s' % (notes['openBeforeBeforeunload'], notes['openAfterBeforeunload'])),
        ('reopenedOnInput', notes['openAfterInput'] is True, 'open after click %s' % notes['openAfterInput']),
        ('newSessionId', bool(s1) and bool(s2) and s1 != s2, 's1 %s s2 %s' % (str(s1)[:8], str(s2)[:8])),
        ('s1SessionEndOnce', received['s1SessionEnd'] == 1, 'received %d' % received['s1SessionEnd']),
        ('s1LevelsSeenOnce', received['s1LevelsSeen'] == 1, 'received %d' % received['s1LevelsSeen']),
        ('s1PlayTotalOnce', received['s1PlayTotal'] == 1, 'received %d' % received['s1PlayTotal']),
        ('s2SessionEndOnceAtClose', s1 != s2 and received['s2SessionEnd'] == 1 and received['s2SessionEndAtClose'] == 1,
         'received %d, in phase close %d' % (received['s2SessionEnd'], received['s2SessionEndAtClose'])),
        ('noDuplicateUuids', bool(uu) and dup == 0, '%d duplicated of %d' % (dup, len(uu))),
        ('everyEventsBodyHmacOk', bool(ev) and all(r['hmacOk'] for r in ev), '%d bodies' % len(ev)),
        ('noPageErrors', not errors, '; '.join(errors)[:300]),
    ]
    for name, ok, info in checks:
        print('%s %s: %s' % ('ok' if ok else 'FAIL', name, info))
    passed = all(ok for _, ok, _ in checks)
    sess = {s1: 's1', s2: 's2'}
    out = {'scenario': 'ga_unload_cancel', 'pass': passed, 'checks': {n: ok for n, ok, _ in checks},
           'received': received, 'duplicates': dup, 'uuids': len(uu), 'errors': errors,
           'notes': {k: v for k, v in notes.items() if k != 'close'},
           'endRows': [[sess.get(s, str(s)[:8]), k, ph] for s, k, ph in rows],
           'requests': [[r['phase'], r['method'], r['path'], r.get('keepalive'), r['bytes'], len(r.get('uuids') or [])]
                        for r in stub.records]}
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, 'unload_cancel.json'), 'w') as f:
            json.dump(out, f, separators=(',', ':'))
    print('PASS' if passed else 'FAIL')
    return passed


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out')
    a = ap.parse_args()
    sys.exit(0 if run(a.out) else 1)
