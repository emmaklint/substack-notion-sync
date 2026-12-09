#!/bin/bash
# Runs the sync with the Notion token from the macOS Keychain.
cd "$(dirname "$0")/.."
NOTION_TOKEN="$(security find-generic-password -s substack-notion-sync -a notion -w 2>/dev/null)"
if [ -z "$NOTION_TOKEN" ]; then
  echo "--- $(date): no Notion token in Keychain (service substack-notion-sync)" >> sync.log
  exit 1
fi
export NOTION_TOKEN
/usr/bin/python3 sync.py >> sync.log 2>&1
