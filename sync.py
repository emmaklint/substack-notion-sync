"""Sync Emma Klint's Substack notes and articles into Notion.

Runs in GitHub Actions. Needs one secret: NOTION_TOKEN (a Notion internal
integration token with access to the Notes DB and Articles databases).

Never deletes anything. Only adds new rows, and for articles only sets
Status, Date, URL and an empty Subtitle.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Stockholm")
SUBSTACK_USER_ID = 170817009
HANDLE = "emmaklint"
PUBLICATION = "https://emmaklint.substack.com"

NOTES_DS = "2f181a4f-d8c6-800f-a45d-000ba532e5ad"
ARTICLES_DS = "26181a4f-d8c6-8031-bc30-000b6416e135"
NOTION_VERSION = "2025-09-03"

DRY_RUN = os.environ.get("DRY_RUN") == "1"


# ---------- HTTP helpers ----------

def http_json(url, method="GET", body=None, headers=None, tries=3):
    data = json.dumps(body).encode() if body is not None else None
    h = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    if data is not None:
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"{method} {url} failed: {e.code} {detail}") from None
        except urllib.error.URLError:
            if attempt < tries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise


def notion(path, method="GET", body=None):
    token = os.environ["NOTION_TOKEN"]
    return http_json(
        "https://api.notion.com/v1/" + path,
        method,
        body,
        {"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION},
    )


def query_all(data_source_id, filter_=None):
    rows, cursor = [], None
    while True:
        body = {"page_size": 100}
        if filter_:
            body["filter"] = filter_
        if cursor:
            body["start_cursor"] = cursor
        d = notion(f"data_sources/{data_source_id}/query", "POST", body)
        rows += d["results"]
        if not d.get("has_more"):
            return rows
        cursor = d["next_cursor"]


def rich_text(s):
    # Notion caps each text chunk at 2000 characters and 100 chunks per property.
    chunks = [s[i:i + 2000] for i in range(0, len(s), 2000)][:100]
    return [{"type": "text", "text": {"content": c}} for c in chunks]


def plain(prop):
    if not prop:
        return ""
    key = prop["type"]
    if key in ("title", "rich_text"):
        return "".join(t.get("plain_text", "") for t in prop[key])
    if key == "url":
        return prop["url"] or ""
    if key in ("status", "select"):
        return (prop[key] or {}).get("name", "")
    if key == "multi_select":
        return ",".join(o["name"] for o in prop[key])
    if key == "date":
        return (prop["date"] or {}).get("start", "")
    return ""


def create_page(data_source_id, properties):
    if DRY_RUN:
        print("  [dry run] would create:", json.dumps(properties, ensure_ascii=False)[:300])
        return
    notion("pages", "POST", {
        "parent": {"type": "data_source_id", "data_source_id": data_source_id},
        "properties": properties,
    })


def update_page(page_id, properties):
    if DRY_RUN:
        print("  [dry run] would update", page_id, json.dumps(properties, ensure_ascii=False)[:300])
        return
    notion(f"pages/{page_id}", "PATCH", {"properties": properties})


# ---------- Notes ----------

def fetch_notes():
    since = max(datetime(2026, 12, 5, tzinfo=TZ),
                datetime.now(timezone.utc) - timedelta(days=7))
    out, cursor = [], None
    for _ in range(20):
        url = f"https://substack.com/api/v1/reader/feed/profile/{SUBSTACK_USER_ID}?types=note"
        if cursor:
            url += "&cursor=" + urllib.parse.quote(cursor)
        d = http_json(url)
        done = False
        for it in d.get("items", []):
            c = it.get("comment") or {}
            if not c.get("id") or not c.get("date"):
                continue
            # Only her own notes, not restacks of other people's.
            if c.get("user_id") not in (None, SUBSTACK_USER_ID):
                continue
            dt = datetime.fromisoformat(c["date"].replace("Z", "+00:00"))
            if dt < since:
                done = True
                break
            body = (c.get("body") or "").strip()
            first = next((l.strip() for l in body.splitlines() if l.strip()), "")
            name = first if len(first) <= 90 else first[:87].rstrip() + "..."
            out.append({
                "id": c["id"],
                "url": f"https://substack.com/@{HANDLE}/note/c-{c['id']}",
                "date": dt.astimezone(TZ).isoformat(timespec="seconds"),
                "name": name or "Image note",
                "text": body,
            })
        cursor = d.get("nextCursor")
        if done or not cursor:
            break
    return out


def sync_notes():
    notes = fetch_notes()
    rows = query_all(NOTES_DS, {"property": "URL", "url": {"contains": "/note/c-"}})
    existing = " ".join(plain(r["properties"].get("URL")) for r in rows)
    added = 0
    for n in reversed(notes):  # oldest first
        if f"c-{n['id']}" in existing:
            continue
        create_page(NOTES_DS, {
            "Name": {"title": rich_text(n["name"])},
            "Text": {"rich_text": rich_text(n["text"])},
            "Date": {"date": {"start": n["date"]}},
            "URL": {"url": n["url"]},
            "Published": {"checkbox": True},
        })
        added += 1
    print(f"Notes: {len(notes)} in the last 7 days, {added} added.")


# ---------- Articles ----------

def norm(s):
    s = (s or "").strip().lower()
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    return s


def fetch_articles():
    since = datetime.now(timezone.utc) - timedelta(days=14)
    d = http_json(f"{PUBLICATION}/api/v1/archive?sort=new&limit=25")
    posts = d["posts"] if isinstance(d, dict) else d
    out = []
    for p in posts:
        dt = datetime.fromisoformat(p["post_date"].replace("Z", "+00:00"))
        if dt < since:
            continue
        out.append({
            "title": p["title"].strip(),
            "subtitle": (p.get("subtitle") or "").strip(),
            "date": dt.astimezone(TZ).isoformat(timespec="seconds"),
            "url": p["canonical_url"],
        })
    return out


def sync_articles():
    posts = fetch_articles()
    if not posts:
        print("Articles: no new articles.")
        return
    rows = query_all(ARTICLES_DS)
    updated = added = 0
    skipped = []
    for post in posts:
        by_url = [r for r in rows if plain(r["properties"].get("URL")) == post["url"]]
        if by_url:
            p = by_url[0]["properties"]
            if plain(p.get("Status")) == "Published" and plain(p.get("Date")):
                continue
            match = by_url[0]
        else:
            cands = [r for r in rows
                     if norm(plain(r["properties"].get("Name"))) == norm(post["title"])
                     and "LinkedIn" not in plain(r["properties"].get("Content Type"))]
            if len(cands) > 1:
                unpub = [r for r in cands if plain(r["properties"].get("Status")) != "Published"]
                cands = unpub if len(unpub) == 1 else cands
            if len(cands) > 1:
                skipped.append(post["title"])
                continue
            match = cands[0] if cands else None

        if match:
            props = {
                "Status": {"status": {"name": "Published"}},
                "Date": {"date": {"start": post["date"]}},
                "URL": {"url": post["url"]},
            }
            if post["subtitle"] and not plain(match["properties"].get("Subtitle")):
                props["Subtitle"] = {"rich_text": rich_text(post["subtitle"])}
            update_page(match["id"], props)
            updated += 1
        else:
            props = {
                "Name": {"title": rich_text(post["title"])},
                "Status": {"status": {"name": "Published"}},
                "Content Type": {"multi_select": [{"name": "Article"}]},
                "Date": {"date": {"start": post["date"]}},
                "URL": {"url": post["url"]},
            }
            if post["subtitle"]:
                props["Subtitle"] = {"rich_text": rich_text(post["subtitle"])}
            create_page(ARTICLES_DS, props)
            added += 1
    msg = f"Articles: {updated} updated, {added} added."
    if skipped:
        msg += " Skipped as ambiguous: " + "; ".join(skipped)
    print(msg)


if __name__ == "__main__":
    print("---", datetime.now(TZ).isoformat(timespec="seconds"))
    which = sys.argv[1:] or ["notes", "articles"]
    failed = False
    for job in which:
        try:
            {"notes": sync_notes, "articles": sync_articles}[job]()
        except Exception as e:  # keep going so one failure doesn't block the other
            print(f"{job} sync failed: {e}", file=sys.stderr)
            failed = True
    sys.exit(1 if failed else 0)
