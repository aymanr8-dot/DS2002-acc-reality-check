"""ACC Reality Check API.

Reads only acc.db, which sits next to this file, so it never contacts Torvik or ESPN.
Every value that comes from a request goes into SQL through a ? placeholder.

Run locally:   uvicorn main:app --reload      (from inside api/)
Docs:          /docs
"""
from __future__ import annotations

import datetime as dt
import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query

HERE = Path(__file__).resolve().parent
# On PythonAnywhere acc.db is uploaded next to main.py. Locally, fall back to the repo's ./acc.db.
DB_PATH = Path(os.environ.get('ACC_DB') or
               (HERE / 'acc.db' if (HERE / 'acc.db').exists() else HERE.parent / 'acc.db'))

app = FastAPI(
    title='ACC Reality Check',
    description='Which ACC men\'s basketball teams are as good as their records? '
                'DS2002 Fall 2026 capstone. Data: Bart Torvik ratings + ESPN game results.',
    version='1.0',
)

# stat name in the URL -> column in player_games. Column names cannot be placeholders, so only these
# whitelisted values are ever placed in the SQL text; anything else is a 400.
LEADER_STATS = {'points': 'points', 'rebounds': 'rebounds', 'assists': 'assists',
                'steals': 'steals', 'blocks': 'blocks'}

NEWEST = '(SELECT MAX(snapshot_date) FROM ratings)'


def query(sql: str, params: tuple = ()) -> list[dict]:
    if not DB_PATH.exists():
        raise HTTPException(status_code=503, detail=f'database not found at {DB_PATH.name}')
    con = sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


# Our team-defined labels. Barthag 0.5 is an average Division I team, so an average opponent Barthag
# under SOFT_SCHEDULE means a schedule easier than average; adj_em is Torvik's adjoe - adjde.
SOFT_SCHEDULE = 0.45      # average opponent Barthag below this = soft schedule so far
TOUGH_SCHEDULE = 0.50     # at or above this = schedule at least as hard as an average D-I team
GOOD_RECORD = 0.75        # winning percentage


def label_for(row: dict) -> str:
    """One-line verdict on whether the record is earned. Checked in this order:
    Unbeaten, soft schedule  - no losses, average opponent Barthag < 0.45
    Unbeaten and tested      - no losses, average opponent Barthag >= 0.45
    Record flatters them     - wins >= 75% of games but efficiency margin under +10
    Built on a soft schedule - wins >= 75% against an average opponent Barthag < 0.45
    Earned it                - wins >= 75% against opponents at least D-I average, margin +15 or better
    Better than their record - lost 2+ games or wins < 80%, but margin +15 or better
    About as good as their record - everything else
    """
    w, l = row['wins'] or 0, row['losses'] or 0
    pct = w / (w + l) if w + l else 0
    opp, em = row['avg_opp_barthag'], row['adj_em']
    if opp is None or em is None:
        return 'Not enough data'
    if l == 0:
        return 'Unbeaten, soft schedule' if opp < SOFT_SCHEDULE else 'Unbeaten and tested'
    if pct >= GOOD_RECORD and em < 10:
        return 'Record flatters them'
    if pct >= GOOD_RECORD and opp < SOFT_SCHEDULE:
        return 'Built on a soft schedule'
    if pct >= GOOD_RECORD and opp >= TOUGH_SCHEDULE and em >= 15:
        return 'Earned it'
    if (l >= 2 or pct < 0.8) and em >= 15:
        return 'Better than their record'
    return 'About as good as their record'


TEAM_SUMMARY_SQL = f"""
    SELECT t.espn_id, t.espn_name AS team, t.torvik_name, t.abbreviation,
           COUNT(tg.game_id)                         AS games,
           COALESCE(SUM(tg.win), 0)                  AS wins,
           COUNT(tg.game_id) - COALESCE(SUM(tg.win), 0) AS losses,
           ROUND(AVG(tg.margin), 1)                  AS avg_margin,
           ROUND(r.adj_em, 2)                        AS adj_em,
           r.barthag, r.barthag_rank,
           ROUND(AVG(ro.barthag), 3)                 AS avg_opp_barthag,
           COUNT(tg.game_id) - COUNT(ro.barthag)     AS unrated_opponents,
           r.snapshot_date                           AS ratings_as_of
    FROM teams t
    LEFT JOIN team_games tg ON tg.team_id = t.espn_id
    LEFT JOIN teams o       ON o.espn_id = tg.opp_id
    LEFT JOIN ratings ro    ON ro.team = o.torvik_name AND ro.snapshot_date = {NEWEST}
    LEFT JOIN ratings r     ON r.team = t.torvik_name  AND r.snapshot_date = {NEWEST}
"""


def with_label(row: dict) -> dict:
    row['record'] = f"{row['wins']}-{row['losses']}"
    row['label'] = label_for(row)
    return row


def resolve_team(name: str, acc_only: bool) -> dict:
    """Accept an ESPN id, ESPN name, Torvik name, display name, or abbreviation (any case)."""
    rows = query(
        """SELECT espn_id, espn_name, torvik_name, is_acc FROM teams
           WHERE (CAST(espn_id AS TEXT) = ? OR LOWER(espn_name) = LOWER(?) OR LOWER(torvik_name) = LOWER(?)
                  OR LOWER(display_name) = LOWER(?) OR LOWER(abbreviation) = LOWER(?))
             AND (is_acc = 1 OR ? = 0)""",
        (name, name, name, name, name, int(acc_only)))
    if not rows:
        raise HTTPException(status_code=404, detail=f'unknown team: {name!r}')
    return rows[0]


@app.get('/', include_in_schema=False)
def root():
    return {'see': '/docs', 'routes': ['/teams', '/teams/{team}', '/games?date=YYYY-MM-DD',
                                       '/matchup?a=...&b=...', '/leaders?stat=points']}


@app.get('/teams', summary='All 18 ACC teams with record, efficiency margin, opponent strength and a label')
def teams():
    rows = query(TEAM_SUMMARY_SQL + ' WHERE t.is_acc = 1 GROUP BY t.espn_id ORDER BY r.adj_em DESC')
    return [with_label(r) for r in rows]


@app.get('/teams/{team}', summary="One ACC team's summary and its last five games")
def team(team: str):
    t = resolve_team(team, acc_only=True)
    summary = with_label(query(TEAM_SUMMARY_SQL + ' WHERE t.espn_id = ? GROUP BY t.espn_id', (t['espn_id'],))[0])
    summary['last_five'] = query(
        """SELECT tg.game_date, o.espn_name AS opponent, tg.site, tg.pts_for, tg.pts_against, tg.margin,
                  CASE WHEN tg.win = 1 THEN 'W' ELSE 'L' END AS result
           FROM team_games tg JOIN teams o ON o.espn_id = tg.opp_id
           WHERE tg.team_id = ?
           ORDER BY tg.game_date DESC, tg.start_utc DESC LIMIT 5""", (t['espn_id'],))
    return summary


@app.get('/games', summary='Every game in the database on one Eastern date')
def games(date: str = Query(..., description='Eastern date, YYYY-MM-DD', examples=['2026-11-24'])):
    try:
        dt.date.fromisoformat(date)
    except ValueError:
        raise HTTPException(status_code=400, detail='date must be written YYYY-MM-DD')
    return query(
        """SELECT g.game_id, g.game_date, g.start_utc,
                  a.espn_name AS away_team, g.away_score, h.espn_name AS home_team, g.home_score,
                  CASE WHEN g.neutral_site = 1 THEN 'neutral' ELSE 'home' END AS site
           FROM games g JOIN teams h ON h.espn_id = g.home_id JOIN teams a ON a.espn_id = g.away_id
           WHERE g.game_date = ? ORDER BY g.start_utc""", (date,))


@app.get('/matchup', summary="Two teams' current ratings, the favorite, and the efficiency-margin gap")
def matchup(a: str = Query(..., description='team name, abbreviation, or ESPN id'),
            b: str = Query(..., description='team name, abbreviation, or ESPN id')):
    ta, tb = resolve_team(a, acc_only=False), resolve_team(b, acc_only=False)
    if ta['espn_id'] == tb['espn_id']:
        raise HTTPException(status_code=400, detail='a and b are the same team')
    out = []
    for t in (ta, tb):
        r = query(f"""SELECT team AS torvik_name, record, ROUND(adjoe, 1) AS adjoe, ROUND(adjde, 1) AS adjde,
                             ROUND(adj_em, 2) AS adj_em, barthag, barthag_rank, snapshot_date
                      FROM ratings WHERE team = ? AND snapshot_date = {NEWEST}""", (t['torvik_name'],))
        if not r:
            raise HTTPException(status_code=404, detail=f"{t['espn_name']} has no Torvik rating (not Division I)")
        out.append({'team': t['espn_name'], **r[0]})
    fav = max(out, key=lambda x: x['barthag'])
    return {'a': out[0], 'b': out[1], 'favorite': fav['team'],
            'adj_em_gap': round(abs(out[0]['adj_em'] - out[1]['adj_em']), 2),
            'ratings_as_of': out[0]['snapshot_date']}


@app.get('/leaders', summary='ACC players ranked by a per-game stat')
def leaders(stat: str = Query(..., description='points, rebounds, assists, steals, or blocks'),
            limit: int = Query(10, ge=1, le=100),
            min_games: int = Query(3, ge=1, description='minimum games played')):
    col = LEADER_STATS.get(stat.lower())
    if col is None:
        raise HTTPException(status_code=400, detail=f'stat must be one of {sorted(LEADER_STATS)}')
    return query(
        f"""SELECT pg.athlete_name AS player, t.espn_name AS team, COUNT(*) AS games,
                   ROUND(AVG(pg.{col}), 1) AS per_game, CAST(SUM(pg.{col}) AS INTEGER) AS total
            FROM player_games pg JOIN teams t ON t.espn_id = pg.team_id AND t.is_acc = 1
            GROUP BY pg.athlete_id HAVING COUNT(*) >= ?
            ORDER BY per_game DESC LIMIT ?""", (min_games, limit))
