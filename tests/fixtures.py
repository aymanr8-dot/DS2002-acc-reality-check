"""Synthetic raw data shaped like the real sources (handout Appendix C), for offline tests.

The numbers are random. Only the shape matters: the tests prove the pipeline, SQL, and API run end to
end and that a second load leaves every row count unchanged. Real answers come from real pulls.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from acc import config

TORVIK_SPELLING = {'NC State': 'N.C. State', 'Miami': 'Miami FL', 'Florida State': 'Florida St.'}
CONF = {**{i: 'ACC' for i in config.ACC_TEAMS}}

OPPONENTS = {   # espn_id: (location, torvik conf)  -- 9999 is a made-up non-Division I school
    2641: ('Texas Tech', 'B12'), 2628: ('TCU', 'B12'), 201: ('Oklahoma', 'SEC'),
    2535: ('Samford', 'SC'), 264: ('Washington', 'B10'), 2117: ('Central Michigan', 'MAC'),
    2427: ('UNC Asheville', 'BSth'), 38: ('Colorado', 'B12'), 2550: ('Seton Hall', 'BE'),
    41: ('UConn', 'BE'), 9999: ('Shaw', None),
}


ACC_ABBR = {103: 'BC', 25: 'CAL', 228: 'CLEM', 150: 'DUKE', 52: 'FSU', 59: 'GT', 97: 'LOU', 2390: 'MIA',
            152: 'NCSU', 153: 'UNC', 87: 'ND', 221: 'PITT', 2567: 'SMU', 24: 'STAN', 183: 'SYR', 258: 'UVA',
            259: 'VT', 154: 'WAKE'}


def _team(espn_id):
    loc = config.ACC_TEAMS.get(espn_id) or OPPONENTS[espn_id][0]
    return {'id': str(espn_id), 'location': loc, 'displayName': f'{loc} Mascots',
            'abbreviation': ACC_ABBR.get(espn_id, loc[:4].upper()), 'conferenceId': '2' if espn_id in config.ACC_TEAMS else '99'}


def _competitor(espn_id, side, score):
    return {'homeAway': side, 'team': _team(espn_id), 'score': str(score)}


def _event(gid, start_utc, home, away, hs, as_, neutral=False, state='post'):
    return {'id': str(gid), 'name': f'{away} at {home}', 'competitions': [{
        'date': start_utc, 'neutralSite': neutral,
        'status': {'type': {'completed': state == 'post', 'state': state,
                            'description': 'Final' if state == 'post' else 'Scheduled'}},
        'competitors': [_competitor(home, 'home', hs), _competitor(away, 'away', as_)]}]}


def _team_box(espn_id, pts, rng):
    fga = rng.randint(52, 66); fgm = rng.randint(22, 30); fta = rng.randint(12, 26); ftm = int(fta * .7)
    return {'team': _team(espn_id), 'statistics': [
        {'name': 'fieldGoalsMade-fieldGoalsAttempted', 'displayValue': f'{fgm}-{fga}'},
        {'name': 'threePointFieldGoalsMade-threePointFieldGoalsAttempted', 'displayValue': f'{rng.randint(5, 12)}-{rng.randint(18, 30)}'},
        {'name': 'freeThrowsMade-freeThrowsAttempted', 'displayValue': f'{ftm}-{fta}'},
        {'name': 'offensiveRebounds', 'displayValue': str(rng.randint(6, 14))},
        {'name': 'defensiveRebounds', 'displayValue': str(rng.randint(18, 28))},
        {'name': 'totalRebounds', 'displayValue': str(rng.randint(28, 40))},
        {'name': 'assists', 'displayValue': str(rng.randint(10, 20))},
        {'name': 'steals', 'displayValue': str(rng.randint(3, 10))},
        {'name': 'blocks', 'displayValue': str(rng.randint(1, 7))},
        {'name': 'turnovers', 'displayValue': str(rng.randint(8, 15))},
        {'name': 'totalTurnovers', 'displayValue': str(rng.randint(9, 16))},
        {'name': 'fouls', 'displayValue': str(rng.randint(12, 20))},
    ]}


KEYS = ['minutes', 'points', 'fieldGoalsMade-fieldGoalsAttempted',
        'threePointFieldGoalsMade-threePointFieldGoalsAttempted', 'freeThrowsMade-freeThrowsAttempted',
        'offensiveRebounds', 'defensiveRebounds', 'rebounds', 'assists', 'turnovers', 'steals', 'blocks', 'fouls']


def _players(espn_id, pts, rng):
    shares = [rng.random() for _ in range(8)]
    pts_each = [int(pts * s / sum(shares)) for s in shares]
    pts_each[0] += pts - sum(pts_each)
    athletes = [{'athlete': {'id': str(espn_id * 100 + i), 'displayName': f'Player {i} ({config.ACC_TEAMS.get(espn_id, espn_id)})'},
                 'starter': i < 5,
                 'stats': [str(rng.randint(8, 36)), str(p), '4-9', '1-3', '2-2', '1', '3', '4', '2', '1', '1', '0', '2']}
                for i, p in enumerate(pts_each)]
    athletes.append({'athlete': {'id': str(espn_id * 100 + 99), 'displayName': 'Bench Walk-on'},
                     'didNotPlay': True, 'stats': []})
    return {'team': _team(espn_id), 'statistics': [{'keys': KEYS, 'athletes': athletes}]}


def build(root: Path, seed: int = 7) -> dict:
    rng = random.Random(seed)
    raw = root / 'data' / 'raw'
    sb_dir, sum_dir, tv_dir = raw / 'espn' / 'scoreboard', raw / 'espn' / 'summary', raw / 'torvik'
    for d in (sb_dir, sum_dir, tv_dir):
        d.mkdir(parents=True, exist_ok=True)

    acc_ids, opp_ids = list(config.ACC_TEAMS), list(OPPONENTS)
    scoreboards: dict[str, list] = {}
    gid = 401900000
    dates = [f'202611{d:02d}' for d in range(1, 26)]
    for date in dates:
        rng.shuffle(acc_ids)
        for i in range(0, 8, 2):                                  # some ACC-vs-opponent games each day
            home = acc_ids[i]
            away = rng.choice(opp_ids)
            hs, as_ = rng.randint(60, 95), rng.randint(55, 90)
            if hs == as_:
                hs += 1
            hour = rng.choice(['T00:00Z', 'T01:00Z', 'T23:30Z', 'T18:00Z'])
            day = date if hour in ('T23:30Z', 'T18:00Z') else f'{date[:6]}{int(date[6:]) + 1:02d}'
            start = f'{day[:4]}-{day[4:6]}-{day[6:]}{hour}'
            gid += 1
            scoreboards.setdefault(date, []).append(_event(gid, start, home, away, hs, as_, neutral=rng.random() < .2))

    # Special cases the pipeline must handle
    gid += 1   # a late West Coast tip: ESPN date Nov 24, Eastern date Nov 25
    late = _event(gid, '2026-11-25T06:00Z', 24, 38, 65, 70, neutral=True)
    scoreboards['20261124'].append(late)
    scoreboards['20261125'].append(late)                          # same game on two scoreboards
    gid += 1   # ACC vs ACC
    scoreboards['20261120'].append(_event(gid, '2026-11-21T00:00Z', 258, 150, 70, 68))
    gid += 1   # a game that is not finished yet
    scoreboards['20261125'].append(_event(gid, '2026-11-26T00:00Z', 153, 2641, 0, 0, state='pre'))

    for date in dates:
        (sb_dir / f'scoreboard_{date}.json').write_text(json.dumps({'events': scoreboards.get(date, [])}))

    finished = {e['id']: e for evs in scoreboards.values() for e in evs
                if e['competitions'][0]['status']['type']['completed']}
    for g, e in finished.items():
        comps = e['competitions'][0]['competitors']
        summary = {'boxscore': {
            'teams': [_team_box(int(c['team']['id']), int(c['score']), rng) for c in comps],
            'players': [_players(int(c['team']['id']), int(c['score']), rng) for c in comps]}}
        (sum_dir / f'summary_{g}.json').write_text(json.dumps(summary))

    header = 'rank,team,conf,record,adjoe,oe Rank,adjde,de Rank,barthag,rank,Con Rec.,sos,ncsos,WAB,adjt'
    rated = {**{i: n for i, n in config.ACC_TEAMS.items()},
             **{i: v[0] for i, v in OPPONENTS.items() if v[1]}}
    filler = [f'Filler {k}' for k in range(30)]
    for snap in ('2026-11-10', '2026-11-17', '2026-11-24'):
        lines = [header]
        names = [TORVIK_SPELLING.get(n, 'Connecticut' if n == 'UConn' else n) for n in rated.values()] + filler
        confs = ['ACC' if i in config.ACC_TEAMS else OPPONENTS[i][1] for i in rated] + ['MEAC'] * len(filler)
        rows = []
        for n, c in zip(names, confs):
            oe, de = rng.uniform(95, 125), rng.uniform(90, 115)
            rows.append((n, c, oe, de, rng.uniform(.05, .97)))
        rows.sort(key=lambda r: -r[4])
        for k, (n, c, oe, de, bh) in enumerate(rows, 1):
            lines.append(f'{k},"{n}",{c},{rng.randint(1, 6)}-{rng.randint(0, 3)},{oe:.1f},{k},{de:.1f},{k},'
                         f'{bh:.4f},{k},0-0,{rng.uniform(.3, .7):.4f},{rng.uniform(.3, .7):.4f},{rng.uniform(-3, 3):.2f},{rng.uniform(62, 74):.1f}')
        (tv_dir / f'torvik_{snap}.csv').write_text('\n'.join(lines) + '\n')

    return {'finished_games': len(finished)}
