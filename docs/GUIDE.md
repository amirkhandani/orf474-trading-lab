# Trading Lab

Welcome to the ORF 474 project! You'll write a trading bot for a simulated market in a card-based asset. You start from a structural model (a mean–variance market maker built on exact card counting) and calibrate it. Then you build a policy that *learns* from playing the market, and you measure what learning added.

This guide covers the game, the market rules, the other traders, the tools and the assignment. It works offline. The interactive replay further down is a real recorded game.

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

A bot is a Python file that defines `make_strategy(rng)`. The function returns an object with a `submit_orders(obs)` method. The other hooks are optional. Here's the full starting bot, `bots/mean_variance.py`:

<!-- template -->

**What `submit_orders` may return:**
- `[]` to do nothing;
- `[Order('buy', price, size), Order('sell', price, size)]`: one or two quotes, bid below ask;
- `[MarketOrder('buy', size)]` or `[MarketOrder('sell', size, bound=31.50)]`: one market order, optionally with a worst acceptable price.

**What the observation `obs` holds:**

| Attribute | Meaning |
|---|---|
| `obs.round` | Cards revealed so far; card `obs.round` was just revealed |
| `obs.revealed` | The revealed cards (`.value`, `.label`) |
| `obs.private_cards` | Your live packet: entries with `.position` and `.card` |
| `obs.cash`, `obs.inventory` | Your account |
| `obs.market` | Published data for every past round (see the market section) |
| `obs.rules` | Tick, limits, target positions, packet probability, and the number of traders of each type |
| `obs.valuation()` | Exact mean and variance of the payoff given what you know |
| `obs.public_valuation()` | The same, using public cards only |

**The card-counting helper:** `obs.valuation()` does the exact card counting for you. It returns the mean and variance of the payoff given everything your bot knows: the revealed cards plus its private packet. Each target card still unknown is treated as equally likely to be any card not yet seen. `obs.public_valuation()` does the same from the public cards only; this is the "public card value" the other traders use.

**Optional hooks:**
- `on_game_start(obs)`;
- `on_execution(report)`, which receives your accepted orders, fills (with phase 1 or 2), messages, cash, inventory and the published data;
- `on_game_end(result)`, which receives the payoff and your P&L.

**Other details:**
- `rng` is a random-number generator (Python's `random.Random`) that the simulator hands your bot at the start of each game. Use it if your bot makes random choices; that way the same seed always gives the same game. The MV bot doesn't use it.
- `PARAMS` is a dictionary of settings. You can override it from the command line with `--params file.json`, so you can tune without editing the code.

## Tools

**Install once** (Python 3.11 or newer), inside the `trading_lab` folder:

```sh
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -e '.[test]'
```

**Evaluate bots on common seeds.** Every bot plays the same games (1,000 by default), so the paired differences are exact comparisons:

```sh
python -m trading_simulator run bots/mean_variance.py --games 1000
python -m trading_simulator run bots/mean_variance.py my_bot.py --games 2000 --seed 5000
python -m trading_simulator run my_bot.py --market evaluation --params tuned.json
python -m trading_simulator run my_bot.py --set cap.multiplier=2 bots.0.activation=0.7
```

`run` uses all your CPU cores. Expect a few hundred games per second per core. `--csv out.csv` saves one row per game.

**Explain a game and export data:**

```sh
python -m trading_simulator replay my_bot.py --seed 12 --output replay.html
python -m trading_simulator data my_bot.py --games 500 --output decisions.csv
```

The `data` command writes one row per decision. Each row holds what your bot saw, what it sent, what it got filled, and the game's payoff and final P&L.

**From Python:**

```python
from trading_simulator import run_games, score, compare, load_market, TradingEnv

rows = run_games('bots/mean_variance.py', 'practice', range(1000), workers=8)
print(score([r['pnl'] for r in rows]))          # mean, SD, score and standard errors

env = TradingEnv('practice')                    # step-by-step, for learning code
obs = env.reset(seed=7)
obs, reward, done, info = env.step([])          # reward: change in cash + inventory x public value
```

**About `TradingEnv`:**
- The same seed gives the same game as `run_games`: the same deck, packets and trader activations.
- A game's rewards add up exactly to its P&L.

## Part One: calibrating the MV bot

The MV bot has three knobs: the risk aversion λ, the half-spread, and the quote size. Your job is to find good values for the evaluation market, and to understand *why* they're good.

**A workflow that works:**
1. **Get a feel for it on the practice market.** Watch a few replays. Change one knob at a time and see what happens to the mean, the SD and the score. Use `--set` to see how the best knobs move when, say, the informed trader gets packets more often.
2. **Search on the evaluation market.** Start with a coarse grid (for example 4 × 5 × 4 values), on the same 1,000 seeds for every setting. Then zoom in around the best point. If the best point is on the edge of your grid, widen the grid.
3. **Keep some seeds for the end.** Tune on one block of seeds (say 0–1,999) and check your final choice on another (say 100,000–104,999). The score on seeds you tuned on is always a bit too optimistic.
4. **Compare on the same seeds.** Two settings run on the same seeds face exactly the same cards and traders, so their difference is much more precise than either score alone. `run` with several bot files does this for you.

**Tools for the search:** a Python loop over `run_games` and `score` is all you need for a grid. If you want something smarter, try random search or CMA-ES (`pip install cma`). Use all your cores: `run_games(..., workers=8)`.

**Things to think about for the report:** Why does the best half-spread land where it does? What is the risk aversion buying you, in mean and in SD? What does the MV bot *not* know that costs it money?

## Part Two: learning what MV misses

The MV bot only knows the cards. It ignores everything the market tells it: prices, flow, the book, its own fills. Some of that is noise, but some of it carries the informed trader's knowledge. Part Two is about learning to use it.

**Three routes, from most guided to most open.** Pick one, or combine them.
1. **Learn from data.** Export decisions with `data`. Each row has what your bot saw, what it sent, what it got filled, and the game's payoff. Fit a model that predicts something useful: for example, the payoff minus public card value, from last round's price, volume, flow and best quotes. Even a linear regression is a fine start. Then use the prediction inside your bot: shift your quotes toward it, or quote less on the side it says is risky.
2. **Tune a richer policy by simulation.** Give the MV bot more knobs: a spread that depends on the round or the public SD, a size that depends on recent flow, and so on. Then search over them as in Part One. It's easy to try but can overfit, so hold out seeds.
3. **Reinforcement learning.** `TradingEnv` lets you play a game one round at a time, with a reward each round that adds up to the game's P&L. Methods that learn from a fixed batch of games (such as fitted Q-iteration) are a good fit. Plain policy gradient on the final P&L is usually too noisy.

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
