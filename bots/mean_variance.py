"""Mean-variance market maker: the Part One starting point.

Quotes a bid and an ask around a reservation price that leans against
inventory:  reservation = mean - risk_aversion x variance x inventory.
Tune PARAMS, then evaluate on common seeds:

    python -m trading_simulator run bots/mean_variance.py --games 1000
"""
from trading_simulator import Strategy, quotes

PARAMS = dict(risk_aversion=0.005, half_spread=1.0, size=10)


class MeanVariance(Strategy):
    def __init__(self, risk_aversion, half_spread, size):
        self.risk_aversion, self.half_spread, self.size = risk_aversion, half_spread, size

    def submit_orders(self, obs):
        value = obs.valuation()   # exact mean and variance of the payoff given what you know
        reservation = value.mean - self.risk_aversion * value.variance * obs.inventory
        return quotes(reservation, self.half_spread, self.size)


def make_strategy(rng):
    """Called once per game. rng is a seeded random.Random for randomized bots."""
    return MeanVariance(**PARAMS)
