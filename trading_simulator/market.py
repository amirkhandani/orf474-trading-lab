"""Market settings. Every bot parameter is fixed for all games.

Two markets ship with the package:
- practice: readable JSON, published to students;
- evaluation: the grading market, stored encrypted. The key is in this file,
  so this is protection by honour code, not real security. Decoding it is
  forbidden; simulating it is encouraged.
"""
import base64
import copy
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path

from .cards import TARGETS

MARKETS = Path(__file__).parent / 'markets'
_MAGIC = b'TRADING-LAB-MARKET-1\n'
_KEY = b'ORF 474 trading lab: decoding this file is an honour-code violation'
KINDS = ('noise', 'momentum', 'reversal', 'market_maker', 'informed')


@dataclass(frozen=True)
class Bot:
    """One background trader type. Unused fields are ignored for that type."""
    type: str                     # noise, momentum, reversal, market_maker or informed
    count: int = 1
    activation: float = 1.0       # chance of acting in a round
    max_size: int = 8             # noise: size drawn from 1..max_size
    lookback: int = 11            # momentum/reversal: rounds of published-price history
    sensitivity: float = 2.0      # momentum/reversal: units per net rise
    k: float = 0.15               # market maker, informed: half-spread = max(min_half_spread, k x public sd)
    min_half_spread: float = 0.25
    size: int = 20                # market maker, informed: units quoted on each side
    lean: float = 60.0            # market maker, informed: inventory that moves the centre by one half-spread
    signal_probability: float = 0.15   # informed: chance per round of a private packet
    packet_min: int = 4           # informed: a packet shows the next packet_min..packet_max cards
    packet_max: int = 10


@dataclass(frozen=True)
class Market:
    name: str
    bots: tuple[Bot, ...]
    tick: float = 0.01
    inventory_limit: int = 100
    order_limit: int = 20
    price_min: float = -10.0
    price_max: float = 100.0
    targets: tuple[int, ...] = TARGETS
    signal_probability: float = 0.05     # your bot's chance per round of a private packet
    signal_horizon: int = 4
    cap_schedule: tuple[tuple[int, float], ...] = ((1, 2.0), (22, 1.5), (42, 1.0), (49, 0.5))
    cap_multiplier: float = 1.0
    hidden: bool = False          # True for the encrypted market: hide bot-level diagnostics

    def cap(self, round):
        """X: background market orders trade within public value +/- X."""
        width = next(x for first, x in reversed(self.cap_schedule) if round >= first)
        return width * self.cap_multiplier

    def population(self):
        counts = {kind: 0 for kind in KINDS}
        for bot in self.bots:
            counts[bot.type] += bot.count
        return tuple(counts.items())

    def to_dict(self):
        return dict(name=self.name, tick=self.tick, inventory_limit=self.inventory_limit,
                    order_limit=self.order_limit, price_min=self.price_min, price_max=self.price_max,
                    targets=list(self.targets), signal_probability=self.signal_probability,
                    signal_horizon=self.signal_horizon,
                    cap=dict(multiplier=self.cap_multiplier, schedule=[list(x) for x in self.cap_schedule]),
                    bots=[{k: v for k, v in vars(b).items() if k == 'type' or v != getattr(Bot(b.type), k)}
                          for b in self.bots])


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def from_dict(data, hidden=False):
    data = copy.deepcopy(data)
    known = {'name', 'tick', 'inventory_limit', 'order_limit', 'price_min', 'price_max', 'targets',
             'signal_probability', 'signal_horizon', 'cap', 'bots'}
    _check(not set(data) - known, f'unknown market fields: {sorted(set(data) - known)}')
    cap = data.pop('cap', {})
    bots = []
    for spec in data.pop('bots'):
        _check(spec.get('type') in KINDS, f'bot type must be one of {KINDS}')
        bad = set(spec) - set(Bot.__dataclass_fields__)
        _check(not bad, f'unknown bot fields: {sorted(bad)}')
        bot = Bot(**spec)
        _check(isinstance(bot.count, int) and bot.count >= 0, 'bot count must be a whole number')
        _check(0 <= bot.activation <= 1, 'activation must be in [0, 1]')
        _check(bot.max_size >= 1 and bot.lookback >= 1 and bot.size >= 1 and bot.lean > 0, 'invalid bot size')
        _check(1 <= bot.packet_min <= bot.packet_max, 'invalid packet length')
        bots.append(bot)
    market = Market(bots=tuple(bots), hidden=hidden,
                    cap_multiplier=cap.get('multiplier', 1.0),
                    cap_schedule=tuple(tuple(x) for x in cap.get('schedule', Market.cap_schedule)),
                    **{k: tuple(v) if k == 'targets' else v for k, v in data.items()})
    cents = round(market.tick * 100)
    _check(cents >= 1 and abs(cents - market.tick * 100) < 1e-9, 'tick must be a whole number of cents')
    _check(market.cap_schedule and market.cap_schedule[0][0] == 1, 'cap schedule must start at round 1')
    _check(market.price_min < 0 and market.price_max >= 50, 'price bounds must bracket the payoff range')
    return market


def encrypt(data: dict) -> bytes:
    raw = json.dumps(data, indent=1).encode()
    nonce = os.urandom(16)
    return _MAGIC + base64.b64encode(nonce + _xor(raw, nonce))


def _decrypt(blob: bytes) -> dict:
    payload = base64.b64decode(blob[len(_MAGIC):])
    nonce, body = payload[:16], payload[16:]
    return json.loads(_xor(body, nonce))


def _xor(data, nonce):
    stream = bytearray()
    counter = 0
    while len(stream) < len(data):
        stream += hashlib.sha256(_KEY + nonce + counter.to_bytes(8, 'big')).digest()
        counter += 1
    return bytes(a ^ b for a, b in zip(data, stream))


def _read(path):
    blob = Path(path).read_bytes()
    if blob.startswith(_MAGIC):
        return _decrypt(blob), True
    return json.loads(blob), False


def set_field(data, dotted, value):
    """Apply one override such as cap.multiplier=2 or bots.0.activation=0.6."""
    target, parts = data, dotted.split('.')
    for part in parts[:-1]:
        target = target[int(part)] if isinstance(target, list) else target.setdefault(part, {})
    last = parts[-1]
    if isinstance(target, list):
        target[int(last)] = value
    else:
        target[last] = value


def load_market(name='practice', overrides=None):
    """Load 'practice', 'evaluation' or a path to a .json / encrypted market file.

    overrides: {'cap.multiplier': 2, 'bots.0.activation': 0.6, ...}. The bot
    list has the same order in every published market."""
    path = Path(name)
    if not path.exists():
        matches = sorted(MARKETS.glob(f'{name}.*'))
        _check(matches, f'no market named {name!r}; use practice, evaluation or a file path')
        path = matches[0]
    data, hidden = _read(path)
    _check(not (hidden and overrides), 'the evaluation market cannot be changed with --set; use the practice market')
    for key, value in (overrides or {}).items():
        set_field(data, key, value)
    return from_dict(data, hidden=hidden)
