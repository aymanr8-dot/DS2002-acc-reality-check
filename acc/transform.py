"""Transform: turn the saved raw responses into the six tables.

Every step that drops, changes, or flags rows records itself in a DecisionLog with the number of
rows it affected, because the decision log in the final notebook has to report those counts.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config


# ---------------------------------------------------------------- decision log

class DecisionLog:
    def __init__(self):
        self.entries: list[dict] = []

    def add(self, step: str, decision: str, rows_affected: int):
        self.entries.append({'step': step, 'decision': decision, 'rows_affected': int(rows_affected)})

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.entries, columns=['step', 'decision', 'rows_affected'])


# ---------------------------------------------------------------- helpers

def req(obj, *path):
    """Walk a nested JSON path and fail loudly, naming the path, if ESPN changed its shape."""
    cur = obj
    for p in path:
        try:
            cur = cur[p]
        except (KeyError, IndexError, TypeError):
            raise KeyError(f"ESPN JSON is missing expected field {'/'.join(map(str, path))} (stopped at {p!r})")
    return cur


def split_made_attempted(value) -> tuple[float, float]:
    """'29-63' -> (29, 63). Missing or '--' -> (nan, nan)."""
    try:
        made, att = str(value).split('-')
        return float(made), float(att)
    except (ValueError, AttributeError):
        return np.nan, np.nan


def to_num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return np.nan


# ---------------------------------------------------------------- scoreboards -> games, teams

def parse_scoreboards(scoreboards: dict[str, dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Flatten every scoreboard into one row per (scoreboard date, game) and one row per team seen."""
    games, teams = [], {}
    for sb_date, sb in scoreboards.items():
        for e in req(sb, 'events'):
            comp = req(e, 'competitions', 0)
            status = req(comp, 'status', 'type')
            sides = {req(t, 'homeAway'): t for t in req(comp, 'competitors')}
            if set(sides) != {'home', 'away'}:
                raise KeyError(f"game {e.get('id')} does not have exactly one home and one away competitor")
            for t in sides.values():
                tm = req(t, 'team')
                teams[int(req(tm, 'id'))] = {
                    'espn_id': int(tm['id']), 'espn_name': req(tm, 'location'),
                    'display_name': tm.get('displayName'), 'abbreviation': tm.get('abbreviation'),
                    'conference_id': tm.get('conferenceId'),
                }
            games.append({
                'game_id': int(req(e, 'id')),
                'scoreboard_date': sb_date,
                'start_utc': req(comp, 'date'),
                'completed': bool(req(status, 'completed')),
                'status': status.get('description'),
                'neutral_site': bool(comp.get('neutralSite', False)),
                'home_id': int(req(sides['home'], 'team', 'id')),
                'away_id': int(req(sides['away'], 'team', 'id')),
                'home_score': sides['home'].get('score'),
                'away_score': sides['away'].get('score'),
            })
    return pd.DataFrame(games), pd.DataFrame(list(teams.values()))


def clean_games(games_raw: pd.DataFrame, log: DecisionLog) -> pd.DataFrame:
    g = games_raw.copy()

    n = len(g)
    g = g.drop_duplicates('game_id', keep='last')
    log.add('games', 'Same game id returned on more than one scoreboard date: kept one row', n - len(g))

    n = len(g)
    g = g[g['completed']]
    log.add('games', 'Dropped games that were not final (scheduled, in progress, postponed, canceled)', n - len(g))

    utc = pd.to_datetime(g['start_utc'], utc=True)
    g['game_date'] = utc.dt.tz_convert(config.EASTERN).dt.strftime('%Y-%m-%d')
    shifted = (g['start_utc'].str[:10] != g['game_date']).sum()
    log.add('games', 'Converted start time from UTC to Eastern and used the Eastern date '
                     '(rows whose date differs from the first 10 characters of the UTC time)', shifted)

    for c in ('home_score', 'away_score'):
        g[c] = pd.to_numeric(g[c], errors='raise').astype(int)
    log.add('games', 'Neutral-site games: site comes from neutralSite, not ESPN\'s home/away label',
            g['neutral_site'].sum())
    cols = ['game_id', 'game_date', 'start_utc', 'scoreboard_date', 'home_id', 'away_id',
            'home_score', 'away_score', 'neutral_site']
    return g[cols].sort_values(['game_date', 'start_utc']).reset_index(drop=True)


# ---------------------------------------------------------------- summaries -> box scores

TEAM_STAT_SPLITS = {
    'fieldGoalsMade-fieldGoalsAttempted': ('fgm', 'fga'),
    'threePointFieldGoalsMade-threePointFieldGoalsAttempted': ('fg3m', 'fg3a'),
    'freeThrowsMade-freeThrowsAttempted': ('ftm', 'fta'),
}
TEAM_STAT_NUMS = {
    'offensiveRebounds': 'oreb', 'defensiveRebounds': 'dreb', 'totalRebounds': 'reb',
    'assists': 'ast', 'steals': 'stl', 'blocks': 'blk', 'fouls': 'pf',
}


def box_team_totals(summaries: dict[str, dict]) -> pd.DataFrame:
    """One row per team per game with numeric box-score totals and a possession estimate."""
    rows = []
    for game_id, s in summaries.items():
        for t in req(s, 'boxscore', 'teams'):
            stats = {st['name']: st.get('displayValue') for st in req(t, 'statistics')}
            row = {'game_id': int(game_id), 'team_id': int(req(t, 'team', 'id'))}
            for key, (made, att) in TEAM_STAT_SPLITS.items():
                row[made], row[att] = split_made_attempted(stats.get(key))
            for key, col in TEAM_STAT_NUMS.items():
                row[col] = to_num(stats.get(key))
            # totalTurnovers includes team turnovers (shot clock, 5-second calls), which also end possessions
            row['tov'] = to_num(stats.get('totalTurnovers', stats.get('turnovers')))
            for need in ('fga', 'oreb', 'tov', 'fta'):
                if pd.isna(row[need]):
                    raise KeyError(f'game {game_id}, team {row["team_id"]}: box score has no {need}')
            row['poss_est'] = row['fga'] - row['oreb'] + row['tov'] + config.FTA_WEIGHT * row['fta']
            rows.append(row)
    return pd.DataFrame(rows)


PLAYER_KEYS = {   # ESPN 'keys' -> our column
    'minutes': 'minutes', 'points': 'points', 'rebounds': 'rebounds', 'assists': 'assists',
    'steals': 'steals', 'blocks': 'blocks', 'turnovers': 'turnovers', 'fouls': 'fouls',
    'offensiveRebounds': 'oreb', 'defensiveRebounds': 'dreb',
    'fieldGoalsMade-fieldGoalsAttempted': 'fg',
    'threePointFieldGoalsMade-threePointFieldGoalsAttempted': 'fg3',
    'freeThrowsMade-freeThrowsAttempted': 'ft',
}
PLAYER_LABELS = {  # fallback when only short labels are present
    'MIN': 'minutes', 'PTS': 'points', 'REB': 'rebounds', 'AST': 'assists', 'STL': 'steals',
    'BLK': 'blocks', 'TO': 'turnovers', 'PF': 'fouls', 'OREB': 'oreb', 'DREB': 'dreb',
    'FG': 'fg', '3PT': 'fg3', 'FT': 'ft',
}


def player_games(summaries: dict[str, dict], log: DecisionLog) -> pd.DataFrame:
    """One row per player per game. Players listed but with no stats (did not play) are skipped."""
    rows, dnp = [], 0
    for game_id, s in summaries.items():
        for team_block in req(s, 'boxscore', 'players'):
            team_id = int(req(team_block, 'team', 'id'))
            block = req(team_block, 'statistics', 0)
            if block.get('keys'):
                cols = [PLAYER_KEYS.get(k) for k in block['keys']]
            else:
                cols = [PLAYER_LABELS.get(k) for k in block.get('labels', block.get('names', []))]
            if 'points' not in cols:
                raise KeyError(f'game {game_id}: player box score has no points column')
            for a in req(block, 'athletes'):
                stats = a.get('stats') or []
                if a.get('didNotPlay') or not stats:
                    dnp += 1
                    continue
                row = {'game_id': int(game_id), 'team_id': team_id,
                       'athlete_id': int(req(a, 'athlete', 'id')),
                       'athlete_name': req(a, 'athlete', 'displayName'),
                       'starter': bool(a.get('starter', False))}
                for col, val in zip(cols, stats):
                    if col in ('fg', 'fg3', 'ft'):
                        row[f'{col}m'], row[f'{col}a'] = split_made_attempted(val)
                    elif col:
                        row[col] = to_num(val)
                rows.append(row)
    log.add('player_games', 'Skipped players listed in the box score who did not play', dnp)
    out = pd.DataFrame(rows)
    for c in ['minutes', 'points', 'rebounds', 'assists', 'steals', 'blocks', 'turnovers', 'fouls',
              'oreb', 'dreb', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta']:
        if c not in out:
            out[c] = np.nan
    return out


# ---------------------------------------------------------------- games -> team_games

def team_games(games: pd.DataFrame, box: pd.DataFrame, log: DecisionLog) -> pd.DataFrame:
    """Reshape to one row per team per game (each game appears twice) and attach box-score totals."""
    base = ['game_id', 'game_date', 'start_utc']
    home = games[base].assign(
        team_id=games['home_id'], opp_id=games['away_id'],
        pts_for=games['home_score'], pts_against=games['away_score'],
        site=np.where(games['neutral_site'], 'neutral', 'home'))
    away = games[base].assign(
        team_id=games['away_id'], opp_id=games['home_id'],
        pts_for=games['away_score'], pts_against=games['home_score'],
        site=np.where(games['neutral_site'], 'neutral', 'away'))
    tg = pd.concat([home, away], ignore_index=True)
    tg['margin'] = tg['pts_for'] - tg['pts_against']
    tg['win'] = (tg['margin'] > 0).astype(int)

    tg = tg.merge(box, on=['game_id', 'team_id'], how='left')
    missing = tg['poss_est'].isna().sum()
    log.add('team_games', 'Team-game rows with no box score (possessions left empty, excluded from Q4)', missing)
    # Appendix A: average the two teams' estimates to get one possession count per game
    tg['game_poss'] = tg.groupby('game_id')['poss_est'].transform(lambda s: s.mean() if s.notna().all() else np.nan)
    return tg.sort_values(['game_date', 'start_utc', 'game_id', 'team_id']).reset_index(drop=True)


# ---------------------------------------------------------------- Torvik -> ratings

def parse_record(record) -> tuple[float, float]:
    try:
        w, l = str(record).split('-')
        return int(w), int(l)
    except ValueError:
        return np.nan, np.nan


def ratings_from_snapshots(snapshots: dict[str, pd.DataFrame], sources: dict[str, str] | None = None) -> pd.DataFrame:
    """Stack every saved snapshot into one table with its date. Keeps all Division I teams."""
    frames = []
    sources = sources or {}
    for date, df in snapshots.items():
        wl = df['record'].map(parse_record)
        frames.append(pd.DataFrame({
            'snapshot_date': date,
            'source': sources.get(date, 'live'),
            'team': df['team'],
            'conf': df['conf'],
            'record': df['record'],
            'wins': [w for w, _ in wl],
            'losses': [l for _, l in wl],
            'adjoe': df['adjoe'],
            'adjde': df['adjde'],
            'adj_em': df['adjoe'] - df['adjde'],
            'barthag': df['barthag'],
            'barthag_rank': df['rank.1'],     # second 'rank' header; national rank by Barthag
            'adjt': df['adjt'],
            'sos': df['sos'],
            'wab': df['WAB'] if 'WAB' in df else np.nan,
            'con_rec': df['Con Rec.'] if 'Con Rec.' in df else None,
        }))
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------- teams

def teams_table(espn_teams: pd.DataFrame, xwalk: pd.DataFrame) -> pd.DataFrame:
    t = espn_teams.merge(xwalk[['espn_id', 'torvik_name']], on='espn_id', how='left')
    t['is_acc'] = t['espn_id'].isin(config.ACC_TEAMS).astype(int)
    return t[['espn_id', 'espn_name', 'display_name', 'abbreviation', 'torvik_name', 'is_acc']]
