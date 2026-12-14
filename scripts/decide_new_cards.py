"""Decide whether new cards join the ban list, once, 3 weeks after release.

Runs after the daily tracker. For every tracked card released on or after the rule's
`applies_from` date that has no decision yet:

* Standard rule (card has week-1 data, i.e. was tracked from release):
  at day >= 21, ratio = median inclusion days 15-21 / median inclusion days 2-7.
    ratio >= RATIO_CUT  (still climbing):  projected = decks(t) * 182 / t
    ratio <  RATIO_CUT  (flat):            projected = decks(t) + rate_7d * (182 - t)
  ban if projected >= THRESHOLD = EDHREC deck count at the exact 10% mark on that day
  (median of the cards ranked N-5..N+5, N = 10% of the pool; logged in data/threshold.csv).

* Catch-up rule (card released before tracking reached it, no week-1 data):
  as soon as 7 days of history exist, projected = decks(t) + rate_7d * damped remaining days
  (rate decays with time constant add_rule.catchup_decay_days).
  Marked provisional: re-evaluated in May 2027.

Every decision (ban or not) is appended to data/decisions.csv. Bans go to banlist["added"].
Decisions are final until the next rotation. Exit code 0 always unless data is unreadable.
"""
import csv
import datetime as dt
import json
import pathlib
import statistics as st
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
TODAY = dt.date.today()
BAN = ROOT / "data/banlist.json"
DEC = ROOT / "data/decisions.csv"
DEC_FIELDS = ["decided", "slug", "name", "set", "release", "method", "age_days", "decks", "ratio",
              "rate_7d", "projected_182d", "threshold", "banned", "provisional"]

ban = json.loads(BAN.read_text())
rule = ban["add_rule"]
RATIO_CUT, DECIDE_DAY = rule["ratio_cut"], rule["decide_day"]
SNAPSHOT = set(ban["oracle_ids"])
APPLIES_FROM = dt.date.fromisoformat(rule["applies_from"])
DECAY = rule.get("catchup_decay_days")  # None = constant rate; else rate decays with this time constant
import math

cards = {c["slug"]: c for c in csv.DictReader((ROOT / "tracker/tracked_cards.csv").open())}
series = defaultdict(dict)  # slug -> {age_days: (decks, inclusion)}
for r in csv.DictReader((ROOT / "tracker/daily.csv").open()):
    c = cards.get(r["slug"])
    if not c:
        continue
    age = (dt.date.fromisoformat(r["date"]) - dt.date.fromisoformat(c["release"])).days
    series[r["slug"]][age] = (int(r["num_decks"]), float(r["inclusion"]), int(r["potential_decks"]))

# Unbanned cards: EDHREC reports nothing while a card is banned, then starts counting with the
# card's whole historical pool of potential decks. Day 0 = first day EDHREC has data; inclusion =
# decks gained / potential decks gained since then, which is what a new card's inclusion measures.
for slug, s in list(series.items()):
    if cards[slug].get("kind") != "unban" or not s:
        continue
    a0 = min(s)
    d0, _, p0 = s[a0]
    rebased = {0: (d0, 0.0, p0)}
    for a, (d, _, p) in s.items():
        if a > a0 and p > p0:
            rebased[a - a0] = (d, (d - d0) / (p - p0), p)
    series[slug] = rebased

decided = set()
if DEC.exists():
    decided = {r["slug"] for r in csv.DictReader(DEC.open())}


def rate_7d(s, t):
    back = [a for a in s if a <= t - 7]
    if not back:
        return None
    a = max(back)
    return (s[t][0] - s[a][0]) / (t - a)


def threshold_today():
    """Deck count at the exact 10% mark today: median EDHREC deck count of the cards
    ranked N-5..N+5, where N = 10% of today's Commander-legal pool. Logged to data/threshold.csv."""
    import re, time, urllib.parse, urllib.request, gzip, unicodedata
    UA = {"User-Agent": "bulk-rare-commander/1.0 (github.com/mfheimbach/bulk-rare-commander)", "Accept": "application/json"}
    def get(url, h):
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r:
            b = r.read()
            return gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
    q = lambda params: "https://api.scryfall.com/cards/search?" + urllib.parse.urlencode(params)
    pool = json.loads(get(q({"q": "f:commander", "unique": "cards"}), UA))["total_cards"]
    n = round(0.10 * pool)
    near = []
    for page in sorted({(n - 6) // 175 + 1, (n + 6) // 175 + 1}):
        d = json.loads(get(q({"q": "f:commander", "unique": "cards", "order": "edhrec", "page": page}), UA))
        near += [c for c in d["data"] if c.get("edhrec_rank") and abs(c["edhrec_rank"] - n) <= 5]
        time.sleep(0.15)
    rec = re.compile(r'"rec\\?":\{\\?"inclusion\\?":[0-9.eE-]+,\\?"numDecks\\?":(\d+)')
    decks = []
    for c in near:
        sl = unicodedata.normalize("NFKD", c["name"].split(" // ")[0]).encode("ascii", "ignore").decode().lower()
        sl = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['\u2019.]", "", sl)).strip("-")
        try:
            m = rec.search(get(f"https://edhrec.com/cards/{sl}/charts",
                               {"User-Agent": "Mozilla/5.0 (" + UA["User-Agent"] + ")", "Accept-Encoding": "gzip"}).decode("utf-8", "replace"))
            if m:
                decks.append(int(m.group(1)))
        except Exception:
            pass
        time.sleep(0.4)
    if len(decks) < 5:
        raise SystemExit(f"Could not determine the 10% mark ({len(decks)} cards read).")
    thr = round(st.median(decks))
    log = ROOT / "data/threshold.csv"
    prev = [int(r["threshold_decks"]) for r in csv.DictReader(log.open())] if log.exists() else []
    if not 20000 <= thr <= 200000 or (prev and abs(thr / prev[-1] - 1) > 0.25):
        raise SystemExit(f"Implausible 10% mark today: {thr} decks (previous {prev[-1] if prev else '-'}). "
                         "No decisions made; check EDHREC data.")
    new = not log.exists()
    if any(r["date"] == TODAY.isoformat() for r in (csv.DictReader(log.open()) if log.exists() else [])):
        return thr  # already logged today (rerun)
    with log.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "pool_size", "cutoff_rank", "cards_read", "threshold_decks"])
        w.writerow([TODAY.isoformat(), pool, n, len(decks), thr])
    return thr


THRESHOLD = threshold_today()
new_rows, new_bans = [], []
for slug, s in series.items():
    c = cards[slug]
    if slug in decided or dt.date.fromisoformat(c["release"]) < APPLIES_FROM or not s:
        continue
    t = max(s)
    week1 = [s[a][1] for a in s if 2 <= a <= 7]
    week3 = [s[a][1] for a in s if 15 <= a <= 21]
    late = False
    if len(week1) >= 3 and not week3 and t >= DECIDE_DAY + 7:
        # outage swallowed days 15-21: use the first week of data after day 14 instead
        first = min((a for a in s if a >= 15), default=None)
        week3 = [s[a][1] for a in s if first is not None and first <= a <= first + 6]
        late = True
    if len(week1) >= 3 and t >= DECIDE_DAY and week3:
        # decide on the numbers as of day 21 (or the last snapshot before it), even if the run is late
        t = max(a for a in s if a <= DECIDE_DAY) if not late else max(a for a in s if a <= first + 6)
        ratio = st.median(week3) / st.median(week1) if st.median(week1) > 0 else 0
        r7 = rate_7d(s, t)
        if ratio >= RATIO_CUT or r7 is None:
            method, proj = "standard-climbing", s[t][0] * 182 / t
        else:
            method, proj = "standard-flat", s[t][0] + r7 * (182 - t)
        if late:
            method += "-late"
        provisional = False
    elif len(week1) < 3 and t >= DECIDE_DAY:
        r7 = rate_7d(s, t)
        if r7 is None:
            continue  # wait until 7 days of history exist
        rest = max(0, 182 - t)
        grow = rest if not DECAY else DECAY * (1 - math.exp(-rest / DECAY))
        ratio, method, proj, provisional = None, "catch-up", s[t][0] + r7 * grow, True
    else:
        continue
    in_snapshot = c.get("oracle_id") in SNAPSHOT
    if in_snapshot:
        method += " (already banned by snapshot)"
    banned = proj >= THRESHOLD and not in_snapshot
    new_rows.append({"decided": TODAY.isoformat(), "slug": slug, "name": c["name"], "set": c["set"],
                     "release": c["release"], "method": method, "age_days": t, "decks": s[t][0],
                     "ratio": "" if ratio is None else round(ratio, 3), "rate_7d": "" if r7 is None else round(r7, 1),
                     "projected_182d": round(proj), "threshold": THRESHOLD, "banned": int(banned),
                     "provisional": int(provisional)})
    if banned:
        new_bans.append({"slug": slug, "oracle_id": c.get("oracle_id", ""), "name": c["name"], "set": c["set"],
                         "date": TODAY.isoformat(), "method": method, "projected_182d": round(proj),
                         "provisional": provisional})

if new_rows:
    exists = DEC.exists()
    with DEC.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=DEC_FIELDS)
        if not exists:
            w.writeheader()
        w.writerows(sorted(new_rows, key=lambda r: (-r["banned"], -r["projected_182d"])))
missing = [b for b in new_bans if not b["oracle_id"]]
if missing:  # Scryfall marking needs oracle IDs
    import urllib.request
    for i in range(0, len(missing), 75):
        req = urllib.request.Request(
            "https://api.scryfall.com/cards/collection",
            data=json.dumps({"identifiers": [{"name": b["name"]} for b in missing[i:i + 75]]}).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json",
                     "User-Agent": "bulk-rare-commander/1.0 (github.com/mfheimbach/bulk-rare-commander)"})
        found = {c["name"]: c["oracle_id"] for c in json.load(urllib.request.urlopen(req, timeout=60))["data"]}
        for b in missing[i:i + 75]:
            b["oracle_id"] = found.get(b["name"], "")
if new_bans:
    ban["added"] += new_bans
    BAN.write_text(json.dumps(ban, indent=0))
    cl = ROOT / "CHANGELOG.md"
    text = cl.read_text() if cl.exists() else "# Ban list changelog\n\n"
    head = f"## Mid-season additions (season {ban['snapshot']})\n\n"
    lines = "".join(f"- {b['date']}: **{b['name']}** ({b['set']}, {b['method']}{', provisional' if b['provisional'] else ''}; "
                    f"projected {b['projected_182d']:,} decks at 6 months)\n" for b in new_bans)
    if head in text:
        i = text.index(head) + len(head)
        j = text.find("\n## ", i)
        j = len(text) if j == -1 else j
        text = text[:j].rstrip("\n") + "\n" + lines + "\n" + text[j:].lstrip("\n")
    else:
        top, rest = text.split("\n\n", 1) if "\n\n" in text else (text.rstrip("\n"), "")
        text = top + "\n\n" + head + lines + "\n" + rest
    cl.write_text(text)

# ---------- pending list: spoiled and young cards count as banned until their day-21 decision ----------
def pending_list():
    import time, urllib.parse, urllib.request
    banned_now = SNAPSHOT | {a["oracle_id"] for a in ban["added"] if a.get("oracle_id")}
    done = decided | {r["slug"] for r in new_rows}
    out = {}
    for slug, c in cards.items():  # released, tracked, not decided yet, at most 4 weeks old
        rel = dt.date.fromisoformat(c["release"])
        age = (TODAY - rel).days
        if slug in done or c.get("oracle_id") in banned_now or rel < APPLIES_FROM or not 0 <= age < DECIDE_DAY + 7:
            continue
        out[slug] = {"oracle_id": c.get("oracle_id", ""), "slug": slug, "name": c["name"], "set": c["set"],
                     "release": c["release"], "status": "new",
                     "decision": (rel + dt.timedelta(days=DECIDE_DAY)).isoformat()}
    # spoiler season: previewed cards with a future release date
    url = "https://api.scryfall.com/cards/search?" + urllib.parse.urlencode(
        {"q": f"not:reprint date>{TODAY.isoformat()} -is:digital -is:funny", "unique": "cards"})
    hdr = {"User-Agent": "bulk-rare-commander/1.0 (github.com/mfheimbach/bulk-rare-commander)", "Accept": "application/json"}
    while url:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=60) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:  # no upcoming cards
                break
            raise
        for c in d["data"]:
            sl = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['\u2019.]", "", unicodedata.normalize("NFKD", c["name"].split(" // ")[0])
                        .encode("ascii", "ignore").decode().lower())).strip("-")
            if sl in out or c.get("oracle_id") in banned_now:
                continue
            rel = dt.date.fromisoformat(c["released_at"])
            out[sl] = {"oracle_id": c.get("oracle_id", ""), "slug": sl, "name": c["name"], "set": c["set"],
                       "release": c["released_at"], "status": "spoiled",
                       "decision": (rel + dt.timedelta(days=DECIDE_DAY)).isoformat()}
        url = d.get("next_page") if d.get("has_more") else None
        time.sleep(0.15)
    return sorted(out.values(), key=lambda x: (x["release"], x["name"]))


import re, unicodedata, urllib.error
pend_path = ROOT / "data/pending.json"
old_pending = json.loads(pend_path.read_text())["cards"] if pend_path.exists() else []
pending = pending_list()
pend_path.write_text(json.dumps({"updated": TODAY.isoformat(), "cards": pending}, indent=0))
pending_changed = {p["slug"] for p in pending} != {p["slug"] for p in old_pending}
print(f"pending: {len(pending)} cards ({sum(p['status'] == 'spoiled' for p in pending)} spoiled, "
      f"{sum(p['status'] == 'new' for p in pending)} released <4 weeks)")

print(f"{TODAY}: {len(new_rows)} cards decided, {len(new_bans)} added to the ban list"
      + (": " + "; ".join(b["name"] for b in new_bans) if new_bans else ""))
(ROOT / ".ban_changed").write_text("1" if new_bans or pending_changed else "0")
