#!/usr/bin/env bash
# Runs on PythonAnywhere as the daily scheduled task (Tasks tab), after the morning GitHub Actions build.
# Pulls the newest acc.db and api/main.py from GitHub, copies them next to the live app, and reloads it.
#
#   bash ~/acc-reality-check/scripts/pa_refresh.sh
set -euo pipefail
REPO="$HOME/acc-reality-check"
APP="$HOME/my_fastapi"
DOMAIN="${PA_DOMAIN:-$(whoami).pythonanywhere.com}"
PA="$(command -v pa || echo "$HOME/.local/bin/pa")"

git -C "$REPO" fetch -q origin main
git -C "$REPO" reset -q --hard origin/main          # this clone is deploy-only; never edited by hand

size=$(stat -c %s "$REPO/acc.db")
if (( size < 100000 )); then                         # never replace a working database with an empty one
  echo "$(date -u +%FT%TZ) acc.db is only $size bytes; not deploying"; exit 1
fi
cp "$REPO/api/main.py" "$REPO/acc.db" "$APP/"
"$PA" website reload --domain "$DOMAIN" >/dev/null
# The site takes a few seconds to come back after a reload; retry the check for up to a minute.
for i in $(seq 1 12); do
  if games=$(curl -s "https://$DOMAIN/teams" | python3 -c "import json,sys; print(sum(t['games'] for t in json.load(sys.stdin)))" 2>/dev/null); then
    echo "$(date -u +%FT%TZ) deployed $(git -C "$REPO" log -1 --format='%h %s'); /teams covers $games ACC team-games"
    exit 0
  fi
  sleep 5
done
echo "$(date -u +%FT%TZ) deployed, but /teams did not answer with JSON within a minute; check the error log"; exit 1
