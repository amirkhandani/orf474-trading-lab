"""The deck, the payoff and the exact card-counting valuation."""
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import math
import random

SUITS = ('C', 'D', 'H', 'S')
TARGETS = (12, 22, 32, 42, 52)


@dataclass(frozen=True, order=True)
class Card:
    rank: int   # 1 (ace) to 13 (king)
    suit: str

    @property
    def value(self):
        """Ace 1, number cards at face value, J/Q/K 10."""
        return min(self.rank, 10)

    @property
    def label(self):
        return {1: 'A', 11: 'J', 12: 'Q', 13: 'K'}.get(self.rank, str(self.rank)) + self.suit


DECK = tuple(Card(rank, suit) for suit in SUITS for rank in range(1, 14))


@dataclass(frozen=True)
class PrivateCard:
    """A future card, privately known: the card at deck position `position`."""
    position: int
    card: Card


@dataclass(frozen=True)
class Valuation:
    mean: float
    variance: float

    @property
    def sd(self):
        return math.sqrt(self.variance)


def stream(*keys):
    """An independent random stream for a tuple of keys (never Python's hash())."""
    digest = hashlib.sha256(repr(keys).encode()).digest()
    return random.Random(int.from_bytes(digest[:16], 'big'))


def payoff(deck, targets=TARGETS):
    return sum(deck[t - 1].value for t in targets)


@lru_cache(maxsize=16384)
def valuation(revealed, targets=TARGETS, private_cards=()):
    """Exact mean and variance of the payoff given the revealed cards and any
    privately known future cards. Unknown target cards are a draw without
    replacement from the cards not yet known."""
    known = set(revealed)
    sure, unknown = 0, 0
    future = {p.position: p.card for p in private_cards}
    known.update(future.values())
    for t in targets:
        if t <= len(revealed):
            sure += revealed[t - 1].value
        elif t in future:
            sure += future[t].value
        else:
            unknown += 1
    if not unknown:
        return Valuation(float(sure), 0.)
    pool = [c.value for c in DECK if c not in known]
    n = len(pool)
    mean = sum(pool) / n
    var = sum((v - mean) ** 2 for v in pool) / n
    scale = unknown * (n - unknown) / (n - 1) if n > 1 else 0.
    return Valuation(sure + unknown * mean, scale * var)
