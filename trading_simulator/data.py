"""Decision data: one row per round your bot played, built only from what the
bot saw (its observation) plus what happened next (labels)."""
import csv
import json
from pathlib import Path

from .evaluate import _factory, as_spec, play_one
from .interface import MarketOrder, Strategy
from .market import load_market


class Recorder(Strategy):
    def __init__(self, inner, seed, rows):
        self.inner, self.seed, self.rows = inner, seed, rows
        self.mine = []

    def on_game_start(self, obs):
        self.inner.on_game_start(obs)

    def submit_orders(self, obs):
        orders = self.inner.submit_orders(obs)
        v, pub = obs.valuation(), obs.public_valuation()
        last = obs.market[-1] if obs.market else None
        self.mine.append(dict(
            seed=self.seed, round=obs.round, card=obs.revealed[-1].label, mean=v.mean, variance=v.variance,
            public_mean=pub.mean, public_variance=pub.variance, inventory=obs.inventory, cash=obs.cash,
            private_packet=len(obs.private_cards),
            last_price=last and last.price, last_volume=last and last.volume,
            last_buy_initiated=last and last.buy_initiated, last_sell_initiated=last and last.sell_initiated,
            last_best_bid=last and last.best_bid, last_best_ask=last and last.best_ask,
            orders=json.dumps([dict(type='market', side=o.side, quantity=o.quantity, bound=o.bound)
                               if isinstance(o, MarketOrder) else
                               dict(type='limit', side=o.side, price=o.price, quantity=o.quantity)
                               for o in orders or []])))
        return orders

    def on_execution(self, report):
        self.mine[-1].update(filled=sum(f.signed_quantity for f in report.fills),
                             fill_cash=-sum(f.signed_quantity * f.price for f in report.fills))
        self.inner.on_execution(report)

    def on_game_end(self, result):
        for row in self.mine:
            row.update(payoff=result.payoff, final_pnl=result.pnl)
        self.rows.extend(self.mine)
        self.inner.on_game_end(result)


def decision_data(bot, market='practice', seeds=range(100), output='decisions.csv'):
    market = load_market(market) if isinstance(market, str) else market
    factory, rows = _factory(as_spec(bot)), []
    for seed in seeds:
        play_one(market, seed, lambda rng, s=seed: Recorder(factory(rng), s, rows))
    with open(output, 'w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return Path(output), len(rows)
