#!/usr/bin/env python3
"""TASK-314: the scripted step that changes tests/stats/fixture_expected.json for the TASK-314 report fields and the
2026-11-22 fixture file (make_fixture.py: user-i si1 + si2, user-j sj1). Every value below is written by hand from the
fixture's event lists (make_fixture.py), never taken from a stats_report.py run.

    python3 tests/stats/expected_314.py           # print what would change
    python3 tests/stats/expected_314.py --write   # rewrite fixture_expected.json (refuses when already applied)
    --part first60 | rest                         # only that part (the pre-commit hook caps a commit at 2000 changed
                                                  # lines: the first60 block went in a commit of its own)

Listed changes (docs/telemetry.md 'Stats report', TASK-314):
- files / lines / records / events / unknown_events: the new per-key file (3 records, 240 events, 'screen:lobby:L2');
- every user: play_total_seconds, play_total_source, sessions_without_end, js_errors, screen_seconds,
  screen_total_sessions; every session_list row: play_total, ended; every user level: end_seconds, screen_seconds,
  screen_visits, geo;
- users user-i and user-j (new);
- every level: give_up, win_time, screen_seconds, screen_visits, geo_lines, top_lines; levels 1-3 counts with i/j;
- screen_new (route-map editor screen time); first60 (new: f60 sessions si1 / sj1).
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'fixture_expected.json')
KEY = '6254c0dd9e9a91ef0e680ee697f8c1a8'
NEWFILE = f'events-{KEY}-2026-11-22.jsonl'
ERR1, ERR2 = 'TypeError: x is undefined @ js/main.js:10', 'ReferenceError: y is not defined @ js/telemetry.js:5'
F30_STEPS = ['first_move', 'first_press', 'point1', 'point2', 'line_drag', 'line_delete', 'reject_limit', 'run', 'pause',
             'offmap', 'restart', 'win', 'menu_open', 'map_open', 'level_change', 'hidden']
F30_TARGETS = ['hud_play', 'hud_menu', 'hud_restart', 'hud_speed', 'bin', 'line_end', 'line', 'ball', 'flag', 'field',
               'menu', 'map', 'other']
BEATS = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60]


def level(attempts, max_attempt, wins, fwa, fwe, win_s, restarts, abandons, skips, offmap, prog, lines, end, scs, scv, geo):
    p, d, dr, drr, rl, runs, um = lines
    return {'attempts': attempts, 'max_attempt': max_attempt, 'wins': wins, 'first_win_attempt': fwa,
            'first_win_events': fwe, 'win_seconds': win_s, 'restarts': restarts, 'abandons': abandons, 'skips': skips,
            'offmap': offmap, 'progression': dict(zip(('Start', 'Complete', 'Fail'), prog)),
            'lines': {'place': p, 'delete': d, 'drag': dr, 'drag_rejected': drr, 'reject_limit': rl, 'runs': runs,
                      'used_max': um},
            'end_seconds': end, 'screen_seconds': scs, 'screen_visits': scv, 'geo': geo}


def totals(attempts, wins, restarts, abandons, skips, offmap, place, delete, drag, drag_rej, rej_limit, buttons):
    return dict(zip(('attempts', 'wins', 'restarts', 'abandons', 'skips', 'offmap', 'lines_place', 'lines_delete',
                     'lines_drag', 'lines_drag_rejected', 'lines_reject_limit', 'buttons'),
                    (attempts, wins, restarts, abandons, skips, offmap, place, delete, drag, drag_rej, rej_limit, buttons)))


NO_ERR = {'events': 0, 'by_message': {}, 'by_kind': {}, 'suppressed': 0}
NO_SCREEN = {'pause': 0, 'map': 0, 'win': 0, 'editor': 0, 'play': 0}
# old users: (play_total_seconds = highest milestones summed, sessions from milestones, sessions without session_end)
OLD_USERS = {'user-a': (60, 1, 0), 'user-b': (150, 2, 0), 'user-c': (60, 1, 0), 'user-d': (0, 1, 1),
             'user-e': (0, 1, 1), 'user-f': (0, 2, 2), 'user-h': (0, 1, 1)}
ENDED = {'sa1': True, 'sb1': True, 'sb2': True, 'sc1': True, 'sd1': False, 'se1': False, 'sf1': False, 'sf2': False,
         'sh1': False}

USER_I = {
    'first_seen': '2026-11-22T09:00:00.000Z', 'last_seen': '2026-11-22T15:00:00.000Z', 'inits': 0, 'builds': ['1.0.3'],
    'sessions': 2,
    'session_list': [
        {'session_id': 'si1', 'build': '1.0.3', 'first_ts': '2026-11-22T09:00:00.000Z', 'events': 136,
         'play_seconds': 60, 'length': 120, 'play_total': 95.5, 'ended': True},
        {'session_id': 'si2', 'build': '1.0.3', 'first_ts': '2026-11-22T15:00:00.000Z', 'events': 16,
         'play_seconds': 120, 'length': 0, 'play_total': None, 'ended': False}],
    'levels_tried': [1, 2, 3],
    'levels': {
        '1': level(2, 2, 1, 2, 1, [3], 0, 0, 0, 1, (2, 1, 1), (1, 0, 1, 0, 0, 2, 1),
                   {'offmap': [5.5], 'win': [14.25]}, {'win': 2.5}, {'win': 1}, 2),
        '2': level(3, 3, 0, None, 0, [], 1, 0, 1, 0, (3, 0, 2), (1, 0, 0, 0, 0, 0, 0),
                   {'restart': [40.5], 'skip': [125.0]}, {'editor': 12.0, 'map': 6.75, 'pause': 7.25},
                   {'editor': 1, 'map': 1, 'pause': 2}, 1),
        '3': level(1, 1, 0, None, 0, [], 0, 0, 0, 0, (1, 0, 0), (0, 0, 0, 0, 0, 0, 0), {}, {}, {}, 0)},
    'buttons': {'map_close': 1, 'map_open': 1, 'menu_close': 2, 'menu_open': 2, 'next_level': 1, 'pause': 2,
                'restart': 1, 'run': 1, 'skip_level': 1},
    'button_ctx': {'map_close': {'map': 1}, 'map_open': {'L2': 1}, 'menu_close': {'L2': 2}, 'menu_open': {'L2': 2},
                   'next_level': {'L1': 1}, 'pause': {'L2': 2}, 'restart': {'L2': 1}, 'run': {'L1': 1},
                   'skip_level': {'L2': 1}},
    'play_seconds': 180, 'session_seconds': 120, 'hides': 0, 'levels_seen_max': 2,
    'totals': totals(6, 1, 1, 0, 1, 1, 2, 0, 1, 0, 0, 12),
    'play_total_seconds': 215.5, 'play_total_source': {'play_total': 1, 'milestones': 1}, 'sessions_without_end': 1,
    'js_errors': {'events': 3, 'by_message': {ERR2: 1, ERR1: 2}, 'by_kind': {'error': 2, 'promise': 1}, 'suppressed': 0},
    'screen_seconds': {'pause': 4.0, 'map': 6.75, 'win': 2.5, 'editor': 12.0, 'play': 70.25},
    'screen_total_sessions': 1}

USER_J = {
    'first_seen': '2026-11-22T10:00:00.000Z', 'last_seen': '2026-11-22T10:00:00.000Z', 'inits': 0, 'builds': ['1.0.3'],
    'sessions': 1,
    'session_list': [{'session_id': 'sj1', 'build': '1.0.3', 'first_ts': '2026-11-22T10:00:00.000Z', 'events': 88,
                      'play_seconds': 0, 'length': 0, 'play_total': 12.5, 'ended': False}],
    'levels_tried': [2],
    'levels': {'2': level(2, 2, 0, None, 0, [], 1, 1, 0, 0, (2, 0, 2), (2, 0, 0, 0, 0, 1, 1),
                          {'abandon': [8.0], 'restart': [14.0]}, {'map': 2.0, 'pause': 5.0}, {'map': 1, 'pause': 1}, 2)},
    'buttons': {'map_open': 1, 'menu_close': 1, 'menu_open': 1, 'restart': 1},
    'button_ctx': {'map_open': {'L2': 1}, 'menu_close': {'L2': 1}, 'menu_open': {'L2': 1}, 'restart': {'L2': 1}},
    'play_seconds': 0, 'session_seconds': 0, 'hides': 1, 'levels_seen_max': 1,
    'totals': totals(2, 0, 1, 1, 0, 0, 2, 0, 0, 0, 0, 4),
    'play_total_seconds': 12.5, 'play_total_source': {'play_total': 1, 'milestones': 0}, 'sessions_without_end': 1,
    'js_errors': {'events': 1, 'by_message': {ERR1: 1}, 'by_kind': {'error': 1}, 'suppressed': 4},
    'screen_seconds': {'pause': 5.0, 'map': 2.0, 'win': 0, 'editor': 3.5, 'play': 17.0},
    'screen_total_sessions': 1}

# aggregated levels: counts change with user-i / user-j (hand sums), new fields for every level
LEVEL_COUNTS = {
    '1': {'users_tried': 4, 'users_won': 4, 'attempts': 9, 'wins': 5, 'offmap': 1, 'lines_place': 6, 'win_rate': 0.5556,
          'median_attempts_to_first_win': 2.0},  # statistics.median; first wins 2 (a), 3 (b), 1 (c), 2 (i)
    '2': {'users_tried': 4, 'attempts': 8, 'restarts': 2, 'abandons': 2, 'skips': 2, 'users_skipped': 2,
          'lines_place': 3, 'win_rate': 0.0},
    '3': {'users_tried': 3, 'attempts': 3, 'win_rate': 0.0}}
LEVEL_NEW = {
    '1': {'give_up': {'count': 1, 'median_seconds': 5.5, 'by_reason': {'offmap': {'count': 1, 'median_seconds': 5.5}}},
          'win_time': {'count': 1, 'median_seconds': 14.25}, 'screen_seconds': {'win': 2.5}, 'screen_visits': {'win': 1},
          'geo_lines': 2, 'top_lines': [['400_400_600_400', 1], ['400_400_640_440', 1]]},
    # give ups 8.0 (j abandon), 14.0 (j restart), 40.5 (i restart), 125 (i skip): median (14.0 + 40.5) / 2
    '2': {'give_up': {'count': 4, 'median_seconds': 27.25,
                      'by_reason': {'restart': {'count': 2, 'median_seconds': 27.25},
                                    'abandon': {'count': 1, 'median_seconds': 8},
                                    'skip': {'count': 1, 'median_seconds': 125}}},
          'win_time': {'count': 0, 'median_seconds': None},
          'screen_seconds': {'editor': 12.0, 'map': 8.75, 'pause': 12.25}, 'screen_visits': {'editor': 1, 'map': 2, 'pause': 3},
          # 395_212_590_230 and 610_235_405_190 (drawn the other way) -> 400_200_600_240; 400_400_500_570 -> 400_400_520_560
          'geo_lines': 3, 'top_lines': [['400_200_600_240', 2], ['400_400_520_560', 1]]},
    '3': {'give_up': {'count': 0, 'median_seconds': None, 'by_reason': {}}, 'win_time': {'count': 0, 'median_seconds': None},
          'screen_seconds': {}, 'screen_visits': {}, 'geo_lines': 0, 'top_lines': []}}


def load(st):
    """load stage block: (count, missing, median, p75, p90)"""
    return {k: {'count': c, 'missing': m, 'median': md, 'p75': p75, 'p90': p90}
            for k, (c, m, md, p75, p90) in st.items()}


def one_load(vals):
    """a kind with one session: each stage's own value (-1 = missing)"""
    names = ['html', 'dom', 'onload', 'boot', 'platform', 'storage', 'fonts', 'first_frame', 'transfer_kb', 'resources']
    return load({n: (0, 1, None, None, None) if v < 0 else (1, 0, v, v, v) for n, v in zip(names, vals)})


def funnel(rows):
    """rows: 16 (sessions, pct, conversion, median_ms) in F30_STEPS order"""
    return [{'index': i, 'step': st, 'sessions': r[0], 'pct': r[1], 'conversion': r[2], 'median_ms': r[3]}
            for i, (st, r) in enumerate(zip(F30_STEPS, rows), 1)]


def heartbeat(beats, hover):
    """beats: {s: (sessions, moved_median, idle_median, idle_over_10s, share)}; empty beats: no sessions"""
    out = {}
    for b in BEATS:
        n, mv, idle, over, share = beats.get(b, (0, None, None, 0, None))
        out[str(b)] = {'sessions': n, 'moved_median': mv, 'idle_median': idle, 'idle_over_10s': over,
                       'idle_over_10s_share': share, 'not_visible': 0, 'hover': hover.get(b, {})}
    return out


def buckets(**set_):
    out = {f'{b}_{b + 5}': 0 for b in range(0, 60, 5)}
    out.update({k[1:]: v for k, v in set_.items()})
    return out


def detail(pt, run, key, rclick, resize, orient, wheel, pinch):
    return {'pt': pt, 'run': run, 'key': key, 'rclick': rclick, 'resize': resize, 'orient': orient, 'wheel': wheel,
            'pinch': pinch}


NONE_BY = lambda: {'events': 0, 'sessions': 0, 'by': {}, 'median_ms': None}
NONE_PLAIN = lambda: {'events': 0, 'sessions': 0, 'median_ms': None}

# si1 (new): steps first_move 500, first_press 1000, point1 1000, point2 2000, line_drag 13000, run 2100, pause 36000,
# offmap 6000, win 19000, menu_open 36000, level_change 21500, end 15
HOVER_NEW = {5: {'field': 1}, 10: {'ball': 1}, 15: {'hud_play': 1}, 20: {'hud_play': 1}, 30: {'field': 1}, 45: {'menu': 1},
             60: {'menu': 1}}
KIND_NEW = {
    'sessions': 1, 'first_frame_sessions': 1, 'load': one_load([100, 200, 300, 210, 220, 230, 250, 260, 500, 20]),
    'context': {'nav': {'navigate': 1}, 'input': {'mouse': 1}, 'embed': {'top': 1}, 'platform': {'local': 1},
                'vw': {'lt1440': 1}, 'visitor': {'new': 1}},
    'funnel': funnel([(1, 1.0, 1.0, 500), (1, 1.0, 1.0, 1000), (1, 1.0, 1.0, 1000), (1, 1.0, 1.0, 2000),
                      (1, 1.0, 1.0, 13000), (0, 0.0, 0.0, None), (0, 0.0, None, None), (1, 1.0, None, 2100),
                      (1, 1.0, 1.0, 36000), (1, 1.0, 1.0, 6000), (0, 0.0, 0.0, None), (1, 1.0, None, 19000),
                      (1, 1.0, 1.0, 36000), (0, 0.0, 0.0, None), (1, 1.0, None, 21500), (0, 0.0, 0.0, None)]),
    'end': {'sessions': 1, 'furthest': {'15': 1}},
    'leaves': {'count': 0, 'by_step': {}, 'by_bucket': buckets()},
    'presses': {'total': 3, 'by_target': {'field': 2, 'hud_play': 1},
                'top_cells': {'field': [['10_10', 1], ['15_10', 1]], 'hud_play': [['30_0', 1]]},
                'field': {'presses': 2, 'before_point1': 1, 'no_point1_2s': 0}},
    'heartbeat': heartbeat({5: (1, 300, 1000, 0, 0.0), 10: (1, 50, 3000, 0, 0.0), 15: (1, 120, 1500, 0, 0.0),
                            20: (1, 0, 1000, 0, 0.0), 30: (1, 200, 500, 0, 0.0), 45: (1, 0, 9000, 0, 0.0),
                            60: (1, 0, 24000, 1, 1.0)}, HOVER_NEW),
    'hover': {str(b): HOVER_NEW.get(b, {}) for b in BEATS},
    'detail': detail(
        {'events': 3, 'sessions': 1, 'by': {'drag': 1, 'point1': 1, 'point2': 1},
         'top_cells': {'drag': [['15_10', 1]], 'point1': [['10_10', 1]], 'point2': [['15_10', 1]]}, 'median_ms': 2000},
        {'events': 2, 'sessions': 1, 'by': {'offmap': 1, 'win': 1},
         'top_cells': {'offmap': [['12_19', 1]], 'win': [['20_8', 1]]}, 'median_ms': {'offmap': 6000, 'win': 19000}},
        {'events': 3, 'sessions': 1, 'by': {'arrow': 2, 'space': 1}, 'median_ms': 25000},
        {'events': 1, 'sessions': 1, 'top_cells': {'rclick': [['5_5', 1]]}, 'median_ms': 12000},
        {'events': 1, 'sessions': 1, 'by': {'lt1024': 1}, 'median_ms': 30000},
        {'events': 1, 'sessions': 1, 'by': {'portrait': 1}, 'median_ms': 30000},
        {'events': 1, 'sessions': 1, 'median_ms': 33000}, {'events': 1, 'sessions': 1, 'median_ms': 34000}),
    'to60': {'sessions': 1, 'reached_60': 1, 'left': 0, 'reached_share': 1.0},
    'run_outcomes': {'win': 1, 'offmap': 1, 'restart': 0, 'abandon': 0},
    'inputs': {'key': 3, 'rclick': 1, 'resize': 1, 'orient': 1, 'wheel': 1, 'pinch': 1}}

# sj1 (ret): first_press 2000, menu_open 2000, point1 11000, point2 12000, run 12500, restart 15000, hidden 22000,
# leave 22000 (step restart), no end
HOVER_RET = {5: {'menu': 1}, 10: {'field': 1}, 15: {'hud_restart': 1}, 20: {'hud_restart': 1}}
KIND_RET = {
    'sessions': 1, 'first_frame_sessions': 1, 'load': one_load([80, 150, -1, 160, 170, 180, 200, 210, 30, 25]),
    'context': {'nav': {'reload': 1}, 'input': {'touch': 1}, 'embed': {'iframe': 1}, 'platform': {'yandex': 1},
                'vw': {'lt480': 1}, 'visitor': {'ret': 1}},
    'funnel': funnel([(0, 0.0, 0.0, None), (1, 1.0, None, 2000), (1, 1.0, 1.0, 11000), (1, 1.0, 1.0, 12000),
                      (0, 0.0, 0.0, None), (0, 0.0, None, None), (0, 0.0, None, None), (1, 1.0, None, 12500),
                      (0, 0.0, 0.0, None), (0, 0.0, None, None), (1, 1.0, None, 15000), (0, 0.0, 0.0, None),
                      (1, 1.0, None, 2000), (0, 0.0, 0.0, None), (0, 0.0, None, None), (1, 1.0, None, 22000)]),
    'end': {'sessions': 0, 'furthest': {}},
    'leaves': {'count': 1, 'by_step': {'restart': 1}, 'by_bucket': buckets(_20_25=1)},
    'presses': {'total': 3, 'by_target': {'field': 2, 'hud_menu': 1},
                'top_cells': {'field': [['10_10', 1], ['12_14', 1]], 'hud_menu': [['31_0', 1]]},
                'field': {'presses': 2, 'before_point1': 1, 'no_point1_2s': 0}},
    'heartbeat': heartbeat({5: (1, 0, 4000, 0, 0.0), 10: (1, 10, 2000, 0, 0.0), 15: (1, 80, 1000, 0, 0.0),
                            20: (1, 0, 6000, 0, 0.0)}, HOVER_RET),
    'hover': {str(b): HOVER_RET.get(b, {}) for b in BEATS},
    'detail': detail(
        {'events': 2, 'sessions': 1, 'by': {'point1': 1, 'point2': 1},
         'top_cells': {'point1': [['10_10', 1]], 'point2': [['12_14', 1]]}, 'median_ms': 11500},
        {'events': 1, 'sessions': 1, 'by': {'restart': 1}, 'top_cells': {'restart': [['11_15', 1]]},
         'median_ms': {'restart': 15000}},
        {'events': 2, 'sessions': 1, 'by': {'escape': 1, 'other': 1}, 'median_ms': 7050},
        {'events': 1, 'sessions': 1, 'top_cells': {'rclick': [['12_14', 1]]}, 'median_ms': 17000},
        NONE_BY(), NONE_BY(), NONE_PLAIN(), NONE_PLAIN()),
    'to60': {'sessions': 1, 'reached_60': 0, 'left': 1, 'reached_share': 0.0},
    'run_outcomes': {'win': 0, 'offmap': 0, 'restart': 1, 'abandon': 0},
    'inputs': {'key': 2, 'rclick': 1, 'resize': 0, 'orient': 0, 'wheel': 0, 'pinch': 0}}

HOVER_ALL = {5: {'field': 1, 'menu': 1}, 10: {'ball': 1, 'field': 1}, 15: {'hud_play': 1, 'hud_restart': 1},
             20: {'hud_play': 1, 'hud_restart': 1}, 30: {'field': 1}, 45: {'menu': 1}, 60: {'menu': 1}}
KIND_ALL = {
    'sessions': 2, 'first_frame_sessions': 2,
    # two values a < b: median (a + b) / 2, p75 = p90 = b (nearest rank 2 of 2); onload: only si1's 300 (sj1 -1)
    'load': load({'html': (2, 0, 90, 100, 100), 'dom': (2, 0, 175, 200, 200), 'onload': (1, 1, 300, 300, 300),
                  'boot': (2, 0, 185, 210, 210), 'platform': (2, 0, 195, 220, 220), 'storage': (2, 0, 205, 230, 230),
                  'fonts': (2, 0, 225, 250, 250), 'first_frame': (2, 0, 235, 260, 260),
                  'transfer_kb': (2, 0, 265, 500, 500), 'resources': (2, 0, 22.5, 25, 25)}),
    'context': {'nav': {'navigate': 1, 'reload': 1}, 'input': {'mouse': 1, 'touch': 1}, 'embed': {'iframe': 1, 'top': 1},
                'platform': {'local': 1, 'yandex': 1}, 'vw': {'lt1440': 1, 'lt480': 1}, 'visitor': {'new': 1, 'ret': 1}},
    'funnel': funnel([(1, 0.5, 0.5, 500), (2, 1.0, 2.0, 1500), (2, 1.0, 1.0, 6000), (2, 1.0, 1.0, 7000),
                      (1, 0.5, 0.5, 13000), (0, 0.0, 0.0, None), (0, 0.0, None, None), (2, 1.0, None, 7300),
                      (1, 0.5, 0.5, 36000), (1, 0.5, 1.0, 6000), (1, 0.5, 1.0, 15000), (1, 0.5, 1.0, 19000),
                      (2, 1.0, 2.0, 19000), (0, 0.0, 0.0, None), (1, 0.5, None, 21500), (1, 0.5, 1.0, 22000)]),
    'end': {'sessions': 1, 'furthest': {'15': 1}},
    'leaves': {'count': 1, 'by_step': {'restart': 1}, 'by_bucket': buckets(_20_25=1)},
    'presses': {'total': 6, 'by_target': {'field': 4, 'hud_menu': 1, 'hud_play': 1},
                'top_cells': {'field': [['10_10', 2], ['12_14', 1], ['15_10', 1]], 'hud_menu': [['31_0', 1]],
                              'hud_play': [['30_0', 1]]},
                'field': {'presses': 4, 'before_point1': 2, 'no_point1_2s': 0}},
    'heartbeat': heartbeat({5: (2, 150, 2500, 0, 0.0), 10: (2, 30, 2500, 0, 0.0), 15: (2, 100, 1250, 0, 0.0),
                            20: (2, 0, 3500, 0, 0.0), 30: (1, 200, 500, 0, 0.0), 45: (1, 0, 9000, 0, 0.0),
                            60: (1, 0, 24000, 1, 1.0)}, HOVER_ALL),
    'hover': {str(b): HOVER_ALL.get(b, {}) for b in BEATS},
    'detail': detail(
        {'events': 5, 'sessions': 2, 'by': {'drag': 1, 'point1': 2, 'point2': 2},
         'top_cells': {'drag': [['15_10', 1]], 'point1': [['10_10', 2]], 'point2': [['12_14', 1], ['15_10', 1]]},
         'median_ms': 11000},  # 1000 2000 11000 12000 13000
        {'events': 3, 'sessions': 2, 'by': {'offmap': 1, 'restart': 1, 'win': 1},
         'top_cells': {'offmap': [['12_19', 1]], 'restart': [['11_15', 1]], 'win': [['20_8', 1]]},
         'median_ms': {'offmap': 6000, 'restart': 15000, 'win': 19000}},
        {'events': 5, 'sessions': 2, 'by': {'arrow': 2, 'escape': 1, 'other': 1, 'space': 1}, 'median_ms': 11000},
        {'events': 2, 'sessions': 2, 'top_cells': {'rclick': [['12_14', 1], ['5_5', 1]]}, 'median_ms': 14500},
        {'events': 1, 'sessions': 1, 'by': {'lt1024': 1}, 'median_ms': 30000},
        {'events': 1, 'sessions': 1, 'by': {'portrait': 1}, 'median_ms': 30000},
        {'events': 1, 'sessions': 1, 'median_ms': 33000}, {'events': 1, 'sessions': 1, 'median_ms': 34000}),
    'to60': {'sessions': 2, 'reached_60': 1, 'left': 1, 'reached_share': 0.5},
    'run_outcomes': {'win': 1, 'offmap': 1, 'restart': 1, 'abandon': 0},
    'inputs': {'key': 5, 'rclick': 2, 'resize': 1, 'orient': 1, 'wheel': 1, 'pinch': 1}}

FIRST60 = {'steps': F30_STEPS, 'targets': F30_TARGETS, 'beats': BEATS,
           'kinds': {'new': KIND_NEW, 'ret': KIND_RET, 'all': KIND_ALL}}


def apply(exp, parts=('rest', 'first60')):
    if 'first60' in parts:
        if 'first60' in exp:
            raise SystemExit('first60 already applied')
        exp['first60'] = FIRST60
    if 'rest' not in parts:
        return exp
    if 'screen_new' in exp:
        raise SystemExit('already applied (screen_new present)')
    exp['files'] = exp['files'] + [NEWFILE]  # day 2026-11-22 sorts last
    exp['lines'] += 3
    exp['records'] += 3
    exp['events'] += 136 + 16 + 88  # si1, si2, sj1
    exp['unknown_events'] = dict(sorted({**exp['unknown_events'], 'screen:lobby:L2': 1}.items()))
    for uid, (pt, ms, no_end) in OLD_USERS.items():
        u = exp['users'][uid]
        for s in u['session_list']:
            s['play_total'], s['ended'] = None, ENDED[s['session_id']]
        for lv in u['levels'].values():
            lv.update({'end_seconds': {}, 'screen_seconds': {}, 'screen_visits': {}, 'geo': 0})
        u.update({'play_total_seconds': pt, 'play_total_source': {'play_total': 0, 'milestones': ms},
                  'sessions_without_end': no_end, 'js_errors': json.loads(json.dumps(NO_ERR)),
                  'screen_seconds': dict(NO_SCREEN), 'screen_total_sessions': 0})
    exp['users']['user-i'] = USER_I
    exp['users']['user-j'] = USER_J
    for k, lv in exp['levels'].items():
        lv.update(LEVEL_COUNTS[k])
        lv.update(LEVEL_NEW[k])
    exp['screen_new'] = {'visits': {'editor': 1}, 'seconds': {'editor': 3.5}}
    return exp


if __name__ == '__main__':
    exp = json.load(open(PATH))
    before = json.dumps(exp, sort_keys=True)
    parts = (sys.argv[sys.argv.index('--part') + 1],) if '--part' in sys.argv else ('rest', 'first60')
    new = apply(exp, parts)
    print('changed top-level keys:', sorted(k for k in new if json.dumps(new[k], sort_keys=True) not in before))
    if '--write' in sys.argv:
        with open(PATH, 'w') as f:
            json.dump(new, f, indent=1)
            f.write('\n')
        print('wrote', PATH)
