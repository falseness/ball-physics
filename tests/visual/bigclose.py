"""telemetry_bigclose (TASK-286): a big queue at page close goes out by keepalive only.

The committed gameanalytics backend (index.html unchanged; navigator.webdriver = a test build) is pointed at a local
relay stub instead of stats.playdiplomacy.online: the served analytics/backends/gameanalytics.js has GA_COLLECTOR_HOST
set to the stub and the SDK's protocol set to http (test routes only). An init script tags every stub request the page
starts with its transport (?via=xhr | ?via=fetch&ka=0|1) and whether pagehide had fired (&after=0|1), and snapshots
the SDK's localStorage event store (GA::<game key>::ga_event) before any page script runs.

  page 1: boot, wait for the GA session, queue N_EVENTS design events, page.close(run_before_unload=True)
  page 2: same context (same localStorage): the rows left over at close are read from the snapshot, then the page
          runs until the stub got them (or WAIT_SENT s), then closes the same way.

Every stub request is recorded (phase, method, path, transport, keepalive, after pagehide, bytes, Authorization ==
HMAC-SHA256(secret, raw body) base64 as the SDK signs, event uuids / categories / session ids). The secret is read
from the backend file at run time and never written out. Writes OUT_DIR/bigclose.json (compact).
BUSY_PH=<ms> (env, TASK-322): page 1's pagehide starts with a busy-wait of that length (a late pagehide under load).
Pass: after pagehide 0 XHR /events; every /events
request is signed with the HMAC of its own body; more than 200 events queued after the burst (sent at close + left
over + TASK-318: the rows of an SDK timed send that left page 1 between the burst and the close, so a timer tick just
before the close does not fail the run);
session_end of page 1's session sent at close, first in its body (TASK-322: or, when page 1 sent no body after pagehide
because it was killed before its pagehide JS ran, left over in the saved store for page 2); keepalive bodies of the close
sum to <= 60000 bytes (all in flight at once: the bulk batch may go at beforeunload); page 1's session_end and the game's
pagehide-time rows (session:levels_seen, session:play_total) received exactly once; the rows left over are sent on page 2; every
event uuid received once (no duplicates); queued set == (sent at close) + (left over), disjoint, and every queued
uuid is received exactly once overall; all N_EVENTS design events received.
"""
import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import socket
import sys
import threading
import time
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND = os.path.join(ROOT, 'analytics', 'backends', 'gameanalytics.js')
N_EVENTS = 260
KEEPALIVE_MAX = 60000
QUIET = 1.5  # s without a stub request before a close counts as done
CAP = 15.0
WAIT_SENT = 40.0
BOOT_JS = "typeof bootComplete !== 'undefined' && bootComplete"
PAGEHIDE_IDS = ('session:levels_seen', 'session:play_total')
HOST_RE = re.compile(r"var GA_COLLECTOR_HOST = '[^']*'")


def keys():
    m = re.search(r"var GA_KEYS = \{gameKey: '([0-9a-f]*)', secretKey: '([0-9a-f]*)'\}", open(BACKEND).read())
    return m.group(1), m.group(2)


class Stub:
    def __init__(self, game_key, secret):
        self.game_key, self.secret = game_key, secret
        self.phase = 'page1'
        self.records = []
        self.lock = threading.Lock()
        self.last = time.time()
        self.drop = None  # TASK-290: record -> True: cut the connection without an answer
        stub = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def cors(self):
                self.send_header('Access-Control-Allow-Origin', '*')
                self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type, Content-Encoding')
                self.send_header('Access-Control-Allow-Methods', 'POST, GET, OPTIONS')

            def answer(self, code, body=b''):
                self.send_response(code)
                self.cors()
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self.answer(204)

            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(n)
                r = stub.record(self, body, n)
                if r.get('dropped'):
                    # TASK-290 (hidedrop.py): no answer, the connection is cut -> the page's fetch rejects
                    self.close_connection = True
                    with contextlib.suppress(OSError):
                        self.connection.shutdown(socket.SHUT_RDWR)
                    return
                if urlsplit(self.path).path.startswith('/r/'):
                    return self.answer(201, json.dumps({'server_ts': int(time.time()), 'configs': [], 'configs_hash': '',
                                                        'ab_id': '', 'ab_variant_id': ''}).encode())
                self.answer(200, b'{}')

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def record(self, h, body, want):
        u = urlsplit(h.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        auth = h.headers.get('Authorization') or ''
        sig = base64.b64encode(hmac.new(self.secret.encode(), body, hashlib.sha256).digest()).decode()
        r = {'phase': self.phase, 'method': h.command, 'path': u.path.replace(self.game_key, '<gameKey>'),
             'events': u.path == '/q/%s/e' % self.game_key, 'transport': q.get('via', '?'), 'keepalive': q.get('ka') == '1',
             'afterPagehide': q.get('after') == '1', 'bytes': len(body), 'contentLength': want, 'hmacOk': auth == sig,
             't': round(time.time(), 3)}
        if r['events']:
            try:
                ev = json.loads(body)
            except ValueError:
                ev = None
            r['uuids'] = [e.get('event_uuid') for e in ev] if isinstance(ev, list) else None
            r['categories'] = [e.get('category') for e in ev] if isinstance(ev, list) else None
            r['sessions'] = sorted({str(e.get('session_id')) for e in ev}) if isinstance(ev, list) else None
            r['designIds'] = [e.get('event_id') for e in ev if e.get('category') == 'design'] if isinstance(ev, list) else None
            # TASK-322: [category, event_id, session_id] per event (page 1's session_end and pagehide-time rows)
            r['evs'] = [[e.get('category'), e.get('event_id'), str(e.get('session_id'))] for e in ev] if isinstance(ev, list) else None
        r['dropped'] = bool(self.drop and self.drop(r))
        with self.lock:
            self.records.append(r)
            self.last = time.time()
        return r

    def quiet(self, start):
        # wait until no stub request for QUIET s (at most CAP s)
        while time.time() - start < CAP:
            if time.time() - max(self.last, start) >= QUIET:
                return round(time.time() - start, 2)
            time.sleep(0.05)
        return None


INIT_JS = r"""(() => {
  const STUB = '127.0.0.1:%(port)d';
  window.__bcAfter = 0;
  addEventListener('pagehide', () => { window.__bcAfter = 1 }, true);
  const tag = (u, via, ka) => u + (u.includes('?') ? '&' : '?') + 'via=' + via + '&ka=' + (ka ? 1 : 0) + '&after=' + window.__bcAfter;
  const of = window.fetch;
  window.fetch = function(u, o) {
    if (typeof u === 'string' && u.includes(STUB)) u = tag(u, 'fetch', o && o.keepalive);
    return of.call(this, u, o);
  };
  const oo = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function(m, u, ...rest) {
    if (typeof u === 'string' && u.includes(STUB)) u = tag(u, 'xhr', false);
    return oo.call(this, m, u, ...rest);
  };
  try { window.__bcStore = localStorage.getItem('GA::%(key)s::ga_event') } catch (e) { window.__bcStore = 'THROWS' }
})()"""

BUSY_PH_JS = r"""// TASK-322: BUSY_PH (env, ms; page 1 only): a busy-wait in a capture pagehide listener that runs before the game's
// pagehide handler, so a late pagehide under CPU load can be reproduced (Chrome kills the closing page ~0.5 s after
// beforeunload; artifacts/TASK-322/sweep_before.txt)
addEventListener('pagehide', () => { let first = false; try { first = %(ms)d > 0 && !localStorage.getItem('__bcPhDone'); if (first) localStorage.setItem('__bcPhDone', '1') } catch (e) {} if (first) { const t0 = performance.now(); while (performance.now() - t0 < %(ms)d) {} } }, true);"""

PROTO_JS = "try { gameanalytics.http.GAHTTPApi.instance.protocol = 'http' } catch (e) {}\n"


def close(page, stub, phase):
    stub.phase = phase
    start = time.time()
    closed = True
    try:
        with page.expect_event('close', timeout=CAP * 1000):
            page.close(run_before_unload=True)
    except Exception:
        closed = False
    return {'closeEvent': closed, 'quietAfter': stub.quiet(start)}


def run(browser, viewport, out_dir, static_handler):
    game_key, secret = keys()
    stub = Stub(game_key, secret)
    static = ThreadingHTTPServer(('127.0.0.1', 0), partial(static_handler, directory=ROOT))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % static.server_port
    errors, notes = [], {}

    def backend(route):
        resp = route.fetch()
        body = resp.text()
        if not HOST_RE.search(body):
            errors.append('GA_COLLECTOR_HOST line not found in the served backend')
        body = PROTO_JS + HOST_RE.sub("var GA_COLLECTOR_HOST = '127.0.0.1:%d'" % stub.port, body)
        route.fulfill(response=resp, body=body)

    ctx = browser.new_context(viewport=viewport)
    try:
        ctx.route('**/analytics/backends/gameanalytics.js', backend)
        if int(os.environ.get('BUSY_PH', '0')) > 0:  # first: its listener runs before every other pagehide listener
            ctx.add_init_script(BUSY_PH_JS % {'ms': int(os.environ['BUSY_PH'])})
        ctx.add_init_script(INIT_JS % {'port': stub.port, 'key': game_key})

        def page_errors(p, tag):
            p.on('pageerror', lambda e: errors.append('%s pageerror: %s' % (tag, e)))
            p.on('console', lambda m: errors.append('%s console: %s' % (tag, m.text)) if m.type == 'error' else None)
        # page 1: GA session, then a big queue, then close
        p1 = ctx.new_page()
        page_errors(p1, 'page1')
        p1.goto(url)
        p1.wait_for_function(BOOT_JS, timeout=20000)
        p1.wait_for_function("ANALYTICS_BACKEND.backendId === 'gameanalytics' && gameanalytics.state.GAState.sessionIsStarted()",
                             timeout=20000)
        # the backend goes live (sends instead of holding events in `pending`) on the tick after the SDK reports
        # its remote configs ready (the init answer)
        p1.wait_for_function("gameanalytics.GameAnalytics.isRemoteConfigsReady()", timeout=20000)
        p1.wait_for_timeout(500)
        s1 = p1.evaluate("gameanalytics.state.GAState.getSessionId()")
        notes['page1Build'] = p1.evaluate("gameanalytics.state.GAState.getBuild ? gameanalytics.state.GAState.getBuild() : null")
        notes['burstT'] = round(time.time(), 3)
        p1.evaluate("n => { for (let i = 0; i < n; i++) ANALYTICS_BACKEND.addDesignEvent('bigclose:e' + String(i).padStart(3, '0'), i) }",
                    N_EVENTS)
        # queued = in the SDK's event store: its GA-thread timer stores the add* tasks (~4 ms each, a localStorage save
        # per event), so a burst of N_EVENTS is stored ~1 s later; closing before that would test the SDK's task queue
        p1.wait_for_function("gameanalytics.threading.GAThreading.instance.taskQueue.length === 0", timeout=20000)
        notes['storedAtClose'] = p1.evaluate("gameanalytics.store.GAStore.instance.eventsStore.length")
        notes['close1'] = close(p1, stub, 'close')
        # page 2: the rows left over at close
        stub.phase = 'reopen'
        p2 = ctx.new_page()
        page_errors(p2, 'page2')
        p2.goto(url)
        raw = p2.evaluate("window.__bcStore")
        leftover = []
        if raw and raw != 'THROWS':
            for row in json.loads(raw):
                e = json.loads(unquote(base64.b64decode(row['event']).decode('utf-8')))  # the SDK base64s encodeURI(json)
                leftover.append({'uuid': e.get('event_uuid'), 'category': e.get('category'), 'session': e.get('session_id'),
                                 'status': row.get('status'), 'id': e.get('event_id')})
        left_ids = {r['uuid'] for r in leftover}
        p2.wait_for_function(BOOT_JS, timeout=20000)
        t0 = time.time()
        while time.time() - t0 < WAIT_SENT:
            got = {u for r in stub.records if r['phase'] == 'reopen' and r.get('uuids') for u in r['uuids']}
            if left_ids <= got:
                break
            p2.wait_for_timeout(250)
        notes['reopenWaitS'] = round(time.time() - t0, 2)
        notes['close2'] = close(p2, stub, 'close2')
    finally:
        try:
            ctx.close()
        except Exception as e:
            errors.append('context close: %s' % e)
        static.shutdown()
        stub.server.shutdown()

    recs = stub.records
    s1_end_left = any(r['category'] == 'session_end' and str(r['session']) == str(s1) for r in leftover)
    ev = [r for r in recs if r['events']]
    p1_after = [r for r in recs if r['phase'] == 'close' or (r['phase'] == 'page1' and r['afterPagehide'])]
    xhr_after = [r for r in p1_after if r['events'] and r['transport'] == 'xhr']
    ka_close = [r for r in p1_after if r['events'] and r['keepalive']]
    ka_after = [r for r in ka_close if r['afterPagehide']]  # the hide flush (visibilitychange) comes before pagehide
    ka_bytes = sum(r['bytes'] for r in ka_after)
    nonka_close = [r for r in p1_after if r['events'] and not r['keepalive']]
    bad_sig = [i for i, r in enumerate(recs) if r['events'] and not r['hmacOk']]
    short = [i for i, r in enumerate(recs) if r['bytes'] != r['contentLength']]
    all_uuids = [u for r in ev for u in (r.get('uuids') or [])]
    dup = sorted({u for u in all_uuids if all_uuids.count(u) > 1})
    sent_close = [u for r in ka_close for u in (r.get('uuids') or [])]
    sent_reopen = {u for r in ev if r['phase'] == 'reopen' for u in (r.get('uuids') or [])}
    queued = set(sent_close) | left_ids
    received = set(all_uuids)
    before_close = {u for r in ev if r['phase'] == 'page1' and not r['afterPagehide'] for u in (r.get('uuids') or [])}
    # TASK-318: page 1 /events requests after the burst (the SDK's 8 s timer can fire between it and the close)
    burst_reqs = [r for r in ev if r['phase'] == 'page1' and r['t'] >= notes['burstT']]
    burst_sent = {u for r in burst_reqs for u in (r.get('uuids') or [])}
    design_ids = [d for r in ev for d in (r.get('designIds') or []) if d.startswith('bigclose:')]
    want_ids = ['bigclose:e%03d' % i for i in range(N_EVENTS)]
    first_cat = [r['categories'][0] if r.get('categories') else None for r in ka_close]
    end_sent = [r for r in ka_close if r.get('categories') and 'session_end' in r['categories']
                and s1 in (r.get('sessions') or [])]
    close_idx = sorted(int(d.split('e')[-1]) for r in ka_close for d in (r.get('designIds') or []) if d.startswith('bigclose:'))
    # newest first: the burst rows sent at close or (TASK-318) by a timer tick just before it are all newer than the
    # rows left over
    newest_idx = sorted(close_idx + [int(d.split('e')[-1]) for r in burst_reqs for d in (r.get('designIds') or [])
                                     if d.startswith('bigclose:')])
    # TASK-322: page 1's session_end and the game's pagehide-time rows (TELEMETRY.pageHide: session:levels_seen,
    # session:play_total) each received exactly once, at close or on the next visit (a page killed before its pagehide
    # handler ran must have stored them earlier)
    p1_end = {}
    for r in ev:
        for cat, eid, sid in r.get('evs') or []:
            if sid == str(s1) and (cat == 'session_end' or eid in PAGEHIDE_IDS):
                p1_end.setdefault(eid if cat != 'session_end' else 'session_end', []).append(r['phase'])
    left_idx = sorted(int(r['id'].split('e')[-1]) for r in leftover if str(r['id']).startswith('bigclose:'))
    checks = {
        'xhrEventsAfterPagehide0': not xhr_after,
        'onlyKeepaliveEventsAtClose': not nonka_close and bool(ka_close),
        # TASK-322: every keepalive body of page 1's close is in flight at once (the bulk batch may go at
        # beforeunload, before pagehide), so their sum is what the 64 KiB browser limit applies to
        'keepaliveBytesAtCloseLe60000': bool(ka_close) and sum(r['bytes'] for r in ka_close) <= KEEPALIVE_MAX,
        'everyEventsRequestHmacOk': not bad_sig and bool(ev),
        'noShortBody': not short,
        'queuedOver200': len(queued | burst_sent) > 200,
        # TASK-322: a page killed before any of its pagehide JS ran (BUSY_PH, or a late pagehide under load) sends no
        # body after pagehide: then page 1's session_end must be in the saved store (left over, sent on the next
        # visit), not regenerated by the SDK there
        'sessionEndSentAtCloseFirst': (bool(end_sent) and all(r['categories'][0] == 'session_end' for r in end_sent))
                                      if ka_after else (not end_sent and s1_end_left),
        'newestRowsSentAtClose': bool(newest_idx) and (not left_idx or max(left_idx) < min(newest_idx)),
        'leftoverNonEmpty': bool(left_ids),
        'leftoverStatusNew': all(r['status'] == 'new' for r in leftover),
        'leftoverDisjointFromClose': not (left_ids & set(sent_close)),
        'leftoverSentOnReopen': left_ids <= sent_reopen,
        'noDuplicateUuids': not dup,
        'queuedAllReceivedOnce': queued <= received and not (queued & before_close),
        'allDesignEventsReceivedOnce': sorted(design_ids) == want_ids,
        'noPageErrors': not errors,
        'pagehideRowsReceivedOnce': all(len(p1_end.get(k, [])) == 1 for k in ('session_end',) + PAGEHIDE_IDS),
    }
    out = {
        'scenario': 'telemetry_bigclose', 'stubPort': stub.port, 'nEvents': N_EVENTS, 'keepaliveMax': KEEPALIVE_MAX,
        'pass': all(checks.values()), 'checks': checks,
        'counts': {'requests': len(recs), 'eventsRequests': len(ev), 'xhrEventsAfterPagehide': len(xhr_after),
                   'keepaliveAtClose': len(ka_close), 'keepaliveAfterPagehide': len(ka_after),
                   'keepaliveBytesAfterPagehide': ka_bytes, 'keepaliveBytesAtClose': sum(r['bytes'] for r in ka_close),
                   'keepaliveBodies': [[r['bytes'], r['afterPagehide']] for r in ka_close], 'firstCategoryPerKeepalive': first_cat,
                   'sentAtClose': len(sent_close), 'leftover': len(left_ids), 'queued': len(queued),
                   'sentAfterBurstBeforeClose': len(burst_sent),
                   'sentBeforeClose': len(before_close), 'sentOnReopen': len(sent_reopen), 'receivedUnique': len(received),
                   'receivedTotal': len(all_uuids), 'duplicates': len(dup), 'designReceived': len(design_ids),
                   'closeDesignIdx': [close_idx[0], close_idx[-1]] if close_idx else None,
                   'leftoverDesignIdx': [left_idx[0], left_idx[-1]] if left_idx else None,
                   'hmacBad': len(bad_sig), 'page1EndRows': p1_end},
        'notes': notes, 'errors': errors,
        'requests': [{k: v for k, v in r.items() if k not in ('uuids', 'designIds', 'evs')} | ({'nEvents': len(r['uuids'])} if r.get('uuids') else {})
                     for r in recs],
        'leftover': [[r['uuid'], r['category'], r['status']] for r in leftover],
        'sentAtCloseUuids': sent_close, 'sentOnReopenUuids': sorted(sent_reopen), 'duplicateUuids': dup,
    }
    with open(os.path.join(out_dir, 'bigclose.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    return out
