#!/usr/bin/env python3
"""TASK-293 self-test of tools/tap_audit.py's duplicate event_uuid class.

Builds a temp tap dir with one per-key file per day over 2 days and checks:
  - 2 real repeats of uuids from earlier 200 records are counted (one on each day, the day-2 one across files)
  - a repeat inside a 401 record is not counted
  - a repeat inside a test record (flag or 'test-' build) is not in the real count
  - a uuid twice inside one record is not a repeat
  - --after splits the repeats: one before, one after
  - TASK-323: audit.md line 3 names the cut-off 'TASK-285 relay deploy' only for the default --after (a second run
    without --after); with a custom --after that line has no 'TASK-285'; --after-label TEXT is printed instead
Exits 0 on pass, 1 on any failed assertion.
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEY = '6254c0dd9e9a91ef0e680ee697f8c1a8'
AFTER = '2026-11-02T12:00:00Z'


def ev(u, build='dev-20261101'):
    return {'category': 'design', 'event_id': 'x', 'event_uuid': u, 'build': build, 'user_id': 'u1'}


def rec(ts, status, body, test=False):
    # the relay's field order: ts, test, ip, ua, path, status, then the body last
    return json.dumps({'ts': ts, 'test': test, 'ip': '10.0.0.1', 'ua': 'UA', 'path': f'/v2/{KEY}/events',
                       'status': status, 'body': body})


DAY1 = [
    rec('2026-11-01T10:00:00.000Z', 200, [ev('aaaaaaaa-1'), ev('bbbbbbbb-1'), ev('cccccccc-1')]),  # line 1
    rec('2026-11-01T10:00:01.000Z', 200, [ev('aaaaaaaa-1'), ev('dddddddd-1'), ev('dddddddd-1')]),  # line 2: real repeat #1 (aaaa); dddd twice in one record
    rec('2026-11-01T10:00:02.000Z', 401, [ev('bbbbbbbb-1')]),                                     # line 3: 401 repeat, not counted
    rec('2026-11-01T10:00:03.000Z', 200, [ev('cccccccc-1')], test=True),                          # line 4: test-flag repeat
    rec('2026-11-01T10:00:04.000Z', 200, [ev('cccccccc-1', build='test-20261101')]),              # line 5: test-build repeat
]
DAY2 = [
    rec('2026-11-02T13:00:00.000Z', 200, [ev('bbbbbbbb-1', build='dev-20261102'), ev('eeeeeeee-1')]),  # line 1: real repeat #2, after AFTER
]

checks = []


def check(name, got, want):
    ok = got == want
    checks.append(ok)
    print(f"{'ok  ' if ok else 'FAIL'} {name}: got {got!r} want {want!r}")


with tempfile.TemporaryDirectory() as tmp:
    tap, out = os.path.join(tmp, 'tap'), os.path.join(tmp, 'out')
    os.makedirs(tap)
    for day, lines in (('2026-11-01', DAY1), ('2026-11-02', DAY2)):
        with open(os.path.join(tap, f'events-{KEY}-{day}.jsonl'), 'w') as f:
            f.write('\n'.join(lines) + '\n')
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'tap_audit.py'), '--dir', tap, '--after', AFTER,
                        '--out', out], capture_output=True, text=True)
    check('tap_audit.py exit code', p.returncode, 0)
    if p.returncode:
        print(p.stdout, p.stderr)
        sys.exit(1)
    rep = json.load(open(os.path.join(out, 'audit.json')))
    md = open(os.path.join(out, 'audit.md')).read()
    g = rep['keys'][KEY]
    d1, d2 = g['days']['2026-11-01'], g['days']['2026-11-02']
    check('total real duplicates (2 real repeats; 401, test and in-record repeats not counted)', g['total']['dup']['real'], 2)
    check('day 2026-11-01 real duplicates', d1['dup']['real'], 1)
    check('day 2026-11-02 real duplicates (repeat of a day-1 uuid, across files)', d2['dup']['real'], 1)
    check(f'after {AFTER} real duplicates (the one before is excluded)', g['after']['dup']['real'], 1)
    check('day 1 example', d1['dup_examples'], [{'uuid': 'aaaaaaaa', 'first': f'events-{KEY}-2026-11-01.jsonl:1 2026-11-01T10:00:00.000Z',
                                                  'repeat': f'events-{KEY}-2026-11-01.jsonl:2 2026-11-01T10:00:01.000Z', 'build': 'dev-20261101'}])
    check('day 2 example', d2['dup_examples'], [{'uuid': 'bbbbbbbb', 'first': f'events-{KEY}-2026-11-01.jsonl:1 2026-11-01T10:00:00.000Z',
                                                  'repeat': f'events-{KEY}-2026-11-02.jsonl:1 2026-11-02T13:00:00.000Z', 'build': 'dev-20261102'}])
    check('status classes unchanged: 200 real / test', (g['total']['200']['real'], g['total']['200']['test']), (3, 2))
    check('status classes unchanged: 401 real', g['total']['401']['real'], 1)
    check("audit.md has the 'dup real' column", '| dup real |' in md, True)
    check("audit.md After line has 'real duplicates = **1**'", 'real duplicates = **1**' in md, True)
    check('audit.md lists the day-2 example', f'`bbbbbbbb` first events-{KEY}-2026-11-01.jsonl:1' in md, True)
    # TASK-323: the cut-off label in the header (audit.md line 3)
    hdr = md.split('\n')[2]
    check(f"custom --after: audit.md line 3 has 'ts >= {AFTER}.' and no 'TASK-285'",
          (f'ts >= {AFTER}.' in hdr, 'TASK-285' in hdr), (True, False))
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    from tap_audit import TASK285_DEPLOY
    runs = {}
    for name, extra in (('default', []), ('label', ['--after', AFTER, '--after-label', 'TASK-999 fix commit'])):
        o = os.path.join(tmp, 'out_' + name)
        q = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'tap_audit.py'), '--dir', tap, *extra, '--out', o],
                           capture_output=True, text=True)
        runs[name] = (q.returncode, open(os.path.join(o, 'audit.md')).read().split('\n')[2] if q.returncode == 0 else '', q.stdout)
    rc, h, so = runs['default']
    check("default --after: audit.md line 3 has 'ts >= <TASK-285 deploy> (TASK-285 relay deploy).', exit 0",
          (rc, f'ts >= {TASK285_DEPLOY} (TASK-285 relay deploy).' in h), (0, True))
    check('default --after: printed summary names the TASK-285 relay deploy', f'after {TASK285_DEPLOY} (TASK-285 relay deploy):' in so, True)
    rc, h, so = runs['label']
    check("--after-label: audit.md line 3 has 'ts >= <after> (TASK-999 fix commit).' and no 'TASK-285', exit 0",
          (rc, f'ts >= {AFTER} (TASK-999 fix commit).' in h, 'TASK-285' in h), (0, True, False))

print(f"{sum(checks)}/{len(checks)} assertions passed")
print('PASS' if all(checks) else 'FAIL')
sys.exit(0 if all(checks) else 1)
