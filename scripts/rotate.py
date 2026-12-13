"""Rotation: rebuild the ban list from scratch and record exactly what changed.

New list = top 10% of all Commander-legal cards by Scryfall edhrec_rank (current data).
Compared against the effective old list (snapshot + mid-season additions), it writes:

  data/rotations/<date>.csv      one row per card that changed: in / out, with old and new rank
  data/history/banlist-<old>.json  the old ban list, archived unchanged
  data/banlist.json              the new snapshot (mid-season additions reset)
  CHANGELOG.md                   a readable section for this rotation (prepended)

DRY_RUN=1 writes only data/rotations/<date>-dry-run.csv and prints the summary.
The add_rule threshold is kept; recalibrate it by hand from the new data if needed.
"""
import csv
import datetime as dt
import json
import os
import pathlib
import re
import time
import unicodedata
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
TODAY = dt.date.today().isoformat()
DRY = os.environ.get("DRY_RUN") == "1"
UA = {"User-Agent": "bulk-rare-commander/1.0 (github.com/mfheimbach/bulk-rare-commander)", "Accept": "application/json"}


def slug(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"['’.]", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _plus6(day):
    d = dt.date.fromisoformat(day)
    m = d.month + 6
    return d.replace(year=d.year + (m - 1) // 12, month=(m - 1) % 12 + 1, day=1).isoformat()


def pool():
    url = "https://api.scryfall.com/cards/search?" + urllib.parse.urlencode({"q": "f:commander", "unique": "cards"})
    out = []
    while url:
        for attempt in range(5):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                    d = json.load(r)
                break
            except Exception:
                time.sleep(3 + 5 * attempt)
        else:
            raise SystemExit(f"Scryfall failed at {url}")
        out += [{"oracle_id": c.get("oracle_id"), "name": c["name"], "rank": c.get("edhrec_rank")} for c in d["data"]]
        url = d.get("next_page") if d.get("has_more") else None
        time.sleep(0.12)
    return out


old = json.loads((ROOT / "data/banlist.json").read_text())
if not DRY and TODAY < old.get("next_rotation", TODAY):
    print(f"Next rotation is {old['next_rotation']}; nothing to do.")
    raise SystemExit(0)
old_ids = set(old["oracle_ids"])
added_ids = {a["oracle_id"]: a for a in old.get("added", []) if a.get("oracle_id")}
old_eff = old_ids | set(added_ids)

cards = pool()
by_id = {c["oracle_id"]: c for c in cards if c["oracle_id"]}
ranked = sorted((c for c in cards if c["rank"]), key=lambda c: c["rank"])
target = round(0.10 * len(cards))
new_list = ranked[:target]
new_ids = {c["oracle_id"] for c in new_list}
cutoff = new_list[-1]["rank"]

changes = []
for oid in sorted(new_ids - old_eff, key=lambda i: by_id[i]["rank"]):
    changes.append({"change": "in", "name": by_id[oid]["name"], "oracle_id": oid,
                    "old_status": "legal", "new_rank": by_id[oid]["rank"]})
for oid in sorted(old_eff - new_ids, key=lambda i: (by_id.get(i, {}).get("rank") or 10**9)):
    c = by_id.get(oid, {})
    changes.append({"change": "out", "name": c.get("name") or added_ids.get(oid, {}).get("name", oid), "oracle_id": oid,
                    "old_status": "mid-season add" if oid in added_ids and oid not in old_ids else "snapshot",
                    "new_rank": c.get("rank") or ("not Commander-legal" if not c else "unranked")})
kept_adds = [a for oid, a in added_ids.items() if oid in new_ids]

rot_dir = ROOT / "data/rotations"
rot_dir.mkdir(parents=True, exist_ok=True)
with (rot_dir / f"{TODAY}{'-dry-run' if DRY else ''}.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["change", "name", "oracle_id", "old_status", "new_rank"])
    w.writeheader()
    w.writerows(changes)

ins = [c for c in changes if c["change"] == "in"]
outs = [c for c in changes if c["change"] == "out"]
summary = (f"## Rotation {TODAY}\n\n"
           f"- Pool: {len(cards):,} Commander-legal cards; banned: top 10% = {target:,} (EDHREC rank ≤ {cutoff:,})\n"
           f"- Previous list ({old['snapshot']}): {len(old_ids):,} snapshot cards + {len(added_ids)} mid-season additions\n"
           f"- **{len(ins)} in, {len(outs)} out** ({sum(c['old_status'] == 'mid-season add' for c in outs)} of the outs were mid-season additions; "
           f"{len(kept_adds)} mid-season additions confirmed)\n\n"
           f"Details: `data/rotations/{TODAY}.csv`\n\n"
           "### In\n\n" + "".join(f"- {c['name']} (rank {c['new_rank']})\n" for c in ins) +
           "\n### Out\n\n" + "".join(f"- {c['name']} (now rank {c['new_rank']}{', was mid-season add' if c['old_status'] == 'mid-season add' else ''})\n" for c in outs) + "\n")
print(summary if DRY else summary.split("### In")[0])

if not DRY:
    hist = ROOT / "data/history"
    hist.mkdir(parents=True, exist_ok=True)
    (hist / f"banlist-{old['snapshot']}.json").write_text(json.dumps(old, indent=0))
    slugs = set()
    for c in new_list:
        slugs.add(slug(c["name"]))
        if " // " in c["name"]:
            slugs.add(slug(c["name"].split(" // ")[0]))
    new = dict(old, snapshot=TODAY, cutoff_rank=cutoff, pool_size=len(cards),
               oracle_ids=sorted(new_ids), slugs=sorted(slugs), added=[],
               next_rotation=_plus6(TODAY))
    (ROOT / "data/banlist.json").write_text(json.dumps(new, indent=0))
    cl = ROOT / "CHANGELOG.md"
    body = cl.read_text().split("\n", 2)[2] if cl.exists() else ""
    cl.write_text("# Ban list changelog\n\n" + summary + body)
