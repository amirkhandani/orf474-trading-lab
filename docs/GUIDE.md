# Trading Lab

Welcome to the ORF 474 project! You'll write a trading bot for a simulated market in a card-based asset. You start from a structural model (a mean–variance market maker built on exact card counting) and calibrate it. Then you build a policy that *learns* from playing the market, and you measure what learning added.

This guide covers the game, the market rules, the other traders, how to write a bot, the tools, how to approach each part, and the assignment. An API reference is at the end. It works offline. The interactive replay further down is a real recorded game.

## The project at a glance

| | Part One: structural policy | Part Two: learned policy |
|---|---|---|
| **Weeks** | 0–5 | 5–12, with a checkpoint in week 8 |
| **You build** | A calibrated mean–variance (MV) market maker | A policy with a component learned from simulated interaction |
| **You hand in** | A frozen `bot.py`, your calibration table and seeds, and a report of at most 5 pages | A frozen `bot.py` with its weight files, the training code and command, and a report of at most 8 pages |

**The big idea:** a structural model wins where it is correctly specified. Learning pays where the model leaves something out. And this market is built so that the MV model *does* leave something out: an informed trader whose knowledge leaks into prices and order flow. In Part Two, your job is to find it, learn it and show what it's worth.

**Two markets: learn on one, calibrate on the other.**
- The **practice market** is a glass box, for understanding how things work. Its settings are printed in this guide. Its replays show every trader's quotes, inventory, P&L (profit and loss) and packets, and you can change any setting with `--set` to run "what if" experiments.
- The **evaluation market** is a black box, for calibration and grading. Same traders, same rules, but different parameter values, and those values are hidden. You can run your bot on it as often as you like. **Calibrate and train on it directly.** Its replays show only what your own bot saw.
- Grading runs the evaluation market on fresh seeds that you can't reproduce. So what counts is how well your bot does on that market in general, not on the particular games you tuned on.

| | Practice | Evaluation |
|---|---|---|
| Run your bot on it | yes | yes |
| Read the other traders' settings | yes | no |
| Replay shows every trader | yes | your bot only |
| Change settings with `--set` | yes | no |
| Used for grading | no | yes, on fresh seeds |

**Grading in brief** (details in the last section):
- Your bot plays alone against the evaluation market's bots on many fresh seeds.
- **Score = mean P&L − γ × variance of P&L**, with γ = 0.01.
- The score is only part of your grade. Most of it is your method, experiments, reports and code.

## The game

**The asset:**
- The deck is a shuffled standard deck of 52 cards.
- The asset pays the sum of the cards at positions **12, 22, 32, 42 and 52**: the *target* cards.
- Card values: ace = 1, number cards at face value, jack, queen and king = 10.
- So the payoff is between 5 and 50. Before any card is seen, it averages about **$32.7**, with a standard deviation (SD) of about **$6.8**.

**Rounds:**
- In round *t*, card *t* is turned face up for everyone.
- There are **51 trading rounds**. After round 51, card 52 is revealed and the asset pays out.

**Private information:**
- In any round where you have no live packet, there's a **5%** chance you privately see the **next 4 cards**, with their positions. That's your *packet*.
- The only other trader who ever gets packets is the **informed trader**. It gets them more often than you, and they're longer: 4 to 10 cards.

**Accounts:**
- Everyone starts with zero cash and zero inventory (the number of units you hold). Short positions (negative inventory) and negative cash are allowed.
- **Final P&L = cash + inventory × payoff.**

**Limits:**
- Inventory must stay within **±100 units**.
- Each order is at most **20 units** per side.
- Prices are in **whole cents**. Bids are rounded down and asks up.
- Orders that would break a limit are cut down, and your bot is told why.

**How uncertain the payoff is:** each revealed card changes the odds for the target cards still hidden, and the uncertainty drops in steps as target cards come up. Typical SD of the payoff given the public cards:

| Rounds | 1–11 | 12–21 | 22–31 | 32–41 | 42–48 | 49–50 | 51 |
|---|---|---|---|---|---|---|---|
| SD | $6.7 | $6.0 | $5.1 | $4.1 | $2.9 | $2.0 | $0 |

## How the market clears

**What a trader can send.** Each round, every trader sends one of three things:
- nothing;
- **limit orders**, also called **quotes**: at most one **bid** (an offer to buy at up to a given price) and one **ask** (an offer to sell at no less than a given price), with the bid below the ask;
- one **market order**: "buy (or sell) this many units now, at whatever price is available", optionally with a worst acceptable price, its *bound*.

**How a round clears.** All orders are collected first, then the round clears in two phases:
1. **Phase 1:** the limit orders trade with each other in a single auction.
2. **Phase 2:** the market orders trade against the limit orders left over from phase 1 (the *book*).

Anything not filled by the end of the round is cancelled. Nothing carries over to the next round.

### Phase 1: a call auction for the limit orders

Think of the bids as a demand curve and the asks as a supply curve, just like in an economics textbook:
- **demand** at price *p*, D(*p*), is the number of units bid at *p* or higher;
- **supply** at price *p*, S(*p*), is the number of units offered at *p* or lower.

At price *p* the market can trade min(D(*p*), S(*p*)) units. The auction picks the price that trades the **most units**. If a whole range of prices ties, it uses **the middle of that range**. Everyone who trades in phase 1 trades at that one price.

**Who gets filled:**
- Better prices go first: the highest bids and the lowest asks.
- If only part of a price level can be filled, the orders at that level share in proportion to their size.
- No one trades at a worse price than their own limit. A bid pays its limit or less, and an ask receives its limit or more.

**Worked example.** These eight limit orders arrive in one round:

| Bids (buy) | Asks (sell) |
|---|---|
| 10 at $33.00 | 8 at $30.50 |
| 5 at $32.50 | 5 at $32.00 |
| 5 at $31.00 | 5 at $33.50 |
| 8 at $29.50 | 10 at $34.00 |

Demand and supply at every quoted price:

| Price *p* | Demand D(*p*) | Supply S(*p*) | Units that can trade |
|---|---|---|---|
| $29.50 | 28 | 0 | 0 |
| $30.50 | 20 | 8 | 8 |
| $31.00 | 20 | 8 | 8 |
| **$32.00** | 15 | 13 | **13** |
| **$32.50** | 15 | 13 | **13** |
| $33.00 | 10 | 13 | 10 |
| $33.50 | 0 | 18 | 0 |
| $34.00 | 0 | 28 | 0 |

Here are the same orders as curves: demand steps down and supply steps up. They overlap at 13 units, between $32.00 and $32.50.

<!-- auction -->

**The result:**
- The most that can trade is **13 units**, at any price from $32.00 to $32.50. Everyone trades at the middle, **$32.25**.
- Bids: the $33.00 bid buys all 10, and the $32.50 bid buys 3 of its 5.
- Asks: the $30.50 ask sells all 8, and the $32.00 ask sells all 5.

**The book after phase 1** (what market orders will face in phase 2):

| Bids left | Asks left |
|---|---|
| 2 at $32.50 | 5 at $33.50 |
| 5 at $31.00 | 10 at $34.00 |
| 8 at $29.50 | |

**Three things worth knowing:**
1. **An aggressive limit order moves its own price.** With one bid of $40 and one ask of $32, the trade is at the middle, $36. If you want to buy right now at the best available price, send a market order instead.
2. **The book can be left with a bid above the trade price.** Here, 2 units bid at $32.50 remain after a trade at $32.25. The book still isn't crossed: the best ask left is $33.50.
3. **Your own bid and ask never trade with each other,** because your bid must be below your ask.

### Phase 2: market orders trade against the book

- **Market buys take the cheapest asks first, and each fill is at that ask's own price.** Market sells take the highest bids first.
- **When there isn't enough at a price, the market orders share it** in proportion to their size. When several quotes sit at the same price and there isn't enough demand for all of them, the quotes share in proportion to *their* size.
- **A market order stops at its bound,** if it has one. Whatever is unfilled is cancelled.
- **Market buys and market sells never trade with each other.** They only trade with the quotes on the book.

**Example, continuing from the book above:**
- A market buy of 8 takes 5 at $33.50 and 3 at $34.00, and pays $33.69 on average.
- A market sell of 4 takes 2 at $32.50 and 2 at $31.00.
- A market buy of 8 with a bound of $33.75 takes only the 5 at $33.50. The other 3 are cancelled.

**A price cap for the simple traders.** The market orders of the noise, momentum and reversal traders carry an automatic bound. They buy no higher than **public card value + X**, and sell no lower than **public card value − X**. *Public card value* is the payoff's mean given the revealed cards. X shrinks as the game goes on:

| Rounds | 1–21 | 22–41 | 42–48 | 49–51 |
|---|---|---|---|---|
| X in the practice market | $2.00 | $1.50 | $1.00 | $0.50 |

Your own market orders have no cap; you choose your own bound.

### What is published after each round

Your bot sees these fields, for every past round, in `obs.market`:

| Field | Meaning |
|---|---|
| `price` | Volume-weighted average price of all trades in the round (`None` if no trade) |
| `volume` | Units traded in both phases |
| `buy_initiated` | Units bought by market orders in phase 2 |
| `sell_initiated` | Units sold by market orders in phase 2 |
| `crossed` | Units traded in phase 1: volume − buy_initiated − sell_initiated |
| `best_bid`, `best_ask` | The best bid and ask of **other traders** resting after phase 1, i.e. what market orders faced. Your own quotes are left out. `None` if that side is empty. |

**Not published:** sizes on the book, who traded, anyone's individual orders, and the phase-1 price on its own.

Your bot also sees:
- its own fills, cash and inventory;
- all revealed cards and its own private packet;
- the rules, and the number of traders of each type.

## The other traders

There are five other traders, one of each type. Their rules are public. **Their parameters are fixed for every game** and differ between the practice and evaluation markets.

Two of them **quote**: they post a bid and an ask every round. The other three only send **market orders**.

**The two quoters use the same rule.** Each one quotes around a value and leans against its inventory:
- **half-spread** h = max($0.25, k × σ), where σ is the public payoff SD;
- **centre** = value − h × inventory / lean;
- **bid** = centre − h and **ask** = centre + h, each for *q* units.

So a quoter that is long (holding positive inventory) lowers both quotes, which makes it keener to sell and less keen to buy. The *lean* is how much inventory it takes to move the quotes by one half-spread.

| Trader | What it does each round |
|---|---|
| **Market maker** | Quotes with the rule above around **public card value** μ. It has no private information. |
| **Informed** | Quotes with the same rule around **its own value**: the payoff's mean given the public cards *and* its packet. Without a packet, its value is public card value. It has a small lean, so it doesn't want to hold much inventory. |
| **Noise** | With probability *a*, sends a market order of 1 to *m* units, buy or sell at random. |
| **Momentum** | With probability *a*, sends a market order of sensitivity × (rises − falls) of **the published price** over the last *L* rounds. Only the direction of each change counts, not its size. A round with no trade repeats the last price. At most 20 units, like every order. *L* is odd, so rises and falls never tie. |
| **Reversal** | The same, with the sign flipped: it sells after rises and buys after falls. |

**How the informed trader trades.** When a packet moves its value far from public value, its quotes move with it. Say its value jumps $3 above public value. Now its bid is *above* the market maker's ask, so the two cross in the phase-1 auction and the informed trader buys. As its inventory builds, its lean pulls its quotes back down until it stops crossing. When the packet runs out, its value falls back to public value, and its lean makes it a keen seller, so it unloads the position bit by bit.

**How they fit together:**
- **The market maker and the informed trader supply liquidity** (they post quotes that others can trade against), **and so can your bot.** Everyone else only sends market orders, which trade against those quotes.
- **The informed trader is why quoting is risky.** If your quote is the one it trades against, it usually knows the value is about to move against you. Economists call this *adverse selection*: the people most eager to trade with you are the ones who know more than you.
- **Noise, momentum and reversal orders are what pay for liquidity.** They trade within public value ± X (the cap above).
- **The informed trader leaves footprints.** Its trades move the published price and show up as phase-1 volume, and its quotes can become the best bid or ask. A careful bot can read some of that.

**Practice market parameters** (published; the evaluation market uses different values):

| Trader | Practice-market settings |
|---|---|
| Market maker | k = 0.2, *q* = 20 units a side, lean 60 |
| Informed | k = 0.2, *q* = 10 units a side, lean 10; a packet with probability 20% per round when it has none, showing the next 4–10 cards (random length) |
| Noise | *a* = 0.9, size 1–6 |
| Momentum | *L* = 11, sensitivity 2, *a* = 0.8 |
| Reversal | *L* = 3, sensitivity 3, *a* = 0.8 |

## One game, round by round

Below is one real game in the practice market, played by the starting MV bot with its default settings. It opens on **round 10**. Here's the story:
- **Round 10.** The informed trader gets a packet showing cards 11–17. Card 12, a target, is a queen, so its value is $35.37 while public card value is only $30.71. Its bid of $33.74 is above the market maker's ask of $32.01, so they cross in the auction: the informed trader buys 10 units at $32.88, the middle of that range.
- **Round 11.** The price is still well below its value, so it buys 10 more in the auction at $32.29. This time the seller is the starting bot, whose ask was $32.21.
- **Round 12.** The queen is revealed, and public value jumps to $34.40. The starting bot sold 10 units about $2 too cheap. That's adverse selection in action.
- **Also in round 12.** Now holding 22 units (it already had 2 before the packet), the informed trader leans hard: its ask drops to $33.90, below its own value, and it sells 10 units back to the starting bot at $34.12. It's taking profit.

How to read the page:
- **The deck:** at the top, the cards revealed so far. Target cards are outlined, and the current round's card is highlighted. Tap a card to jump to its round.
- **The charts:** three panels stacked on one round axis. Top: prices, with volume underneath (split into units crossed in phase 1, buy-initiated and sell-initiated). Middle: every trader's marked P&L. Bottom: every trader's inventory. Dashed lines mark the target cards. Shading marks rounds when the informed trader knows a target card (blue) and when your bot holds a packet (orange). Hover over a line to see that trader's P&L, inventory and any packet. Click a chart to jump to a round, and click a trader's name to hide or show it.
- **Below the charts:** what happened in the chosen round, in four steps. Use the slider or the arrow keys to move between rounds.

<!-- replay -->

You can make the same page for any bot and seed:

```sh
python -m trading_simulator replay bots/mean_variance.py --seed 11 --output replay.html
```

On the evaluation market, the replay shows only what your own bot could see.

## How the starting bot does

The starting MV bot quotes around a *reservation price*, the value it would be happy to trade at, which leans against its inventory: **reservation = mean − λ × variance × inventory**. Here λ is its risk aversion. Its bid and ask sit a fixed half-spread on either side. These are its results over many practice-market games, with its default settings (λ = 0.005, half-spread $1.00, 10 units).

<!-- results -->

These defaults are untuned. Calibrating them is Part One.

## Your bot

A bot is one Python file. Here's the whole starting bot, `bots/mean_variance.py`:

<!-- template -->

**The parts of a bot file:**
- **`make_strategy(rng)`** is the entry point. The simulator calls it **once at the start of every game** and uses the object it returns for that game only. Since each game gets a fresh object, nothing leaks from one game into the next, and the simulator can run games in parallel on several cores.
- **`rng`** is a random-number generator (Python's `random.Random`) seeded from the game's seed. If your bot makes random choices, draw them from `rng`, not from `random` or NumPy's global generator. That way the same seed always gives the same game, so experiments repeat exactly. The MV bot doesn't need it.
- **The strategy class** inherits from `Strategy`. The base class supplies do-nothing versions of all four hooks, so **`submit_orders` is the only method you must write.**
- **`PARAMS`** is an optional dictionary of settings. The `--params file.json` option on the command line, or `BotFile(path, params)` in Python, overrides some of its keys before each game, so you can tune a bot without editing it.

**The four hooks,** in the order the simulator calls them:

| Hook | When | Receives | Returns | Typical use |
|---|---|---|---|---|
| `on_game_start(obs)` | Once, before round 1 | An `Observation` (round 0, no cards yet) | nothing | Reset counters and running averages; load a model |
| `submit_orders(obs)` | Every round, 1 to 51 | An `Observation`: cards, packet, account, published history | a list of orders | Value the asset, manage inventory, decide what to send |
| `on_execution(report)` | Every round, right after clearing | An `ExecutionReport`: your accepted orders, fills, messages, new cash and inventory, this round's published data | nothing | Record fills, spot rejected orders, update an estimate for next round |
| `on_game_end(result)` | Once, after the payoff | A `GameEnd`: payoff, P&L, final cash and inventory | nothing | Diagnostics; log what happened |

A **simple bot** only overrides `submit_orders` and works everything out from the observation each round, as the MV bot does. A **stateful bot** also uses the other hooks to carry memory between rounds: for example, a running estimate of how often its quotes get picked off, updated in `on_execution` and used in the next `submit_orders`. Anything your bot learns *during* a game must live in the strategy object.

**What `submit_orders` may return:**
- `[]` to do nothing;
- `[Order('buy', price, size), Order('sell', price, size)]`: one or two quotes (at most one per side), bid below ask;
- `[MarketOrder('buy', size)]` or `[MarketOrder('sell', size, bound=31.50)]`: one market order on its own, optionally with a worst acceptable price.

The helper `quotes(center, half_spread, size)` builds the usual bid and ask pair.

**What the simulator does to your orders before they trade:**
- quantities are cut to 20 per order and to whatever keeps your inventory within ±100;
- bids are rounded down to the cent and asks up;
- orders with a price outside −$10 to $100, a non-positive size, or the wrong shape are rejected.

Each change comes back as a sentence in `report.messages`, and `report.orders` shows what was actually accepted. Every object and field is listed in the [API reference](#api-reference) at the end.

## Inside one round

Here is what passes between the simulator and the starting bot in **round 11 of the replayed game above**, when the bot sells 10 units to the informed trader. Every number below comes from the simulator and is recomputed each time this guide is built.

<!-- trace -->

**Reading it:**
1. **Before deciding,** the bot knows the cards so far, its own account, and the *published* data of every finished round. Here `obs.market[-1]` is round 10: the price was $32.37, and 15 units traded. The bot can't see the informed trader's packet, only its footprints in these numbers.
2. **The decision.** The MV bot is short 1 unit, so its reservation price sits slightly *above* card value. It quotes a dollar on either side.
3. **After clearing,** the report shows the accepted orders (after rounding) and two fills. First, the ask sold 10 units at $32.29 in the phase-1 auction, to the informed trader, who bid higher. Then a market sell from one of the simple traders hit the bid for 6 units at $30.20 in phase 2. Net, the bot sold 4 units. `report.market` is round 11's published data, the same record every trader gets.
4. **The next round** starts with that record as `obs.market[-1]`. The queen at card 12 is now revealed, and card value jumps to $34.40. The 10 units sold at $32.29 went about $2 too cheap.

Each of these three moments has different information:

| | Your account and fills | Published market data | Cards |
|---|---|---|---|
| In `submit_orders` (round *t*) | up to the end of round *t*−1 | rounds 1 to *t*−1 | cards 1 to *t*, plus your packet |
| In `on_execution` (round *t*) | including round *t*'s fills | round *t* (`report.market`) | unchanged |
| In `submit_orders` (round *t*+1) | the same as `on_execution` | rounds 1 to *t* | card *t*+1 is new |

## Tools

**Install once** (Python 3.11 or newer), inside the `trading_lab` folder:

```sh
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -e '.[test]'                 # the simulator and its tests
python -m pip install -e '.[notebooks]'            # optional: NumPy, pandas, matplotlib and Jupyter, for the notebooks
```

### `run`: score bots on many games

`run` plays each bot alone against the market's traders, on consecutive seeds, and prints its score with standard errors. It uses all your CPU cores; 1,000 games take a few seconds.

```sh
python -m trading_simulator run bots/mean_variance.py                     # 1,000 practice games
python -m trading_simulator run my_bot.py --market evaluation --games 5000
python -m trading_simulator run my_bot.py --params tuned.json             # override PARAMS from a JSON file
```

**Comparing bots.** With several bot files, every bot plays **the same games**: same decks, same packets, same traders showing up. Here are the starting bot and the example bot from the Part Two notebook, on 2,000 practice games:

```sh
python -m trading_simulator run bots/mean_variance.py notebooks/volume_bot.py --games 2000 --seed 5000
```

```text
practice market · 2000 games from seed 5000 · score = mean − 0.01 × variance

bot                              score    ± se  mean P&L    ± se       SD
mean_variance                    57.02    1.01     77.11    1.00    44.82
volume_bot                       52.79    1.24     78.40    1.13    50.60

Paired score differences vs mean_variance (same seeds):
  volume_bot                     -4.23 ± 1.05  (z = -4.0)

Background bots, mean P&L per game by type (mean_variance run):
  noise             -96.74
  momentum          -94.17
  reversal         -103.69
  market_maker       44.48
  informed          173.01
```

**How to read it:**
- **score, mean P&L and SD** are per game. Each **± se** is a standard error, roughly SD / √games.
- **The paired difference** is each bot's score minus the first bot's, game by game. Both bots faced exactly the same cards and traders, so most of the luck cancels. The standard error of the *difference* (1.05) is far smaller than two independent runs would give (about √(1.01² + 1.24²) ≈ 1.6). Here volume_bot is worse by 4.2 ± 1.1: four standard errors, so not luck.
- **z** is the difference divided by its standard error. Roughly, |z| above 2 is a real difference; below 2, run more games before you believe it.
- **Background bots** shows where the money went. It's printed for the practice market only.

**Options:**

| Option | What it does |
|---|---|
| `--market` | `practice` (the default), `evaluation`, or a market JSON file of your own |
| `--games N`, `--seed S` | Play seeds S, S+1, …, S+N−1. Use different seed blocks for tuning and for final checks |
| `--params file.json` | Override `PARAMS` keys; applies to every bot in the command |
| `--set FIELD=VALUE …` | Change the **practice** market, e.g. `--set bots.4.signal_probability=0.4 cap.multiplier=2`. Bots are numbered in the order of the settings table above (0 = noise … 4 = informed). Refused on the evaluation market |
| `--csv out.csv` | Save one row per game and bot: seed, P&L, final inventory, payoff, and the other traders' P&L (practice only) |
| `--workers N` | Number of processes (default: all cores) |

### `replay`: look at one game

```sh
python -m trading_simulator replay my_bot.py --seed 12 --output replay.html
```

This writes a page like the replay above: prices and volume, every trader's P&L and inventory, and each round's orders, clearing and fills. Use it when a bot does something you don't understand: find a bad game in your `--csv` output, replay that seed, and step to the rounds where the loss happened. On the evaluation market the replay shows only what your bot could see.

### `data`: one row per decision

```sh
python -m trading_simulator data my_bot.py --games 500 --output decisions.csv
```

This plays your bot and writes a CSV with one row per round (51 per game). Each row holds what the bot saw when it decided, what it sent, what happened, and how the game ended:

| Columns | Known when the bot decides? |
|---|---|
| `seed`, `round`, `card` | yes |
| `mean`, `variance` (from `obs.valuation()`), `public_mean`, `public_variance` | yes |
| `inventory`, `cash`, `private_packet` (number of live packet cards) | yes |
| `last_price`, `last_volume`, `last_buy_initiated`, `last_sell_initiated`, `last_best_bid`, `last_best_ask` (the previous round; empty in round 1) | yes |
| `orders` (the orders sent, as JSON) | the decision |
| `filled`, `fill_cash` (net units and cash from this round's fills) | no: after the round |
| `payoff`, `final_pnl` | no: at the end of the game |

Model features may use only the "yes" columns; the others are possible targets. To build longer histories, such as the volume over the last five rounds, group rows by `seed`. The Part Two notebook shows how.

### From Python

The same tools, for loops and notebooks:

```python
from trading_simulator import BotFile, TradingEnv, compare, load_market, run_games, score

rows = run_games('bots/mean_variance.py', 'practice', range(1000), workers=8)
rows[0]        # {'seed': 0, 'pnl': 41.18, 'inventory': -1, 'payoff': 40, 'noise_pnl': -24.45, ...}

a = score([r['pnl'] for r in rows])                     # dict: games, mean, sd, mean_se, score, score_se, gamma
tighter = BotFile('bots/mean_variance.py', {'half_spread': 0.8})    # the same bot with a PARAMS override
b = [r['pnl'] for r in run_games(tighter, 'practice', range(1000), workers=8)]
compare(b, [r['pnl'] for r in rows])                    # dict: difference, se, z (paired: same seeds!)

market = load_market('practice', {'bots.4.signal_probability': 0.4})   # a "what if" market
run_games(tighter, market, range(1000), workers=8)
```

| Function | What it does |
|---|---|
| `run_games(bot, market, seeds, workers=1)` | Plays the bot on each seed; returns one dict per game, in seed order. `bot` is a file path, a `BotFile`, or a `make_strategy` function |
| `score(pnls, gamma=0.01)` | Mean, SD and score of a list of P&Ls, with standard errors |
| `compare(pnls_a, pnls_b)` | Score of A minus score of B, with a paired standard error. The two lists must come from the same seeds, in the same order |
| `BotFile(path, params)` | A bot file with some `PARAMS` overridden |
| `load_market(name, overrides)` | A market object, `'practice'` or `'evaluation'`; overrides work like `--set` (practice only) |
| `TradingEnv(market)` | Plays one game a round at a time, for reinforcement learning (below) |

**In a script** (not a notebook), put code that uses `workers` under `if __name__ == '__main__':`. The worker processes re-import your script, and without that line they would start running it again.

**`TradingEnv`** lets you run the round-by-round loop that `run_games` normally runs for you:

```python
env = TradingEnv('practice')
obs = env.reset(seed=7)                     # the same game as seed 7 in run_games
while obs is not None:
    obs, reward, done, info = env.step(my_orders(obs))   # info['report'] is the ExecutionReport
```

The reward each round is the change in *marked value*, cash + inventory × public card value. A game's rewards add up exactly to its P&L.

**Two notebooks** in the `notebooks` folder put all of this together: `part1_calibration.ipynb` (a calibration experiment) and `part2_learning.ipynb` (from data to a learned bot). They are separate files, not part of this page. Open them with `jupyter lab` from the `trading_lab` folder after installing the `notebooks` extra. Each runs in about a minute and comes with its results already shown, so you can also just read them.

## Part One: calibrating the MV bot

The MV bot has three knobs:
- the **risk aversion** λ: how hard the reservation price leans against inventory;
- the **half-spread**: how far the quotes sit from the reservation price;
- the **size** of each quote.

Your job is to find good values for the evaluation market, and to understand *why* they're good. Calibrating is an experiment, and the way you run it matters as much as the answer.

**A workflow that works** (notebook 1, `notebooks/part1_calibration.ipynb`, runs a miniature version of it on the practice market):
1. **Get a feel for it on the practice market.** Watch a few replays. Change one knob at a time and see what happens to the mean, the SD and the score. Use `--set` to see how things move when, say, the informed trader gets packets more often.
2. **Plan your seeds before you start.** Use one block to search (say 0–1,999), a second to choose among the best few settings (say 10,000–12,999), and a third, used once at the end, to report the result (say 100,000–104,999). The best score on the games you searched on is always a bit too optimistic, because part of what made it best was luck on those games.
3. **Search on the evaluation market.** Start with a coarse grid over all three knobs, every setting on the same search seeds. Then zoom in around the best region. If the best point is on the edge of your grid, widen the grid. Alternatives: random search covers more values of each knob for the same number of runs, and optimizers such as CMA-ES (`pip install cma`) pick the next settings from the results so far.
4. **Compare on the same seeds.** Two settings run on the same seeds face exactly the same cards and traders, so their difference is much more precise than either score alone. `compare`, or `run` with several bot files, does this for you.
5. **Report mean, SD, score and standard errors together,** and the difference from the starting bot on the final seeds.

**Things to think about for the report:** Why does the best half-spread land where it does? What is the risk aversion buying you, in mean and in SD? What does the MV bot *not* know that costs it money?

## Part Two: learning what MV misses

The MV bot only knows the cards. It ignores everything the market tells it: prices, flow, the book, its own fills. Some of that is noise, but some of it carries the informed trader's knowledge. Part Two is about learning to use it.

**Three routes, from most guided to most open.** Pick one, or combine them.
1. **Learn from data.** Export decisions with `data`, fit a model that predicts something useful for trading, and use the prediction inside your bot. The workflow is below.
2. **Tune a richer policy by simulation.** Give the MV bot more knobs that depend on more of what it sees, and search over them as in Part One. It's easy to try but can overfit, so hold out seeds.
3. **Reinforcement learning.** `TradingEnv` plays a game one round at a time, with per-round rewards that add up to the game's P&L. Methods that learn from a fixed batch of games (such as fitted Q-iteration) are a good fit. Plain policy gradient on the final P&L is usually too noisy.

**The data-to-bot workflow** (notebook 2, `notebooks/part2_learning.ipynb`, runs every step on a deliberately simple example):
1. **Generate data.** `data` (or `decision_data` in Python) writes one row per decision. A few hundred games give tens of thousands of rows in seconds. The bot that generates the data matters: the rows show the market as *that* bot experienced it.
2. **Define a target and features.** The target is what you want to predict; the features are what you predict it from. Every feature must be known when the bot decides; the `data` table above says which columns are. Build longer histories (averages over several rounds, decayed sums) by grouping rows by game.
3. **Fit, and validate on other games.** Split by whole games, not by rows, because rows from one game are related. Start with a linear regression. Check the fit on the held-out games, not the ones you trained on.
4. **Save the model** to a small file, such as JSON coefficients, and load it once, when the bot is created.
5. **Predict online.** Inside `submit_orders`, compute the *same* features from the observation and turn the prediction into a decision: where to quote, how much, or whether to quote at all. Keep **one definition** of the features and test that the bot and the training data agree; notebook 2 shows a test that does this.
6. **Evaluate as a trader, not as a model.** A good R² doesn't mean more P&L. Compare your bot with your tuned MV bot on fresh seeds, paired. Then run **ablations**: remove one part at a time to see what each part contributes.

A model is not a strategy. It produces an estimate; your bot decides what to do with it. Notebook 2's model is statistically solid, yet its bot still loses to the MV bot it's built on. Read it before you start.

**Some friendly advice:**
- **Start simple.** A small model you understand beats a big one you can't explain. Your report has to say what your bot learned and why it helps.
- **The noise is large.** The P&L of one game has an SD of about $50. Compare on the same seeds, and use at least a few thousand games before you believe a difference of a few dollars.
- **Look at the replays.** When your learned bot does something odd, a replay of one game usually shows why.
- **Measure against your tuned MV bot,** on the same held-out seeds. That difference is the headline number for Part Two.

## Rules of conduct

**Allowed and encouraged:**
- any experiment through the public tools, on either market;
- `--set` overrides;
- adding your own probe bots;
- training directly on the evaluation market.

Figuring out how the market behaves by experiment is part of the project. Your report must explain how you learned whatever your bot exploits.

**Not allowed:**
- decoding the evaluation market file;
- changing the engine;
- reading anything other than your bot's observation and reports (for example, other Python objects or stack frames);
- trying to infer the seed or the deck.

At grading, every bot runs in a separate process and sees only its observations, on fresh seeds that can't be reproduced locally.

## The assignment and grading

*To be settled by the teaching team. This outline gives the intent only.*

- **Part One: structural policy.** Calibrate the mean–variance bot on the evaluation market, and explain the profit/risk trade-off and what the model can't see.
- **Part Two: learned policy.** Build a policy with a component learned from playing the simulator. Show, on the same games, what it adds over a tuned mean–variance bot.
- **Performance** is the score (mean P&L − γ × variance) on fresh evaluation-market games that no one can reproduce in advance. Scores within statistical noise count as ties.
- **Most of the grade** is the method, the experiments and the reports, not the score alone.

Deliverables, weights and dates will follow.

## API reference

Everything below can be imported from `trading_simulator`. All objects your bot receives are read-only. Prices are in dollars.

**`Observation`**, passed to `on_game_start` and `submit_orders`:

| Attribute | Type | Meaning |
|---|---|---|
| `round` | int | Cards revealed so far; card `round` was just revealed (0 in `on_game_start`) |
| `revealed` | tuple of `Card` | The revealed cards, in order. `revealed[-1]` is the newest |
| `private_cards` | tuple of `PrivateCard` | Your live packet, empty if none. Each has `.position` (1–52) and `.card` |
| `cash` | float | Your cash |
| `inventory` | int | Units held; negative when short |
| `market` | tuple of `MarketRound` | Published data of every finished round, oldest first. `market[-1]` is last round; empty in round 1 |
| `rules` | `Rules` | The game's fixed settings |
| `valuation()` | `Valuation` | Exact mean and variance of the payoff given the revealed cards **and your packet** |
| `public_valuation()` | `Valuation` | The same from the revealed cards only: the "public card value" other traders use |

A `Valuation` has `.mean`, `.variance` and `.sd`. Unknown target cards are treated as equally likely to be any card not yet seen, so these are exact, not estimates. A `Card` has `.value` (1–10), `.rank` (1–13), `.suit` and `.label` (e.g. `'QH'`).

**`MarketRound`**, one per finished round, in `obs.market` and `report.market`:

| Attribute | Type | Meaning |
|---|---|---|
| `round` | int | The round |
| `price` | float or None | Volume-weighted average price of all trades; None if nothing traded |
| `volume` | int | Units traded in both phases |
| `buy_initiated`, `sell_initiated` | int | Units bought / sold by market orders in phase 2 |
| `crossed` | int | Units traded in the phase-1 auction (volume − buy_initiated − sell_initiated) |
| `best_bid`, `best_ask` | float or None | Best quotes of **other** traders resting after phase 1 |

**`ExecutionReport`**, passed to `on_execution` after each round:

| Attribute | Type | Meaning |
|---|---|---|
| `round` | int | The round that just cleared |
| `orders` | tuple | Your orders as accepted: clipped and rounded to the cent |
| `fills` | tuple of `Fill` | Your trades this round |
| `messages` | tuple of str | Why an order was cut, rounded or rejected; empty if nothing happened |
| `cash`, `inventory` | float, int | Your account after the round |
| `market` | `MarketRound` | This round's published data, the same record everyone gets |

**`Fill`**: `side` (`'buy'` or `'sell'`), `quantity`, `price`, `phase` (1: your quote crossed in the auction; 2: a market order traded with your quote, or your market order traded), and `signed_quantity` (+ for buys, − for sells).

**`GameEnd`**, passed to `on_game_end`: `payoff` (the asset's value), `pnl` (cash + inventory × payoff), `cash`, `inventory`.

**`Rules`**, in `obs.rules`:

| Attribute | Practice value | Meaning |
|---|---|---|
| `tick` | 0.01 | Price grid |
| `inventory_limit` | 100 | Inventory must stay within ± this |
| `order_limit` | 20 | Most units per order |
| `price_min`, `price_max` | −10, 100 | Allowed price range |
| `targets` | (12, 22, 32, 42, 52) | Positions of the target cards |
| `signal_probability`, `signal_horizon` | 0.05, 4 | Your chance of a packet per round, and cards per packet |
| `population` | (('noise', 1), …) | Number of traders of each type |

**Orders you send:**

| Class | Fields | Meaning |
|---|---|---|
| `Order(side, price, quantity)` | `'buy'`/`'sell'`, dollars, units | A quote (limit order). It rests for this round only |
| `MarketOrder(side, quantity, bound=None)` | `'buy'`/`'sell'`, units, dollars or None | Trade now against the book, at worst at `bound`. Unfilled units are cancelled |
| `quotes(center, half_spread, size)` | | Helper that returns `[Order('buy', center − half_spread, size), Order('sell', center + half_spread, size)]` |
