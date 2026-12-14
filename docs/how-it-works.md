# How it works

The technical side of Bulk Rare Commander: where the ban list comes from, how new cards are decided, and what runs automatically. For the format itself, see the [README](../README.md).

## Rules in detail

- **Ban list:** the top 10% of Commander-legal cards by Scryfall's EDHREC rank, rebuilt at each rotation.
- **Rotations:** 1 January and 1 July; the current list is from 2026-11-15, the next rotation is **2027-07-01**. Every rotation records which cards came in and went out (`CHANGELOG.md`, `data/rotations/`).
- **New cards** are decided once, 3 weeks after release, and the decision holds until the next rotation:
  - ratio = median inclusion in week 3 ÷ median inclusion in week 1 (EDHREC);
  - ratio ≥ 1.2 (still climbing): projected decks at 6 months = decks at day 21 × 182/21;
  - otherwise: decks at day 21 + current weekly rate continued to 6 months;
  - banned if the projection reaches the deck count at the exact 10% mark on decision day (median of the cards ranked around the cutoff; logged in `data/threshold.csv`).
- **Pending:** from spoiler season until its day-21 decision, every new card counts as banned. The userscript shows these in amber with a `PENDING · <decision date>` badge (hidden in hide mode like any ban); the list is `data/pending.json`, refreshed daily.
- Cards released before tracking covered their first week get a provisional catch-up decision (current weekly rate, decaying with a 60-day time constant), re-evaluated in May 2027.
- All decisions, banned or not: `data/decisions.csv`. Parameters: `add_rule` in `data/banlist.json`.


## Userscript (development)

`userscript/bulk-rare-commander.user.js` greys out or hides banned cards on Scryfall, EDHREC (incl. combos), Moxfield and TappedOut. Install with Tampermonkey or Violentmonkey; it updates itself from this repo. Toggle with the floating button or Alt+B (greyed → hidden → shown).

Rebuild after changing `data/banlist.json`:

```
python scripts/build_userscript.py   # version = build date, e.g. 2026.11.15
```

## Tracker

`tracker/fetch_daily.py` runs daily via GitHub Actions. It lists every new Commander-legal card (Scryfall, non-reprint) in `tracker/tracked_cards.csv` and records its EDHREC numbers (`num_decks`, `potential_decks`, `inclusion`) in `tracker/daily.csv` every day for its first 6 months after release (`WINDOW_DAYS`, default 183). Once we know how many weeks a decision needs, the window can be shortened. The first phase (Nov 15 – Dec 12, 2026) tracked only the top 30 cards of six sets. Purpose: decide when and how new cards join the ban list.

## Monitoring

- Each daily run retries failed cards once after a short pause, checks the numbers for plausibility (no shrinking deck counts, sane 10% mark) and writes `tracker/health.json`.
- Partial data from a failed run is still committed. Decisions are skipped that day and happen on the next good run, still based on day-21 data. If days 15–21 are lost entirely, a card is decided from its first week of data after day 14 (marked `-late`).
- **Four attempts a day** (01:23, 07:23, 13:23, 19:23 UTC): GitHub often delays scheduled runs by many hours, so the tracker is scheduled four times; each attempt only fetches cards still missing for today. A run that finds whole days missing since the last good day raises an alert.
- **Watchdog:** if there is no successful run by 10:41 or 13:41 UTC, the tracker is restarted; at 16:41 UTC it opens an issue.
- **Alerts** are GitHub issues labelled `pipeline-alert` that mention @mfheimbach; they close themselves on the next successful run. Triggers: too many EDHREC errors, most pages missing (URL change), Scryfall discovery failing, EDHREC numbers unchanged for 2 days, an implausible 10% mark, a failed rotation.

## Commander ban-list changes

- Every run compares Scryfall's `banned:commander` list with the stored one (`data/commander_banned.json`).
- **Unbanned cards** are treated like new releases: tracked from the day of the change, pending (banned) until their decision. EDHREC shows no data for banned cards, so day 0 is the first day EDHREC reports the card, and its inclusion is measured over the decks built since then (EDHREC otherwise counts the card's whole historical pool of potential decks). The usual day-21 rule then applies.
- **Newly banned cards** need no action: they leave the Commander-legal pool automatically.
- Either change opens a `legality-change` issue.
- 2026-12-14: Griselbrand and Sylvan Primordial were unbanned and added by hand (Scryfall's API still listed them as banned that day).

