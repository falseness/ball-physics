// GameAnalytics analytics backend (itch.io and Y8 builds: GamePix and Playgama
// forbid third-party analytics, see docs/platform-sdk.md). Same inner
// methods as none.js; analytics.js (the ANALYTICS facade) has already
// sanitized every argument. Needs the vendored SDK
// analytics/vendor/GameAnalytics.min.js (v5.0.0, MIT) loaded before it.
//
// The GameAnalytics keys of the game "ball-physics" are committed in GA_KEYS
// below (the browser SDK signs requests in the client; see
// docs/telemetry.md). Without both keys (or without the SDK) every method is
// a no-op. Nothing here ever throws into the game.
//
// GameAnalytics drops events ("SDK is disabled") until its init request has
// answered, which takes a network round trip after initialize(). Events sent
// before that (the env:* events and the run's progression Start at boot) wait
// in a bounded queue and go out in order once the SDK reports it is ready
// (addRemoteConfigsListener / isRemoteConfigsReady). An SDK without those
// calls is treated as ready at once.
//
// Quit (TASK-899): the SDK runs every add*/endSession call later as a task
// on its timer "GA thread" and posts by async XHR, so on a page unload the
// quit-time events were never stored or sent, and its own beforeunload
// handler stored session_end before the game's pagehide events. Now its
// beforeunload session end waits for endSession(), which runs the queued
// GA-thread tasks at once (the events, then session_end and the send) with
// the /events POST sent only by fetch(keepalive), signed like the SDK signs,
// so it outlives the page; rows handed to that request leave the SDK's
// localStorage store so a revisit does not send them again. Browsers allow
// 64 KiB of keepalive bodies in flight: at most KEEPALIVE_MAX bytes go,
// session_end first, then the newest rows; the rest stay in the store for
// the next visit (TASK-286: no XHR /events while the page closes). After
// endSession nothing is sent until startSession() reopens the session (a
// page restored from the back/forward cache, TASK-907). A pagehide without
// endSession ends the session the same way. flush() (a hidden tab, TASK-908)
// sends the same way without ending the session, leaving END_RESERVE bytes
// of the keepalive budget for the pagehide batch (session_end).
// Docs: https://github.com/GameAnalytics/GA-SDK-JAVASCRIPT
var GA_KEYS = {gameKey: '6254c0dd9e9a91ef0e680ee697f8c1a8', secretKey: 'b734ffe5d5bfab3c8a7749f527a5847a5e351f99'}
// The GameAnalytics collector is reached through a first-party relay
// (deploy/ga-relay: Caddy on stats.playdiplomacy.online forwarding to
// api.gameanalytics.com), because ad-block lists (EasyPrivacy
// ||gameanalytics.com^$third-party) block the SDK's own host. '' = direct.
var GA_COLLECTOR_HOST = 'stats.playdiplomacy.online'

var ANALYTICS_BACKEND = (function()
{
    const PROGRESSION = {Start: 'Start', Complete: 'Complete', Fail: 'Fail'}
    const SEVERITY = {debug: 'Debug', info: 'Info', warning: 'Warning', error: 'Error', critical: 'Critical'}
    const AD_ACTION = {clicked: 'Clicked', show: 'Show', failed_show: 'FailedShow',
        reward_received: 'RewardReceived'}
    const AD_TYPE = {video: 'Video', rewarded: 'RewardedVideo', rewarded_video: 'RewardedVideo',
        playable: 'Playable', interstitial: 'Interstitial', offerwall: 'OfferWall', banner: 'Banner'}
    const warned = new Set()
    // Events held until GameAnalytics answered its init (oldest kept)
    const PENDING_MAX = 200
    const POLL_MS = 250, POLL_FOR_MS = 60000
    const pending = []
    let initialized = false
    let ready = false
    let live = false
    let listening = false
    // endSession ran: later calls are dropped until startSession()
    let ended = false
    // Bytes a keepalive request may carry (browsers allow 64 KiB in flight)
    const KEEPALIVE_MAX = 60000
    // Bytes of keepalive bodies sent and not answered yet
    let inFlight = 0
    // Bytes a flush on hide leaves for the pagehide batch that usually
    // follows it (session_end and the health event, ~1 KB)
    const END_RESERVE = 4000

    function own(table, key)
    {
        return Object.prototype.hasOwnProperty.call(table, key)
    }

    function sdk()
    {
        const ns = typeof gameanalytics === 'object' && gameanalytics
        return ns && ns.GameAnalytics ? ns : null
    }

    function warn(fn, e)
    {
        if (warned.has(fn))
            return
        warned.add(fn)
        console.warn('GameAnalytics.' + fn + ' failed, ignored:', e && e.message || e)
    }

    // gameanalytics.<enumName>[key]; undefined when the SDK lacks it
    function enumValue(enumName, key)
    {
        const table = sdk()[enumName]
        return table && own(table, key) ? table[key] : undefined
    }

    function deliver(fn, args)
    {
        try
        {
            sdk().GameAnalytics[fn](...args)
        }
        catch (e)
        {
            warn(fn, e)
        }
    }

    // Calls gameanalytics.GameAnalytics.<fn>(...args) once initialize() ran;
    // until the SDK is ready (live) the call waits in `pending`
    function call(fn, args)
    {
        if (!ready || ended)
            return
        if (live)
            return deliver(fn, args)
        if (pending.length < PENDING_MAX)
            pending.push([fn, args])
    }

    function goLive()
    {
        if (live || ended)
            return
        live = true
        for (const [fn, args] of pending.splice(0))
            deliver(fn, args)
    }

    // The SDK calls its remote-configs listeners while it handles the init
    // answer, just before it starts the session: flush on the next tick.
    // Polling covers a listener that is never called.
    function waitUntilReady()
    {
        const ga = sdk().GameAnalytics
        if (typeof ga.isRemoteConfigsReady !== 'function')
            return goLive()
        if (!listening && typeof ga.addRemoteConfigsListener === 'function')
        {
            listening = true
            deliver('addRemoteConfigsListener', [{onRemoteConfigsUpdated: () => setTimeout(goLive, 0)}])
        }
        const started = Date.now()
        const timer = setInterval(() =>
        {
            let isReady = false
            try { isReady = !!ga.isRemoteConfigsReady() } catch (e) {}
            if (isReady)
                setTimeout(goLive, 0)
            if (isReady || live || Date.now() - started > POLL_FOR_MS)
                clearInterval(timer)
        }, POLL_MS)
    }

    // gameanalytics.<path> of the real SDK's internals; null in a mock / other SDK
    function internal(path)
    {
        let node = sdk()
        for (const key of path.split('.'))
            node = node && node[key]
        return node || null
    }

    // Points the SDK's HTTP API (init, events, remote configs) at
    // GA_COLLECTOR_HOST; the SDK builds every URL from these two bases
    function useCollectorHost()
    {
        const host = typeof GA_COLLECTOR_HOST === 'string' ? GA_COLLECTOR_HOST : ''
        const api = internal('http.GAHTTPApi')
        const http = api && api.instance
        if (!host || !http || typeof http.hostName !== 'string')
            return
        // Neutral paths: EasyPrivacy's generic '/stats.*/event' rule blocks
        // <host>/v2/<key>/events. The relay maps /q/<key>/e -> /v2/<key>/events
        // and /r/i -> /remote_configs/v1/init (deploy: /etc/caddy/Caddyfile)
        http.hostName = host
        http.baseUrl = http.protocol + '://' + host + '/q'
        http.eventsUrlPath = 'e'
        http.remoteConfigsBaseUrl = http.protocol + '://' + host + '/r'
        http.initializeUrlPath = 'i'
    }

    // The SDK's beforeunload handler ends the session (storing session_end)
    // before the game's pagehide events: skip that while the page unloads,
    // endSession() ends it right after those events
    function holdUnloadSessionEnd()
    {
        const threading = internal('threading.GAThreading')
        const state = internal('state.GAState')
        if (!threading || typeof threading.endSessionAndStopQueue !== 'function' || !state)
            return
        const end = threading.endSessionAndStopQueue
        threading.endSessionAndStopQueue = function()
        {
            if (!ended && state.instance && state.instance.isUnloading)
                return
            return end.apply(this, arguments)
        }
    }

    // GAHTTPApi.sendRequest(url, payload, extra, gzip, callback, done) while
    // the page closes or hides (TASK-286): /events goes only by
    // fetch(keepalive), never by the SDK's XHR, which a closing page cuts off
    // (the relay got a short body, answered 401). Browsers allow 64 KiB of
    // keepalive bodies in flight, so the batch (rows marked with its id,
    // extra[1]) sends what fits in what is left of KEEPALIVE_MAX: its
    // session_end first, then the newest rows; the body is signed on its own,
    // as the SDK signs. The picked rows leave the store, and the store is
    // saved to localStorage, BEFORE the fetch (TASK-287): a busy page can be
    // cut anywhere in the pagehide handler, and a row saved after its fetch
    // went out came back on the next visit as a duplicate. Cut between the
    // save and the fetch, those rows are lost instead (never sent twice).
    // Rows that do not fit (or a batch that cannot go by keepalive) go back
    // to 'new' in that store: the next visit (or, on a hidden page, the
    // SDK's own timer) sends them. Anything else uses the SDK's XHR.
    // The SDK's /events URL: '<baseUrl>/<game key>/events', or '.../e' once
    // useCollectorHost renamed the path (TASK-284)
    function isEventsUrl(url)
    {
        const api = internal('http.GAHTTPApi')
        const path = api && api.instance && api.instance.eventsUrlPath || 'events'
        return typeof url === 'string' && url.endsWith('/' + path)
    }

    // Puts the rows of batch `id` whose event_uuid is not in `keep` (all
    // when keep is null) back to 'new'
    function unmark(id, keep)
    {
        const store = internal('store.GAStore')
        const kinds = internal('store.EGAStore')
        const ops = internal('store.EGAStoreArgsOperator')
        const utils = internal('utilities.GAUtilities')
        if (!id || !store || !kinds || !ops)
            return
        try
        {
            if (!keep)
                return store.update(kinds.Events, [['status', 'new']], [['status', ops.Equal, id]])
            for (const row of store.select(kinds.Events, [['status', ops.Equal, id]]) || [])
            {
                let uuid
                // native atob + a regex (the SDK's encode64 is base64 of
                // encodeURI(json), so '"' reads '%22'): its JS decode64 +
                // JSON.parse of every row took most of the close budget on a
                // busy page (TASK-287)
                try { uuid = (/%22event_uuid%22:%22([0-9A-Za-z-]*)%22/.exec(atob(row.event)) || [])[1] } catch (e) {}
                if (uuid === undefined)
                    try { uuid = JSON.parse(utils.decode64(row.event)).event_uuid } catch (e) {}
                if (!keep.has(uuid))
                    row.status = 'new'
            }
        }
        catch (e)
        {
            warn('store', e)
        }
    }

    // Takes the rows of batch `id` out of the store and saves the store
    // (they are about to go by keepalive); returns them, so that a request
    // that cannot start can put them back (restore)
    function persistSent(id)
    {
        const store = internal('store.GAStore')
        const kinds = internal('store.EGAStore')
        const ops = internal('store.EGAStoreArgsOperator')
        const state = internal('state.GAState')
        if (!id || !store || !kinds || !ops || !state)
            return []
        let rows = []
        try
        {
            rows = (store.select(kinds.Events, [['status', ops.Equal, id]]) || []).slice()
            store.delete(kinds.Events, [['status', ops.Equal, id]])
            store.save(state.getGameKey())
        }
        catch (e)
        {
            warn('store', e)
        }
        return rows
    }

    function restore(rows)
    {
        const store = internal('store.GAStore')
        const kinds = internal('store.EGAStore')
        const state = internal('state.GAState')
        try
        {
            for (const row of rows)
            {
                row.status = 'new'
                store.insert(kinds.Events, row)
            }
            store.save(state.getGameKey())
        }
        catch (e)
        {
            warn('store', e)
        }
    }

    function keepaliveSender(original, reserve, hold)
    {
        const bytes = text => typeof TextEncoder === 'function' ? new TextEncoder().encode(text).length
            : String(text).length * 3
        return function(url, payload, extra, gzip, callback, done)
        {
            if (!isEventsUrl(url))
                return original.apply(this, arguments)
            const id = extra && extra[1]
            let events
            try { events = JSON.parse(payload) } catch (e) {}
            if (gzip || typeof fetch !== 'function' || !Array.isArray(events) || !events.length)
                return unmark(id, null)
            // pagehide: a batch without session_end (the SDK's timed send,
            // run by the queue before the endSession task) waits for the
            // endSession batch, so session_end goes first and the close does
            // one send (TASK-287: a busy page can be cut after the first)
            if (hold && hold.on && !events.some(e => e && e.category === 'session_end'))
                return unmark(id, null)
            // session_end first, then the newest rows, while they fit
            const budget = KEEPALIVE_MAX - reserve - inFlight
            const ends = events.filter(e => e && e.category === 'session_end')
            const others = events.filter(e => !(e && e.category === 'session_end'))
            const picked = []
            let size = 2
            const fits = e =>
            {
                const add = bytes(JSON.stringify(e)) + (picked.length ? 1 : 0)
                if (size + add > budget)
                    return false
                size += add
                picked.push(e)
                return true
            }
            ends.forEach(fits)
            const nEnds = picked.length
            for (let i = others.length - 1; i >= 0; i--)
                if (!fits(others[i]))
                    break
            if (!picked.length)
                return unmark(id, null)
            // body: the session_end rows, then the picked rows oldest first
            const body = JSON.stringify(picked.slice(0, nEnds).concat(picked.slice(nEnds).reverse()))
            let request, auth
            try
            {
                auth = internal('utilities.GAUtilities').getHmac(internal('state.GAState').getGameSecret(), body)
            }
            catch (e)
            {
                return unmark(id, null)
            }
            // persist before sending: only the picked rows stay marked, they
            // leave the saved store, then the request goes
            if (picked.length < events.length)
                unmark(id, new Set(picked.map(e => e && e.event_uuid)))
            const rows = persistSent(id)
            try
            {
                request = fetch(url, {method: 'POST', keepalive: true, body,
                    headers: {'Content-Type': 'application/json', 'Authorization': auth}})
            }
            catch (e)
            {
                return restore(rows)
            }
            inFlight += size
            const answered = request.then(r => r.text().then(text => [r.status, r.statusText, text]))
                .catch(() => [0, '', '']).then(a => { inFlight -= size; return a })
            const args = [auth].concat(Array.from(extra || []))
            args[3] = String(picked.length)
            answered.then(([status, statusText, text]) =>
            {
                // TASK-290: the hide flush (page still alive): a fetch that
                // rejected or an empty body is NoResponse to the SDK, whose
                // callback can only retry rows still marked with the batch
                // id; they left the store, so they go back as 'new' for its
                // next timed send. pagehide (ending) keeps them out (no
                // duplicates on the next visit)
                if (!hold.ending && !text)
                    restore(rows)
                try { callback({readyState: 4, status, statusText, responseText: text}, url, done, args) }
                catch (e) {}
            })
        }
    }

    // Runs the SDK's queued GA-thread tasks now (the add* events, then the
    // endSession task that stores session_end and sends the batch), with
    // /events sent only by keepalive; then also sends anything still new
    // that fits. reserve: bytes of the keepalive budget left unused;
    // ending (pagehide): batches wait for the one carrying session_end
    function flushForUnload(reserve, ending)
    {
        const threading = internal('threading.GAThreading')
        const http = internal('http.GAHTTPApi')
        if (!threading || typeof threading.run !== 'function')
            return
        const original = http && http.sendRequest
        const hold = {on: !!ending, ending: !!ending}
        if (typeof original === 'function')
            http.sendRequest = keepaliveSender(original, reserve || 0, hold)
        try
        {
            threading.run()
            hold.on = false
            const events = internal('events.GAEvents')
            if (events && typeof events.processEvents === 'function')
                events.processEvents('', false)
        }
        catch (e)
        {
            warn('flush', e)
        }
        finally
        {
            if (typeof original === 'function')
                http.sendRequest = original
        }
    }

    function endNow()
    {
        if (ended)
            return
        if (!live)
        {
            ended = ready
            return
        }
        deliver('endSession', [])
        ended = true
        flushForUnload(0, true)
    }

    // TASK-907: the page came back from the back/forward cache after endNow.
    // GameAnalytics.startSession() sends a new init request and starts a new
    // session (and its event queue timer, stopped by endSessionAndStopQueue;
    // the GA-thread task timer never stops) when that answers. Until then the
    // SDK drops events ("Session has not started yet"), so they wait in
    // `pending` again until GAState reports the new session (or the
    // remote-configs listener fires on the answer).
    function restart()
    {
        ended = false
        if (!live)
            return waitUntilReady()
        live = false
        deliver('startSession', [])
        const state = internal('state.GAState')
        if (!state || typeof state.sessionIsStarted !== 'function')
            return goLive()
        const started = Date.now()
        const timer = setInterval(() =>
        {
            let isStarted = false
            try { isStarted = !!state.sessionIsStarted() } catch (e) {}
            if (isStarted || Date.now() - started > POLL_FOR_MS)
                setTimeout(goLive, 0)
            if (isStarted || live || ended || Date.now() - started > POLL_FOR_MS)
                clearInterval(timer)
        }, POLL_MS)
    }

    return {
        backendId: 'gameanalytics',

        // config: {build}. Once per page. The GA build is the release build id
        // (BUILD_CONFIG.build, '<sha12>-<YYYYMMDD>') when the build has one,
        // else config.build. GA itself starts the session when its init
        // request answers (automatic session handling)
        initialize(config)
        {
            if (initialized)
                return
            initialized = true
            const keys = typeof GA_KEYS === 'object' && GA_KEYS || {}
            if (!keys.gameKey || !keys.secretKey || !sdk())
                return
            const cfg = typeof BUILD_CONFIG === 'object' && BUILD_CONFIG || {}
            const release = String(cfg.build || config && config.build || '')
            // '<portal>-<build id>' so the itch.io and Y8 builds stay apart in GameAnalytics
            // Automated browsers (navigator.webdriver: the smoke tests and test harnesses) and ?gaTest=1
            // send 'test-<portal>-<build id>', so their sessions can be filtered out by build in GameAnalytics
            const testRun = navigator.webdriver === true || /[?&]gaTest=1(&|$)/.test(location.search)
            // analyticsSource: the itch build uploaded elsewhere (e.g. newgrounds) keeps its own GA build name
            const source = cfg.analyticsSource || cfg.platform
            const build = ((testRun ? 'test-' : '') + (release && source ? source + '-' + release : release)).slice(0, 32)
            ready = true
            if (build)
                deliver('configureBuild', [build])
            useCollectorHost()
            deliver('initialize', [keys.gameKey, keys.secretKey])
            holdUnloadSessionEnd()
            // After the game's own pagehide handler (watchAnalytics, added
            // before boot): ends the session if the game did not
            window.addEventListener('pagehide', endNow)
            waitUntilReady()
        },

        // GA starts the session itself when its init answers, so a start or
        // end before that is dropped rather than queued. After endSession
        // (a pageshow from the back/forward cache) it reopens the session.
        startSession()
        {
            if (!ready)
                return
            if (ended)
                return restart()
            if (live)
                call('startSession', [])
        },

        // Once per session: runs the queued events, stores session_end and
        // sends the batch at once (keepalive); later calls are dropped
        endSession()
        {
            endNow()
        },

        // TASK-908: the tab went hidden (a phone may discard it with no
        // pagehide): the queued GA-thread tasks run now and the event store
        // goes out by keepalive, as on pagehide but without endSession: the
        // session and the SDK's timers go on. The sent rows leave the store
        // (the SDK's next timed processEvents resets every row to 'new', and
        // a discarded page would send them again on the next visit); rows
        // over the keepalive budget (less END_RESERVE) stay for the SDK's
        // timer. Before the SDK is live or after endSession there is nothing
        // to send.
        flush()
        {
            if (live && !ended)
                flushForUnload(END_RESERVE)
        },

        // status: 'Start' | 'Complete' | 'Fail' (EGAProgressionStatus)
        addProgressionEvent(status, p1, p2, p3, score)
        {
            if (!ready || !own(PROGRESSION, status))
                return
            const value = enumValue('EGAProgressionStatus', PROGRESSION[status])
            if (value === undefined)
                return
            const args = [value, p1, p2 || '', p3 || '']
            if (typeof score === 'number')
                args.push(score)
            call('addProgressionEvent', args)
        },

        addDesignEvent(id, value)
        {
            call('addDesignEvent', typeof value === 'number' ? [id, value] : [id])
        },

        // severity: 'debug' | 'info' | 'warning' | 'error' | 'critical' (EGAErrorSeverity)
        addErrorEvent(severity, message)
        {
            if (!ready || !own(SEVERITY, severity))
                return
            const value = enumValue('EGAErrorSeverity', SEVERITY[severity])
            if (value !== undefined)
                call('addErrorEvent', [value, String(message)])
        },

        // action: show | failed_show | reward_received | clicked (EGAAdAction);
        // type: interstitial | rewarded | ... (EGAAdType); others are dropped
        addAdEvent(action, type, sdkName, placement)
        {
            if (!ready || !own(AD_ACTION, action) || !own(AD_TYPE, type))
                return
            const adAction = enumValue('EGAAdAction', AD_ACTION[action])
            const adType = enumValue('EGAAdType', AD_TYPE[type])
            if (adAction !== undefined && adType !== undefined)
                call('addAdEvent', [adAction, adType, String(sdkName || 'ballphysics').toLowerCase(),
                    placement || 'none'])
        },
    }
})()
