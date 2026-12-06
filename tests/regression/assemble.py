#!/usr/bin/env python3
# Builds <outdir>/regression.log from <outdir>/logs/*.log (written by tests/regression/run_checks.sh), quoting each
# check's own summary lines. The expected counts (shoot levelNN scenarios, sim scenarios, fuzz seeds) come from
# <outdir>/logs/plan.json, so preview and full runs are judged on what they ran. Ported from the TASK-213 tools.
#   python3 tests/regression/assemble.py <outdir> <outdir>/regression.log      exit 0 = ALL PASS, 1 otherwise
import json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
D = os.path.abspath(sys.argv[1]); L = f'{D}/logs'; out = []; fails = []
def lines(n): return open(f'{L}/{n}.log').read().splitlines() if os.path.exists(f'{L}/{n}.log') else ['MISSING LOG ' + n]
def ex(n):
    e = [l for l in lines(n) if l.startswith('exit=')]; return e[-1] if e else 'exit=MISSING'
def ok0(n): return ex(n).startswith('exit=0 ')
def sec(title): out.append(''); out.append('# ' + title)
def chk(ok, what):
    out.append(('PASS ' if ok else 'FAIL ') + what)
    if not ok: fails.append(what)
plan = json.load(open(f'{L}/plan.json'))
mode = plan['mode']; seeds = [int(s) for s in plan['seeds'].split()]
shard_sc = [s.split(',') for s in plan['shards']]
levels = [s for sh in shard_sc for s in sh if re.fullmatch(r'level\d+', s)]
sims = plan['sim'].split(',')
out.append(f'physics/visual regression (tests/regression/run_checks.sh {mode})')
out.append(open(f'{L}/head.txt').read().strip())
out.append(open(f'{L}/run_checks.done').read().strip() if os.path.exists(f'{L}/run_checks.done') else 'run_checks.done MISSING')
sec('shoot.py, %d scenarios in 4 shards (%s)' % (sum(map(len, shard_sc)), 'tests/regression/shard0..3.txt' if mode == 'full' else 'preview subset'))
# TASK-328: srcId 31 lineK 4 -> 3, no 3-line win known: level31 is a limit check (3 lines accepted, a 4th refused,
# the run ends win/off/still) and passes on its LEVEL31_LIMIT pass=true row with 0 errors instead of a win
# TASK-329: srcId 24 lineK 3 -> 2, no 2-line win known then: level24 was a limit check too (2 accepted, a 3rd refused)
# TASK-332: level31 is a win again (real-player 3-line solution, TASK-331), only level24 stays a limit check
# TASK-333: level24 is a win again (2-line win from a local search around a real-player win), no limit checks left
LIMIT_LEVELS = set()
lv, lim = {}, {}
for i in range(4):
    ls = lines(f'shoot_s{i}')
    for l in ls:
        if l.startswith(('OK:', 'FAILED', 'exit=')): out.append(f'  shoot_s{i}: ' + l)
        m = re.match(r'^LEVEL(\d+)_LIMIT (\{.*\})', l)  # TASK-328: limit-check levelNN (printed before its errors= row)
        if m: lim[f'level{m.group(1)}'] = json.loads(m.group(2))
        m = re.match(r'^(level\d+)\s+errors=(\d+)', l)
        if m: lv[m.group(1)] = {'errors': int(m.group(2))}
        m = re.search(r'levelCompleted=(\w+) winFrame=(\w+)', l)
        if m and lv:
            last = list(lv)[-1]; lv[last].update(won=m.group(1) == 'True', frame=m.group(2))
    chk(ok0(f'shoot_s{i}') and any(l.startswith('OK:') for l in ls), f'shoot shard {i} {ex(f"shoot_s{i}")}')
if mode == 'full':  # TASK-276: every shoot.py SCENARIOS key is in exactly the shard files, and the run ran them all
    import ast
    tree = ast.parse(open(os.path.join(ROOT, 'tests/visual/shoot.py')).read())
    known = next([k.value for k in n.value.keys] for n in tree.body if isinstance(n, ast.Assign)
                 and any(getattr(t, 'id', None) == 'SCENARIOS' for t in n.targets))
    files = [s for i in range(4) for s in open(f'{HERE}/shard{i}.txt').read().strip().split(',') if s]
    ran = [s for sh in shard_sc for s in sh if s]
    miss = [s for s in known if s not in files]; unk = sorted(set(files) - set(known))
    dup = sorted({s for s in files if files.count(s) > 1}); not_run = [s for s in known if s not in ran]
    out.append(f'  SCENARIOS {len(known)} in shard files {len(files)} not_in_any_shard {miss} unknown {unk} duplicates {dup} not_run {not_run}')
    chk(not miss and not unk and not dup and not not_run, f'shoot coverage: {len(known)} SCENARIOS, not_in_any_shard {miss}, unknown {unk}, duplicates {dup}, not_run {not_run}')
# TASK-310: editor drafts (shoot scenario editor_drafts, cases a-e in its drafts.json) wherever the plan runs it
for i, sh in enumerate(shard_sc):
    if 'editor_drafts' in sh:
        p = f'{D}/shoot_s{i}/drafts.json'
        try: dj = json.load(open(p))
        except Exception: dj = {}
        cs = dj.get('cases', {})
        out.append('  editor_drafts cases: ' + ' '.join(f'{k}={c.get("pass")}' for k, c in sorted(cs.items())) + f' consoleErrors={dj.get("consoleErrors")}')
        chk(dj.get('pass') is True and sorted(cs) == list('abcde') and all(c.get('pass') is True for c in cs.values()),
            f'editor_drafts (shoot_s{i}/drafts.json) pass={dj.get("pass")} cases {len(cs)}/5')
# TASK-311: telemetry gaps (shoot scenario telemetry_gaps: gaps.json checks, session_end.json one end per session id)
for i, sh in enumerate(shard_sc):
    if 'telemetry_gaps' in sh:
        gj, sj = {}, {}
        try: gj = json.load(open(f'{D}/shoot_s{i}/gaps.json'))
        except Exception: pass
        try: sj = json.load(open(f'{D}/shoot_s{i}/session_end.json'))
        except Exception: pass
        ck = gj.get('checks', {})
        out.append('  telemetry_gaps checks: ' + ' '.join(f'{k}={v}' for k, v in ck.items()) + f' sessions={sj.get("perSession")}')
        chk(gj.get('pass') is True and ck and all(ck.values()) and sj.get('pass') is True,
            f'telemetry_gaps (shoot_s{i}/gaps.json pass={gj.get("pass")} checks {sum(map(bool, ck.values()))}/{len(ck)}, session_end.json pass={sj.get("pass")})')
# TASK-313: screen time (shoot scenario telemetry_screens: screens.json visits = scripted durations, totals = sums)
for i, sh in enumerate(shard_sc):
    if 'telemetry_screens' in sh:
        sj = {}
        try: sj = json.load(open(f'{D}/shoot_s{i}/screens.json'))
        except Exception: pass
        ck = sj.get('checks', {})
        out.append('  telemetry_screens checks: ' + ' '.join(f'{k}={v}' for k, v in ck.items()))
        chk(sj.get('pass') is True and ck and all(ck.values()),
            f'telemetry_screens (shoot_s{i}/screens.json pass={sj.get("pass")} checks {sum(map(bool, ck.values()))}/{len(ck)})')
# TASK-339: viewport coverage (shoot scenario viewports: viewports/viewports.json canvas / margins / menu per window size)
for i, sh in enumerate(shard_sc):
    if 'viewports' in sh:
        vj = {}
        try: vj = json.load(open(f'{D}/shoot_s{i}/viewports/viewports.json'))
        except Exception: pass
        vs = {k: v for k, v in vj.items() if k != 'pass'}
        out.append('  viewports: ' + ' '.join(f'{k}=' + '/'.join(str(v.get(c, {}).get('pass')) for c in ('canvas', 'margins', 'menu')) for k, v in vs.items()))
        chk(vj.get('pass') is True and len(vs) == 6 and all(v.get('pass') is True for v in vs.values()),
            f'viewports (shoot_s{i}/viewports/viewports.json pass={vj.get("pass")} sizes {sum(v.get("pass") is True for v in vs.values())}/{len(vs)})')
# TASK-346: finger-sized touch targets (shoot scenario touch_targets: touch_targets.json, touch + mouse probes)
for i, sh in enumerate(shard_sc):
    if 'touch_targets' in sh:
        tj = {}
        try: tj = json.load(open(f'{D}/shoot_s{i}/touch_targets.json'))
        except Exception: pass
        rows = {m: [x.get('pass') for k in ('a', 'b', 'e') for x in tj.get(m, {}).get(k, [])] + [tj.get(m, {}).get(k, {}).get('pass') for k in ('c', 'd') if k in tj.get(m, {})] for m in ('touch', 'mouse')}
        out.append('  touch_targets: ' + ' '.join(f'{m}={sum(v is True for v in r)}/{len(r)}' for m, r in rows.items()))
        chk(tj.get('pass') is True and all(r and all(v is True for v in r) for r in rows.values()),
            f'touch_targets (shoot_s{i}/touch_targets.json pass={tj.get("pass")})')
# TASK-347: touch aim (shoot scenario touch_aim: touch_aim.json, a: tap / down / moved / lifted, b still touch, c single gesture, d visible trail)
for i, sh in enumerate(shard_sc):
    if 'touch_aim' in sh:
        aj = {}
        try: aj = json.load(open(f'{D}/shoot_s{i}/touch_aim.json'))
        except Exception: pass
        rows = {k: aj.get('a', {}).get(k, {}).get('pass') for k in ('tap', 'down', 'moved', 'lifted')}
        rows.update({k: aj.get(k, {}).get('pass') for k in ('b', 'c', 'd')})
        out.append('  touch_aim: ' + ' '.join(f'{k}={v}' for k, v in rows.items()))
        chk(aj.get('pass') is True and all(v is True for v in rows.values()),
            f'touch_aim (shoot_s{i}/touch_aim.json pass={aj.get("pass")} {sum(v is True for v in rows.values())}/{len(rows)})')
wins = sorted([k for k, v in lv.items() if k not in LIMIT_LEVELS and v.get('won') and v['errors'] == 0], key=lambda s: int(s[5:]))
lims = sorted([k for k, v in lv.items() if k in LIMIT_LEVELS and v['errors'] == 0 and lim.get(k, {}).get('pass') is True])
out.append('  levelNN wins: ' + ' '.join(f'{k}@{lv[k]["frame"]}' for k in wins)
           + ''.join(f' {k}:limit(end={lim[k].get("end")},frames={lim[k].get("frames")})' for k in lims))
chk(sorted(wins + lims) == sorted(levels) and len(lv) == len(levels),
    f'every levelNN wins: {len(wins)}/{len(levels) - len(set(levels) & LIMIT_LEVELS)} + limit checks {len(lims)}/{len(set(levels) & LIMIT_LEVELS)} (scenarios seen {len(lv)})')
sec(f'tests/portal/sim.py, {len(sims)} scenarios ({plan["sim"]})')
s = lines('sim'); out += ['  ' + l for l in s if l.startswith('OK') or ' FAIL' in l]
np_ = sum(1 for l in s if re.match(r'^[SW]\d+ PASS', l)); nf = sum(1 for l in s if re.match(r'^[SW]\d+ FAIL', l))
chk(ok0('sim') and np_ == len(sims) and nf == 0, f'sim PASS lines {np_}/{len(sims)}, FAIL lines {nf}, {ex("sim")}')
sec('tests/portal/fuzz.py default / --crossing / --backside / --touching, seeds ' + ','.join(map(str, seeds)))
for m in ('default', 'crossing', 'backside', 'touching'):
    for sd in seeds:
        n = f'fuzz_{m}_s{sd}'; j = [l for l in lines(n) if l.startswith('{"cases"')]
        r = json.loads(j[-1]) if j else {}
        out.append(f'  {n}: cases={r.get("cases")} teleports={r.get("teleports")} traps={r.get("traps")} embedded={r.get("embedded")} nan={r.get("nanCount")} tunnels={r.get("tunnels")} traceHash={r.get("traceHash","")[:16]} | ' + ' '.join(l for l in lines(n) if l.startswith('PASS') or l.startswith('FAIL')))
        chk(ok0(n) and r.get('traps') == 0 and r.get('embedded') == 0, f'{n} trapped 0 embedded 0 {ex(n)}')
for n in ('rimtrap', 'embed'):
    sec(f'tests/portal/{n}.py (committed baseline in tests/portal/baselines + hash-pinned allowlist)')
    out += ['  ' + l for l in lines(n) if re.match(r'^(front_diff|repro\.|baseline=|EXIT)', l)]
    chk(ok0(n) and 'EXIT 0' in lines(n), f'{n} {ex(n)}')
sec('node tests/physics/portal_parity.mjs (TASK-278: node harness vs browser, bit for bit, incl. the glibc sin/cos port)')
pl = lines('portal_parity'); out += ['  ' + l[:400] for l in pl if l.startswith(('math check:', 'portal parity:', 'fresh-scope', 'MISSING'))]
pp = [l for l in pl if re.match(r'^portal parity: scenes \d+, .*mismatching scenes 0,.* pass true$', l)]
mc = [l for l in pl if l.startswith('math check: ')]
try: mok = bool(mc) and json.loads(mc[-1][len('math check: '):]).get('ok') is True
except ValueError: mok = False
chk(ok0('portal_parity') and bool(pp) and mok, f'portal_parity mismatching scenes 0 pass true {bool(pp)}, math ok {mok}, {ex("portal_parity")}')
sec('tests/platform/test_backends.py, test_analytics.py --backend none, stats_report.py fixture (TASK-280), tap_audit self-test (TASK-295)')
bl = lines('backends'); out += ['  backends: ' + l[:200] for l in bl if re.match(r'^(\w+\s+platformId=|index:|OK:|FAILED|MISSING)', l)]
chk(ok0('backends') and 'OK: 5 backends' in bl, f'backends OK: 5 backends {"OK: 5 backends" in bl}, {ex("backends")}')
al = lines('analytics'); out += ['  analytics: ' + l[:200] for l in al if re.match(r'^(none\s|OK$|FAILED|MISSING)', l)]
anone = any(re.match(r'^none\s.*\sPASS$', l) for l in al); afin = [l for l in al if not l.startswith('exit=')]
chk(ok0('analytics') and anone and bool(afin) and afin[-1] == 'OK', f'analytics none PASS {anone}, final OK {bool(afin) and afin[-1] == "OK"}, {ex("analytics")}')
sl = lines('stats_fixture'); sj = [l for l in sl if l.startswith('{"equal":')]
try: seq = bool(sj) and json.loads(sj[-1]).get('equal') is True
except ValueError: seq = False
out += ['  stats_fixture: ' + l[:200] for l in sj or [l for l in sl if l.startswith('MISSING')]]
chk(ok0('stats_fixture') and seq, f'stats_fixture check_fixture "equal":true {seq}, {ex("stats_fixture")}')
tl = lines('tap_audit_selftest'); ta = [l for l in tl if re.fullmatch(r'(\d+)/\1 assertions passed', l)]
tfin = [l for l in tl if not l.startswith('exit=')]; tpass = bool(tfin) and tfin[-1] == 'PASS'
out += ['  tap_audit_selftest: ' + l[:200] for l in tl if re.match(r'^(\d+/\d+ assertions passed|PASS$|FAIL|MISSING)', l)]
chk(ok0('tap_audit_selftest') and bool(ta) and tpass, f'tap_audit_selftest N/N assertions passed {bool(ta)}, final PASS {tpass}, {ex("tap_audit_selftest")}')
sec('tests/platform/ga_endcap.py (TASK-319: session_end length capped at 86400 s in the close batch)')
gl = lines('ga_endcap'); out += ['  ga_endcap: ' + l[:200] for l in gl if re.match(r'^(ok |FAIL|PASS$|MISSING)', l)]
gfin = [l for l in gl if not l.startswith('exit=')]
gok = [l for l in gl if l.startswith('ok ')]
chk(ok0('ga_endcap') and bool(gfin) and gfin[-1] == 'PASS' and len(gok) == 7 and not any(l.startswith('FAIL') for l in gl),
    f'ga_endcap 7 ok assertions {len(gok) == 7}, final PASS {bool(gfin) and gfin[-1] == "PASS"}, {ex("ga_endcap")}')
sec('tests/platform/ga_pending.py (TASK-320: calls made before the GA init answers replayed once on the next visit)')
pl2 = lines('ga_pending'); out += ['  ga_pending: ' + l[:200] for l in pl2 if re.match(r'^(ok |FAIL|PASS$|MISSING)', l)]
pfin = [l for l in pl2 if not l.startswith('exit=')]
pok = [l for l in pl2 if l.startswith('ok ')]
chk(ok0('ga_pending') and bool(pfin) and pfin[-1] == 'PASS' and len(pok) == 15 and not any(l.startswith('FAIL') for l in pl2),
    f'ga_pending 15 ok assertions {len(pok) == 15}, final PASS {bool(pfin) and pfin[-1] == "PASS"}, {ex("ga_pending")}')
sec('tests/platform/ga_unload_cancel.py (TASK-325: beforeunload without pagehide: session reopened on input, no duplicate end rows)')
ul = lines('ga_unload_cancel'); out += ['  ga_unload_cancel: ' + l[:200] for l in ul if re.match(r'^(ok |FAIL|PASS$|MISSING)', l)]
ufin = [l for l in ul if not l.startswith('exit=')]
uok = {l.split(':')[0][3:] for l in ul if l.startswith('ok ')}
UNEED = {'sessionClosedAtBeforeunload', 'reopenedOnInput', 'newSessionId', 's1SessionEndOnce', 's1LevelsSeenOnce', 's1PlayTotalOnce',
         's2SessionEndOnceAtClose', 'noDuplicateUuids', 'everyEventsBodyHmacOk', 'noPageErrors'}
chk(ok0('ga_unload_cancel') and bool(ufin) and ufin[-1] == 'PASS' and UNEED <= uok and not any(l.startswith('FAIL') for l in ul),
    f'ga_unload_cancel {len(UNEED & uok)}/{len(UNEED)} ok assertions, final PASS {bool(ufin) and ufin[-1] == "PASS"}, {ex("ga_unload_cancel")}')
sec('node tests/physics/edge_cases.mjs')
out += ['  ' + l for l in lines('edge') if l.startswith(('PASS', 'FAIL', 'ALL'))]
chk(ok0('edge') and 'ALL PASS' in lines('edge'), f'edge_cases {ex("edge")}')
sec('tests/physics/run_fast.sh (energy, stuck, portal_fast, edge_cases)')
out += ['  ' + l for l in lines('run_fast') if re.match(r'^(energy|stuck|portal_fast|edge_cases|wall|RUN_FAST)', l)]
chk(ok0('run_fast') and 'RUN_FAST PASS' in lines('run_fast'), f'run_fast {ex("run_fast")}')
sec('invariants: --fuzz 1-5 --chains 1-5 (headless), --levels, --browser --portal-fuzz 1-3')
for n in ('inv_fuzz_chains', 'inv_levels', 'inv_portal'):
    t = [l for l in lines(n) if 'total:' in l or l.startswith('TOTAL')]; out += [f'  {n}: ' + l for l in t]
    tot = [l for l in t if l.startswith('TOTAL')]
    chk(ok0(n) and bool(tot) and re.search(r'I1 0 I2 0 I3 0 T 0', tot[-1]) is not None, f'{n} 0 violations {ex(n)}')
sec('rolling.mjs x3 vs tests/physics/rolling_accepted.json (tests/physics/rolling_compare.py, TASK-199 rule)')
for i in (1, 2, 3): chk(ok0(f'rolling_{i}'), f'rolling run {i} {ex(f"rolling_{i}")}')
out += ['  ' + l for l in lines('rolling_compare') if l.startswith(('rolling metrics', 'outside:'))]
rj = f'{D}/rolling.json'
chk(ok0('rolling_compare') and os.path.exists(rj) and json.load(open(rj)).get('pass') is True, f'rolling within tolerance {ex("rolling_compare")}')
for n, key in (('preview_check', 'allPass True'), ('trail_check', 'allPass True'), ('trail_speed', 'allPass True'), ('speed_check', 'allPass')):
    sec(n + (' (base: git archive 7bf1d25 + fonts/img + this tree\'s js/ball.js, js/portal.js, js/levels.js)' if n == 'trail_speed' else ''))
    out += ['  ' + l for l in lines(n) if l.startswith(('allPass', 'PASS identity', 'FAIL', 'PASS fill', 'PASS srcId', 'points', 'shared'))]
    chk(ok0(n) and any(l.startswith(key) for l in lines(n)), f'{n} {ex(n)}')
if os.path.exists(f'{D}/trail_speed.json'):
    ts = json.load(open(f'{D}/trail_speed.json')); mm = json.dumps(ts.get('mismatches', ts.get('mismatchTotal')))
    out.append('  trail_speed.json mismatches: ' + mm)
sec('node tests/visual/map_check.mjs')
out += ['  ' + l[:160] for l in lines('map_check') if l.startswith('{"pass"')]
chk(ok0('map_check'), f'map_check {ex("map_check")}')
sec('node tests/levels/frozen_check.mjs (TASK-243 frozen layouts vs tests/levels/frozen.json)')
out += ['  ' + l for l in lines('frozen_check') if l.startswith(('FAIL', 'FROZEN', 'ERROR'))]
chk(ok0('frozen_check') and any(l.startswith('FROZEN OK') for l in lines('frozen_check')), f'frozen_check {ex("frozen_check")}')
sec('telemetry sequences (tests/regression/seq_check.py, independent of shoot.py verdicts)')
r = subprocess.run([sys.executable, os.path.join(HERE, 'seq_check.py'), D], capture_output=True, text=True, cwd=ROOT)
out.append('  ' + (r.stdout.strip() or r.stderr.strip().splitlines()[-1] if (r.stdout or r.stderr) else 'no output'))
chk(r.returncode == 0 and 'equal: True' in r.stdout, 'telemetry sequences equal')
sec('SUMMARY'); out.append(f'failed rows: {len(fails)} {fails}'); out.append('ALL PASS' if not fails else 'NOT ALL PASS')
open(sys.argv[2], 'w').write('\n'.join(out) + '\n'); print('\n'.join(out[-3:]))
sys.exit(0 if not fails else 1)
