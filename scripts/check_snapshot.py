"""Fail (exit 1) when the newest ratings snapshot is too old, so the scheduled workflow goes red and
GitHub emails the repository owner. Snapshots come from the laptop job (scripts/save_torvik_snapshot.py),
because Torvik refuses GitHub's servers. One missed day is fine (the next laptop run backfills it from
Torvik's archive); two or more means the laptop job has stopped and someone should look.
"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from acc import extract  # noqa: E402

MAX_AGE_DAYS = 2
snaps = extract.list_torvik_snapshots()
if not snaps:
    sys.exit('MISSING: no Torvik snapshots at all.')
newest = dt.date.fromisoformat(max(snaps))
age = (extract.today_eastern() - newest).days
print(f'{len(snaps)} snapshot dates, newest {newest} ({age} days old)')
if age > MAX_AGE_DAYS:
    sys.exit(f'STALE: newest snapshot is {age} days old. The laptop job has not pushed; on the Mac run '
             '`tail ~/Library/Logs/acc-torvik.log`, or run `python scripts/save_torvik_snapshot.py --backfill --push`.')
