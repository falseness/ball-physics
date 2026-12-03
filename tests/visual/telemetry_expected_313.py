#!/usr/bin/env python3
"""TASK-313: rewrite tests/visual/telemetry_expected_ui.json from a shoot.py telemetry_ui run (sequence.json), changing
only what TASK-313 changed:

  - + session:screen_total:<pause|map|win|editor|play> (pagehide, after session:play_total)  -> 'time>0'
    (the telemetry_ui run visits every screen, so every total is positive)

screen:<name>:<ctx> visit events are not in the ui:/lines:/session: filter of telemetry_ui. Every other event of the
run must equal the old expected list (same order, same value or 'time>0' pattern), else the script stops without
writing. Usage: telemetry_expected_313.py <run dir> [--write] (prints the diff summary as JSON).
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NAME = 'telemetry_expected_ui.json'
NEW_TIME = re.compile(r'^session:screen_total:(pause|map|win|editor|play)$')
DOC = (" TASK-313: + session:screen_total:<pause|map|win|editor|play> ('time>0') after session:play_total;"
       " written by tests/visual/telemetry_expected_313.py from a run.")


def same(a, e):
    if e[2] == 'time>0':
        return a[:2] == e[:2] and isinstance(a[2], (int, float)) and a[2] > 0
    return a == e


def rewrite(actual, old):
    new, changes, i = [], [], 0
    for a in actual:
        ident = a[1] if a[0] == 'addDesignEvent' else None
        if ident and NEW_TIME.match(ident):
            if not (isinstance(a[2], (int, float)) and a[2] > 0):
                raise SystemExit('%s has no positive value: %r' % (ident, a))
            new.append([a[0], ident, 'time>0'])
            changes.append(['added', ident, 'time>0'])
            continue
        if i >= len(old):
            raise SystemExit('run has an extra event not listed by TASK-313: %r' % (a,))
        e = old[i]
        i += 1
        if not same(a, e):
            raise SystemExit('event %d differs outside TASK-313: run %r, expected %r' % (i - 1, a, e))
        new.append(e)
    if i != len(old):
        raise SystemExit('run misses expected events: %r' % old[i:])
    return new, changes


def main():
    run_dir = sys.argv[1]
    write = '--write' in sys.argv
    path = os.path.join(ROOT, 'tests', 'visual', NAME)
    with open(path) as f:
        want = json.load(f)
    with open(os.path.join(run_dir, 'sequence.json')) as f:
        seq = json.load(f)
    if any(NEW_TIME.match(e[1]) for e in want['events']):
        raise SystemExit('%s already has session:screen_total rows' % NAME)
    new, changes = rewrite(seq['debugLog'], want['events'])
    report = {NAME: {'events': {'before': len(want['events']), 'after': len(new), 'changes': changes}}}
    if write:
        want['events'] = new
        want['_doc'] = want['_doc'].split(' TASK-313:')[0] + DOC
        body = '{' + ',\n'.join('"%s":%s' % (k, json.dumps(v, separators=(',', ':')) if not isinstance(v, list)
                                else '[\n' + ',\n'.join(json.dumps(x, separators=(',', ':')) for x in v) + '\n]')
                                for k, v in want.items()) + '}\n'
        with open(path, 'w') as f:
            f.write(body)
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
