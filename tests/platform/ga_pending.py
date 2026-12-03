#!/usr/bin/env python3
"""ga_pending (TASK-320): calls made before the GameAnalytics init answers survive a page that unloads first.

The committed gameanalytics backend (navigator.webdriver = a 'test-' build) is pointed at a local relay stub
(tests/visual/bigclose.py's Stub, INIT_JS and backend rewrite). The stub can hold the SDK's init request (/r/...)
unanswered, so the backend never goes live on that page and its calls wait in `pending`.

An init script wraps ANALYTICS_BACKEND (the `var` the backend file assigns) and logs every add*Event / endSession /
initialize call synchronously to localStorage '__pendLog' (read by the next page as window.__pendPrev). A page's
"accepted calls" = its add*Event calls between initialize and its first endSession (the backend drops later ones).
Rows are compared without uuids: design (event_id, value), progression (event_id, score), error (severity, message).

Scenario game (index.html, a "few game events" page):
  page 1: init held; boot, 3 extra ANALYTICS.design('pend:a', i); close (pagehide) while not live.
  page 2: init answered; boot, live, close. Its /events rows == page-1 accepted calls + page-2 accepted calls
          (multiset: each page-1 call exactly once).
  page 3: same; its rows == page-3 accepted calls only (nothing replayed again); the saved key is empty.
Scenario cap (tests/platform/ga_pending.html, the backend alone):
  page 1: init held; 250 addDesignEvent('pend:d<i>', i); close.
  page 2: init held until 1 own call 'pend:own' waits in pending, then answered; rows: pend:d0..d199 once each,
          none of d200..d249, one design 'session:pending_drop' value 50; the SDK's addDesignEvent is called with
          pend:d0..d199 in order, then pending_drop, then 'pend:own' (replay before the page's own calls).
  page 3: no pend:d* / pending_drop rows.
Also: every /events body HMAC-signed, no event uuid received twice, no page errors.
Prints 'ok|FAIL <name>: ...' per assertion, PASS / FAIL last; exit 0 = PASS. --out DIR: pending.json (compact).
"""
import argparse
import collections
import json
import os
import sys
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'platform'))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'visual'))
import bigclose  # noqa: E402
import test_analytics as ta  # noqa: E402

PENDING_MAX = 200
N_CAP = 250
WAIT_SEND = 40.0
CARRY_STORE = 'bp.ga_pending.v1'

LOG_JS = r"""(() => {
  const K = '__pendLog';
  try { window.__pendPrev = localStorage.getItem(K); window.__carrySnap = localStorage.getItem('%(carry)s');
        localStorage.setItem(K, '[]') } catch (e) { window.__pendPrev = 'THROWS' }
  const FNS = ['initialize', 'endSession', 'addDesignEvent', 'addProgressionEvent', 'addErrorEvent', 'addAdEvent'];
  let b;
  Object.defineProperty(window, 'ANALYTICS_BACKEND', {configurable: true, get() { return b }, set(v) {
    b = v;
    if (!v) return;
    for (const fn of FNS) {
      const f = v[fn];
      if (typeof f !== 'function') continue;
      v[fn] = function(...a) {
        try { const l = JSON.parse(localStorage.getItem(K) || '[]'); l.push([fn, a]);
              localStorage.setItem(K, JSON.stringify(l)) } catch (e) {}
        return f.apply(this, a);
      };
    }
  }});
})()"""


DELIV_JS = r"""(() => {
  const ga = gameanalytics.GameAnalytics, f = ga.addDesignEvent;
  window.__deliv = [];
  ga.addDesignEvent = function(id, ...a) { window.__deliv.push(id); return f.call(this, id, ...a) };
})()"""


class HoldStub(bigclose.Stub):
    """bigclose.Stub that keeps the SDK's init request (/r/...) unanswered while self.hold is set."""

    def __init__(self, game_key, secret):
        self.hold = threading.Event()
        self.release = threading.Event()
        self.held = 0
        super().__init__(game_key, secret)
        self.server.handle_error = lambda *a: None  # the held request's page is gone when it is answered

    def record(self, h, body, want):
        r = super().record(h, body, want)
        if r['events']:
            try:
                r['body'] = json.loads(body)
            except ValueError:
                r['body'] = None
        if urlsplit(h.path).path.startswith('/r/') and self.hold.is_set():
            r['held'] = True
            self.held += 1
            self.release.wait(60)
        return r


def call_key(fn, a):
    if fn == 'addDesignEvent':
        return ('design', a[0], a[1] if len(a) > 1 and isinstance(a[1], (int, float)) else None)
    if fn == 'addProgressionEvent':
        eid = ':'.join([a[0], a[1]] + [x for x in a[2:4] if x])
        return ('progression', eid, a[4] if len(a) > 4 and isinstance(a[4], (int, float)) else None)
    if fn == 'addErrorEvent':
        return ('error', a[0], a[1])
    return ('ads', fn, json.dumps(a))


def row_key(e):
    c = e.get('category')
    if c == 'design':
        return ('design', e.get('event_id'), e.get('value'))
    if c == 'progression':
        return ('progression', e.get('event_id'), e.get('score'))
    if c == 'error':
        return ('error', e.get('severity'), e.get('message'))
    if c == 'ads':
        return ('ads', 'addAdEvent', None)
    return None  # user / session_end / sdk rows: the SDK's own


def accepted(log):
    """add*Event calls of one page between initialize and its first endSession."""
    out, started = [], False
    for fn, a in json.loads(log or '[]'):
        if fn == 'initialize':
            started = True
        elif fn == 'endSession':
            if started:
                break
        elif started:
            out.append(call_key(fn, a))
    return out


def norm(k):
    # GA stores numbers as JSON numbers: 1 and 1.0 compare equal, keep keys hashable as tuples
    return tuple(float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else x for x in k)


def run(out_dir):
    from playwright.sync_api import sync_playwright
    game_key, secret = bigclose.keys()
    stub = HoldStub(game_key, secret)
    static = ThreadingHTTPServer(('127.0.0.1', 0), partial(ta.QuietHandler, directory=ROOT))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:%d/' % static.server_port
    errors, notes = [], {}

    def backend(route):
        resp = route.fetch()
        body = resp.text()
        if not bigclose.HOST_RE.search(body):
            errors.append('GA_COLLECTOR_HOST line not found in the served backend')
        body = bigclose.PROTO_JS + bigclose.HOST_RE.sub("var GA_COLLECTOR_HOST = '127.0.0.1:%d'" % stub.port, body)
        route.fulfill(response=resp, body=body)

    def new_ctx(browser):
        ctx = browser.new_context(viewport={'width': 1280, 'height': 720})
        ctx.route('**/analytics/backends/gameanalytics.js', backend)
        ctx.add_init_script(bigclose.INIT_JS % {'port': stub.port, 'key': game_key})
        ctx.add_init_script(LOG_JS % {'carry': CARRY_STORE})
        return ctx

    def open_page(ctx, url, boot_js, tag):
        p = ctx.new_page()
        p.on('pageerror', lambda e: errors.append('%s pageerror: %s' % (tag, e)))
        p.goto(url)
        p.wait_for_function(boot_js, timeout=20000)
        return p

    def live_page(ctx, url, boot_js, tag, before_live=None):
        stub.phase = tag
        if before_live:
            # init held until this page's own call waits in `pending` and the SDK's addDesignEvent is wrapped to
            # log the delivery order (window.__deliv)
            stub.hold.set()
            stub.release.clear()
        p = open_page(ctx, url, boot_js, tag)
        prev, snap = p.evaluate('[window.__pendPrev, window.__carrySnap]')
        if before_live:
            p.wait_for_timeout(500)
            p.evaluate(DELIV_JS)
            p.evaluate(before_live)
            notes[tag + 'LiveBeforeOwnCall'] = p.evaluate("!!gameanalytics.GameAnalytics.isRemoteConfigsReady()")
            stub.hold.clear()
            stub.release.set()
        p.wait_for_function("gameanalytics.state.GAState.sessionIsStarted() && "
                            "gameanalytics.GameAnalytics.isRemoteConfigsReady()", timeout=20000)
        # the SDK's timed send (8 s) takes the whole store; closing before it would leave rows over the keepalive
        # budget for the next visit (sent there, as tests/visual/bigclose.py checks), mixing pages
        t0 = time.time()
        while time.time() - t0 < WAIT_SEND and not (
                # a body with game rows: the backend went live (goLive hands every held/replayed call to the SDK
                # at once), so an empty store after it means all sent. The SDK's first 1-row send (user) can
                # come while the store is empty just before goLive: not enough (TASK-320 regression run 1)
                any(r['events'] and r['phase'] == tag and set(r.get('categories') or ()) & {'design', 'progression'}
                    for r in list(stub.records))
                and p.evaluate("gameanalytics.store.GAStore.instance.eventsStore.length") == 0):
            p.wait_for_timeout(250)
        notes[tag + 'StoreRowsAtClose'] = p.evaluate("gameanalytics.store.GAStore.instance.eventsStore.length")
        notes[tag + 'WaitS'] = round(time.time() - t0, 1)
        if before_live:
            notes[tag + 'Delivered'] = p.evaluate('window.__deliv')
        stub.quiet(time.time())
        bigclose.close(p, stub, 'close-' + tag)
        return prev, snap

    def held_page(ctx, url, boot_js, tag, js):
        stub.phase = tag
        stub.hold.set()
        stub.release.clear()
        p = open_page(ctx, url, boot_js, tag)
        p.wait_for_timeout(1500)
        p.evaluate(js)
        notes[tag + 'LiveBeforeClose'] = p.evaluate("!!gameanalytics.GameAnalytics.isRemoteConfigsReady()")
        bigclose.close(p, stub, 'close-' + tag)
        stub.hold.clear()
        stub.release.set()

    def read_last(ctx, tag):
        p = ctx.new_page()
        p.goto(base + 'tests/platform/ga_pending.html?noinit')
        p.wait_for_function('window.__pendBoot === true', timeout=20000)
        v = p.evaluate('[window.__pendPrev, localStorage.getItem(%r)]' % CARRY_STORE)
        p.close()
        return v

    def rows(tags):
        out = []
        for r in stub.records:
            if r['events'] and r['phase'] in tags and isinstance(r.get('body'), list):
                out += [e for e in r['body'] if isinstance(e, dict)]
        return out

    game, boot = base + 'index.html', bigclose.BOOT_JS
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            # --- scenario game
            ctx = new_ctx(browser)
            held_page(ctx, game, boot, 'g1', "for (let i = 0; i < 3; i++) ANALYTICS.design('pend:a', i)")
            g1_log, g1_snap = live_page(ctx, game, boot, 'g2')
            g2_log, g2_snap = live_page(ctx, game, boot, 'g3')
            g3_log, g3_after = read_last(ctx, 'g4')
            ctx.close()
            # --- scenario cap
            stub_page = base + 'tests/platform/ga_pending.html'
            ctx = new_ctx(browser)
            held_page(ctx, stub_page, 'window.__pendBoot === true', 'c1',
                      "for (let i = 0; i < %d; i++) ANALYTICS_BACKEND.addDesignEvent('pend:d' + i, i)" % N_CAP)
            c1_log, c1_snap = live_page(ctx, stub_page, 'window.__pendBoot === true', 'c2',
                                        "ANALYTICS_BACKEND.addDesignEvent('pend:own', 7)")
            _, c2_snap = live_page(ctx, stub_page, 'window.__pendBoot === true', 'c3')
            ctx.close()
        finally:
            browser.close()
            static.shutdown()
            stub.server.shutdown()

    p1, p2, p3 = accepted(g1_log), accepted(g2_log), accepted(g3_log)
    got2 = [row_key(e) for e in rows(('g2', 'close-g2')) if row_key(e)]
    got3 = [row_key(e) for e in rows(('g3', 'close-g3')) if row_key(e)]
    C = lambda xs: collections.Counter(norm(x) for x in xs)  # noqa: E731
    want2, have2 = C(p1) + C(p2), C(got2)
    p1c = C(p1)
    # each page-1 call once: page 2's rows hold every page-1 key exactly (page-1 count + page-2 count) times
    p1_once = all(have2[k] == p1c[k] + C(p2)[k] for k in p1c)
    extra_pend = C(p1)[norm(('design', 'pend:a', 0))]

    c2rows = rows(('c2', 'close-c2'))
    c3rows = rows(('c3', 'close-c3'))
    d2 = collections.Counter(e.get('event_id') for e in c2rows if e.get('category') == 'design')
    drops = [e for e in c2rows if e.get('category') == 'design' and e.get('event_id') == 'session:pending_drop']
    order = notes.get('c2Delivered') or []
    pos_own = order.index('pend:own') if 'pend:own' in order else -1
    pos_last = max((i for i, x in enumerate(order) if x and x.startswith('pend:d')), default=-1)
    c3_pend = [e.get('event_id') for e in c3rows if str(e.get('event_id', '')).startswith(('pend:d', 'session:pending_drop'))]

    ev = [r for r in stub.records if r['events']]
    uuids = [e.get('event_uuid') for r in ev for e in (r.get('body') or []) if isinstance(e, dict)]
    dup = [u for u, n in collections.Counter(uuids).items() if n > 1]
    carried1 = json.loads(g1_snap) if g1_snap else None
    checks = [
        ('page1InitHeldNotLive', stub.held >= 2 and notes.get('g1LiveBeforeClose') is False
         and notes.get('c1LiveBeforeClose') is False, 'held %d, g1 live %s, c1 live %s'
         % (stub.held, notes.get('g1LiveBeforeClose'), notes.get('c1LiveBeforeClose'))),
        ('page1NoEventsSent', not [r for r in ev if r['phase'] in ('g1', 'close-g1', 'c1', 'close-c1')],
         '%d bodies' % len([r for r in ev if r['phase'] in ('g1', 'close-g1', 'c1', 'close-c1')])),
        ('page1CallsSavedAtClose', bool(carried1) and len(carried1.get('calls', [])) == len(p1) and len(p1) > 3,
         'saved %s, page-1 accepted calls %d (pend:a %d)' % (len(carried1.get('calls', [])) if carried1 else None,
                                                              len(p1), extra_pend)),
        ('page1CallsDeliveredOnceOnPage2', bool(p1) and p1_once,
         'page-1 keys %d, wrong counts %s' % (len(p1c), [(k, have2[k], p1c[k] + C(p2)[k]) for k in p1c
                                                          if have2[k] != p1c[k] + C(p2)[k]][:5])),
        ('page2RowsEqualPage1PlusPage2Calls', have2 == want2,
         'rows %d, want %d, missing %s, extra %s' % (sum(have2.values()), sum(want2.values()),
                                                       list((want2 - have2).items())[:4], list((have2 - want2).items())[:4])),
        ('page3RowsEqualPage3CallsOnly', C(got3) == C(p3) and bool(p3),
         'rows %d, want %d, extra %s' % (len(got3), len(p3), list((C(got3) - C(p3)).items())[:4])),
        ('savedKeyEmptyAfterReplay', not g2_snap and not g3_after, 'page3 start %r, after page3 %r' % (g2_snap, g3_after)),
        ('cap200Replayed', all(d2['pend:d%d' % i] == 1 for i in range(PENDING_MAX)),
         '%d/%d once' % (sum(d2['pend:d%d' % i] == 1 for i in range(PENDING_MAX)), PENDING_MAX)),
        ('capOverflowNotSent', not any(d2['pend:d%d' % i] for i in range(PENDING_MAX, N_CAP)),
         '%d sent' % sum(d2['pend:d%d' % i] for i in range(PENDING_MAX, N_CAP))),
        ('pendingDropOnceValue50', len(drops) == 1 and drops[0].get('value') == N_CAP - PENDING_MAX,
         'pending_drop rows %s' % [d.get('value') for d in drops]),
        ('replayBeforePageOwnCalls', notes.get('c2LiveBeforeOwnCall') is False and pos_own > pos_last >= 0
         and order[:PENDING_MAX] == ['pend:d%d' % i for i in range(PENDING_MAX)] and d2['pend:own'] == 1,
         'SDK addDesignEvent order: pend:d0..d199 first %s, pend:own at %d, last pend:d at %d, pending_drop at %s'
         % (order[:PENDING_MAX] == ['pend:d%d' % i for i in range(PENDING_MAX)], pos_own, pos_last,
            order.index('session:pending_drop') if 'session:pending_drop' in order else None)),
        ('capNothingAgainOnPage3', not c3_pend and not c2_snap, 'page3 pend rows %d, saved %r' % (len(c3_pend), c2_snap)),
        ('noDuplicateUuids', bool(uuids) and not dup, '%d uuids, %d dup' % (len(uuids), len(dup))),
        ('everyEventsBodyHmacOk', bool(ev) and all(r['hmacOk'] for r in ev), '%d bodies' % len(ev)),
        ('noPageErrors', not errors, '; '.join(errors)[:300]),
    ]
    for name, ok, info in checks:
        print('%s %s: %s' % ('ok' if ok else 'FAIL', name, info))
    passed = all(ok for _, ok, _ in checks)
    out = {'scenario': 'ga_pending', 'pass': passed, 'checks': {n: ok for n, ok, _ in checks},
           'details': {n: info for n, _, info in checks}, 'notes': notes, 'errors': errors,
           'page1Calls': len(p1), 'page2Calls': len(p2), 'page3Calls': len(p3), 'page2Rows': len(got2),
           'page3Rows': len(got3), 'capPage2Delivered': len(order),
           'requests': [{k: v for k, v in r.items() if k not in ('body', 'uuids', 'designIds')} for r in stub.records]}
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, 'pending.json'), 'w') as f:
            json.dump(out, f, separators=(',', ':'))
    print('PASS' if passed else 'FAIL')
    return passed


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out')
    a = ap.parse_args()
    sys.exit(0 if run(a.out) else 1)
