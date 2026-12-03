#!/usr/bin/env python3
"""TASK-287: audit the GA relay tap (/var/lib/ga-tap) for /events uploads GameAnalytics did not accept.

For each game key and UTC day, counts the POST /v2/<key>/events records by status class
  200        accepted by GA
  401        GA rejected the HMAC (a body that is not the one the client signed, e.g. cut short)
  truncated  the relay got fewer bytes than Content-Length and did not forward the upload (TASK-285 status 'truncated';
             the older TASK-284 records with status 400 + a 'truncated' {got, want} field count here too)
  other      any other status (counted per code)
split into test traffic (the record's 'test' flag, or a 'test-' build in the body, as tools/stats_report.py) and real
players, and lists the first 3 examples of each non-200 class (test and real separately). Nothing is filtered out: every
/events record lands in exactly one class.

Duplicates (TASK-293): an event in an accepted (200) real /events record whose event_uuid was already in an earlier
200 real record of the same game key (files in day order, lines in file order) is a duplicate GA counted twice. It is
counted by the day of the repeat (file day) and in 'total' / 'after' as 'dup' {'real': n}, with the first 3 real
examples per day (uuid first 8 chars, first and repeat as file:line + ts, build). Only real 200 records feed the seen
set and are checked: 401 / truncated / other records never count, and test duplicates are not counted (flagged test
records are not fully parsed, for speed; parsing every test body would mean reading ~3 GB of JSON).

The same counts are also given for records at or after --after (default: the TASK-285 relay deploy,
2026-11-27T18:14:31Z), so a fix can be judged on the traffic it saw. TASK-323: the report names the cut-off as the
TASK-285 relay deploy only for the default --after; a custom time is printed alone, or with --after-label TEXT.

Files: events-<key>-<day>.jsonl (one key per file) and the older combined events-<day>.jsonl (the key is taken from
each record's path). Old tap files are only read.

Usage: python3 tools/tap_audit.py [--dir /var/lib/ga-tap] [--after ISO_TS [--after-label TEXT]] [--key KEY ...] --out DIR
Writes DIR/audit.json (compact) and DIR/audit.md; prints the markdown summary table.
"""
import argparse, json, os, re, sys, time
from urllib.parse import parse_qs, urlsplit

TAP_DIR = '/var/lib/ga-tap'
TASK285_DEPLOY = '2026-11-27T18:14:31Z'  # artifacts/TASK-285/deploy.json stop_utc: the relay that records 'truncated'
GAMES = {'6254c0dd9e9a91ef0e680ee697f8c1a8': 'ball-physics', '30115570bdc7d2fb17f377c6e7961d24': 'grapnelninja'}
CLASSES = ('200', '401', 'truncated', 'other')
N_EXAMPLES = 3
FILE_RE = re.compile(r'^events-(?:([0-9A-Za-z]{1,64})-)?(\d{4}-\d{2}-\d{2})\.jsonl$')
# the relay writes ts, test, ip, ua, path, status first (json.dumps of a dict literal) and the body last, so the
# header is read from the start of the line without parsing multi-MB bodies of accepted uploads
HEAD_RE = re.compile(rb'^\{"ts":"([^"]*)","test":(true|false),"ip":"((?:[^"\\]|\\.)*)","ua":"((?:[^"\\]|\\.)*)",'
                     rb'"path":"((?:[^"\\]|\\.)*)","status":("truncated"|\d+|null)')
EVENTS_RE = re.compile(r'^/v2/([0-9A-Za-z]{1,64})/events(?:$|\?)')


def key_of(path):
    m = re.match(r'^/v2/([0-9A-Za-z]{1,64})/', path)
    if m:
        return m.group(1)
    k = (parse_qs(urlsplit(path).query).get('game_key') or [''])[0]
    return k if re.match(r'^[0-9A-Za-z]{1,64}$', k) else 'unknown'


def body_events(body):
    return body if isinstance(body, list) else []


def is_test(rec):
    return bool(rec.get('test')) or any(isinstance(e, dict) and str(e.get('build', '')).startswith('test-')
                                        for e in body_events(rec.get('body')))


def mask_ip(ip):
    p = ip.split('.')
    return '.'.join(p[:3] + ['x']) if len(p) == 4 else (ip.split(':')[0] + ':…' if ':' in ip else ip)


def example(rec, raw_len):
    body = rec.get('body')
    if isinstance(body, dict) and 'undecoded' in body:
        b = body['undecoded']
        shape = {'body': 'undecoded', 'body_chars': len(b), 'body_tail': b[-60:]}
    elif body is None:
        shape = {'body': 'empty'}
    else:
        evs = body_events(body)
        shape = {'body': 'json', 'events': len(evs),
                 'categories': sorted({str(e.get('category')) for e in evs if isinstance(e, dict)})[:6]}
    ex = {'ts': rec.get('ts'), 'test': rec.get('test'), 'ip': mask_ip(str(rec.get('ip', ''))),
          'ua': str(rec.get('ua', ''))[:110], 'status': rec.get('status'), 'line_bytes': raw_len, **shape}
    for k in ('expected_bytes', 'received_bytes', 'error', 'truncated'):
        if k in rec:
            ex[k] = rec[k]
    return ex


def classify(status, rec_trunc):
    if status == 'truncated' or rec_trunc:
        return 'truncated'
    if status in ('200', '401'):
        return status
    return 'other'


def new_bucket():
    return {'total': 0, **{c: {'test': 0, 'real': 0} for c in CLASSES}, 'other_codes': {},
            'examples': {c: {'test': [], 'real': []} for c in CLASSES if c != '200'},
            'dup': {'real': 0}, 'dup_examples': []}


def check_dups(rec, fname, line, ts, seen, buckets, day_bucket):
    """rec: a real 200 /events record. Counts its events whose event_uuid is in seen (earlier real 200 records of the
    key), then adds its uuids to seen (a uuid twice inside one record is not a repeat of an earlier record)."""
    new = {}
    for e in body_events(rec.get('body')):
        if not isinstance(e, dict):
            continue
        u = e.get('event_uuid')
        if not isinstance(u, str) or not u:
            continue
        if u in seen:
            for b in buckets:
                b['dup']['real'] += 1
            if len(day_bucket['dup_examples']) < N_EXAMPLES:
                f0, l0, t0 = seen[u]
                day_bucket['dup_examples'].append({'uuid': u[:8], 'first': f'{f0}:{l0} {t0}',
                                                   'repeat': f'{fname}:{line} {ts}', 'build': e.get('build')})
        elif u not in new:
            new[u] = (fname, line, ts)
    seen.update(new)


def add(b, cls, who, status, rec, raw_len, ex_cache):
    b['total'] += 1
    b[cls][who] += 1
    if cls == 'other':
        b['other_codes'][status] = b['other_codes'].get(status, 0) + 1
    if cls != '200' and len(b['examples'][cls][who]) < N_EXAMPLES:
        b['examples'][cls][who].append(ex_cache())


def scan(path, file_key, day, after, rep, keys, seen_by_key):
    stats = {'file': os.path.basename(path), 'lines': 0, 'events_records': 0, 'parsed_fully': 0, 'unparsed': 0}
    with open(path, 'rb') as f:
        for raw in f:
            stats['lines'] += 1
            m = HEAD_RE.match(raw)
            rec = None
            if m:
                rpath = m.group(5).decode('utf-8', 'replace')
                status = m.group(6).decode().strip('"')
                ts = m.group(1).decode()
                flag_test = m.group(2) == b'true'
            else:  # unexpected layout: parse the whole line
                try:
                    rec = json.loads(raw)
                except ValueError:
                    stats['unparsed'] += 1
                    continue
                rpath, status, ts, flag_test = str(rec.get('path', '')), str(rec.get('status')), str(rec.get('ts', '')), bool(rec.get('test'))
            if not EVENTS_RE.match(rpath):
                continue
            key = file_key or key_of(rpath)
            if keys and key not in keys:
                continue
            stats['events_records'] += 1
            # a 200 needs a full parse only when its test flag is false and the body could carry a 'test-' build;
            # non-200 records are always parsed (they are few) so examples and the TASK-284 'truncated' field are read
            need_full = status != '200' or not flag_test or b'"truncated":{' in raw[-200:]
            if need_full and rec is None:
                try:
                    rec = json.loads(raw)
                    stats['parsed_fully'] += 1
                except ValueError:
                    stats['unparsed'] += 1
                    rec = {'ts': ts, 'test': flag_test, 'path': rpath, 'status': status, 'body': None}
            rec_trunc = bool(rec and isinstance(rec.get('truncated'), dict))
            test = is_test(rec) if rec is not None else flag_test
            cls = classify(status, rec_trunc)
            who = 'test' if test else 'real'
            g = rep['keys'].setdefault(key, {'game': GAMES.get(key, '?'), 'days': {}, 'total': new_bucket(),
                                              'after': new_bucket()})
            d = g['days'].setdefault(day, new_bucket())
            cache = {}

            def ex(rec=rec, raw_len=len(raw)):
                if 'v' not in cache:
                    cache['v'] = example(rec or {'ts': ts, 'test': flag_test, 'status': status}, raw_len)
                return cache['v']
            buckets = (d, g['total']) + ((g['after'],) if after and ts >= after else ())
            for b in buckets:
                add(b, cls, who, status, rec, len(raw), ex)
            if cls == '200' and who == 'real' and rec is not None:
                check_dups(rec, stats['file'], stats['lines'], ts, seen_by_key.setdefault(key, {}), buckets, d)
    return stats


def fmt_cell(b, cls):
    t, r = b[cls]['test'], b[cls]['real']
    return f'{r} / {t}'


def after_label(after, label=None):
    """TASK-323: the name of the --after cut-off: --after-label if given, the TASK-285 relay deploy only for the
    default time, else nothing (a custom time is printed alone)."""
    if label:
        return label
    return 'TASK-285 relay deploy' if after == TASK285_DEPLOY else ''


def after_desc(rep):
    lab = rep.get('after_label') or ''
    return f"{rep['after']} ({lab})" if lab else rep['after']


def markdown(rep):
    out = ['# GA tap audit: /events records by status', '',
           f"Source `{rep['dir']}`, generated {rep['generated']}, {rep['files_scanned']} files, {rep['seconds']} s. "
           f"Cells are **real / test** counts. 'after' = records with ts >= {after_desc(rep)}.", '']
    for key, g in sorted(rep['keys'].items(), key=lambda kv: kv[1]['game']):
        out += [f"## {g['game']} (`{key}`)", '',
                '| day | /events | 200 | 401 | truncated | other | dup real | other codes |',
                '|---|---|---|---|---|---|---|---|']
        rows = sorted(g['days'].items()) + [('**all**', g['total']), (f"**after {rep['after']}**", g['after'])]
        for day, b in rows:
            out.append(f"| {day} | {b['total']} | {fmt_cell(b, '200')} | {fmt_cell(b, '401')} | {fmt_cell(b, 'truncated')} "
                       f"| {fmt_cell(b, 'other')} | {b['dup']['real']} | {json.dumps(b['other_codes']) if b['other_codes'] else ''} |")
        a = g['after']
        out += ['', f"After {rep['after']}: real 401 = **{a['401']['real']}**, real truncated = **{a['truncated']['real']}**, "
                f"real other = **{a['other']['real']}**, real duplicates = **{a['dup']['real']}**; test non-200 = {sum(a[c]['test'] for c in ('401', 'truncated', 'other'))}.", '']
        out += ['### Non-200 examples (first 3 per day, class and traffic)', '']
        anyex = False
        for day, b in sorted(g['days'].items()):
            for cls in ('401', 'truncated', 'other'):
                for who in ('real', 'test'):
                    for e in b['examples'][cls][who]:
                        anyex = True
                        out.append(f"- {day} {cls} {who}: `{json.dumps(e, ensure_ascii=False)}`")
        if not anyex:
            out.append('- none')
        out.append('')
        out += ['### Real duplicate event_uuids (accepted twice; first 3 per day)', '']
        anydup = False
        for day, b in sorted(g['days'].items()):
            for e in b['dup_examples']:
                anydup = True
                out.append(f"- {day}: `{e['uuid']}` first {e['first']}, repeat {e['repeat']}, build {e['build']}")
        if not anydup:
            out.append('- none')
        out.append('')
    return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--dir', default=TAP_DIR)
    ap.add_argument('--after', default=TASK285_DEPLOY, help='also count records with ts >= this (ISO, UTC, Z)')
    ap.add_argument('--after-label', default=None,
                    help="name of the --after cut-off in the report (default: 'TASK-285 relay deploy' for the default "
                         "--after, none for any other time)")
    ap.add_argument('--key', action='append', default=[], help='only these game keys (default: all)')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    t0 = time.time()
    rep = {'dir': a.dir, 'after': a.after, 'after_label': after_label(a.after, a.after_label), 'generated': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
           'classes': list(CLASSES), 'keys': {}, 'files': []}
    keys = set(a.key)
    seen_by_key = {}
    for name in sorted(os.listdir(a.dir)):
        m = FILE_RE.match(name)
        if not m:
            continue
        file_key, day = m.group(1), m.group(2)
        if file_key and keys and file_key not in keys:
            continue
        st = scan(os.path.join(a.dir, name), file_key, day, a.after, rep, keys, seen_by_key)
        rep['files'].append(st)
        print(f"{name}: {st['events_records']} /events records, {st['unparsed']} unparsed", file=sys.stderr, flush=True)
    rep['files_scanned'] = len(rep['files'])
    rep['unparsed'] = sum(f['unparsed'] for f in rep['files'])
    rep['seconds'] = round(time.time() - t0, 1)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'audit.json'), 'w') as f:
        json.dump(rep, f, separators=(',', ':'), ensure_ascii=False)
    md = markdown(rep)
    with open(os.path.join(a.out, 'audit.md'), 'w') as f:
        f.write(md)
    for key, g in rep['keys'].items():
        b, aft = g['total'], g['after']
        print(f"{g['game']} {key[:6]}: events {b['total']} 200 {b['200']} 401 {b['401']} truncated {b['truncated']} "
              f"other {b['other']} | after {after_desc(rep)}: events {aft['total']} real401 {aft['401']['real']} "
              f"realtrunc {aft['truncated']['real']} | dup real {b['dup']['real']} after {aft['dup']['real']} test_non200 {sum(aft[c]['test'] for c in ('401', 'truncated', 'other'))}")
    print(f"wrote {a.out}/audit.json, audit.md ({rep['seconds']} s, unparsed {rep['unparsed']})")


if __name__ == '__main__':
    main()
