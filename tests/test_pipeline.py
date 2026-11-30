"""Offline end-to-end test: fixtures -> pipeline (twice) -> SQL questions -> API routes.

    python -m tests.test_pipeline        (from the repo root)

Uses a temporary folder, so it never touches the real data/ or acc.db.
"""
from __future__ import annotations

import importlib
import os
import tempfile
from pathlib import Path

from acc import config


def main():
    tmp = Path(tempfile.mkdtemp())
    from tests import fixtures
    info = fixtures.build(tmp)

    # point the pipeline at the temporary folder
    config.RAW_TORVIK = tmp / 'data/raw/torvik'
    config.RAW_TORVIK_ARCHIVE = tmp / 'data/raw/torvik/archive'
    config.RAW_SCOREBOARD = tmp / 'data/raw/espn/scoreboard'
    config.RAW_SUMMARY = tmp / 'data/raw/espn/summary'
    db = tmp / 'acc.db'

    from acc import crosswalk, pipeline, queries
    crosswalk.CONFIRMED_NON_D1.add('Shaw')     # the made-up Division II opponent, "looked up" by hand
    first = pipeline.run(db_path=db, download=False)
    second = pipeline.run(db_path=db, download=False, verbose=False)
    assert first['counts'] == second['counts'], f"rerun changed row counts: {first['counts']} -> {second['counts']}"
    c = first['counts']
    assert c['games'] == info['finished_games'], (c['games'], info['finished_games'])
    assert c['team_games'] == 2 * c['games']
    assert c['ratings'] == 3 * (18 + 10 + 30)
    print('rerun-safe load OK:', c)
    print(first['log'].to_string(index=False))

    # time zones: the late West Coast tip lands on Nov 25 Eastern; a 01:00Z tip lands on the previous day
    g = first['frames']['games']
    assert (g['start_utc'].str[:10] != g['game_date']).any()
    assert g.loc[g['start_utc'] == '2026-11-25T06:00Z', 'game_date'].iloc[0] == '2026-11-25'

    xw = first['crosswalk']
    assert xw.loc[xw.espn_name == 'NC State', 'torvik_name'].iloc[0] == 'N.C. State'
    assert xw.loc[xw.espn_name == 'Miami', 'torvik_name'].iloc[0] == 'Miami FL'
    assert xw.loc[xw.espn_name == 'Florida State', 'torvik_name'].iloc[0] == 'Florida St.'
    assert xw.loc[xw.espn_name == 'UConn', 'torvik_name'].iloc[0] == 'Connecticut'
    assert xw.loc[xw.espn_name == 'Shaw', 'method'].iloc[0] == 'non_d1'

    for name in queries.QUESTIONS:
        df = queries.run(name, db)
        assert len(df), f'{name} returned no rows'
        print(f'{name}: {len(df)} rows, columns {list(df.columns)[:6]}...')
    assert len(queries.run('q1_record_vs_rating', db)) == 18
    q6 = queries.run('q6_favorites', db).iloc[0]
    assert q6['first_game_tested'] > '2026-11-10', q6

    # API
    os.environ['ACC_DB'] = str(db)
    import api.main as api_main
    importlib.reload(api_main)
    from fastapi.testclient import TestClient
    client = TestClient(api_main.app)

    r = client.get('/teams'); assert r.status_code == 200 and len(r.json()) == 18, r.text
    assert {'record', 'adj_em', 'avg_opp_barthag', 'label'} <= set(r.json()[0])
    r = client.get('/teams/virginia'); assert r.status_code == 200 and len(r.json()['last_five']) == 5, r.text
    assert client.get('/teams/N.C. State').status_code == 200
    assert client.get('/teams/UVA').status_code == 200
    assert client.get('/teams/Nowhere State').status_code == 404
    assert client.get('/teams/Texas Tech').status_code == 404              # not ACC
    r = client.get('/games', params={'date': '2026-11-25'}); assert r.status_code == 200 and r.json(), r.text
    assert client.get('/games', params={'date': '11/25/2026'}).status_code == 400
    r = client.get('/matchup', params={'a': 'Duke', 'b': 'Texas Tech'}); assert r.status_code == 200, r.text
    assert r.json()['favorite'] in ('Duke', 'Texas Tech')
    assert client.get('/matchup', params={'a': 'Duke', 'b': 'Shaw'}).status_code == 404
    assert client.get('/matchup', params={'a': 'Duke', 'b': 'duke'}).status_code == 400
    for stat in ('points', 'rebounds', 'assists', 'steals', 'blocks'):
        r = client.get('/leaders', params={'stat': stat}); assert r.status_code == 200 and r.json(), r.text
    assert client.get('/leaders', params={'stat': 'points; DROP TABLE games'}).status_code == 400
    assert client.get('/teams', params={}).status_code == 200
    r = client.get('/openapi.json').json()['paths']
    assert {'/teams', '/teams/{team}', '/games', '/matchup', '/leaders'} <= set(r)
    print('API OK: all five routes, 400/404 errors, /docs schema')
    print('ALL TESTS PASSED')


if __name__ == '__main__':
    main()
