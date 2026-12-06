"""Step-by-step interface for learning code (reinforcement learning and the like).

    env = TradingEnv('practice')
    obs = env.reset(seed=7)
    while True:
        obs, reward, done, info = env.step(my_orders(obs))
        if done:
            break

reward is the change in marked value, cash + inventory x public card value,
using the public value after the next card is revealed. On the last step the
mark is the settled P&L, so the rewards of a game add up exactly to its P&L.
You see exactly what a bot sees, and the same seed gives the same game as
run_games (same deck, packets and bot activations).
"""
from .cards import valuation
from .game import ROUNDS, Game
from .interface import Strategy
from .market import load_market


class TradingEnv:
    def __init__(self, market='practice', *, salt=''):
        self.market = load_market(market) if isinstance(market, str) else market
        self.salt = salt
        self.game = None

    def _mark(self):
        me = self.game.agents['student']
        public = valuation(self.game.deck[:self.game.round], self.market.targets).mean
        return me.cash / 200 + me.inventory * public

    def reset(self, seed):
        self.game = Game(self.market, seed, {'student': Strategy()}, salt=self.salt)
        self.game.start()
        self.report = None
        observation = self.game.open_round()['student']
        self.last_mark = self._mark()
        return observation

    def step(self, orders):
        if self.game is None or self.game.result is not None:
            raise RuntimeError('call reset(seed) first')
        me = self.game.agents['student']
        reports = []
        me.spec.on_execution = reports.append
        self.game.close_round({'student': orders})
        info = dict(report=reports[0])
        if self.game.round == ROUNDS:
            result = self.game.settle()
            pnl = result.agents['student']['pnl']
            reward, self.last_mark = pnl - self.last_mark, pnl
            info['pnl'] = pnl
            return None, reward, True, info
        observation = self.game.open_round()['student']
        mark = self._mark()
        reward, self.last_mark = mark - self.last_mark, mark
        return observation, reward, False, info
