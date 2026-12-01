"""Extract: download both sources and save every raw response.

Every function reads the saved copy when one exists, so re-running the notebook does not send the
same request again. The only exceptions are scoreboards that still contain unfinished games (they are
re-fetched until every game on that date is final) and today's Torvik snapshot (one per day).
"""
from __future__ import annotations

import datetime as dt
import gzip
import io
import json
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from . import config


# ---------------------------------------------------------------- helpers

HEADERS = {'User-Agent': 'DS2002-capstone/1.0 (UVA student project; ACC Reality Check)'}


def _get(url: str, params: dict | None = None, retries: int = 3) -> requests.Response:
    """GET with a timeout, a short pause after each call (polite to ESPN), and retries on 5xx/timeouts.
    A 4xx answer (such as Torvik's 403) is raised immediately."""
    for attempt in range(retries):
        try:
            resp = requests.get(url, params=params, timeout=config.REQUEST_TIMEOUT, headers=HEADERS)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code >= 500 and attempt < retries - 1:
            time.sleep(2 * (attempt + 1))
            continue
        resp.raise_for_status()
        time.sleep(config.REQUEST_PAUSE)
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
    """Every scoreboard from start through end, one date per request.

    The default end is yesterday (Eastern): a scoreboard saved while games are still being played
    would hold unfinished games, so the pipeline runs in the morning and stops at the day before.
    """
    end = end or (today_eastern() - dt.timedelta(days=1)).isoformat()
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


def saved_scoreboards() -> dict[str, dict]:
    """Every scoreboard already on disk, keyed by its YYYYMMDD date (no network)."""
    return {p.stem.split('_')[1]: json.loads(p.read_text())
            for p in sorted(config.RAW_SCOREBOARD.glob('scoreboard_*.json'))}


def saved_summaries(game_ids) -> dict[str, dict]:
    """The saved summary for each game id (no network); fails if one is missing."""
    out = {}
    for g in game_ids:
        p = config.RAW_SUMMARY / f'summary_{g}.json'
        if not p.exists():
            raise FileNotFoundError(f'{p} is missing; run with downloads on')
        out[str(g)] = json.loads(p.read_text())
    return out


# ---------------------------------------------------------------- Torvik

# Live snapshots: data/raw/torvik/torvik_YYYY-MM-DD.csv, where the date is the Eastern day we downloaded it.
SNAPSHOT_RE = re.compile(r'torvik_(\d{4}-\d{2}-\d{2})\.csv$')
# Archive files: Torvik's "time machine" keeps the ratings as they stood at the end of each day.
ARCHIVE_RE = re.compile(r'(\d{8})_team_results\.json\.gz$')

# The archive stores each team as a list with the same 45 values, in the same order, as the CSV.
# pandas renames the second "rank" header to "rank.1", so we use those names here too.
TORVIK_COLUMNS = [
    'rank', 'team', 'conf', 'record', 'adjoe', 'oe Rank', 'adjde', 'de Rank', 'barthag', 'rank.1',
    'proj. W', 'Proj. L', 'Pro Con W', 'Pro Con L', 'Con Rec.', 'sos', 'ncsos', 'consos', 'Proj. SOS',
    'Proj. Noncon SOS', 'Proj. Con SOS', 'elite SOS', 'elite noncon SOS', 'Opp OE', 'Opp DE',
    'Opp Proj. OE', 'Opp Proj DE', 'Con Adj OE', 'Con Adj DE', 'Qual O', 'Qual D', 'Qual Barthag',
    'Qual Games', 'FUN', 'ConPF', 'ConPA', 'ConPoss', 'ConOE', 'ConDE', 'ConSOSRemain', 'Conf Win%',
    'WAB', 'WAB Rk', 'Fun Rk', 'adjt',
]
REQUIRED_TORVIK = ['team', 'conf', 'record', 'adjoe', 'adjde', 'barthag', 'rank.1', 'adjt', 'sos']


def looks_like_torvik(text: str) -> bool:
    return text.lstrip().lower().startswith('rank')


def save_torvik_snapshot(date: dt.date | None = None) -> Path | None:
    """Download today's ratings and save them as data/raw/torvik/torvik_YYYY-MM-DD.csv.

    Torvik answers 403 Forbidden to some cloud servers (Colab included). When that happens this
    returns None and prints what to do. The GitHub Actions workflow runs this every morning.
    """
    config.RAW_TORVIK.mkdir(parents=True, exist_ok=True)
    date = date or today_eastern()
    path = config.RAW_TORVIK / f'torvik_{date.isoformat()}.csv'
    if path.exists():
        return path
    try:
        text = _get(config.TORVIK_URL).text
    except requests.RequestException as e:
        if getattr(getattr(e, 'response', None), 'status_code', None) == 403:
            print("Torvik refuses downloads from this machine (403, as it does for Colab and GitHub); "
                  "today's snapshot comes from the laptop job.")
        else:
            print(f'Torvik download failed ({e}). Open {config.TORVIK_URL} in a browser and save it as {path}')
        return None
    if not looks_like_torvik(text):
        print('Torvik returned something other than the ratings CSV (maybe a bot check page); not saved.')
        return None
    path.write_text(text, encoding='utf-8')
    return path


def _ungzip(raw: bytes) -> bytes:
    """Archive files may be gzipped or (if saved by an older version of this code) plain JSON."""
    return gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw


def archive_path(day: dt.date) -> Path:
    return config.RAW_TORVIK_ARCHIVE / f'{day:%Y%m%d}_team_results.json.gz'


def save_torvik_archive_day(day: dt.date) -> Path | None:
    """Save Torvik's archived ratings for the end of `day` (raw .json.gz, exactly as served)."""
    config.RAW_TORVIK_ARCHIVE.mkdir(parents=True, exist_ok=True)
    path = archive_path(day)
    if path.exists():
        return path
    try:
        resp = _get(config.TORVIK_ARCHIVE_URL.format(yyyymmdd=f'{day:%Y%m%d}'))
    except requests.RequestException as e:
        if getattr(getattr(e, 'response', None), 'status_code', None) == 403:
            raise PermissionError('Torvik refuses downloads from this machine (403)') from e
        print(f'Torvik archive for {day} not available yet ({e})')
        return None
    raw = resp.content        # requests undoes the server's Content-Encoding: gzip, so this is usually plain JSON
    try:                      # validate before saving: a JSON list of 45-value rows
        rows = json.loads(_ungzip(raw))
        assert isinstance(rows, list) and len(rows) > 300 and len(rows[0]) == len(TORVIK_COLUMNS)
    except Exception as e:                      # noqa: BLE001
        print(f'Torvik archive for {day} did not look like ratings ({e}); not saved.')
        return None
    path.write_bytes(raw if raw[:2] == b'\x1f\x8b' else gzip.compress(raw))   # store gzipped, as the name says
    return path


def backfill_torvik_archive(start: str = config.SNAPSHOT_BACKFILL_START, end: dt.date | None = None) -> list[Path]:
    """Fill every day from `start` through `end` (default: yesterday) from Torvik's archive.

    Archive day D holds the ratings after D's games, which is what a download on the morning of D+1
    returns, so it stands in for a snapshot dated D+1. Days already saved are read from disk.
    """
    end = end or (today_eastern() - dt.timedelta(days=1))
    saved = []
    for d in pd.date_range(start, end).date:
        try:
            p = save_torvik_archive_day(d)
        except PermissionError:
            print("Torvik refuses downloads from this machine (403, as it does for Colab and GitHub). "
                  "Using the snapshots the laptop job committed to the repo.")
            break
        if p:
            saved.append(p)
    return saved


def list_torvik_snapshots() -> dict[str, tuple[Path, str]]:
    """{'YYYY-MM-DD': (path, source)} for every snapshot date, oldest first.

    source is 'live' for a CSV we downloaded that morning and 'archive' for a day rebuilt from
    Torvik's archive. When both exist for a date, the live download wins.
    """
    found: dict[str, tuple[Path, str]] = {}
    for p in sorted(config.RAW_TORVIK_ARCHIVE.glob('*_team_results.json.gz')):
        m = ARCHIVE_RE.search(p.name)
        if m:
            snap = dt.datetime.strptime(m.group(1), '%Y%m%d').date() + dt.timedelta(days=1)
            found[snap.isoformat()] = (p, 'archive')
    for p in sorted(config.RAW_TORVIK.glob('torvik_*.csv')):
        m = SNAPSHOT_RE.search(p.name)
        if m:
            found[m.group(1)] = (p, 'live')
    return dict(sorted(found.items()))


def read_torvik_snapshot(path: Path) -> pd.DataFrame:
    """Read one saved snapshot (live CSV or archive .json.gz) into the CSV's column layout."""
    path = Path(path)
    if path.name.endswith('.json.gz'):
        rows = json.loads(_ungzip(path.read_bytes()))
        df = pd.DataFrame(rows, columns=TORVIK_COLUMNS)
    else:
        text = path.read_text(encoding='utf-8')
        if not looks_like_torvik(text):
            raise ValueError(f'{path} does not look like the Torvik ratings CSV')
        df = pd.read_csv(io.StringIO(text))
    missing = [c for c in REQUIRED_TORVIK if c not in df.columns]
    if missing:
        raise KeyError(f'{path.name} is missing expected Torvik columns: {missing}')
    return df
