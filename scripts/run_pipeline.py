"""Rebuild acc.db from the sources (or only from saved raw files with --offline), then copy it to api/.

    python scripts/run_pipeline.py            # pull new games, rebuild acc.db
    python scripts/run_pipeline.py --offline  # no network: use data/raw only
    python scripts/run_pipeline.py --extract-only   # download and save raw files, build nothing
"""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from acc import pipeline  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('--offline', action='store_true', help='use saved raw files only')
ap.add_argument('--extract-only', action='store_true', help='download raw files and stop')
ap.add_argument('--no-torvik', action='store_true', help='with --extract-only: skip Torvik (it refuses cloud servers)')
args = ap.parse_args()

if args.extract_only:
    pipeline.extract_only(torvik=not args.no_torvik)
    sys.exit(0)

result = pipeline.run(download=not args.offline)
print(result['log'].to_string(index=False))
shutil.copy(ROOT / 'acc.db', ROOT / 'api' / 'acc.db')
print('copied acc.db -> api/acc.db (upload this file to PythonAnywhere, then reload the web app)')
