"""telemetry_hidedrop (TASK-290): a hide-flush keepalive that gets no answer is retried by the SDK, never lost.

Same setup as bigclose.py (the committed gameanalytics backend pointed at its local relay stub, every stub request
tagged with its transport). The page boots, the GA session goes live, N_EVENTS design events are queued, then the tab
goes hidden (visibilitychange: telemetry runs ANALYTICS.flush() -> /events by fetch(keepalive)). While hidden the stub
cuts every keepalive /events connection without an answer (the fetch rejects -> NoResponse to the SDK). The tab is
shown again and the stub answers normally: the rows of the dropped batch must come back to the SDK store as 'new'
and go out on its next timed send.
Pass: droppedRows > 0 (all from keepalive fetches); after the drop every dropped row is back in the store; every
dropped row is received later in an answered request; no uuid received twice (answered requests); every queued
design event received exactly once; no page errors. Writes OUT_DIR/hidedrop.json (compact).
"""
import json
import os
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer

import bigclose as bc

N_EVENTS = 40
WAIT_DROP = 8.0
WAIT_RESENT = 30.0
HIDE_JS = """() => { Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'hidden'});
    Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
    document.dispatchEvent(new Event('visibilitychange')) }"""
SHOW_JS = """() => { delete document.visibilityState; delete document.hidden;
    document.dispatchEvent(new Event('visibilitychange')) }"""
# uuid and status of every row in the SDK's in-memory event store
STORE_JS = """() => gameanalytics.store.GAStore.instance.eventsStore.map(r => {
    let e = {}; try { e = JSON.parse(decodeURIComponent(atob(r.event))) } catch (x) {}
    return [e.event_uuid, r.status] })"""


def run(browser, viewport, out_dir, static_handler):
    game_key, secret = bc.keys()
    stub = bc.Stub(game_key, secret)
    stub.drop = lambda r: r['phase'] == 'hidden' and r['events'] and r['keepalive']
    static = ThreadingHTTPServer(('127.0.0.1', 0), partial(static_handler, directory=bc.ROOT))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % static.server_port
    errors, notes, cut_logs = [], {}, []

    def backend(route):
        resp = route.fetch()
        body = resp.text()
        if not bc.HOST_RE.search(body):
            errors.append('GA_COLLECTOR_HOST line not found in the served backend')
        body = bc.PROTO_JS + bc.HOST_RE.sub("var GA_COLLECTOR_HOST = '127.0.0.1:%d'" % stub.port, body)
        route.fulfill(response=resp, body=body)

    ctx = browser.new_context(viewport=viewport)
    store_after = []
    try:
        ctx.route('**/analytics/backends/gameanalytics.js', backend)
        ctx.add_init_script(bc.INIT_JS % {'port': stub.port, 'key': game_key})
        p = ctx.new_page()
        p.on('pageerror', lambda e: errors.append('pageerror: %s' % e))
        # the cut connection itself logs 'Failed to load resource: net::ERR_EMPTY_RESPONSE' (expected, counted apart)
        p.on('console', lambda m: (cut_logs if 'ERR_EMPTY_RESPONSE' in m.text and stub.phase == 'hidden' else errors)
             .append('console: %s' % m.text) if m.type == 'error' else None)
        p.goto(url)
        p.wait_for_function(bc.BOOT_JS, timeout=20000)
        p.wait_for_function("ANALYTICS_BACKEND.backendId === 'gameanalytics' && gameanalytics.state.GAState.sessionIsStarted()"
                            " && gameanalytics.GameAnalytics.isRemoteConfigsReady()", timeout=20000)
        p.wait_for_timeout(500)
        p.evaluate("n => { for (let i = 0; i < n; i++) ANALYTICS_BACKEND.addDesignEvent('hidedrop:e' + String(i).padStart(3, '0'), i) }",
                   N_EVENTS)
        p.wait_for_function("gameanalytics.threading.GAThreading.instance.taskQueue.length === 0", timeout=20000)
        # hidden: the flush keepalive is cut by the stub
        stub.phase = 'hidden'
        p.evaluate(HIDE_JS)
        t0 = time.time()
        while time.time() - t0 < WAIT_DROP and not any(r['dropped'] for r in stub.records):
            p.wait_for_timeout(100)
        p.wait_for_timeout(1000)  # the fetch rejection reaches the backend (restore)
        notes['dropWaitS'] = round(time.time() - t0, 2)
        store_after = p.evaluate(STORE_JS)
        # visible again, the stub answers
        stub.phase = 'visible'
        p.evaluate(SHOW_JS)
        dropped = {u for r in stub.records if r['dropped'] for u in (r.get('uuids') or [])}
        t0 = time.time()
        while time.time() - t0 < WAIT_RESENT:
            got = {u for r in stub.records if r['phase'] == 'visible' and not r['dropped'] for u in (r.get('uuids') or [])}
            if dropped and dropped <= got:
                break
            p.wait_for_timeout(250)
        notes['resentWaitS'] = round(time.time() - t0, 2)
        p.wait_for_timeout(500)
    finally:
        try:
            ctx.close()
        except Exception as e:
            errors.append('context close: %s' % e)
        static.shutdown()
        stub.server.shutdown()

    recs = stub.records
    ev = [r for r in recs if r['events']]
    drops = [r for r in ev if r['dropped']]
    dropped = {u for r in drops for u in (r.get('uuids') or [])}
    answered = [r for r in ev if not r['dropped']]
    all_uuids = [u for r in answered for u in (r.get('uuids') or [])]
    dup = sorted({u for u in all_uuids if all_uuids.count(u) > 1})
    later = {u for r in answered if r['phase'] == 'visible' for u in (r.get('uuids') or [])}
    in_store_new = {u for u, s in store_after if s == 'new'}
    design = [d for r in answered for d in (r.get('designIds') or []) if d.startswith('hidedrop:')]
    want = ['hidedrop:e%03d' % i for i in range(N_EVENTS)]
    checks = {
        'droppedRowsOver0': bool(dropped),
        'droppedAllKeepaliveFetch': bool(drops) and all(r['keepalive'] and r['transport'] == 'fetch' for r in drops),
        'droppedBackInStoreAsNew': bool(dropped) and dropped <= in_store_new,
        'droppedAllReceivedLater': bool(dropped) and dropped <= later,
        'noDuplicateUuids': not dup,
        'allDesignEventsReceivedOnce': sorted(design) == want,
        'everyEventsRequestHmacOk': all(r['hmacOk'] for r in ev) and bool(ev),
        'noPageErrors': not errors,
    }
    out = {
        'scenario': 'telemetry_hidedrop', 'nEvents': N_EVENTS, 'pass': all(checks.values()), 'checks': checks,
        'counts': {'eventsRequests': len(ev), 'droppedRequests': len(drops), 'droppedRows': len(dropped),
                   'droppedReceivedLater': len(dropped & later), 'droppedBackInStore': len(dropped & in_store_new),
                   'storeAfterDrop': len(store_after), 'receivedUnique': len(set(all_uuids)), 'receivedTotal': len(all_uuids),
                   'duplicates': len(dup), 'designReceived': len(design)},
        'requests': [[r['phase'], r['transport'], r['keepalive'], r['dropped'], len(r.get('uuids') or [])] for r in ev],
        'notes': notes, 'errors': errors, 'cutConnectionLogs': len(cut_logs), 'duplicateUuids': dup,
    }
    with open(os.path.join(out_dir, 'hidedrop.json'), 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    return out
