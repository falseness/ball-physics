#!/usr/bin/env python3
"""TASK-312: write tests/visual/telemetry_expected_first60.json from a telemetry_first60 run (was TASK-240's
f30_expected.py for telemetry_expected_first30.json; the first-30 'f30:' window became the first-60 'f60:' window).

  python3 tests/visual/shoot.py --task <dir> --scenarios telemetry_first60   (fails until the file matches)
  python3 tests/visual/f60_expected.py artifacts/<dir>/sequence_first60.json [--init] [--replace-steps]

--init (the file does not exist yet): 'events' / 'afterReload' (the load: / ctx: ids, unchanged by TASK-312) are taken
from the run, only when the run matched the previous expected file's ids (seq 'matchExpected' / 'matchAfterReload'
against telemetry_expected_first30.json, removed after this step). Otherwise 'events' and 'afterReload' are never
changed. Writes 'visitors' (f60:<k>: step ids, a visitor missing from the file is added), 'presses', 'heartbeats'
and 'detail' (f60:pt / run / key / rclick / resize / orient / wheel / pinch) per visitor. A visitor whose recorded
steps differ from 'visitors' is reported and the script exits 1, unless --replace-steps: then only step VALUES may
change (same ids in the same order) and every changed [id, old, new] is printed.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXPECTED = os.path.join(ROOT, 'tests', 'visual', 'telemetry_expected_first60.json')


def main(seq_path, init=False, replace_steps=False):
    with open(seq_path) as f:
        seq = json.load(f)
    if init:
        if os.path.exists(EXPECTED):
            print('--init: %s exists already' % os.path.relpath(EXPECTED, ROOT))
            return 1
        if not (seq.get('matchExpected') and seq.get('matchAfterReload')):
            print('--init: the run\'s load:/ctx: ids differ from the previous expected file (not written)')
            return 1
        want = {'events': seq['ids'], 'afterReload': seq['idsAfterReload'], 'visitors': {}}
    else:
        with open(EXPECTED) as f:
            want = json.load(f)
    runs = seq['visitors']
    bad = [n for n, r in runs.items() if n in want['visitors'] and want['visitors'][n] != r['actual']]
    if bad and not replace_steps:
        print('step sequences differ from the expected file (not rewritten): %s' % bad)
        return 1
    for n in bad:
        old, new = want['visitors'][n], runs[n]['actual']
        if [e[0] for e in old] != [e[0] for e in new]:
            print('visitor %s: step ids differ (only values may be replaced): %s / %s' % (n, old, new))
            return 1
        for a, b in zip(old, new):
            if a != b:
                print('replace %s %s: %r -> %r' % (n, a[0], a[1], b[1]))
        want['visitors'][n] = new
    for n, r in runs.items():
        if n not in want['visitors']:
            want['visitors'][n] = r['actual']
    want['visitorsNote'] = ('TASK-239 / TASK-312 f60: step ids of visitors A-F ([id, value], value = ms since t0; '
                            'end = furthest funnel index; leave_step has no value), each in a clean context with '
                            'touch; page.clock installed and paused before navigation, stepped in 16 ms to t0, every '
                            'action at an exact fake time (shoot.py f30_visitor_a..e, f60_visitor_f); window 60 s')
    want['pressesNote'] = ('TASK-240 f60:press:<target>:<gx>_<gy> per visitor ([id, value], value = ms since t0; '
                           'cell = floor(x / 40)_floor(y / 40) on the logical 1280x800 field); visitor E adds touch '
                           'presses at the logical points other visitors press with the mouse, F a right click and a '
                           'two-finger touch')
    want['presses'] = {n: r['presses'] for n, r in runs.items()}
    want['heartbeatsNote'] = ('TASK-240 / TASK-312 f60:hb:<s>:moved|idle|visible|step|hover:<target> per visitor at '
                              '5..60 s while the page is open (moved = logical px since the previous beat, idle = ms '
                              'since the last input at the nominal beat time, step = furthest funnel index, hover = '
                              'the press target at the last pointer position, no value)')
    want['heartbeats'] = {n: r['heartbeats'] for n, r in runs.items()}
    want['detailNote'] = ('TASK-312 f60:pt / run / key / rclick / resize / orient / wheel / pinch per visitor in send '
                          'order ([id, value]; pt and the input events: ms since t0, run: run time in ms)')
    want['detail'] = {n: r['detail'] for n, r in runs.items()}
    with open(EXPECTED, 'w') as f:
        json.dump(want, f, indent=1)
        f.write('\n')
    print('wrote %s: visitors %s, presses %s, heartbeats %s, detail %s' % (
        os.path.relpath(EXPECTED, ROOT), list(want['visitors']), {n: len(v) for n, v in want['presses'].items()},
        {n: len(v) for n, v in want['heartbeats'].items()}, {n: len(v) for n, v in want['detail'].items()}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], '--init' in sys.argv[2:], '--replace-steps' in sys.argv[2:]))
