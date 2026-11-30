"""The whole pipeline in one call: extract -> transform -> load.

    from acc.pipeline import run
    result = run()                       # pulls Nov 1 through today, builds acc.db
    result['log']                        # decision log with rows affected
    result['counts']                     # row count per table

Run it again on a later date and the new games are added with no duplicates.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config, crosswalk, extract, load, transform


def run(db_path: Path | str = config.DB_PATH, start: str = config.SEASON_START, end: str | None = None,
        download: bool = True, verbose: bool = True) -> dict:
    log = transform.DecisionLog()

    # ---- Extract
    if download:
        extract.save_torvik_snapshot()          # no-op if today's file exists; prints a fallback on 403
    snap_paths = extract.list_torvik_snapshots()
    if not snap_paths:
        raise FileNotFoundError(f'No Torvik snapshots in {config.RAW_TORVIK}. Save one first.')
    snapshots = {d: extract.read_torvik_snapshot(p) for d, p in snap_paths.items()}
    scoreboards = extract.pull_scoreboards(start, end) if download else _cached_scoreboards()

    # ---- Transform: games and teams
    games_raw, espn_teams = transform.parse_scoreboards(scoreboards)
    games = transform.clean_games(games_raw, log)

    # Only teams that appear in a kept game belong in the teams table
    in_games = set(games['home_id']) | set(games['away_id'])
    espn_teams = espn_teams[espn_teams['espn_id'].isin(in_games)].reset_index(drop=True)

    # ---- Transform: crosswalk against the newest snapshot's names
    newest = max(snapshots)
    xwalk = crosswalk.build_crosswalk(espn_teams, snapshots[newest]['team'])
    if verbose:
        crosswalk.check_crosswalk(xwalk)
    else:
        _quiet(crosswalk.check_crosswalk, xwalk)
    log.add('crosswalk', 'ESPN teams matched to Torvik by hand (MANUAL_FIXES)', (xwalk['method'] == 'manual').sum())
    log.add('crosswalk', 'ESPN teams matched after normalizing names (St. = State, no periods)',
            (xwalk['method'] == 'normalized').sum())
    unrated = xwalk['torvik_name'].isna()
    log.add('crosswalk', 'Opponents with no Torvik rating (kept in records; excluded from Barthag averages and Q6)',
            unrated.sum())
    unrated_ids = set(xwalk.loc[unrated, 'espn_id'])
    log.add('games', 'Games against an opponent with no Torvik rating',
            (games['home_id'].isin(unrated_ids) | games['away_id'].isin(unrated_ids)).sum())

    # ---- Transform: box scores
    summaries = extract.pull_summaries(games['game_id']) if download else _cached_summaries(games['game_id'])
    box = transform.box_team_totals(summaries)
    tg = transform.team_games(games, box, log)
    players = transform.player_games(summaries, log)

    frames = {
        'teams': transform.teams_table(espn_teams, xwalk),
        'team_crosswalk': crosswalk.crosswalk_long(xwalk),
        'ratings': transform.ratings_from_snapshots(snapshots),
        'games': games.astype({'neutral_site': int}),
        'team_games': tg,
        'player_games': players.astype({'starter': int}),
    }

    # ---- Load
    con = load.connect(db_path)
    try:
        counts = load.load_all(con, frames)
    finally:
        con.close()
    if verbose:
        print('row counts:', counts)
    return {'frames': frames, 'crosswalk': xwalk, 'log': log.frame(), 'counts': counts,
            'snapshots': list(snapshots)}


def _cached_scoreboards() -> dict[str, dict]:
    import json
    return {p.stem.split('_')[1]: json.loads(p.read_text())
            for p in sorted(config.RAW_SCOREBOARD.glob('scoreboard_*.json'))}


def _cached_summaries(game_ids) -> dict[str, dict]:
    import json
    out = {}
    for g in game_ids:
        p = config.RAW_SUMMARY / f'summary_{g}.json'
        if not p.exists():
            raise FileNotFoundError(f'{p} is missing; run with download=True')
        out[str(g)] = json.loads(p.read_text())
    return out


def _quiet(fn, *args):
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        fn(*args)
