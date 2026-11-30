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
        download: bool = True, backfill: bool = True, verbose: bool = True) -> dict:
    log = transform.DecisionLog()

    # ---- Extract
    if download:
        extract.save_torvik_snapshot()          # no-op if today's file exists; prints a fallback on 403
        if backfill:
            extract.backfill_torvik_archive()   # rebuild any missed snapshot days from Torvik's archive
    snap_paths = extract.list_torvik_snapshots()
    if not snap_paths:
        raise FileNotFoundError(f'No Torvik snapshots in {config.RAW_TORVIK}. Save one first.')
    snapshots = {d: extract.read_torvik_snapshot(p) for d, (p, _) in snap_paths.items()}
    sources = {d: src for d, (_, src) in snap_paths.items()}
    n_live = sum(v == 'live' for v in sources.values())
    log.add('ratings', f'Ratings snapshots: {n_live} downloaded live, {len(sources) - n_live} rebuilt from '
                       "Torvik's archive (archive day D = snapshot dated D+1); rows = snapshots x ~365 teams",
            sum(len(df) for df in snapshots.values()))
    check_archive_matches_live(snap_paths, log)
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
        'ratings': transform.ratings_from_snapshots(snapshots, sources),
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


def extract_only(start: str = config.SEASON_START, end: str | None = None, torvik: bool = True) -> dict:
    """Download everything (Torvik live + archive, every scoreboard, every finished game's summary)
    without transforming it. The scheduled workflow runs this first, so the raw files are saved even
    if a later step (such as a new unmatched team name) stops the run."""
    if torvik:
        live = extract.save_torvik_snapshot()
        archive = extract.backfill_torvik_archive()
    else:                                       # GitHub Actions: Torvik refuses cloud servers
        live, archive = None, []
    scoreboards = extract.pull_scoreboards(start, end)
    games_raw, _ = transform.parse_scoreboards(scoreboards)
    done = games_raw.loc[games_raw['completed'], 'game_id'].drop_duplicates()
    extract.pull_summaries(done)
    out = {'torvik_live': live is not None, 'archive_days': len(archive),
           'scoreboards': len(scoreboards), 'summaries': len(done)}
    print('extract:', out)
    return out


def check_archive_matches_live(snap_paths: dict, log: transform.DecisionLog) -> None:
    """Where we have both a live download on day D+1 and Torvik's archive for day D, they should agree.
    This is the evidence that archive day D really is the snapshot a download on D+1 would have given."""
    import datetime as dt
    checked = mismatched = 0
    for date, (path, src) in snap_paths.items():
        if src != 'live':
            continue
        arch = extract.archive_path(dt.date.fromisoformat(date) - dt.timedelta(days=1))
        if not arch.exists():
            continue
        live = extract.read_torvik_snapshot(path).set_index('team')
        old = extract.read_torvik_snapshot(arch).set_index('team')
        both = live.index.intersection(old.index)
        diff = (live.loc[both, 'barthag'] - old.loc[both, 'barthag']).abs().max()
        rec_diff = (live.loc[both, 'record'] != old.loc[both, 'record']).sum()
        checked += 1
        if diff > 1e-6 or rec_diff:
            mismatched += 1
            print(f'note: live snapshot {date} differs from archive day {arch.name[:8]} '
                  f'(max Barthag gap {diff:.4f}, {rec_diff} records differ)')
    if checked:
        log.add('ratings', f'Checked archive day D against our live download on D+1 for {checked} dates; '
                           f'{mismatched} differed', mismatched)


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
