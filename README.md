# Trading Lab

The ORF 474 final project. Write a trading bot for a simulated market in a card-based asset.

**Start here:** read the walkthrough online at **https://amirkhandani.github.io/orf474-trading-lab/docs/WALKTHROUGH.html**, or open [docs/WALKTHROUGH.html](docs/WALKTHROUGH.html) from your copy in a browser. It is one offline page with the game, the market rules, the other traders, a real game replayed round by round, how to write a bot, the tools, how to approach each part, and an API reference. Its source is [docs/GUIDE.md](docs/GUIDE.md).

## Install

Python 3.11 or newer. No other packages are needed to run the simulator.

```sh
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -e '.[test]'
python -m pytest -q                # about one second
python -m pip install -e '.[notebooks]'   # optional: for the two notebooks
```

## Use

```sh
python -m trading_simulator run bots/mean_variance.py --games 1000            # score a bot
python -m trading_simulator run bots/mean_variance.py my_bot.py               # paired comparison
python -m trading_simulator run my_bot.py --market evaluation                 # the grading market
python -m trading_simulator replay my_bot.py --seed 8 --output replay.html    # one game, explained
python -m trading_simulator data my_bot.py --games 500 --output decisions.csv # decision data
python -m trading_simulator run --help
```

From Python: `run_games`, `score`, `compare` and the step-by-step `TradingEnv`. See the "Tools" section of the walkthrough.

**Notebooks** (run `jupyter lab` from this folder):
- `notebooks/part1_calibration.ipynb`: a calibration experiment for the MV bot, with paired seeds and separate search, choice and test seeds.
- `notebooks/part2_learning.ipynb`: from decision data to a model to a bot that uses it, with a paired evaluation and an ablation.

Both run on the practice market in about a minute, and are saved with their results.

## Folders

- `bots/mean_variance.py`: the starting bot. Copy it to begin your own.
- `trading_simulator/`: the engine.
  - `clearing.py`: the two-phase market.
  - `game.py`: rounds and the background traders.
  - `markets/`: the practice market (readable) and the evaluation market (encrypted; decoding it breaks the honour code).
- `docs/`: the guide and the walkthrough page.
- `notebooks/`: the two notebooks, and `volume_bot.py`, the example bot from notebook 2 with its fitted model files.
- `tests/`: checks of the market rules and the engine.
- `tools/build_walkthrough.py`: rebuilds the walkthrough from the guide with fresh simulations. Run `pip install -e '.[docs]'` first.
