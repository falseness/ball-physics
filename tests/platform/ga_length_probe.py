#!/usr/bin/env python3
"""Probe the GameAnalytics session_end length limit through the relay (TASK-319).

For each --lengths value, one separate signed /events request (as the SDK signs: HMAC-SHA256(secret, raw body),
base64) through https://stats.playdiplomacy.online/q/<game key>/e holding one session_end row (build 'test-probe-319',
unique user/session per run, so reports exclude it). Records each HTTP status and the tap record's status;
MAX = the largest accepted (200) length. Keys from GA_KEYS in analytics/backends/gameanalytics.js.
Writes compact JSON to --out. Exit 0 when every request got an answer.
"""
import argparse, base64, datetime, hashlib, hmac, json, os, re, sys, time, urllib.error, urllib.request, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND = os.path.join(ROOT, 'analytics', 'backends', 'gameanalytics.js')
RELAY = 'https://stats.playdiplomacy.online'


def keys():
    m = re.search(r"var GA_KEYS = \{gameKey: '([0-9a-f]*)', secretKey: '([0-9a-f]*)'\}", open(BACKEND).read())
    return m.group(1), m.group(2)


def row(user, session, length, build):
    return {'v': 2, 'event_uuid': str(uuid.uuid4()), 'user_id': user, 'client_ts': int(time.time()),
            'sdk_version': 'javascript 5.0.0', 'os_version': 'linux 0.0.0', 'manufacturer': 'unknown',
            'device': 'unknown', 'browser_version': 'chrome 148', 'platform': 'linux', 'session_id': session,
            'session_num': 1, 'connection_type': 'lan', 'build': build, 'category': 'session_end', 'length': length}


def post(game_key, secret, events):
    body = json.dumps(events, separators=(',', ':')).encode()
    auth = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    req = urllib.request.Request('%s/q/%s/e' % (RELAY, game_key), data=body, method='POST',
                                 headers={'Content-Type': 'application/json', 'Authorization': auth,
                                          'User-Agent': 'ball-physics ga_length_probe'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode(errors='replace')[:300]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors='replace')[:300]


def tap_status(tap_dir, game_key, ev_uuid):
    day = datetime.datetime.utcnow()
    for d in (day, day - datetime.timedelta(days=1)):
        p = os.path.join(tap_dir, 'events-%s-%s.jsonl' % (game_key, d.strftime('%Y-%m-%d')))
        if not os.path.exists(p):
            continue
        with open(p, 'rb') as f:
            f.seek(max(0, os.path.getsize(p) - 20_000_000))
            for ln in f:
                if ev_uuid.encode() in ln:
                    r = json.loads(ln)
                    return {'status': r.get('status'), 'test': r.get('test'), 'ts': r.get('ts')}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lengths', default='86400,86401,99875')
    ap.add_argument('--build', default='test-probe-319')
    ap.add_argument('--tap-dir', default='/var/lib/ga-tap')
    ap.add_argument('--out')
    a = ap.parse_args()
    game_key, secret = keys()
    user = 'probe319-' + uuid.uuid4().hex[:12]
    res = {'ts': datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z', 'build': a.build, 'user_id': user,
           'url': RELAY + '/q/<gameKey>/e', 'probes': []}
    for n in [int(x) for x in a.lengths.split(',')]:
        ev = row(user, str(uuid.uuid4()), n, a.build)
        st, text = post(game_key, secret, [ev])
        res['probes'].append({'length': n, 'status': st, 'answer': text, 'uuid': ev['event_uuid']})
        time.sleep(1)
    time.sleep(2)
    for p in res['probes']:
        p['tap'] = tap_status(a.tap_dir, game_key, p['uuid'])
    ok = [p['length'] for p in res['probes'] if p['status'] == 200]
    res['MAX'] = max(ok) if ok else None
    res['statusByLength'] = {str(p['length']): p['status'] for p in res['probes']}
    out = json.dumps(res, separators=(',', ':'))
    if a.out:
        open(a.out, 'w').write(out + '\n')
    print(out)
    return 0 if all(p['status'] for p in res['probes']) else 1


if __name__ == '__main__':
    sys.exit(main())
