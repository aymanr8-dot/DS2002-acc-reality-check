"""Exit with an error if today's ratings snapshot is missing, so the scheduled workflow fails loudly
and GitHub emails the repository owner. Today's snapshot counts as present if we downloaded the CSV
this morning, or if Torvik's archive for yesterday (the same ratings) was saved instead."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from acc import config, extract  # noqa: E402

today = extract.today_eastern()
live = config.RAW_TORVIK / f'torvik_{today.isoformat()}.csv'
archive = extract.archive_path(today - dt.timedelta(days=1))
snaps = extract.list_torvik_snapshots()
print(f'{len(snaps)} snapshots on disk, newest {max(snaps) if snaps else None}')
if live.exists():
    print(f'OK: live snapshot {live.name}')
elif archive.exists():
    print(f'OK (fallback): live download failed, but {archive.name} holds the same ratings')
else:
    sys.exit(f'MISSING: no snapshot for {today}. Torvik may be blocking this runner; '
             'run `python scripts/save_torvik_snapshot.py` from a laptop and push.')
