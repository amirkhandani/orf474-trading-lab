"""Two-phase clearing, as in instructor/market_rules_agreed.md.

All prices are integers in half-cents (1 = $0.005), so there is no rounding
error. Quotes are on whole-cent ticks, so the phase-1 price (lo + hi) / 2 is
always a whole number of half-cents.

Phase 1: all limit orders clear in one uniform-price call auction.
Phase 2: market orders trade against the resting book at each quote's price.
"""
from dataclasses import dataclass, field

HALF_CENTS = 200   # half-cents per dollar


@dataclass(eq=False)
class Quote:
    agent: str
    side: str          # 'buy' or 'sell'
    price: int         # half-cents
    quantity: int
    remaining: int = field(init=False)

    def __post_init__(self):
        self.remaining = self.quantity


@dataclass(eq=False)
class Take:
    agent: str
    side: str
    bound: int         # worst acceptable price, half-cents
    quantity: int
    remaining: int = field(init=False)

    def __post_init__(self):
        self.remaining = self.quantity


@dataclass(frozen=True)
class Trade:
    """One allocation: `agent` bought or sold `quantity` at `price`."""
    agent: str
    side: str
    quantity: int
    price: int
    phase: int
    taker: bool = False


@dataclass
class Clearing:
    trades: list
    phase1_volume: int = 0
    phase1_price: int | None = None
    phase1_range: tuple | None = None
    resting: list = field(default_factory=list)   # (agent, side, price, quantity) after phase 1
    buy_initiated: int = 0
    sell_initiated: int = 0

    @property
    def volume(self):
        return sum(t.quantity for t in self.trades if t.side == 'buy')

    @property
    def vwap(self):
        """Volume-weighted price in half-cents (float), or None."""
        volume = self.volume
        if not volume:
            return None
        return sum(t.price * t.quantity for t in self.trades if t.side == 'buy') / volume


def allocate(total, claims, rng):
    """Split `total` units among (key, weight) claims in proportion to weight.

    Shares are rounded down; each leftover unit goes to a different claim
    with a fractional share, chosen by seeded random draw. Nobody gets more
    than its weight. `claims` must be in a deterministic order."""
    weight = sum(w for _, w in claims)
    if total >= weight:
        return {k: w for k, w in claims}
    shares = {k: total * w // weight for k, w in claims}
    left = total - sum(shares.values())
    if left:
        fractional = [k for k, w in claims if (total * w) % weight]
        for k in rng.sample(fractional, left):
            shares[k] += 1
    return shares


def _levels(orders, best_first):
    """Group orders by price, best price first; agents sorted inside a level."""
    prices = sorted({o.price for o in orders}, reverse=best_first)
    return [(p, sorted((o for o in orders if o.price == p), key=lambda o: o.agent)) for p in prices]


def call_auction(quotes, rng):
    """Phase 1. Returns (volume, price, (lo, hi), trades); updates `remaining`."""
    bids = [q for q in quotes if q.side == 'buy']
    asks = [q for q in quotes if q.side == 'sell']
    if not bids or not asks or max(b.price for b in bids) < min(a.price for a in asks):
        return 0, None, None, []
    best, at = 0, []
    for p in sorted({q.price for q in quotes}):
        demand = sum(b.quantity for b in bids if b.price >= p)
        supply = sum(a.quantity for a in asks if a.price <= p)
        volume = min(demand, supply)
        if volume > best:
            best, at = volume, [p]
        elif volume == best and volume:
            at.append(p)
    lo, hi = min(at), max(at)
    price = (lo + hi) // 2
    trades = []
    for side, book in (('buy', _levels(bids, True)), ('sell', _levels(asks, False))):
        left = best
        for _, level in book:
            if not left:
                break
            shares = allocate(left, [(q, q.quantity) for q in level], rng)
            for q in level:
                if shares[q]:
                    q.remaining -= shares[q]
                    trades.append(Trade(q.agent, side, shares[q], price, 1))
                    left -= shares[q]
    return best, price, (lo, hi), trades


def market_orders(quotes, takes, rng):
    """Phase 2. Market buys walk up the resting asks, market sells walk down
    the resting bids. Each fill is at the quote's own price. Buys and sells
    never trade with each other."""
    trades = []
    for side, book_side, best_first in (('buy', 'sell', False), ('sell', 'buy', True)):
        takers = sorted((t for t in takes if t.side == side), key=lambda t: t.agent)
        book = [q for q in quotes if q.side == book_side and q.remaining]
        for price, level in _levels(book, best_first):
            eligible = [t for t in takers if t.remaining and
                        (t.bound >= price if side == 'buy' else t.bound <= price)]
            if not eligible:
                break
            total = min(sum(t.remaining for t in eligible), sum(q.remaining for q in level))
            for t, n in allocate(total, [(t, t.remaining) for t in eligible], rng).items():
                if n:
                    t.remaining -= n
                    trades.append(Trade(t.agent, side, n, price, 2, taker=True))
            for q, n in allocate(total, [(q, q.remaining) for q in level], rng).items():
                if n:
                    q.remaining -= n
                    trades.append(Trade(q.agent, book_side, n, price, 2))
    return trades


def clear(quotes, takes, rng):
    """Run both phases on fresh Quote/Take objects."""
    volume, price, span, trades = call_auction(quotes, rng)
    resting = [(q.agent, q.side, q.price, q.remaining) for q in quotes if q.remaining]
    phase2 = market_orders(quotes, takes, rng)
    result = Clearing(trades + phase2, volume, price, span, resting)
    result.buy_initiated = sum(t.quantity for t in phase2 if t.taker and t.side == 'buy')
    result.sell_initiated = sum(t.quantity for t in phase2 if t.taker and t.side == 'sell')
    return result
