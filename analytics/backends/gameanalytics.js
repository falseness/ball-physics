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
// TASK-318: a closing page is killed about 0.5 s after the close starts (seen
// under CPU load), so on pagehide the session_end batch goes out first, with
// no store save before it: session_end and the newest rows stored by that
// pagehide (the game's pagehide events), at most END_RESERVE bytes; rows that
// were never saved cannot come back on the next visit. The bulk batch (saved
// first, as before) follows; flush() called from a pagehide handler sends
// nothing (the session end that follows sends it all).
// TASK-322: that kill timer starts after beforeunload has run, and under CPU
// load pagehide itself can come so late (>= ~450 ms) that the page dies before
// any pagehide JS runs. So where the browser fires beforeunload the game ends
// the session then (index.html): the game's close rows, health and session_end
// are stored and the store is saved with them (the end set), the bulk batch
// goes (the rest of the store, newest first, room left for the end set), and
// pagehide only sends the end set (same rows, same uuids: they leave the saved
// store before that fetch). A page killed before pagehide leaves the end set in
// the saved store for the next visit. Without beforeunload (mobile) the
// TASK-318 pagehide path is unchanged.
// TASK-291: the close batch is built straight from the SDK's event store
// (no per-event saves, no processEvents), and the SDK's timed /events sends
// go by keepalive too, so no /events XHR is in flight when the page closes.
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
    // TASK-320: calls past PENDING_MAX while the SDK is not live (counted,
    // sent as one design event 'session:pending_drop' with the count)
    let dropped = 0
    // TASK-320: a page that unloads before the init request answers saves
    // `pending` under this PLATFORM.storage key ({v: 1, calls: [[fn, args,
    // client ms], ...], dropped}); the next visit takes it out of storage at
    // initialize (the key is set to '') and sends it once the SDK is live,
    // before that page's own pending calls
    const CARRY_STORE = 'bp.ga_pending.v1'
    // the saved calls read at initialize / restart; null until read
    let carried = null
    // goLive() waited for the saved calls to be read
    let liveWanted = false
    let initialized = false
    let ready = false
    let live = false
    let listening = false
    // endSession ran: later calls are dropped until startSession()
    let ended = false
    // TASK-316: endNow calls so far (pagehide); a hide-flush request sent
    // before one is not restored when it fails (see sendStoreBatch)
    let endCount = 0
    // TASK-322: the rows stored by a session end inside beforeunload (the
    // game's close rows, health, session_end): in the saved store until the
    // pagehide that follows sends them; null when there are none
    let endSet = null
    // TASK-322: at most this many bytes of the keepalive budget are kept for
    // the end set while the bulk batch goes at beforeunload
    const END_SET_MAX = 15000
    // Bytes a keepalive request may carry (browsers allow 64 KiB in flight)
    const KEEPALIVE_MAX = 60000
    // Bytes of keepalive bodies sent and not answered yet
    let inFlight = 0
    // Bytes a flush on hide leaves for the pagehide batch that usually
    // follows it (session_end and the health event, ~1 KB)
    const END_RESERVE = 4000
    // TASK-319: GameAnalytics answers 400 to a whole /events batch holding a
    // session_end with length over 86400 s (probed through the relay), and
    // the SDK does not resend after a 400. A tab left open for over a day
    // stores such a session_end, and the close batch sends session_end rows
    // first: every session_end row sent here carries min(length, this)
    const SESSION_END_MAX = 86400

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
            pending.push([fn, args, Date.now()])
        else
            dropped++
    }

    function storage()
    {
        return typeof PLATFORM === 'object' && PLATFORM && PLATFORM.storage || null
    }

    // {calls, dropped} from the stored string; garbage = nothing saved
    function parseCarry(text)
    {
        const empty = {calls: [], dropped: 0}
        if (typeof text !== 'string' || !text)
            return empty
        try
        {
            const v = JSON.parse(text)
            const calls = v && Array.isArray(v.calls) ? v.calls.filter(c => Array.isArray(c) &&
                typeof c[0] === 'string' && /^add\w+Event$/.test(c[0]) && Array.isArray(c[1])) : []
            const n = v && typeof v.dropped === 'number' && v.dropped > 0 ? Math.floor(v.dropped) : 0
            return {calls: calls.slice(0, PENDING_MAX), dropped: n + Math.max(0, calls.length - PENDING_MAX)}
        }
        catch (e)
        {
            return empty
        }
    }

    // Reads the calls a previous page saved and removes them from storage at
    // once (this page saves them again if it too unloads before going live)
    function loadCarried()
    {
        carried = null
        const store = storage()
        const done = values =>
        {
            if (carried)
                return
            carried = parseCarry(values && values[CARRY_STORE])
            if (carried.calls.length || carried.dropped)
                store.setMany({[CARRY_STORE]: ''})
            if (liveWanted)
                goLive()
        }
        if (!store)
            return done(null)
        try
        {
            Promise.resolve(store.getMany([CARRY_STORE])).then(done, () => done(null))
        }
        catch (e)
        {
            done(null)
        }
    }

    // endNow before the SDK is live: the calls read from storage, then this
    // page's pending calls (oldest first, at most PENDING_MAX; the rest are
    // counted) go to storage for the next visit
    function saveCarried()
    {
        const old = carried || {calls: [], dropped: 0}
        const all = old.calls.concat(pending.splice(0))
        const kept = all.slice(0, PENDING_MAX)
        const n = old.dropped + dropped + all.length - kept.length
        carried = {calls: [], dropped: 0}
        dropped = 0
        const store = storage()
        if (!store || !kept.length && !n)
            return
        try
        {
            store.setMany({[CARRY_STORE]: JSON.stringify({v: 1, calls: kept, dropped: n})})
        }
        catch (e)
        {
            warn('saveCarried', e)
        }
    }

    function goLive()
    {
        if (live || ended)
            return
        if (!carried)
        {
            liveWanted = true
            return
        }
        liveWanted = false
        live = true
        const old = carried
        carried = {calls: [], dropped: 0}
        for (const [fn, args] of old.calls)
            deliver(fn, args)
        const n = old.dropped + dropped
        dropped = 0
        if (n > 0)
            deliver('addDesignEvent', ['session:pending_drop', n])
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

    // The close batch (TASK-286/287/291): while the page closes or hides,
    // /events goes only by fetch(keepalive), never by the SDK's XHR, which a
    // closing page cuts off (the relay got a short body, answered 401).
    // Browsers allow 64 KiB of keepalive bodies in flight, so one batch takes
    // what fits in what is left of KEEPALIVE_MAX (less `reserve`): the
    // session_end rows first, then the newest rows. It is built straight from
    // the SDK's event store (TASK-291): the SDK's processEvents decodes every
    // stored row with its JS base64 decoder and its add* tasks save the whole
    // store to localStorage once per event, which on a busy page took longer
    // than a closing page lives. Only the picked rows are decoded (native
    // atob; the SDK's encode64 is base64 of encodeURI(json)); the body is
    // signed on its own, as the SDK signs. The picked rows leave the store,
    // and the store is saved to localStorage, BEFORE the fetch (TASK-287): a
    // busy page can be cut anywhere in the pagehide handler, and a row saved
    // after its fetch went out came back on the next visit as a duplicate.
    // Cut between the save and the fetch, those rows are lost instead (never
    // sent twice). Rows that do not fit stay 'new' in that store: the next
    // visit (or, on a hidden page, the SDK's own timer) sends them.

    // The stored JSON of an event row as the SDK would send it; null when
    // it does not decode (the row stays in the store)
    function rowJson(row, utils, validators)
    {
        let text = null
        try { text = decodeURI(atob(row.event)) } catch (e) {}
        if (text === null)
            try { text = utils.decode64(row.event) } catch (e) {}
        let ev
        try { ev = JSON.parse(text) } catch (e) {}
        if (!ev || typeof ev !== 'object')
            return null
        // as the SDK's processEvents: an invalid client_ts is not sent
        if (ev.client_ts && validators && typeof validators.validateClientTs === 'function'
            && !validators.validateClientTs(ev.client_ts))
            delete ev.client_ts
        // TASK-319: session_end length capped (see SESSION_END_MAX)
        if (ev.category === 'session_end' && typeof ev.length === 'number' && ev.length > SESSION_END_MAX)
            ev.length = SESSION_END_MAX
        return JSON.stringify(ev)
    }

    // UTF-8 bytes of a string (an upper bound without TextEncoder)
    function byteLength(text)
    {
        return typeof TextEncoder === 'function' ? new TextEncoder().encode(text).length : String(text).length * 3
    }

    function saveStore(store, state)
    {
        try
        {
            store.save(state.getGameKey())
        }
        catch (e)
        {
            warn('store', e)
        }
    }

    // Puts rows taken out for a keepalive back to 'new' and saves the store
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

    // Saves the store, then sends the batch (see above) of the rows with
    // `status`: 'new' (the close path) or the id the SDK's processEvents
    // marked a batch with (its timed sends, useKeepaliveSends; the rows not
    // picked go back to 'new'). ending: pagehide (rows of a request without
    // an answer stay out of the store). cap: at most that many body bytes.
    // opts.only: only these rows; opts.noSave (TASK-318: rows stored since the
    // last save, so not in the saved store): no save before the fetch;
    // opts.skip (TASK-322): rows left out (and left in the store).
    // false: no fetch/atob/HTTP API here
    function sendStoreBatch(reserve, ending, status, cap, opts)
    {
        const only = opts && opts.only, skip = opts && opts.skip
        const store = internal('store.GAStore')
        const kinds = internal('store.EGAStore')
        const ops = internal('store.EGAStoreArgsOperator')
        const state = internal('state.GAState')
        const utils = internal('utilities.GAUtilities')
        const api = internal('http.GAHTTPApi')
        const http = api && api.instance
        if (!store || !kinds || !ops || !state || !utils || !http || typeof fetch !== 'function'
            || typeof atob !== 'function')
            return false
        status = status || 'new'
        let rows = []
        try
        {
            const enabled = typeof state.isEventSubmissionEnabled !== 'function' || state.isEventSubmissionEnabled()
            if (enabled)
                rows = store.select(kinds.Events, [['status', ops.Equal, status]]) || []
            if (only)
                rows = rows.filter(r => only.has(r))
            if (skip)
                rows = rows.filter(r => !skip.has(r))
        }
        catch (e)
        {
            warn('store', e)
        }
        const bytes = byteLength
        const validators = internal('validators.GAValidator')
        const budget = Math.min(cap || KEEPALIVE_MAX, KEEPALIVE_MAX - reserve - inFlight)
        const picked = [], jsons = []
        let size = 2, full = false
        const fits = row =>
        {
            if (full)
                return
            const json = rowJson(row, utils, validators)
            if (json === null)
                return
            const add = bytes(json) + (picked.length ? 1 : 0)
            if (size + add > budget)
                return void (full = true)
            size += add
            picked.push(row)
            jsons.push(json)
        }
        rows.filter(r => r && r.category === 'session_end').forEach(fits)
        const nEnds = picked.length
        full = false
        const others = rows.filter(r => !(r && r.category === 'session_end'))
        for (let i = others.length - 1; i >= 0 && !full; i--)
            fits(others[i])
        // body: the session_end rows, then the picked rows oldest first
        const body = picked.length ? '[' + jsons.slice(0, nEnds).concat(jsons.slice(nEnds).reverse()).join(',') + ']' : ''
        let auth, url
        if (body)
            try
            {
                auth = utils.getHmac(state.getGameSecret(), body)
                url = http.baseUrl + '/' + state.getGameKey() + '/' + http.eventsUrlPath
            }
            catch (e)
            {
                warn('flush', e)
                auth = null
            }
        // persist before sending: the picked rows leave the saved store
        const sent = auth ? new Set(picked) : new Set()
        try
        {
            if (status !== 'new')
                for (const row of rows)
                    if (!sent.has(row))
                        row.status = 'new'
            const list = store.instance && store.instance.eventsStore
            for (let i = list && sent.size ? list.length - 1 : -1; i >= 0; i--)
                if (sent.has(list[i]))
                    list.splice(i, 1)
        }
        catch (e)
        {
            warn('store', e)
        }
        if (!(opts && opts.noSave))
            saveStore(store, state)
        if (!auth)
            return true
        let request
        try
        {
            request = fetch(url, {method: 'POST', keepalive: true, body,
                headers: {'Content-Type': 'application/json', 'Authorization': auth}})
        }
        catch (e)
        {
            restore(picked)
            return true
        }
        inFlight += size
        const endsBefore = endCount
        const answered = request.then(r => r.text().then(text => [r.status, r.statusText, text]))
            .catch(() => [0, '', '']).then(a => { inFlight -= size; return a })
        answered.then(([status, statusText, text]) =>
        {
            // TASK-290: the hide flush (page still alive): a fetch that
            // rejected or an empty body is NoResponse to the SDK; the rows
            // go back as 'new' for its next timed send. pagehide (ending)
            // keeps them out (no duplicates on the next visit). TASK-316: so
            // does a hide flush followed by pagehide (a reload or navigation
            // hides the page first): the unloading page sees its keepalive
            // fetch rejected (net::ERR_ABORTED) while the browser still
            // delivers it, and a restore then re-sent those rows next visit
            if (!ending && !text && endCount === endsBefore)
                restore(picked)
            // the SDK's own answer handling (logs; its store has no row
            // marked with this batch id)
            try
            {
                const id = typeof utils.createGuid === 'function' ? utils.createGuid() : 'keepalive'
                const events = internal('events.GAEvents')
                api.sendEventInArrayRequestCallback({readyState: 4, status, statusText, responseText: text}, url,
                    events.processEventsCallback, [auth, body, id, String(picked.length)])
            }
            catch (e) {}
        })
        return true
    }

    // GAHTTPApi.sendRequest(url, payload, extra, gzip, callback, done): the
    // SDK's own /events sends (its 8 s timer) go by the same keepalive
    // batch, so no /events XHR is ever in flight when the page closes
    // (TASK-291: a timed XHR that reached the collector just before the page
    // died left its rows marked in the saved store, and the next visit sent
    // them again). They leave END_RESERVE of the keepalive budget for the
    // pagehide batch. Anything else uses the SDK's XHR.
    // The SDK's /events URL: '<baseUrl>/<game key>/events', or '.../e' once
    // useCollectorHost renamed the path (TASK-284)
    function isEventsUrl(url)
    {
        const api = internal('http.GAHTTPApi')
        const path = api && api.instance && api.instance.eventsUrlPath || 'events'
        return typeof url === 'string' && url.endsWith('/' + path)
    }

    function useKeepaliveSends()
    {
        const http = internal('http.GAHTTPApi')
        if (!http || typeof http.sendRequest !== 'function')
            return
        const original = http.sendRequest
        http.sendRequest = function(url, payload, extra)
        {
            const id = extra && extra[1]
            if (!isEventsUrl(url) || typeof id !== 'string' || !id || id === 'new' || !sendStoreBatch(END_RESERVE, false, id))
                return original.apply(this, arguments)
        }
    }

    // Runs the SDK's queued GA-thread tasks now (the add* events, then the
    // endSession task that stores health and session_end) without their
    // per-event localStorage saves and without the SDK's processEvents (its
    // own send); then saves the store and sends the close batch.
    // reserve: bytes of the keepalive budget left unused; ending: pagehide.
    // TASK-318: on pagehide a small batch first: session_end and the newest
    // rows stored by this run (never saved: the run's saves are skipped), up
    // to END_RESERVE bytes, sent with no store save before it (a few ms, so
    // it leaves before a page killed mid-handler dies); then the bulk batch
    // (the store saved first) with what is left of the budget
    function flushForUnload(reserve, ending)
    {
        const added = runTasks()
        if (added === null)
            return
        if (ending && added)
            sendStoreBatch(0, true, 'new', END_RESERVE, {only: added, noSave: true})
        sendStoreBatch(reserve || 0, !!ending)
    }

    // Runs the SDK's queued GA-thread tasks now, without their per-event
    // store saves and without its processEvents; returns the set of rows they
    // stored (null when the SDK internals are missing; nothing run)
    function runTasks()
    {
        const threading = internal('threading.GAThreading')
        const store = internal('store.GAStore')
        const events = internal('events.GAEvents')
        const state = internal('state.GAState')
        if (!threading || typeof threading.run !== 'function' || !store || typeof store.save !== 'function'
            || !events || typeof events.processEvents !== 'function' || !state)
            return null
        const save = store.save, process = events.processEvents
        const stored = store.instance && store.instance.eventsStore
        const before = Array.isArray(stored) ? new Set(stored) : null
        store.save = function() {}
        events.processEvents = function() {}
        try
        {
            threading.run()
        }
        catch (e)
        {
            warn('flush', e)
        }
        finally
        {
            store.save = save
            events.processEvents = process
        }
        const now = store.instance && store.instance.eventsStore
        return before && Array.isArray(now) ? new Set(now.filter(r => !before.has(r))) : new Set()
    }

    // The event being dispatched is a `type` event (window.event: set while
    // its listeners run, so also inside the game's handlers)
    function inEvent(type)
    {
        const event = typeof window === 'object' && window.event
        return !!(event && event.type === type)
    }

    // TASK-322: the session ended inside beforeunload: the queued tasks run
    // (the game's close rows, then health and session_end); those rows are
    // the end set. The bulk batch (the rest, newest first; the store is saved
    // first, with the end set in it) leaves now with room kept for the end
    // set; a failed answer restores its rows only if no pagehide came
    // (TASK-316). Work done in beforeunload does not shorten the time the page
    // gets after it (artifacts/TASK-322/bu_busy.txt)
    function endAtUnload()
    {
        const added = runTasks()
        if (added === null)
            return
        endSet = added.size ? added : null
        let room = 2
        if (endSet)
        {
            const utils = internal('utilities.GAUtilities')
            const validators = internal('validators.GAValidator')
            for (const row of endSet)
            {
                const json = utils ? rowJson(row, utils, validators) : null
                room += json === null ? 0 : byteLength(json) + 1
                if (room >= END_SET_MAX)
                    break
            }
        }
        sendStoreBatch(Math.min(END_SET_MAX, Math.max(END_RESERVE, room)), false, 'new', 0, {skip: endSet})
    }

    // TASK-322: pagehide after a session end in beforeunload: the end set
    // leaves the saved store (saved first, TASK-287) and goes by keepalive,
    // session_end first
    function sendEndSet()
    {
        const rows = endSet
        endSet = null
        sendStoreBatch(0, true, 'new', 0, {only: rows})
    }

    function endNow()
    {
        // TASK-322: a session end inside beforeunload is not the pagehide
        // that the TASK-316 restore rule counts
        const atUnload = inEvent('beforeunload')
        if (!atUnload)
            endCount++
        if (ended)
        {
            if (!atUnload && endSet)
                sendEndSet()
            return
        }
        if (!live)
        {
            ended = ready
            liveWanted = false
            if (ready)
                saveCarried()
            return
        }
        deliver('endSession', [])
        ended = true
        if (atUnload)
            return endAtUnload()
        flushForUnload(0, true)
    }

    // TASK-322: beforeunload (a close, reload or navigation on desktop) when
    // the game did not end the session in its own beforeunload handler (added
    // before this one; index.html does): the bulk batch goes now, as a hide
    // flush (store saved first, END_RESERVE left for the pagehide batch).
    // Chrome starts the closing page's ~0.5 s kill timer after beforeunload
    // has run, and under CPU load pagehide came up to ~340 ms after it, so the
    // bulk build (~70-150 ms loaded) inside pagehide died before its fetch.
    // The SDK's own beforeunload handler (added at SDK load, so before this
    // one) only tries to end the session, which holdUnloadSessionEnd skips
    function beforeUnload()
    {
        if (live && !ended)
            flushForUnload(END_RESERVE)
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
        // TASK-322: an end set not sent (the page stayed after beforeunload)
        // is in the store as 'new': the SDK's timer sends it
        endSet = null
        if (!live)
        {
            loadCarried()
            return waitUntilReady()
        }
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
            loadCarried()
            if (build)
                deliver('configureBuild', [build])
            useCollectorHost()
            deliver('initialize', [keys.gameKey, keys.secretKey])
            holdUnloadSessionEnd()
            useKeepaliveSends()
            // After the game's own pagehide handler (watchAnalytics, added
            // before boot): ends the session if the game did not
            window.addEventListener('pagehide', endNow)
            window.addEventListener('beforeunload', beforeUnload)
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
        // sends the batch at once (keepalive); later calls are dropped.
        // TASK-322: inside beforeunload the session_end set is saved and only
        // the bulk batch goes; the pagehide after it sends the set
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
        // TASK-318: called from a pagehide handler (index.html flushes, then
        // ends the session) it sends nothing: the session end right after it
        // sends session_end first and then these rows, in one pass. TASK-322:
        // the same from a beforeunload handler
        flush()
        {
            if (live && !ended && !inEvent('pagehide') && !inEvent('beforeunload'))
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
