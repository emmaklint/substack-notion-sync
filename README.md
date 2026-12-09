# Substack to Notion sync

Every evening this copies Emma's new Substack Notes into Notes DB and marks new articles as Published in Articles. It never deletes anything.

## Setup (once)

1. In Notion, go to Settings, Connections, Develop or manage integrations, and create an internal integration called "Substack sync". Copy its token.
2. Open Notes DB and Articles in Notion. On each, use the ••• menu, Connections, and add "Substack sync".
3. In this repo, go to Settings, Secrets and variables, Actions, and add a secret called `NOTION_TOKEN` with the token.
4. Under Actions, open "Sync Substack to Notion" and press "Run workflow" to test it.

## Running by hand

```
NOTION_TOKEN=... python sync.py            # both
NOTION_TOKEN=... python sync.py notes      # notes only
DRY_RUN=1 NOTION_TOKEN=... python sync.py  # show what would change
```

## Running on a Mac instead (what we use)

Substack blocks GitHub's servers, so this runs on Emma's Mac every evening at 22:34. If the Mac is asleep then, it runs when it wakes.

1. Save the Notion token in Keychain (it asks you to paste it):
   `security add-generic-password -s substack-notion-sync -a notion -w`
2. Install and test:
   `bash ~/Dev/substack-notion-sync/mac/install.sh`

The log is in `sync.log`. To stop it: `launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/se.emmaklint.substack-notion-sync.plist`
