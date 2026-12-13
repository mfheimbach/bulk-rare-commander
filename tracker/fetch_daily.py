"""Daily EDHREC snapshot for every new Commander-legal card during its first weeks after release.

1. Discovery: asks Scryfall for all new (non-reprint) Commander-legal cards released in the last
   WINDOW_DAYS days and adds any not yet listed to tracker/tracked_cards.csv.
2. Snapshot: for every listed card still inside its window, fetches
   https://edhrec.com/cards/<slug>/charts, extracts {inclusion, numDecks, potentialDecks}
   and appends one row to tracker/daily.csv.

Cards without an EDHREC page yet (404) are skipped silently. The run fails (-> GitHub email)
if EDHREC can't be read for more than 20% of the cards that do have pages, or Scryfall fails.
CHECK_ONLY=1 fetches five cards and writes nothing.
"""
import csv
import datetime as dt
import gzip
import json
import os
import pathlib
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
TODAY = dt.date.today()
WINDOW_DAYS = int(os.environ.get("WINDOW_DAYS", "84"))  # track each card for 12 weeks after release
UA = "bulk-rare-commander/1.0 (github.com/mfheimbach/bulk-rare-commander)"
REC = re.compile(r'"rec\\?":\{\\?"inclusion\\?":([0-9.eE-]+),\\?"numDecks\\?":(\d+),\\?"potentialDecks\\?":(\d+)')
FIELDS = ["set", "set_name", "release", "name", "slug", "oracle_id", "rarity", "color_identity",
          "edhrec_rank_at_start", "track_until"]


def slug(name):
    s = unicodedata.normalize("NFKD", name.split(" // ")[0]).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"['’.]", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def http(url, headers, as_json=False):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=40) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            b = gzip.decompress(b)
        t = b.decode("utf-8", "replace")
        return json.loads(t) if as_json else t


def edhrec(card_slug):
    """(num_decks, potential_decks, inclusion), 'missing' for 404, or None on error."""
    url = f"https://edhrec.com/cards/{card_slug}/charts"
    for attempt in range(4):
        try:
            m = REC.search(http(url, {"User-Agent": "Mozilla/5.0 (" + UA + ")", "Accept-Encoding": "gzip"}))
            # page loaded but record not found: format change -> error, no retry
            return (int(m.group(2)), int(m.group(3)), float(m.group(1))) if m else None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "missing"
            time.sleep(3 + 5 * attempt)
        except Exception:
            time.sleep(3 + 5 * attempt)
    return None


def discover():
    since = (TODAY - dt.timedelta(days=WINDOW_DAYS)).isoformat()
    q = f"f:commander not:reprint date>={since} date<={TODAY.isoformat()}"
    url = "https://api.scryfall.com/cards/search?" + urllib.parse.urlencode({"q": q, "unique": "cards", "order": "released"})
    found = []
    while url:
        d = http(url, {"User-Agent": UA, "Accept": "application/json"}, as_json=True)
        for c in d["data"]:
            rel = c["released_at"]
            found.append({
                "set": c["set"], "set_name": c["set_name"], "release": rel, "name": c["name"],
                "slug": slug(c["name"]), "oracle_id": c.get("oracle_id", ""), "rarity": c["rarity"],
                "color_identity": "".join(c.get("color_identity", [])),
                "edhrec_rank_at_start": c.get("edhrec_rank") or "",
                "track_until": (dt.date.fromisoformat(rel) + dt.timedelta(days=WINDOW_DAYS)).isoformat(),
            })
        url = d.get("next_page") if d.get("has_more") else None
        time.sleep(0.15)
    return found


tracked_path = ROOT / "tracked_cards.csv"
tracked = list(csv.DictReader(tracked_path.open())) if tracked_path.exists() else []
for t in tracked:  # cards from the first (fixed-list) phase have no window: give them one
    t.setdefault("oracle_id", "")
    if not t.get("track_until"):
        t["track_until"] = (dt.date.fromisoformat(t["release"]) + dt.timedelta(days=WINDOW_DAYS)).isoformat()

if os.environ.get("CHECK_ONLY") == "1":
    ok = sum(isinstance(edhrec(t["slug"]), tuple) for t in tracked[:5])
    print(f"EDHREC check: {ok}/5 readable")
    sys.exit(0 if ok >= 3 else "EDHREC check failed")

try:
    new = discover()
except Exception as e:
    sys.exit(f"Scryfall discovery failed: {e}")
known = {t["slug"] for t in tracked}
added = [c for c in new if c["slug"] not in known and not known.add(c["slug"])]
tracked += added
with tracked_path.open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
    w.writeheader()
    w.writerows(tracked)

daily = ROOT / "daily.csv"
done = {(r["date"], r["slug"]) for r in csv.DictReader(daily.open())} if daily.exists() else set()
active = [t for t in tracked if t["release"] <= TODAY.isoformat() <= t["track_until"]
          and (TODAY.isoformat(), t["slug"]) not in done]

rows, errors, missing = [], [], 0
for t in active:
    res = edhrec(t["slug"])
    if res is None:
        errors.append(t["name"])
    elif res == "missing":
        missing += 1
    else:
        rows.append([TODAY.isoformat(), t["set"], t["slug"], *res[:2], round(res[2], 6)])
    time.sleep(0.4)

with daily.open("a", newline="") as f:
    csv.writer(f).writerows(rows)

print(f"{TODAY}: {len(added)} new cards listed, {len(active)} active, {len(rows)} rows, "
      f"{missing} without EDHREC page, {len(errors)} errors")
if errors:
    print("errors:", "; ".join(errors[:30]))
reachable = len(rows) + len(errors)
if active and (reachable == 0 or len(errors) > 0.2 * reachable):
    sys.exit(f"Too many EDHREC errors ({len(errors)}/{reachable}) - page format changed or requests blocked.")
