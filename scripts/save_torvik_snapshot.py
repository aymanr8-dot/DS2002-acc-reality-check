"""Save today's Torvik ratings snapshot, fill any missed days from Torvik's archive, and (optionally)
commit and push them so GitHub Actions rebuilds acc.db and redeploys the API.

    python scripts/save_torvik_snapshot.py                 # today's snapshot only
    python scripts/save_torvik_snapshot.py --backfill      # plus every missed day since Nov 17
    python scripts/save_torvik_snapshot.py --backfill --push

Torvik refuses downloads from cloud servers (Colab and GitHub Actions both get 403), so this runs on a
laptop. scripts/install_torvik_schedule_mac.sh installs it as a daily background job (launchd), which
also runs at the next wake if the laptop was asleep at the scheduled time. Because every run backfills
from the archive, a few missed days heal themselves the next time it runs.
"""
import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from acc import config, extract  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('--backfill', action='store_true', help="fill missed days from Torvik's archive")
ap.add_argument('--push', action='store_true', help='git pull, commit the new files, and push')
args = ap.parse_args()


def git(*cmd, check=True):
    return subprocess.run(['git', '-C', str(ROOT), *cmd], check=check, capture_output=True, text=True)


print(f'--- {dt.datetime.now():%Y-%m-%d %H:%M} Torvik snapshot job')
if args.push:
    git('pull', '--rebase', '--autostash', '-q')       # pick up the bot's acc.db commits first

path = extract.save_torvik_snapshot()
if path:
    df = extract.read_torvik_snapshot(path)
    print(f'live snapshot {path.name}: {len(df)} teams, {(df["conf"] == "ACC").sum()} ACC')
if args.backfill:
    new = extract.backfill_torvik_archive()
    print(f'archive: {len(new)} day files present since {config.SNAPSHOT_BACKFILL_START}')

snaps = extract.list_torvik_snapshots()
print(f'{len(snaps)} snapshot dates on disk: {min(snaps)} .. {max(snaps)}' if snaps else 'no snapshots yet')

if args.push:
    git('add', 'data/raw/torvik')
    if git('diff', '--cached', '--quiet', check=False).returncode == 0:
        print('nothing new to commit')
    else:
        git('commit', '-q', '-m', f'Torvik snapshot {extract.today_eastern()}')
        res = git('push', '-q', check=False)
        if res.returncode:
            sys.exit(f'git push failed: {res.stderr.strip()}')
        print('pushed; GitHub Actions will rebuild acc.db')

if path is None:
    sys.exit(1)        # non-zero so the log shows the failure
