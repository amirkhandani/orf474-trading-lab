"""Run many games, in parallel if asked, and score them.

Score = mean P&L - gamma x variance of P&L across games (gamma = 0.01 by
default). Standard errors use each game's
influence on the score, so paired differences between bots are exact
per-seed comparisons.
"""
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
import json
import math
import multiprocessing
from pathlib import Path
import types

from .cards import stream
from .game import Game
from .market import load_market

GAMMA = 0.01


@dataclass(frozen=True)
class BotFile:
    """A bot file plus optional overrides of its PARAMS dictionary."""
    path: str
    params: dict | None = None

    def factory(self):
        return load_bot(self.path, self.params)


def load_bot(path, params=None):
    """Load a bot file and return its make_strategy(rng) function.

    The file defines make_strategy(rng) and may define a PARAMS dict; `params`
    overrides keys of PARAMS before make_strategy runs."""
    path = Path(path).expanduser().resolve(strict=True)
    if isinstance(params, (str, Path)):
        params = json.loads(Path(params).read_text())
    module = types.ModuleType('_bot_' + path.stem)
    module.__file__ = str(path)
    exec(compile(path.read_bytes(), str(path), 'exec'), module.__dict__)
    if params:
        defaults = module.__dict__.get('PARAMS')
        if not isinstance(defaults, dict) or set(params) - set(defaults):
            raise ValueError(f'{path.name}: overrides must be keys of its PARAMS dict')
        module.PARAMS = deepcopy(defaults) | params
    factory = module.__dict__.get('make_strategy')
    if not callable(factory):
        raise ValueError(f'{path.name} must define make_strategy(rng)')
    return factory


def as_spec(bot):
    """A path, BotFile, or picklable make_strategy function."""
    if isinstance(bot, (str, Path)):
        return BotFile(str(bot))
    return bot


def _factory(spec):
    return spec.factory() if isinstance(spec, BotFile) else spec


def play_one(market, seed, factory, *, salt='', record=False, isolated=None):
    """One game for one student bot. Returns the GameResult."""
    rng = stream(*((salt, seed) if salt else (seed,)), 'student', 'policy')
    strategy = isolated.new_game(rng) if isolated else factory(rng)
    return Game(market, seed, {'student': strategy}, salt=salt, record=record).play()


def _outcome(result, hidden):
    me = result.agents['student']
    row = dict(seed=result.seed, pnl=me['pnl'], inventory=me['inventory'], payoff=result.payoff)
    if not hidden:
        by_kind = {}
        for a in result.agents.values():
            if a['kind'] != 'student':
                by_kind[a['kind']] = by_kind.get(a['kind'], 0.) + a['pnl']
        row.update({f'{k}_pnl': v for k, v in by_kind.items()})
    return row


def _run_chunk(market, spec, seeds, salt, isolate):
    isolated = None
    if isolate:
        from .isolation import IsolatedBot
        isolated = IsolatedBot(spec)
    try:
        factory = None if isolate else _factory(spec)
        return [_outcome(play_one(market, s, factory, salt=salt, isolated=isolated), market.hidden)
                for s in seeds]
    finally:
        if isolated:
            isolated.close()


def run_games(bot, market='practice', seeds=range(1000), *, workers=1, salt='', isolate=False):
    """Play `bot` alone against the market's bots on each seed.

    bot: a bot file path, BotFile(path, params) or make_strategy function
    (with workers > 1 it must be importable, i.e. defined at module level).
    salt: an instructor-only string mixed into every random draw.
    isolate: run the bot in a separate process that sees only observations.
    Returns one dict per game, in seed order."""
    if isinstance(market, str):
        market = load_market(market)
    spec, seeds = as_spec(bot), list(seeds)
    if len(set(seeds)) != len(seeds):
        raise ValueError('seeds must be unique')
    if workers <= 1 or len(seeds) < 2 * workers:
        return _run_chunk(market, spec, seeds, salt, isolate)
    size = math.ceil(len(seeds) / (workers * 4))
    chunks = [seeds[i:i + size] for i in range(0, len(seeds), size)]
    context = multiprocessing.get_context('spawn')
    with ProcessPoolExecutor(workers, mp_context=context) as pool:
        parts = pool.map(_run_chunk, [market] * len(chunks), [spec] * len(chunks), chunks,
                         [salt] * len(chunks), [isolate] * len(chunks))
        return [row for part in parts for row in part]


def _influence(pnls, gamma):
    n = len(pnls)
    mean = sum(pnls) / n
    var = sum((x - mean) ** 2 for x in pnls) / (n - 1)
    return mean, var, [(x - mean) - gamma * ((x - mean) ** 2 - var) for x in pnls]


def score(pnls, gamma=GAMMA):
    """Mean, SD and score = mean - gamma x variance, with standard errors."""
    pnls = list(pnls)
    n = len(pnls)
    if n < 2:
        raise ValueError('need at least two games')
    mean, var, psi = _influence(pnls, gamma)
    se = math.sqrt(sum(p * p for p in psi) / (n - 1) / n)
    return dict(games=n, mean=mean, sd=math.sqrt(var), mean_se=math.sqrt(var / n),
                score=mean - gamma * var, score_se=se, gamma=gamma)


def compare(pnls_a, pnls_b, gamma=GAMMA):
    """Score of A minus score of B on the same seeds, with a paired SE."""
    a, b = list(pnls_a), list(pnls_b)
    if len(a) != len(b):
        raise ValueError('paired comparison needs the same seeds')
    ma, va, pa = _influence(a, gamma)
    mb, vb, pb = _influence(b, gamma)
    d = [x - y for x, y in zip(pa, pb)]
    n = len(d)
    se = math.sqrt(sum(x * x for x in d) / (n - 1) / n)
    diff = (ma - gamma * va) - (mb - gamma * vb)
    return dict(difference=diff, se=se, z=diff / se if se else None)
