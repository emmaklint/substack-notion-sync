#!/bin/bash
# One-time setup: schedules the sync every evening at 22:34 and runs it once to test.
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/se.emmaklint.substack-notion-sync.plist"
mkdir -p "$HOME/Library/LaunchAgents"
cp "$DIR/mac/se.emmaklint.substack-notion-sync.plist" "$PLIST"
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Scheduled. Running a test now..."
bash "$DIR/mac/run.sh" || true
tail -n 4 "$DIR/sync.log"
