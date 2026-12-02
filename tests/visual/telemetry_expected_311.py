#!/usr/bin/env python3
"""TASK-311: rewrite tests/visual/telemetry_expected_levels.json and telemetry_expected_ui.json from a shoot.py run
(sequence_levels.json / sequence.json of telemetry_levels / telemetry_ui), changing only what TASK-311 changed:

  - level:<srcId>:fail:offmap | restart | abandon | skip  gain a value (seconds since the attempt started) -> 'time>0'
  - + level:<srcId>:end_seconds:<win|offmap|restart|abandon|skip>                       -> 'time>0'
  - + lines:<srcId>:geo:<idx>:<x1>_<y1>_<x2>_<y2>  (value = line length, deterministic) -> the run's value
  - + session:play_total (pagehide)                                                     -> 'time>0'

Every other event of the run must equal the old expected list (same order, same value or 'time>0' pattern), else the
script stops without writing. Usage: telemetry_expected_311.py <run dir> [--write] (prints the diff summary as JSON).
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FILES = {'telemetry_expected_levels.json': ('sequence_levels.json', ['events', 'afterReload'], ['debugLog', 'debugLogAfterReload']),
         'telemetry_expected_ui.json': ('sequence.json', ['events'], ['debugLog'])}
VALUED = re.compile(r'^level:\d+:(fail:offmap|restart|abandon|skip)$')
NEW_TIME = re.compile(r'^(level:\d+:end_seconds:(win|offmap|restart|abandon|skip)|session:play_total)$')
NEW_EXACT = re.compile(r'^lines:\d+:geo:\d+:\d+_\d+_\d+_\d+$')


def same(a, e):
    if e[2] == 'time>0':
        return a[:2] == e[:2] and isinstance(a[2], (int, float)) and a[2] > 0
    return a == e


def rewrite(actual, old):
    new, changes, i = [], [], 0
    for a in actual:
        ident = a[1] if a[0] == 'addDesignEvent' else None
        if ident and NEW_TIME.match(ident):
            new.append([a[0], ident, 'time>0'])
            changes.append(['added', ident, 'time>0'])
            continue
        if ident and NEW_EXACT.match(ident):
            new.append(list(a))
            changes.append(['added', ident, a[2]])
            continue
        if i >= len(old):
            raise SystemExit('run has an extra event not listed by TASK-311: %r' % (a,))
        e = old[i]
        i += 1
        if ident and VALUED.match(ident) and e == [a[0], ident, None]:
            if not (isinstance(a[2], (int, float)) and a[2] > 0):
                raise SystemExit('%s has no positive value: %r' % (ident, a))
            new.append([a[0], ident, 'time>0'])
            changes.append(['value', ident, 'null -> time>0'])
            continue
        if not same(a, e):
            raise SystemExit('event %d differs outside TASK-311: run %r, expected %r' % (i - 1, a, e))
        new.append(e)
    if i != len(old):
        raise SystemExit('run misses expected events: %r' % old[i:])
    return new, changes


def main():
    run_dir = sys.argv[1]
    write = '--write' in sys.argv
    report = {}
    for name, (seq_name, keys, run_keys) in FILES.items():
        path = os.path.join(ROOT, 'tests', 'visual', name)
        with open(path) as f:
            want = json.load(f)
        with open(os.path.join(run_dir, seq_name)) as f:
            seq = json.load(f)
        report[name] = {}
        for k, rk in zip(keys, run_keys):
            new, changes = rewrite(seq[rk], want[k])
            report[name][k] = {'before': len(want[k]), 'after': len(new), 'changes': changes}
            want[k] = new
        if write:
            want['_doc'] = want['_doc'].split(' TASK-311:')[0] + (
                " TASK-311: fail:offmap / restart / abandon / skip carry seconds since the attempt started ('time>0'),"
                " + level:<srcId>:end_seconds:<reason> ('time>0'), + lines:<srcId>:geo (exact) and session:play_total"
                " ('time>0'); written by tests/visual/telemetry_expected_311.py from a run.")
            body = '{' + ',\n'.join('"%s":%s' % (k, json.dumps(v, separators=(',', ':')) if not isinstance(v, list)
                                    else '[\n' + ',\n'.join(json.dumps(x, separators=(',', ':')) for x in v) + '\n]')
                                    for k, v in want.items()) + '}\n'
            with open(path, 'w') as f:
                f.write(body)
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
