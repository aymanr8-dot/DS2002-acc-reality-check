#!/usr/bin/env bash
# Install (or reinstall) the daily Torvik snapshot job on a Mac.
#
#   cd acc-reality-check && bash scripts/install_torvik_schedule_mac.sh
#
# It runs scripts/save_torvik_snapshot.py --backfill --push every day at 7:05 am and 7:05 pm.
# If the Mac is asleep at that time, launchd runs it once when the Mac wakes up.
# Log: ~/Library/Logs/acc-torvik.log      Remove: bash scripts/install_torvik_schedule_mac.sh --uninstall
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="edu.virginia.ds2002.acc-torvik"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/acc-torvik.log"

if [[ "${1:-}" == "--uninstall" ]]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"; echo "removed $LABEL"; exit 0
fi

# A private virtual environment so the job does not depend on whatever Python is active.
if [[ ! -x "$REPO/.venv/bin/python" ]]; then
  echo "creating $REPO/.venv ..."
  python3 -m venv "$REPO/.venv"
fi
"$REPO/.venv/bin/pip" install -q -r "$REPO/requirements.txt"

# The job pushes without a prompt, so check that git can push from here now.
if ! git -C "$REPO" push --dry-run -q 2>/dev/null; then
  echo "git cannot push from $REPO without asking for a password."
  echo "Fix it once (for example: brew install gh && gh auth login), then run this script again."
  exit 1
fi

mkdir -p "$HOME/Library/LaunchAgents" "$(dirname "$LOG")"
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$REPO/.venv/bin/python</string>
    <string>$REPO/scripts/save_torvik_snapshot.py</string>
    <string>--backfill</string>
    <string>--push</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>StartCalendarInterval</key>
  <array>
    <dict><key>Hour</key><integer>7</integer><key>Minute</key><integer>5</integer></dict>
    <dict><key>Hour</key><integer>19</integer><key>Minute</key><integer>5</integer></dict>
  </array>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string></dict>
</dict>
</plist>
PLIST

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "installed $LABEL; it is running once now (RunAtLoad). Watch it with:  tail -f $LOG"
