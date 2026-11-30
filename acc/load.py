"""Load: create the tables and upsert with INSERT OR REPLACE so the load is safe to rerun."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from . import config

TABLES = ['teams', 'team_crosswalk', 'ratings', 'games', 'team_games', 'player_games']


def connect(db_path: Path | str = config.DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(db_path)
    con.execute('PRAGMA foreign_keys = ON')
    return con


def create_schema(con: sqlite3.Connection) -> None:
    con.executescript(config.SCHEMA_PATH.read_text())


def upsert(con: sqlite3.Connection, table: str, df: pd.DataFrame) -> int:
    """INSERT OR REPLACE every row of df into table, matching columns by name."""
    table_cols = [r[1] for r in con.execute(f'PRAGMA table_info({table})')]   # table names are ours, not user input
    cols = [c for c in df.columns if c in table_cols]
    extra = set(df.columns) - set(table_cols)
    if extra:
        raise KeyError(f'{table}: columns not in the schema: {sorted(extra)}')
    rows = df[cols].astype(object).where(df[cols].notna(), None).values.tolist()
    sql = f'INSERT OR REPLACE INTO {table} ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})'
    con.executemany(sql, rows)
    return len(rows)


def row_counts(con: sqlite3.Connection) -> dict[str, int]:
    return {t: con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in TABLES}


def load_all(con: sqlite3.Connection, frames: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Load in dependency order inside one transaction."""
    create_schema(con)
    with con:
        for t in TABLES:
            upsert(con, t, frames[t])
    return row_counts(con)
