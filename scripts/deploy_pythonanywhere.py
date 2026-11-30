"""Upload acc.db (and optionally api/main.py) to PythonAnywhere, then reload the site.

This does the same thing as the brief's "Moving acc.db to PythonAnywhere" steps, through
PythonAnywhere's own API, so the GitHub Actions workflow can keep the live API current.

    export PA_USERNAME=aymanr
    export PA_API_TOKEN=...            # Account -> API Token on pythonanywhere.com
    python scripts/deploy_pythonanywhere.py            # acc.db only
    python scripts/deploy_pythonanywhere.py --code     # also api/main.py and api/requirements.txt

Optional: PA_APP_DIR (default /home/USERNAME/my_fastapi) and PA_DOMAIN (default USERNAME.pythonanywhere.com).
"""
import argparse
import os
import sqlite3
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
API_HOST = os.environ.get('PA_HOST', 'https://www.pythonanywhere.com')

user = (os.environ.get('PA_USERNAME') or '').strip()
token = (os.environ.get('PA_API_TOKEN') or '').strip()   # a pasted secret often carries a trailing newline
if not user or not token:
    sys.exit('Set PA_USERNAME and PA_API_TOKEN first.')
if not all(c.isalnum() for c in token):
    # Describe the problem without printing the secret itself.
    kinds = sorted({'space' if c == ' ' else 'line break' if c in '\r\n' else 'tab' if c == '\t' else 'other symbol'
                    for c in token if not c.isalnum()})
    sys.exit(f'PA_API_TOKEN does not look like a PythonAnywhere token: {len(token)} characters, containing {kinds}. '
             'A token is about 40 letters and digits. Re-copy it from Account -> API Token and paste only the token.')
app_dir = os.environ.get('PA_APP_DIR', f'/home/{user}/my_fastapi').rstrip('/')
domain = os.environ.get('PA_DOMAIN', f'{user}.pythonanywhere.com')
auth = {'Authorization': f'Token {token}'}

ap = argparse.ArgumentParser()
ap.add_argument('--code', action='store_true', help='also upload api/main.py and api/requirements.txt')
args = ap.parse_args()

db = ROOT / 'acc.db'
# Step 2 of the brief: a real database is hundreds of kilobytes. Never upload an empty one.
size = db.stat().st_size if db.exists() else 0
if size < 100_000:
    sys.exit(f'acc.db is only {size} bytes; refusing to upload a database that looks empty.')
with sqlite3.connect(db) as con:
    n_games = con.execute('SELECT COUNT(*) FROM games').fetchone()[0]
    newest = con.execute('SELECT MAX(snapshot_date) FROM ratings').fetchone()[0]
print(f'acc.db: {size / 1e6:.1f} MB, {n_games} games, newest snapshot {newest}')

uploads = [(db, 'acc.db')]
if args.code:
    uploads += [(ROOT / 'api' / 'main.py', 'main.py'), (ROOT / 'api' / 'requirements.txt', 'requirements.txt')]

for local, name in uploads:
    url = f'{API_HOST}/api/v0/user/{user}/files/path{app_dir}/{name}'
    with open(local, 'rb') as f:
        r = requests.post(url, headers=auth, files={'content': f}, timeout=120)
    if r.status_code not in (200, 201):
        sys.exit(f'upload of {name} failed: {r.status_code} {r.text[:300]}')
    print(f'uploaded {name} -> {app_dir}/{name}')

# Uploading does not restart the API; reload it (same call as `pa website reload`).
r = requests.post(f'{API_HOST}/api/v1/user/{user}/websites/{domain}/reload/', headers=auth, timeout=120)
if r.status_code != 200:
    sys.exit(f'reload failed: {r.status_code} {r.text[:300]}')
print(f'reloaded https://{domain}')

# Step 6: test it. The site takes a few seconds to come back after a reload, so retry for up to a minute.
import time
for attempt in range(12):
    try:
        r = requests.get(f'https://{domain}/teams', timeout=30)
        if r.ok:
            print(f'GET /teams -> {r.status_code}, {len(r.json())} teams')
            sys.exit(0)
    except (requests.RequestException, ValueError):
        pass
    time.sleep(5)
sys.exit(f'GET /teams did not answer within a minute after the reload; check /var/log/{domain}.error.log')
