# Bulk Rare Commander

An anti-meta Commander variant: normal Commander rules, minus the most-played cards.

## Rules

- **Ban list:** the top 10% of Commander-legal cards by Scryfall's EDHREC rank, rebuilt at each rotation.
- **Rotations:** 1 January and 1 July; the current list is from 2026-11-15, the next rotation is **2027-07-01**. Every rotation records which cards came in and went out (`CHANGELOG.md`, `data/rotations/`).
- **New cards** are decided once, 3 weeks after release, and the decision holds until the next rotation:
  - ratio = median inclusion in week 3 ÷ median inclusion in week 1 (EDHREC);
  - ratio ≥ 1.2 (still climbing): projected decks at 6 months = decks at day 21 × 182/21;
  - otherwise: decks at day 21 + current weekly rate continued to 6 months;
  - banned if the projection reaches the deck count at the exact 10% mark on decision day (median of the cards ranked around the cutoff; logged in `data/threshold.csv`).
- Cards released before tracking covered their first week get a provisional catch-up decision (current weekly rate, decaying with a 60-day time constant), re-evaluated in May 2027.
- All decisions, banned or not: `data/decisions.csv`. Parameters: `add_rule` in `data/banlist.json`.

## Userscript

`userscript/bulk-rare-commander.user.js` greys out or hides banned cards on Scryfall, EDHREC (incl. combos), Moxfield and TappedOut. Install with Tampermonkey or Violentmonkey; it updates itself from this repo. Toggle with the floating button or Alt+B (greyed → hidden → shown).

Rebuild after changing `data/banlist.json`:

```
python scripts/build_userscript.py   # version = build date, e.g. 2026.11.15
```

## Tracker

`tracker/fetch_daily.py` runs daily via GitHub Actions. It lists every new Commander-legal card (Scryfall, non-reprint) in `tracker/tracked_cards.csv` and records its EDHREC numbers (`num_decks`, `potential_decks`, `inclusion`) in `tracker/daily.csv` every day for its first 6 months after release (`WINDOW_DAYS`, default 183). Once we know how many weeks a decision needs, the window can be shortened. The first phase (Nov 15 – Dec 12, 2026) tracked only the top 30 cards of six sets. Purpose: decide when and how new cards join the ban list.
