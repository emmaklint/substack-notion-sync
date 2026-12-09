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
