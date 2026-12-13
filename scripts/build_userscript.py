"""Build userscript/bulk-rare-commander.user.js from data/banlist.json.

Usage: python scripts/build_userscript.py [version]
Version defaults to the build date as YYYY.M.D (e.g. 2026.11.15); same-day rebuilds can pass YYYY.M.D.N.
Mid-season additions live in banlist["added"] (list of {oracle_id, slug, name, date, reason})
and are merged into the ban list here.
"""
import json
import pathlib
import re
import sys
import unicodedata
import datetime as dt

def _slug(name):
    t = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"['\u2019.]", "", t)).strip("-")


ROOT = pathlib.Path(__file__).resolve().parent.parent
ban = json.loads((ROOT / "data/banlist.json").read_text())
_d = dt.date.today()
version = sys.argv[1] if len(sys.argv) > 1 else f"{_d.year}.{_d.month}.{_d.day}"

ids = set(ban["oracle_ids"])
slugs = set(ban["slugs"])
for a in ban.get("added", []):
    if a.get("oracle_id"):
        ids.add(a["oracle_id"])
    if a.get("slug"):
        slugs.add(a["slug"])

# pending: spoiled or < 4 weeks old, not decided yet -> banned for now, shown differently
pend_file = ROOT / "data/pending.json"
pend = json.loads(pend_file.read_text())["cards"] if pend_file.exists() else []
pending = {}
for p in pend:
    if p.get("oracle_id") and p["oracle_id"] not in ids:
        pending[p["oracle_id"]] = p["decision"]
    for sl in {p.get("slug"), _slug(p["name"])}:  # front face and full name (Moxfield/TappedOut use the latter)
        if sl and sl not in slugs:
            pending[sl] = p["decision"]

tpl = (ROOT / "userscript/template.user.js").read_text()
js = (tpl.replace("__IDS__", json.dumps(sorted(ids)))
         .replace("__SLUGS__", json.dumps(sorted(slugs)))
         .replace("__PENDING__", json.dumps(pending, sort_keys=True))
         .replace("__DATE__", ban["snapshot"])
         .replace("__CUTOFF__", str(ban["cutoff_rank"]))
         .replace("__N__", str(len(ids)))
         .replace("__VERSION__", version))
out = ROOT / "userscript/bulk-rare-commander.user.js"
out.write_text(js)
print(f"{out.name}: {len(ids)} banned cards, {len(pend)} pending, version {version}")
