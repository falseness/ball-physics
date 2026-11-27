"""Shut a game browser down without cutting its GameAnalytics uploads (TASK-284).

The committed gameanalytics backend posts to the relay (stats.playdiplomacy.online) on the SDK's timer by XHR and, when
the page goes away, by fetch(keepalive) from its pagehide handler. A test that closes the page (or the browser) while
such a POST is still uploading leaves the relay a short or empty body; GameAnalytics signs the raw body (HMAC), so the
relay's copy is answered 401. Playwright reports nothing about a request started while the page unloads, so this helper
launches Chromium with a NetLog (--log-net-log, a temp file read as it grows) and watches every request to the relay host
in it, including the keepalive ones that outlive the page.

    browser = ga_close.launch(pw.chromium)          # chromium.launch(**kw) + the NetLog
    ga_close.close_page(page)                       # instead of page.close()
    ga_close.close_context(context)                 # instead of context.close()
    ga_close.close_browser(browser)                 # instead of browser.close()

close_page: (0) wait for the relay requests already in flight (an SDK timer XHR would be cut by the unload),
(1) page.close(run_before_unload=True) so pagehide fires and the game flushes, then wait for the page's close event,
(2) wait until every relay request has a response or failed and none started for QUIET s, at most CAP s each wait;
requests still pending at the cap are logged (stderr) with method, url and bytes uploaded / total.
close_browser runs close_page on every page still open, then closes the browser and removes the NetLog.
A browser not launched here has no NetLog: the waits are skipped (logged once).
STATS sums every close (pages, relay requests seen, waits, pending at the cap) for a tool's own report.
"""
import json
import os
import shutil
import sys
import tempfile
import time
from urllib.parse import urlsplit

RELAY_HOST = 'stats.playdiplomacy.online'
CAP = 10.0  # s, per wait
QUIET = 0.5  # s with no relay request alive before a wait ends
POLL = 0.05
POKE_EVERY = 0.25  # s between NetLog flush pokes while a relay request looks alive
POKE_URL = 'http://127.0.0.1:9/'  # discard port: refused at once, never the relay
STATS = {'pages': 0, 'relayRequests': 0, 'waits': 0, 'waitSeconds': 0.0, 'capHits': 0, 'pendingAtCap': [],
         'noNetlog': 0}
_WATCH = {}  # id(browser) -> NetLog


def _log(msg):
    print('ga_close: ' + msg, file=sys.stderr, flush=True)


class NetLog:
    """Relay-host URL requests of a Chromium NetLog file, read incrementally as Chromium streams it."""

    def __init__(self, path, host=RELAY_HOST, poke=None):
        self.path, self.host, self.poke = path, host, poke
        self.off, self.tail, self.types = 0, '', None
        self.alive, self.done = {}, []  # source id -> request; finished requests
        self.last_start = 0.0

    def _event(self, e):
        name = self.types.get(e.get('type'))
        sid = (e.get('source') or {}).get('id')
        params = e.get('params') or {}
        if name == 'REQUEST_ALIVE' and e.get('phase') == 1:
            url = params.get('url', '')
            if (urlsplit(url).hostname or '') == self.host:
                self.alive[sid] = {'url': url, 'method': None, 'status': None, 'total': None, 'sent': False,
                                   'error': None, 't0': time.time()}
                self.last_start = time.time()
                STATS['relayRequests'] += 1
            return
        r = self.alive.get(sid)
        if r is None:
            return
        if name == 'URL_REQUEST_START_JOB' and e.get('phase') == 1:
            r['method'] = params.get('method')
        elif name == 'UPLOAD_DATA_STREAM_INIT' and e.get('phase') == 2:
            r['total'] = params.get('total_size')
        elif name == 'HTTP_TRANSACTION_SEND_REQUEST' and e.get('phase') == 2:
            r['sent'] = True  # headers and the whole body are out
        elif name == 'HTTP_TRANSACTION_READ_RESPONSE_HEADERS':
            h = params.get('headers') or ['']
            try:
                r['status'] = int(h[0].split()[1])
            except (IndexError, ValueError):
                pass
        elif name in ('CANCELLED', 'FAILED'):
            r['error'] = name if name == 'CANCELLED' else params.get('net_error')
        elif name == 'REQUEST_ALIVE' and e.get('phase') == 2:
            self.done.append(self.alive.pop(sid))

    def poll(self):
        try:
            with open(self.path, encoding='utf-8', errors='replace') as f:
                f.seek(self.off)
                chunk = f.read()
                self.off = f.tell()
        except OSError:
            return
        text = self.tail + chunk
        lines = text.split('\n')
        self.tail = lines.pop()  # incomplete last line
        for ln in lines:
            if self.types is None:
                if ln.startswith('{"constants"'):
                    c = json.loads(ln.rstrip().rstrip(',') + '}')['constants']
                    self.types = {v: k for k, v in c['logEventTypes'].items()}
                continue
            ln = ln.rstrip().rstrip(',')
            if not ln.startswith('{'):
                continue
            try:
                self._event(json.loads(ln))
            except ValueError:
                pass

    def wait_idle(self, cap=CAP, quiet=QUIET, label=''):
        """Until no relay request is alive for `quiet` s (or `cap` s passed); returns the requests still alive."""
        t0 = time.time()
        idle_since = None
        poked = 0.0
        while True:
            now = time.time()
            if self.poke and now - poked >= POKE_EVERY and (self.alive or poked == 0.0):
                # Chromium writes NetLog events in batches of 15: a request that ended while the browser is otherwise
                # quiet stays unwritten until more events come. A refused local request adds ~20, so every relay
                # event before it is on disk once the poke's own events are.
                self.poke()
                poked = now
            self.poll()
            now = time.time()
            if self.alive:
                idle_since = None
            elif idle_since is None:
                idle_since = now
            if idle_since is not None and now - idle_since >= quiet and now - self.last_start >= quiet:
                break
            if now - t0 >= cap:
                break
            time.sleep(POLL)
        STATS['waits'] += 1
        STATS['waitSeconds'] = round(STATS['waitSeconds'] + time.time() - t0, 3)
        pending = list(self.alive.values())
        if pending:
            STATS['capHits'] += 1
            rows = ['%s %s uploaded=%s total=%s' % (r['method'], r['url'], r['sent'], r['total']) for r in pending]
            STATS['pendingAtCap'] += rows
            _log('%d relay request(s) still pending after %.0f s%s: %s' % (len(pending), cap, label and ' (' + label + ')',
                                                                            '; '.join(rows)))
        return pending


def launch(chromium, **kw):
    """chromium.launch(**kw) with a NetLog in a temp dir (removed by close_browser)."""
    d = tempfile.mkdtemp(prefix='ga_close_')
    path = os.path.join(d, 'netlog.json')
    kw['args'] = list(kw.get('args') or []) + ['--log-net-log=' + path, '--net-log-capture-mode=Default']
    browser = chromium.launch(**kw)
    poker = {}

    def poke():
        # a page of its own (about:blank, own context), so it works after the game page closed
        try:
            if 'page' not in poker:
                poker['ctx'] = browser.new_context()
                poker['page'] = poker['ctx'].new_page()
            poker['page'].evaluate("u => { fetch(u, {mode: 'no-cors'}).catch(() => 0) }", POKE_URL)
        except Exception as e:
            _log('netlog poke failed: %s' % type(e).__name__)
    nl = NetLog(path, poke=poke)
    nl.poker = poker
    _WATCH[id(browser)] = nl
    return browser


def _netlog(browser):
    nl = _WATCH.get(id(browser)) if browser is not None else None
    if nl is None:
        if not STATS['noNetlog']:
            _log('browser not launched by ga_close.launch: relay requests are not watched')
        STATS['noNetlog'] += 1
    return nl


def close_page(page, cap=CAP):
    """(0) in-flight relay requests answer, (1) close with runBeforeUnload (pagehide: the game flushes), (2) the
    relay requests started by then answer or fail; each wait at most `cap` s."""
    if page.is_closed():
        return
    STATS['pages'] += 1
    nl = _netlog(page.context.browser)
    if nl:
        nl.wait_idle(cap, label='before close')
    url = page.url
    page.once('dialog', lambda d: d.accept())  # a beforeunload prompt must not keep the page open
    try:
        with page.expect_event('close', timeout=cap * 1000):  # subscribed before the close, so no race
            page.close(run_before_unload=True)
    except Exception as e:
        _log('page %s did not close by runBeforeUnload in %.0f s (%s): closing it' % (url, cap, type(e).__name__))
        if not page.is_closed():
            page.close()
    if nl:
        nl.wait_idle(cap, label='after close')


def close_context(context, cap=CAP):
    for p in list(context.pages):
        close_page(p, cap)
    context.close()


def close_browser(browser, cap=CAP):
    """close_page for every open page, a last wait, then browser.close() and the NetLog removed."""
    try:
        nl = _WATCH.get(id(browser))
        own = nl.poker.get('ctx') if nl else None
        for ctx in list(browser.contexts):
            if ctx is own:
                continue
            for p in list(ctx.pages):
                close_page(p, cap)
        if nl:
            nl.wait_idle(cap, label='before browser close')
    finally:
        nl = _WATCH.pop(id(browser), None)
        browser.close()
        if nl:
            shutil.rmtree(os.path.dirname(nl.path), ignore_errors=True)
