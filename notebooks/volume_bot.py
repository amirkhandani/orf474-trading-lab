"""Example for notebook 2: the MV bot plus a fitted model of next-round volume.

The model (fitted in part2_learning.ipynb, saved in volume_model.json) predicts
how many units will trade in the coming round. The bot quotes a larger size
when it expects more volume and a smaller size when it expects less.

This is an illustration of the workflow (train offline, predict online), not a
good trading idea. features() is the single definition of the inputs, used
both to build the training data in the notebook and inside the bot.
"""
import json
from pathlib import Path

from trading_simulator import Strategy, quotes

PARAMS = dict(risk_aversion=0.005, half_spread=1.0, size=10, model='volume_model.json')

FEATURES = ['last_volume', 'avg_volume_5', 'last_market_orders', 'public_sd', 'rounds_left']


def features(obs):
    """The model inputs, from what the bot can see when it decides."""
    recent = obs.market[-5:]
    last = recent[-1] if recent else None
    return dict(
        last_volume=last.volume if last else 0,
        avg_volume_5=sum(m.volume for m in recent) / len(recent) if recent else 0,
        last_market_orders=last.buy_initiated + last.sell_initiated if last else 0,
        public_sd=obs.public_valuation().sd,
        rounds_left=51 - obs.round,
    )


class VolumeMV(Strategy):
    def __init__(self, risk_aversion, half_spread, size, model):
        self.risk_aversion, self.half_spread, self.size = risk_aversion, half_spread, size
        path = Path(__file__).parent / model
        fit = json.loads(path.read_text())
        self.intercept, self.coef, self.average = fit['intercept'], fit['coef'], fit['average_volume']

    def predict(self, obs):
        x = features(obs)
        return self.intercept + sum(self.coef[name] * x[name] for name in FEATURES)

    def submit_orders(self, obs):
        value = obs.valuation()
        reservation = value.mean - self.risk_aversion * value.variance * obs.inventory
        ratio = max(self.predict(obs), 0) / self.average
        size = min(20, max(1, round(self.size * ratio)))
        return quotes(reservation, self.half_spread, size)


def make_strategy(rng):
    return VolumeMV(**PARAMS)
