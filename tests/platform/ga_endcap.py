#!/usr/bin/env python3
"""ga_endcap (TASK-319): a session_end row over 24 h goes out with its length capped at GA's limit.

GameAnalytics answers HTTP 400 to a whole /events batch holding a session_end whose length is over 86400 s (probed
through the relay: artifacts/TASK-319/probe.json), and the SDK does not resend after a 400. The committed gameanalytics
backend (navigator.webdriver = a 'test-' build) is pointed at a local relay stub (tests/visual/bigclose.py's Stub,
INIT_JS and backend rewrite). Once the GA session is live, the page puts into the SDK's event store, as the SDK stores
rows: one session_end row of a stale session with length 100000 and 3 design rows; then the page is closed with
run_before_unload (pagehide: the close batch). Assertions (each printed as 'ok|FAIL <name>: ...'):
  one stub /events body holds the stale session_end and all 3 design rows; that session_end's length == MAX (86400);
  its other fields are unchanged; each design row equals the stored JSON; every /events body is HMAC-signed.
Prints PASS / FAIL last; exit 0 = PASS. --out DIR: endcap.json (compact).
--live: no stub; the 'test-' build sends to the relay (stats.playdiplomacy.online), the page is closed by
tests/platform/ga_close.py (waits for the relay requests), then the relay tap (/var/lib/ga-tap, run on the relay host)
is searched for the record(s) holding the stale session_end: status 200, its length == MAX, and every event uuid the
page put in the store found in a status-200 record. Writes live.json.
"""
import argparse
import json
import os
import sys
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'platform'))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'visual'))
import bigclose  # noqa: E402
import test_analytics as ta  # noqa: E402

MAX = 86400
STALE_LENGTH = 100000
N_DESIGN = 3

INSERT_JS = r"""([length, n]) => {
  const ga = gameanalytics, st = ga.state.GAState, store = ga.store.GAStore, kinds = ga.store.EGAStore;
  const utils = ga.utilities.GAUtilities;
  const uuid = () => typeof utils.createGuid === 'function' ? utils.createGuid() : String(Math.random()).slice(2);
  const add = fields => {
    const ev = Object.assign(st.getEventAnnotations(), fields);
    store.insert(kinds.Events, {status: 'new', category: ev.category, session_id: ev.session_id,
      client_ts: ev.client_ts, event: utils.encode64(JSON.stringify(ev))});
    return ev;
  };
  const stale = add({category: 'session_end', session_id: uuid(), length: length});
  const design = [];
  for (let i = 0; i < n; i++) design.push(add({category: 'design', event_id: 'endcap:d' + i, value: i}));
  return {stale, design};
}"""


SENT_JS = r"""(() => {
  const isE = u => typeof u === 'string' && u.endsWith('/%(key)s/e');
  const of = window.fetch;
  window.fetch = function(u, o) {
    if (isE(u) && o && typeof o.body === 'string') window.__endcapSent(o.body);
    return of.apply(this, arguments);
  };
  const oo = XMLHttpRequest.prototype.open, os = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function(m, u) { this.__e = isE(u); return oo.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function(b) {
    if (this.__e && typeof b === 'string') window.__endcapSent(b);
    return os.apply(this, arguments);
  };
})()"""


class BodyStub(bigclose.Stub):
    def record(self, h, body, want):
        r = super().record(h, body, want)
        if r['events']:
            try:
                r['body'] = json.loads(body)
            except ValueError:
                r['body'] = None
        return r


def tap_records(uuids, game_key, tap_dir='/var/lib/ga-tap'):
    import datetime
    now = datetime.datetime.utcnow()
    recs = []
    for d in (now - datetime.timedelta(days=1), now, now + datetime.timedelta(days=1)):
        path = os.path.join(tap_dir, 'events-%s-%s.jsonl' % (game_key, d.strftime('%Y-%m-%d')))
        if not os.path.exists(path):
            continue
        with open(path, 'rb') as f:
            f.seek(max(0, os.path.getsize(path) - 30_000_000))
            for ln in f:
                if any(u.encode() in ln for u in uuids):
                    try:
                        recs.append(json.loads(ln))
                    except ValueError:
                        pass
    return recs


def run_live(out_dir):
    from playwright.sync_api import sync_playwright
    import ga_close
    game_key, _ = bigclose.keys()
    static = ThreadingHTTPServer(('127.0.0.1', 0), partial(ta.QuietHandler, directory=ROOT))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % static.server_port
    errors, notes = [], {}
    with sync_playwright() as pw:
        browser = ga_close.launch(pw.chromium)
        try:
            ctx = browser.new_context(viewport={'width': 1280, 'height': 720})
            p = ctx.new_page()
            p.on('pageerror', lambda e: errors.append('pageerror: %s' % e))

            # every /events body the page hands to fetch/XHR (incl. the pagehide keepalive, which Playwright's
            # request events miss), reported through a binding
            page_sent = []

            def seen(source, body):
                try:
                    page_sent.extend(e.get('event_uuid') for e in json.loads(body or '[]'))
                except (ValueError, AttributeError):
                    errors.append('unparsed /events body')
            ctx.expose_binding('__endcapSent', seen)
            ctx.add_init_script(SENT_JS % {'key': game_key})
            p.goto(url)
            p.wait_for_function(bigclose.BOOT_JS, timeout=20000)
            p.wait_for_function("ANALYTICS_BACKEND.backendId === 'gameanalytics' && "
                                "gameanalytics.state.GAState.sessionIsStarted()", timeout=20000)
            p.wait_for_function("gameanalytics.GameAnalytics.isRemoteConfigsReady()", timeout=20000)
            p.wait_for_timeout(500)
            notes['build'] = p.evaluate("gameanalytics.state.GAState.getBuild()")
            notes['session'] = p.evaluate("gameanalytics.state.GAState.getSessionId()")
            notes['t0'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
            stored = p.evaluate(INSERT_JS, [STALE_LENGTH, N_DESIGN])
            ga_close.close_page(p)
        finally:
            ga_close.close_browser(browser)
            static.shutdown()
    notes['closeStats'] = {k: ga_close.STATS[k] for k in ('pages', 'relayRequests', 'capHits', 'pendingAtCap')}
    stale, design = stored['stale'], stored['design']
    injected = [stale['event_uuid']] + [d['event_uuid'] for d in design]
    sent = injected + [u for u in dict.fromkeys(page_sent) if u not in injected]
    notes['pageSentEvents'] = len(page_sent)
    recs = []
    for _ in range(20):
        time.sleep(1)
        recs = tap_records(sent, game_key)
        if {u for r in recs for e in (r.get('body') or []) if isinstance(e, dict) for u in [e.get('event_uuid')]} >= set(sent):
            break
    holding = [r for r in recs if any(isinstance(e, dict) and e.get('event_uuid') == stale['event_uuid']
                                      for e in (r.get('body') or []))]
    ok200 = {e.get('event_uuid') for r in recs if r.get('status') == 200 for e in (r.get('body') or []) if isinstance(e, dict)}
    end_rows = [e for r in holding for e in r['body'] if e.get('event_uuid') == stale['event_uuid']]
    checks = [
        ('tapHasStaleSessionEnd', bool(holding), '%d record(s)' % len(holding)),
        ('status200', bool(holding) and all(r.get('status') == 200 for r in holding),
         'statuses %s' % [r.get('status') for r in holding]),
        ('sessionEndLengthIsMAX', bool(end_rows) and all(e.get('length') == MAX for e in end_rows),
         'lengths %s' % [e.get('length') for e in end_rows]),
        ('injectedSeenInPageRequests', set(injected) <= set(page_sent), '%d/%d' % (len(set(injected) & set(page_sent)), len(injected))),
        ('everySentUuidIn200Record', set(sent) <= ok200, '%d/%d' % (len(set(sent) & ok200), len(sent))),
        ('everyTapRecordStatus200', bool(recs) and all(r.get('status') == 200 for r in recs),
         'statuses %s' % [r.get('status') for r in recs]),
        ('testBuild', str(notes.get('build', '')).startswith('test-'), str(notes.get('build'))),
        ('noPageErrors', not errors, '; '.join(errors)[:300]),
    ]
    for name, ok, info in checks:
        print('%s %s: %s' % ('ok' if ok else 'FAIL', name, info))
    passed = all(ok for _, ok, _ in checks)
    out = {'scenario': 'ga_endcap_live', 'max': MAX, 'staleLength': STALE_LENGTH, 'pass': passed,
           'checks': {n: ok for n, ok, _ in checks}, 'notes': notes, 'errors': errors, 'sentUuids': sent,
           'tapRecords': [{'ts': r.get('ts'), 'test': r.get('test'), 'path': str(r.get('path')).replace(game_key, '<gameKey>'),
                           'status': r.get('status'), 'nEvents': len(r.get('body') or []),
                           'events': [{k: e.get(k) for k in ('event_uuid', 'category', 'event_id', 'length', 'session_id', 'build')
                                       if k in e} for e in (r.get('body') or []) if isinstance(e, dict)]} for r in recs]}
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, 'live.json'), 'w') as f:
            json.dump(out, f, separators=(',', ':'))
    print('PASS' if passed else 'FAIL')
    return passed


def run(out_dir):
    from playwright.sync_api import sync_playwright
    game_key, secret = bigclose.keys()
    stub = BodyStub(game_key, secret)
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
            p.wait_for_timeout(500)
            notes['build'] = p.evaluate("gameanalytics.state.GAState.getBuild ? gameanalytics.state.GAState.getBuild() : null")
            stored = p.evaluate(INSERT_JS, [STALE_LENGTH, N_DESIGN])
            notes['close'] = bigclose.close(p, stub, 'close')
            ctx.close()
        finally:
            browser.close()
            static.shutdown()
            stub.server.shutdown()

    stale, design = stored['stale'], stored['design']
    ev = [r for r in stub.records if r['events']]
    holding = [r for r in ev if any(e.get('event_uuid') == stale['event_uuid'] for e in (r.get('body') or []))]
    body = holding[0]['body'] if len(holding) == 1 else []
    by_uuid = {e.get('event_uuid'): e for e in body}
    got_end = by_uuid.get(stale['event_uuid'], {})
    want_end = dict(stale, length=MAX)
    checks = [
        ('stubGotOneBodyWithStaleSessionEnd', len(holding) == 1, 'bodies holding it: %d' % len(holding)),
        ('sessionEndLengthIsMAX', got_end.get('length') == MAX, 'length %s (stored %s, MAX %d)'
         % (got_end.get('length'), stale['length'], MAX)),
        ('sessionEndOtherFieldsUnchanged', bool(got_end) and got_end == want_end,
         'diff keys %s' % sorted(k for k in set(got_end) | set(want_end) if got_end.get(k) != want_end.get(k))),
        ('allDesignRowsInThatBody', all(d['event_uuid'] in by_uuid for d in design),
         '%d/%d' % (sum(d['event_uuid'] in by_uuid for d in design), len(design))),
        ('designRowsUnchanged', all(by_uuid.get(d['event_uuid']) == d for d in design),
         'equal %d/%d' % (sum(by_uuid.get(d['event_uuid']) == d for d in design), len(design))),
        ('everyEventsBodyHmacOk', bool(ev) and all(r['hmacOk'] for r in ev), '%d bodies' % len(ev)),
        ('noPageErrors', not errors, '; '.join(errors)[:300]),
    ]
    for name, ok, info in checks:
        print('%s %s: %s' % ('ok' if ok else 'FAIL', name, info))
    passed = all(ok for _, ok, _ in checks)
    out = {'scenario': 'ga_endcap', 'max': MAX, 'staleLength': STALE_LENGTH, 'pass': passed,
           'checks': {n: ok for n, ok, _ in checks}, 'notes': notes, 'errors': errors,
           'storedSessionEnd': stale, 'receivedSessionEnd': got_end,
           'designUuids': [d['event_uuid'] for d in design],
           'requests': [{k: v for k, v in r.items() if k not in ('body', 'uuids', 'designIds')} for r in stub.records],
           'holdingBodyCategories': [e.get('category') for e in body]}
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, 'endcap.json'), 'w') as f:
            json.dump(out, f, separators=(',', ':'))
    print('PASS' if passed else 'FAIL')
    return passed


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out')
    ap.add_argument('--live', action='store_true')
    a = ap.parse_args()
    sys.exit(0 if (run_live if a.live else run)(a.out) else 1)
