"""Run the question queries in sql/ against acc.db."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from . import config

SQL_DIR = config.ROOT / 'sql'


def sql_text(name: str) -> str:
    return (SQL_DIR / f'{name}.sql').read_text()


def run(name: str, db_path: Path | str = config.DB_PATH) -> pd.DataFrame:
    """run('q1_record_vs_rating') -> DataFrame. The answer comes from SQL; pandas only holds the result."""
    with sqlite3.connect(db_path) as con:
        return pd.read_sql_query(sql_text(name), con)


QUESTIONS = ['q1_record_vs_rating', 'q2_opponent_strength', 'q3_close_games', 'q3_rolling_margin',
             'q4_pace_efficiency', 'q5_leading_scorers', 'q6_favorites', 'q6_by_gap']
