<p align="center"><img src="assets/logo.jpg" alt="Bulk Rare Commander: Don Quixote and Sancho Panza riding toward the sun" width="320"></p>

# Bulk Rare Commander

**Commander without the staples.**

Bulk Rare Commander is regular Commander with one extra rule: the most-played 10% of all cards are banned. No Sol Ring, no Command Tower, no Arcane Signet, no Cultivate, and none of the other cards that show up in every deck. What's left is about 29,000 cards, and the long tail of Magic gets a second chance.

It isn't a budget format. A card isn't banned for being expensive. It's banned because everyone already plays it. Cheap staples go, pricey oddballs stay.

## The rules

1. **It's Commander.** 100 cards, singleton, a legendary commander, color identity, 40 life, 21 commander damage. Everything follows the official Commander rules and ban list.
2. **The top 10% are banned.** A card is banned if it's among the 10% most-played Commander cards, measured by EDHREC rank (as Scryfall shows it). In December 2026 that removes a little over 3,000 cards from the pool. This number is naturally increasing, as new cards get released.
3. **The list is frozen for a season.** It's rebuilt twice a year, on 1 January and 1 July. In between, an old card that gets popular stays legal until the next rotation. The current list is from 2026-11-15, and the next rotation is on **2027-07-01**.
4. **New cards are judged early** (see below).

That's all. There are no brackets, no Game Changer list and no hand-picked bans. For now, the ban list is the number and nothing else.

## New cards

New sets bring new staples, and we don't want to wait half a year for them to show up in the rankings.

- **Pending:** from the moment a card is previewed until 3 weeks after its release, it counts as banned. You'll see it marked as *pending*.
- **Decision at 3 weeks:** we look at how often the card was played in its first three weeks on EDHREC, and whether it's still catching on. From that, we estimate how many decks it will be in six months after release. If that puts it among the top 10%, it's banned until the next rotation. If not, it's legal.
- **Final for the season:** a decision isn't revisited until the next rotation, so once a card is legal, you can build with it.

Cards that came out before we started tracking got a provisional decision, which we'll review in May 2027.

Every change is listed in the [changelog](CHANGELOG.md): which cards came in and went out at each rotation, and every new card that was added in between.

## Why?

Commander decks tend to converge. The same ramp, the same rocks, the same lands, the same answers, no matter the commander. Cutting the most-played cards forces every deck to find its own solutions. Old, forgotten cards come back, weird commanders become workable, and games stop feeling like they've been played before.

It also means a lot of decks can be built from the bulk box. Hence the name.

## Building a deck

Our userscript marks banned cards directly on **Scryfall, EDHREC, Moxfield and TappedOut**. Banned cards are greyed out, pending cards are shown in amber, and EDHREC combos that need a banned card are marked as a whole. One button (or Alt+B) switches between *greyed*, *hidden* and *shown*. On Moxfield it also counts the banned cards in your deck.

1. Install [Tampermonkey](https://www.tampermonkey.net/) or [Violentmonkey](https://violentmonkey.github.io/) in your browser. On Android, Firefox works too.
2. Open [the userscript](https://raw.githubusercontent.com/mfheimbach/bulk-rare-commander/main/userscript/bulk-rare-commander.user.js) and click Install.

It updates itself whenever the ban list changes.

Without the script: the ban list is in `data/banlist.json`, the pending cards are in `data/pending.json`, and on Scryfall a search sorted by EDHREC rank (`f:commander order:edhrec`) shows roughly the banned cards first.

## FAQ

**Is this a budget format?** No. Price plays no role. Plenty of banned cards cost cents, and some legal cards are expensive.

**Why EDHREC rank?** It's the closest thing to a public, neutral measure of what Commander players actually play, and it's available for every card.

**Why ban by popularity and not by power?** Popular cards are popular because they're good in nearly every deck. Banning them removes the default choices without anyone having to argue about which cards are "too strong".

**Will there be extra bans?** Not yet. If a combo or a card turns out to ruin games, we might add a short manual list, but we'd rather see how far the simple rule goes.

**Can I play Game Changers?** If they aren't in the top 10%, yes. Brackets and the Game Changer list don't apply here.

**Can I proxy?** That's up to your table. The format is meant to be proxied, so little played old cards get a chance as well.

## Who we are

A small team that plays a lot of Commander and got tired of sleeving the same 99 cards into every deck. The format is a work in progress; the details of how the list is made are in [How it works](docs/how-it-works.md), along with the data behind it.
