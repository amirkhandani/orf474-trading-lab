"""Everything a bot sees and sends. Prices are in dollars here; the engine
works in integer half-cents internally."""
from dataclasses import dataclass
from typing import Literal

from .cards import Card, PrivateCard, Valuation, valuation


@dataclass(frozen=True)
class Order:
    """A limit order (a quote). Rests on the book for this round only."""
    side: Literal['buy', 'sell']
    price: float
    quantity: int


@dataclass(frozen=True)
class MarketOrder:
    """Trade now against posted quotes. `bound` is the worst price you accept
    (None: no bound). Unfilled quantity is cancelled."""
    side: Literal['buy', 'sell']
    quantity: int
    bound: float | None = None


@dataclass(frozen=True)
class Fill:
    side: str
    quantity: int
    price: float
    phase: int   # 1: limit orders crossed in the call auction; 2: against a market order

    @property
    def signed_quantity(self):
        return self.quantity if self.side == 'buy' else -self.quantity


@dataclass(frozen=True)
class MarketRound:
    """Published after each round. best_bid/best_ask are the best resting quotes
    of OTHER traders after phase 1 (your own quotes are excluded)."""
    round: int
    price: float | None        # volume-weighted average price of all trades
    volume: int                # units traded, both phases
    buy_initiated: int         # units bought by market orders (phase 2)
    sell_initiated: int        # units sold by market orders (phase 2)
    best_bid: float | None
    best_ask: float | None

    @property
    def crossed(self):
        """Units traded when limit orders crossed in phase 1."""
        return self.volume - self.buy_initiated - self.sell_initiated


@dataclass(frozen=True)
class Rules:
    tick: float
    inventory_limit: int
    order_limit: int
    price_min: float
    price_max: float
    targets: tuple[int, ...]
    signal_probability: float     # default chance per round of a private packet
    signal_horizon: int           # cards per packet
    population: tuple[tuple[str, int], ...]   # public count of each bot type


@dataclass(frozen=True)
class Observation:
    round: int                          # cards revealed so far (card `round` was just revealed)
    revealed: tuple[Card, ...]
    private_cards: tuple[PrivateCard, ...]
    cash: float
    inventory: int
    market: tuple[MarketRound, ...]     # one entry per completed round, oldest first
    rules: Rules

    def valuation(self) -> Valuation:
        """Exact mean and variance of the payoff given everything you know."""
        return valuation(self.revealed, self.rules.targets, self.private_cards)

    def public_valuation(self) -> Valuation:
        """The same, using public cards only."""
        return valuation(self.revealed, self.rules.targets)


@dataclass(frozen=True)
class ExecutionReport:
    round: int
    orders: tuple                       # your accepted orders, after clipping and rounding
    fills: tuple[Fill, ...]
    messages: tuple[str, ...]           # why an order was clipped, rounded or rejected
    cash: float
    inventory: int
    market: MarketRound


@dataclass(frozen=True)
class GameEnd:
    payoff: int
    pnl: float
    cash: float
    inventory: int


class Strategy:
    """Override submit_orders. The other hooks are optional."""

    def on_game_start(self, observation: Observation) -> None:
        pass

    def submit_orders(self, observation: Observation) -> list:
        return []

    def on_execution(self, report: ExecutionReport) -> None:
        pass

    def on_game_end(self, result: GameEnd) -> None:
        pass


def quotes(center, half_spread, size, bid_size=None, ask_size=None):
    """A bid and an ask around `center`. Sides with no size are left out."""
    bid_size = size if bid_size is None else bid_size
    ask_size = size if ask_size is None else ask_size
    out = []
    if bid_size > 0:
        out.append(Order('buy', center - half_spread, bid_size))
    if ask_size > 0:
        out.append(Order('sell', center + half_spread, ask_size))
    return out
