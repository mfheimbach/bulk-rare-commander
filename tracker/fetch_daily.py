"""Daily EDHREC snapshot for every new Commander-legal card during its first ~6 months after release.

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
WINDOW_DAYS = int(os.environ.get("WINDOW_DAYS", "183"))  # track each card for ~6 months after release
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
for t in tracked:  # window always follows WINDOW_DAYS, so changing it applies to every card
    t.setdefault("oracle_id", "")
    t["track_until"] = (dt.date.fromisoformat(t["release"]) + dt.timedelta(days=WINDOW_DAYS)).isoformat()

if os.environ.get("CHECK_ONLY") == "1":
    ok = sum(isinstance(edhrec(t["slug"]), tuple) for t in tracked[:5])
    print(f"EDHREC check: {ok}/5 readable")
    sys.exit(0 if ok >= 3 else "EDHREC check failed")

try:
    new = discover()
except Exception as e:  # keep tracking known cards; a failed discovery only delays new ones by a day
    print(f"WARNING: Scryfall discovery failed: {e}")
    new, discovery_error = [], str(e)
else:
    discovery_error = None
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

# latest earlier value per card, for sanity and staleness checks
last = {}
if daily.exists():
    for r in csv.DictReader(daily.open()):
        if r["date"] < TODAY.isoformat():
            last[r["slug"]] = int(r["num_decks"])


def valid(res, slug):
    decks, potential, incl = res
    if decks < 0 or potential <= 0 or decks > potential or not 0 <= incl <= 1:
        return False
    prev = last.get(slug)
    return prev is None or decks >= 0.9 * prev  # deck counts only grow; a big drop means bad data


health_path = ROOT / "health.json"
prev_health = json.loads(health_path.read_text()) if health_path.exists() else {}
if not active:  # today is already complete (one of several daily attempts): keep today's health record
    print(f"{TODAY}: nothing left to fetch today.")
    sys.exit(0)

rows, errors, missing, retry = [], [], 0, []
for t in active:
    res = edhrec(t["slug"])
    if res == "missing":
        missing += 1
    elif res is None or not valid(res, t["slug"]):
        retry.append(t)
    else:
        rows.append([TODAY.isoformat(), t["set"], t["slug"], *res[:2], round(res[2], 6)])
    time.sleep(0.4)

if retry:  # second pass after a pause: transient errors and rate limits usually clear
    time.sleep(120)
    for t in retry:
        res = edhrec(t["slug"])
        if res == "missing":
            missing += 1
        elif res is None or not valid(res, t["slug"]):
            errors.append(t["name"])
        else:
            rows.append([TODAY.isoformat(), t["set"], t["slug"], *res[:2], round(res[2], 6)])
        time.sleep(1.0)

with daily.open("a", newline="") as f:
    csv.writer(f).writerows(rows)

# staleness: EDHREC sometimes skips a day; two stale days in a row is a problem
unchanged = sum(1 for r in rows if last.get(r[2]) == r[3])
comparable = sum(1 for r in rows if r[2] in last)
stale = comparable >= 50 and unchanged >= 0.95 * comparable
same_day = prev_health.get("date") == TODAY.isoformat()
stale_days = (prev_health.get("stale_days", 0) + (0 if same_day else 1)) if stale else 0
reachable = len(rows) + len(errors)
problems = []
if errors and len(errors) > 0.2 * reachable:
    problems.append(f"Too many EDHREC errors ({len(errors)}/{reachable}): page format changed or requests blocked.")
if len(active) >= 50 and missing > 0.5 * len(active):
    problems.append(f"{missing}/{len(active)} cards have no EDHREC page: URL scheme changed?")
last_ok = prev_health.get("last_ok") or prev_health.get("date")
gap = (TODAY - dt.date.fromisoformat(last_ok)).days - 1 if last_ok else 0
if gap > 0:  # data collected today, but whole days were missed before it
    problems.append(f"No tracker data for {gap} day(s) before today (last good day {last_ok}).")
if discovery_error:  # new releases would miss their week-1 data
    problems.append(f"Scryfall discovery failed: {discovery_error}")
if stale_days >= 2:
    problems.append(f"EDHREC numbers unchanged for {stale_days} days in a row ({unchanged}/{comparable} cards).")
health = {"date": TODAY.isoformat(), "active": len(active), "rows": len(rows), "errors": len(errors),
          "missing_pages": missing, "new_cards": len(added), "stale": stale, "stale_days": stale_days,
          "status": "failed" if problems else "ok", "problems": problems,
          "last_ok": TODAY.isoformat() if rows else last_ok}
health_path.write_text(json.dumps(health, indent=1))

print(f"{TODAY}: {len(added)} new cards listed, {len(active)} active, {len(rows)} rows, "
      f"{missing} without EDHREC page, {len(errors)} errors, stale={stale}")
if errors:
    print("errors:", "; ".join(errors[:30]))
if problems:
    sys.exit(" ".join(problems))
