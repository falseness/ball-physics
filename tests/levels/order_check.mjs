// TASK-299: the play order. Loads js/levels.js the way the game does (one plain script scope, stubs as in
// frozen_check.mjs) and asserts that LEVEL_ORDER names every defined (non-null) srcId exactly once and that levels[]
// is built in LEVEL_ORDER. Also asserts that a LEVEL_ORDER with a missing or duplicated srcId makes levels.js throw.
// Usage: node tests/levels/order_check.mjs [--levels FILE]. Exit 0 = all assertions pass, 1 = a failure.
import fs from 'fs'
import path from 'path'
import vm from 'vm'
import { fileURLToPath } from 'url'

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const args = process.argv.slice(2)
const file = path.resolve(args.includes('--levels') ? args[args.indexOf('--levels') + 1] : path.join(ROOT, 'js', 'levels.js'))

function run(src)
{
    const ctx = {
        console, Math, JSON, Map, Set, Error, GAME_W: 1280, GAME_H: 800, dotRadius: 5, levelLineColor: '#000',
        Line: class { constructor(x1, y1, x2, y2) { Object.assign(this, { x1, y1, x2, y2 }) } },
        PLATFORM: { storage: { getMany() { return {} }, setMany() {} } }
    }
    vm.createContext(ctx)
    vm.runInContext(src + '\n;this.__r = {order: LEVEL_ORDER, srcIds: levels.map(l => l.srcId), levelBySrc}', ctx)
    return ctx.__r
}
const src = fs.readFileSync(file, 'utf8')
// defined srcIds straight from the source: the level array entries, null placeholders included
const pushed = (() => { const ctx = { GAME_W: 1280, GAME_H: 800, dotRadius: 5, levelLineColor: '#000', Math,
    Line: class {}, PLATFORM: {} }; vm.createContext(ctx)
    vm.runInContext(src.slice(0, src.indexOf('const LEVEL_ORDER')) + '\n;this.__l = levels', ctx); return ctx.__l })()
const defined = pushed.map((l, i) => l ? i + 1 : 0).filter(n => n)
const r = run(src)
const results = []
const check = (name, ok, got) => { results.push({ name, ok: !!ok }); console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' got ' + JSON.stringify(got)}`) }
const count = n => r.order.filter(m => m === n).length
check('every defined srcId appears exactly once in LEVEL_ORDER', defined.every(n => count(n) === 1), defined.map(n => [n, count(n)]))
check('LEVEL_ORDER names no undefined srcId', r.order.every(n => defined.includes(n)), r.order.filter(n => !defined.includes(n)))
check('LEVEL_ORDER length equals the defined level count', r.order.length === defined.length, [r.order.length, defined.length])
check('levels[] srcIds equal LEVEL_ORDER', r.srcIds.join() === r.order.join(), r.srcIds)
const removed = Array.from({ length: pushed.length }, (_, i) => i + 1).filter(n => !defined.includes(n))
check('levelBySrc(removed) == -1 for ' + removed.join(','), removed.every(n => r.levelBySrc(n) === -1), removed.map(n => r.levelBySrc(n)))
const mutate = (name, f) => {
    const m = src.replace(/const LEVEL_ORDER = \[([^\]]*)\]/, (_, l) => 'const LEVEL_ORDER = [' + f(l.split(',').map(Number)).join(', ') + ']')
    let threw = false
    try { run(m) } catch (e) { threw = /LEVEL_ORDER/.test(e.message) }
    check('levels.js throws when LEVEL_ORDER ' + name, threw, threw)
}
mutate('misses a srcId', a => a.slice(1))
mutate('repeats a srcId', a => a.slice(0, -1).concat(a[0]))
mutate('names a removed srcId', a => a.slice(0, -1).concat(removed[0] || 999))
const ok = results.every(x => x.ok)
console.log(`${results.filter(x => x.ok).length}/${results.length} assertions passed`)
console.log(ok ? 'PASS' : 'FAIL')
process.exit(ok ? 0 : 1)
