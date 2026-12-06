"""One game: 51 trading rounds, then settlement.

Each round: reveal a card, hand out private packets, collect orders, clear in
two phases (clearing.py), publish the round's market data.

Background traders:
- noise:         with prob. activation, a market order of 1..max_size, random side;
- momentum:      with prob. activation, a market order of sensitivity x (rises - falls)
                 of the published price over the last `lookback` rounds (a round with
                 no trade repeats the last price);
- reversal:      the same with the sign flipped;
- market_maker:  a bid and an ask of `size` units around public card value:
                 half-spread h = max(min_half_spread, k x public sd),
                 centre = public value - h x inventory / lean;
- informed:      the market maker's rule around its own value (private value while it
                 holds a packet, public value otherwise). Packets show the next
                 packet_min..packet_max cards.
Noise, momentum and reversal orders trade only within public value +/- X (market.cap).
Only informed traders and student bots receive private packets.
"""
from dataclasses import dataclass, field
import math

from .cards import DECK, PrivateCard, payoff, stream, valuation
from .clearing import HALF_CENTS, Quote, Take, clear
from .interface import (ExecutionReport, Fill, GameEnd, MarketOrder, MarketRound, Observation,
                        Order, Rules)
from .market import Market

ROUNDS = 51


def to_dollars(hc):
    return None if hc is None else hc / HALF_CENTS


@dataclass
class Agent:
    id: str
    kind: str                 # noise, momentum, reversal, market_maker, informed or student
    spec: object = None       # market.Bot for background bots, Strategy for students
    signal_probability: float = 0.05
    cash: int = 0             # half-cents
    inventory: int = 0
    packet: tuple = ()
    history: list = field(default_factory=list)     # this agent's view of the published data
    activation: tuple = ()
    signal_draws: tuple = ()
    noise_draws: tuple = ()

    @property
    def student(self):
        return self.kind == 'student'


@dataclass(frozen=True)
class GameResult:
    seed: int
    payoff: int
    agents: dict              # id -> dict(kind, cash, inventory, pnl)
    rounds: list | None = None   # full per-round record when record=True


class Game:
    def __init__(self, market: Market, seed: int, students: dict, *, salt: str = '', record=False):
        """students: {agent id: Strategy}. Background draws depend only on
        (salt, seed, agent id), so two policies run on the same seed face
        the same deck, packets and bot activations (paired comparisons)."""
        self.market, self.seed, self.record = market, seed, record
        self._key = (salt, seed) if salt else (seed,)
        deck = list(DECK)
        stream(*self._key, 'deck').shuffle(deck)
        self.deck = tuple(deck)
        self.tick = round(market.tick * 100) * 2          # tick in half-cents
        self.agents = {}
        for bot in market.bots:
            for _ in range(bot.count):
                n = sum(a.kind == bot.type for a in self.agents.values()) + 1
                self._add(Agent(f'{bot.type}_{n}', bot.type, bot,
                                bot.signal_probability if bot.type == 'informed' else 0.))
        for aid, strategy in students.items():
            if aid in self.agents:
                raise ValueError(f'student id {aid!r} is taken by a background bot')
            self._add(Agent(aid, 'student', strategy, market.signal_probability))
        self.rules = Rules(market.tick, market.inventory_limit, market.order_limit, market.price_min,
                           market.price_max, market.targets, market.signal_probability,
                           market.signal_horizon, market.population())
        self.round = 0
        self.prices = []          # published price by round; a round with no trade repeats the last
        self.log = [] if record else None
        self.result = None

    def _add(self, agent):
        rng = stream(*self._key, agent.id, 'activation')
        agent.activation = tuple(rng.random() for _ in range(ROUNDS))
        rng = stream(*self._key, agent.id, 'signal')
        agent.signal_draws = tuple(rng.random() for _ in range(ROUNDS))
        if agent.kind == 'informed':
            rng = stream(*self._key, agent.id, 'horizon')
            agent.horizon_draws = tuple(rng.randint(agent.spec.packet_min, agent.spec.packet_max)
                                        for _ in range(ROUNDS))
        if agent.kind == 'noise':
            rng = stream(*self._key, agent.id, 'noise')
            agent.noise_draws = tuple((rng.choice((-1, 1)), rng.randint(1, agent.spec.max_size))
                                      for _ in range(ROUNDS))
        self.agents[agent.id] = agent

    # ----- observations ---------------------------------------------------

    def observation(self, aid):
        a = self.agents[aid]
        return Observation(self.round, self.deck[:self.round], a.packet, to_dollars(a.cash), a.inventory,
                           tuple(a.history), self.rules)

    def start(self):
        """Call on_game_start for every student (round 0: nothing revealed)."""
        for a in self.agents.values():
            if a.student:
                a.spec.on_game_start(self.observation(a.id))

    def open_round(self):
        """Reveal the next card and hand out packets. Returns student observations."""
        self.round += 1
        t = self.round
        for a in self.agents.values():
            a.packet = tuple(p for p in a.packet if p.position > t)
            if not a.packet and a.signal_draws[t - 1] < a.signal_probability:
                horizon = a.horizon_draws[t - 1] if a.kind == 'informed' else self.market.signal_horizon
                last = min(52, t + horizon)
                a.packet = tuple(PrivateCard(p, self.deck[p - 1]) for p in range(t + 1, last + 1))
        return {aid: self.observation(aid) for aid, a in self.agents.items() if a.student}

    # ----- orders ---------------------------------------------------------

    def _price(self, dollars, down):
        """Dollars -> half-cents on the tick grid, rounded down (bids) or up (asks)."""
        x = dollars * HALF_CENTS
        if abs(x - round(x)) < 1e-6:
            x = round(x)
        steps = math.floor(x / self.tick) if down else math.ceil(x / self.tick)
        return steps * self.tick

    def _accept(self, agent, orders, cap=None):
        """Validate, clip to limits, round to the tick. Returns (quotes, takes, messages)."""
        m, msgs = self.market, []
        if orders is None:
            orders = []
        if not isinstance(orders, (list, tuple)) or len(orders) > 2 or \
                any(not isinstance(o, (Order, MarketOrder)) for o in orders):
            return [], [], ['rejected: send a list of up to two Order objects, or one MarketOrder']
        if any(isinstance(o, MarketOrder) for o in orders) and len(orders) > 1:
            return [], [], ['rejected: a market order must be your only order']
        sides = [o.side for o in orders]
        if len(set(sides)) != len(sides) or any(s not in ('buy', 'sell') for s in sides):
            return [], [], ['rejected: at most one buy and one sell']
        quotes, takes = [], []
        for o in orders:
            price = o.price if isinstance(o, Order) else o.bound
            if price is None:
                price = m.price_max if o.side == 'buy' else m.price_min
            try:
                qty, price = float(o.quantity), float(price)
            except (TypeError, ValueError):
                msgs.append(f'{o.side}: rejected, price and quantity must be numbers')
                continue
            if not (math.isfinite(qty) and math.isfinite(price)) or qty <= 0:
                msgs.append(f'{o.side}: rejected, quantity must be positive')
                continue
            if not m.price_min <= price <= m.price_max:
                msgs.append(f'{o.side}: rejected, price outside [{m.price_min}, {m.price_max}]')
                continue
            room = m.inventory_limit - agent.inventory if o.side == 'buy' else m.inventory_limit + agent.inventory
            n = int(min(qty, m.order_limit, room))
            if n < qty:
                msgs.append(f'{o.side}: quantity cut from {o.quantity:g} to {n} (order or inventory limit)')
            hc = self._price(price, down=o.side == 'buy')
            if cap is not None:
                hc = min(hc, cap[1]) if o.side == 'buy' else max(hc, cap[0])
            if n <= 0:
                continue
            if isinstance(o, Order):
                quotes.append(Quote(agent.id, o.side, hc, n))
            else:
                takes.append(Take(agent.id, o.side, hc, n))
        if len(quotes) == 2 and quotes[0].side == 'sell':
            quotes.reverse()
        if len(quotes) == 2 and quotes[0].price >= quotes[1].price:
            return [], [], msgs + ['rejected: your bid must be below your ask']
        return quotes, takes, msgs

    def _background(self, a):
        """Orders of one background bot this round (dollars; capped later)."""
        t, b = self.round, a.spec
        if a.kind == 'noise':
            side, size = a.noise_draws[t - 1]
            return [MarketOrder('buy' if side > 0 else 'sell', size)]
        if a.kind in ('momentum', 'reversal'):
            history = self.prices[-(b.lookback + 1):]
            if len(history) % 2 == 1 and len(history) > 1:      # an even number of changes could tie
                history = history[1:]
            signal = sum((y > x) - (y < x) for x, y in zip(history, history[1:]))
            if a.kind == 'reversal':
                signal = -signal
            size = int(abs(b.sensitivity * signal))
            return [MarketOrder('buy' if signal > 0 else 'sell', size)] if size else []
        # market maker and informed trader: quote around a value, leaning against inventory
        public = valuation(self.deck[:t], self.market.targets)
        value = valuation(self.deck[:t], self.market.targets, a.packet).mean if a.packet else public.mean
        half = max(b.min_half_spread, b.k * public.sd)
        centre = value - half * a.inventory / b.lean
        return [Order('buy', centre - half, b.size), Order('sell', centre + half, b.size)]

    # ----- one round --------------------------------------------------------

    def close_round(self, student_orders):
        """Collect background orders, clear, publish. student_orders: {id: orders}."""
        t, m = self.round, self.market
        public = valuation(self.deck[:t], m.targets)
        width = m.cap(t)
        cap = (self._price(public.mean - width, down=False), self._price(public.mean + width, down=True))
        quotes, takes, messages, active, submitted = [], [], {}, {}, {}
        for a in self.agents.values():
            if a.student:
                active[a.id] = True
                orders = student_orders.get(a.id, [])
            else:
                active[a.id] = a.activation[t - 1] < a.spec.activation
                orders = self._background(a) if active[a.id] else []
            capped = a.kind in ('noise', 'momentum', 'reversal')
            q, k, msgs = self._accept(a, orders, cap if capped else None)
            quotes += q
            takes += k
            messages[a.id] = msgs
            submitted[a.id] = (q, k)
        result = clear(quotes, takes, stream(*self._key, 'clearing', t))

        for trade in result.trades:
            a = self.agents[trade.agent]
            sign = 1 if trade.side == 'buy' else -1
            a.inventory += sign * trade.quantity
            a.cash -= sign * trade.quantity * trade.price
        assert sum(a.inventory for a in self.agents.values()) == 0
        assert sum(a.cash for a in self.agents.values()) == 0
        assert all(abs(a.inventory) <= m.inventory_limit for a in self.agents.values())

        vwap = result.vwap
        price = None if vwap is None else round(vwap / HALF_CENTS, 4)
        if price is not None:
            self.prices.append(price)
        elif self.prices:
            self.prices.append(self.prices[-1])
        for a in self.agents.values():
            others = [(side, p) for aid, side, p, _ in result.resting if aid != a.id]
            bids = [p for side, p in others if side == 'buy']
            asks = [p for side, p in others if side == 'sell']
            view = MarketRound(t, price, result.volume, result.buy_initiated, result.sell_initiated,
                               to_dollars(max(bids)) if bids else None, to_dollars(min(asks)) if asks else None)
            a.history.append(view)
            if a.student:
                q, k = submitted[a.id]
                accepted = tuple([Order(x.side, to_dollars(x.price), x.quantity) for x in q] +
                                 [MarketOrder(x.side, x.quantity, to_dollars(x.bound)) for x in k])
                fills = tuple(Fill(tr.side, tr.quantity, to_dollars(tr.price), tr.phase)
                              for tr in result.trades if tr.agent == a.id)
                a.spec.on_execution(ExecutionReport(t, accepted, fills, tuple(messages[a.id]),
                                                    to_dollars(a.cash), a.inventory, view))
        if self.log is not None:
            self.log.append(self._record(public, width, active, submitted, messages, result, price))

    def _record(self, public, width, active, submitted, messages, result, price):
        """Everything about one round, for replays and teaching (instructor view)."""
        t = self.round
        agents = {}
        for a in self.agents.values():
            q, k = submitted[a.id]
            v = valuation(self.deck[:t], self.market.targets, a.packet)
            agents[a.id] = dict(
                kind=a.kind, active=active[a.id], mean=v.mean, sd=v.sd,
                packet=[[p.position, p.card.label] for p in a.packet],
                quotes=[[x.side, to_dollars(x.price), x.quantity] for x in q],
                market=[[x.side, x.quantity, to_dollars(x.bound)] for x in k],
                fills=[[tr.side, tr.quantity, to_dollars(tr.price), tr.phase]
                       for tr in result.trades if tr.agent == a.id],
                messages=messages[a.id], cash=to_dollars(a.cash), inventory=a.inventory,
                best_bid=a.history[-1].best_bid, best_ask=a.history[-1].best_ask)
        return dict(round=t, card=self.deck[t - 1].label, target=t in self.market.targets,
                    public_mean=public.mean, public_sd=public.sd, cap=width,
                    phase1=dict(volume=result.phase1_volume, price=to_dollars(result.phase1_price),
                                range=None if result.phase1_range is None else [to_dollars(x) for x in result.phase1_range]),
                    resting=[[aid, side, to_dollars(p), n] for aid, side, p, n in result.resting],
                    price=price, volume=result.volume, buy_initiated=result.buy_initiated,
                    sell_initiated=result.sell_initiated, agents=agents)

    # ----- whole game ---------------------------------------------------------

    def settle(self):
        value = payoff(self.deck, self.market.targets)
        agents = {}
        for a in self.agents.values():
            pnl = to_dollars(a.cash + a.inventory * value * HALF_CENTS)
            agents[a.id] = dict(kind=a.kind, cash=to_dollars(a.cash), inventory=a.inventory, pnl=pnl)
            if a.student:
                a.spec.on_game_end(GameEnd(value, pnl, to_dollars(a.cash), a.inventory))
        self.result = GameResult(self.seed, value, agents, self.log)
        return self.result

    def play(self):
        self.start()
        while self.round < ROUNDS:
            observations = self.open_round()
            orders = {aid: self.agents[aid].spec.submit_orders(obs) for aid, obs in observations.items()}
            self.close_round(orders)
        return self.settle()
