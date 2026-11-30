"""Extract: download both sources and save every raw response.

Every function reads the saved copy when one exists, so re-running the notebook does not send the
same request again. The only exceptions are scoreboards that still contain unfinished games (they are
re-fetched until every game on that date is final) and today's Torvik snapshot (one per day).
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from . import config


# ---------------------------------------------------------------- helpers

def _get(url: str, params: dict | None = None) -> requests.Response:
    resp = requests.get(url, params=params, timeout=config.REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp


def today_eastern() -> dt.date:
    return dt.datetime.now(ZoneInfo(config.EASTERN)).date()


def _all_final(scoreboard: dict) -> bool:
    """True when no game on this scoreboard is scheduled or in progress."""
    for e in scoreboard.get('events', []):
        state = e['competitions'][0]['status']['type'].get('state')
        if state in ('pre', 'in'):
            return False
    return True


# ---------------------------------------------------------------- ESPN

def get_scoreboard(date: str, refresh: bool = False) -> dict:
    """One ACC scoreboard for a date written YYYYMMDD, cached in data/raw/espn/scoreboard/."""
    config.RAW_SCOREBOARD.mkdir(parents=True, exist_ok=True)
    path = config.RAW_SCOREBOARD / f'scoreboard_{date}.json'
    if path.exists() and not refresh:
        data = json.loads(path.read_text())
        if _all_final(data):
            return data
    data = _get(config.SCOREBOARD_URL, {'groups': config.ACC_GROUP, 'dates': date, 'limit': 200}).json()
    if 'events' not in data:
        raise KeyError(f"ESPN scoreboard for {date} has no 'events' key; the response shape changed")
    path.write_text(json.dumps(data))
    return data


def pull_scoreboards(start: str = config.SEASON_START, end: str | None = None) -> dict[str, dict]:
    """Every scoreboard from start through end (default: today, Eastern), one date per request."""
    end = end or today_eastern().isoformat()
    dates = pd.date_range(start, end).strftime('%Y%m%d')
    return {d: get_scoreboard(d) for d in dates}


def get_summary(game_id: str) -> dict:
    """Full box score for one finished game, cached in data/raw/espn/summary/."""
    config.RAW_SUMMARY.mkdir(parents=True, exist_ok=True)
    path = config.RAW_SUMMARY / f'summary_{game_id}.json'
    if path.exists():
        return json.loads(path.read_text())
    data = _get(config.SUMMARY_URL, {'event': game_id}).json()
    if 'boxscore' not in data:
        raise KeyError(f"ESPN summary for game {game_id} has no 'boxscore' key; the response shape changed")
    path.write_text(json.dumps(data))
    return data


def pull_summaries(game_ids) -> dict[str, dict]:
    return {str(g): get_summary(str(g)) for g in game_ids}


# ---------------------------------------------------------------- Torvik

SNAPSHOT_RE = re.compile(r'torvik_(\d{4}-\d{2}-\d{2})\.csv$')


def looks_like_torvik(text: str) -> bool:
    return text.lstrip().lower().startswith('rank')


def save_torvik_snapshot(date: dt.date | None = None) -> Path | None:
    """Download today's ratings and save them as data/raw/torvik/torvik_YYYY-MM-DD.csv.

    Torvik answers 403 Forbidden to some cloud servers (Colab included). When that happens this
    returns None and prints what to do: download the CSV in a browser and save it with the same
    file-name pattern. Run scripts/save_torvik_snapshot.py from a laptop at least twice a week.
    """
    config.RAW_TORVIK.mkdir(parents=True, exist_ok=True)
    date = date or today_eastern()
    path = config.RAW_TORVIK / f'torvik_{date.isoformat()}.csv'
    if path.exists():
        return path
    try:
        text = _get(config.TORVIK_URL).text
    except requests.RequestException as e:
        print(f'Torvik download failed ({e}). Open {config.TORVIK_URL} in a browser and save it as {path}')
        return None
    if not looks_like_torvik(text):
        print('Torvik returned something other than the ratings CSV; not saved.')
        return None
    path.write_text(text, encoding='utf-8')
    return path


def list_torvik_snapshots() -> dict[str, Path]:
    """{'YYYY-MM-DD': path} for every saved snapshot, oldest first."""
    found = {}
    for p in sorted(config.RAW_TORVIK.glob('torvik_*.csv')):
        m = SNAPSHOT_RE.search(p.name)
        if m:
            found[m.group(1)] = p
    return found


def read_torvik_snapshot(path: Path) -> pd.DataFrame:
    """Read one saved snapshot. pandas renames the second 'rank' header to 'rank.1'."""
    text = Path(path).read_text(encoding='utf-8')
    if not looks_like_torvik(text):
        raise ValueError(f'{path} does not look like the Torvik ratings CSV')
    df = pd.read_csv(io.StringIO(text))
    required = ['team', 'conf', 'record', 'adjoe', 'adjde', 'barthag', 'rank.1', 'adjt', 'sos']
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise KeyError(f'{path.name} is missing expected Torvik columns: {missing}')
    return df
