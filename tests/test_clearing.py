"""The clearing rules of instructor/market_rules_agreed.md."""
import random

from trading_simulator.clearing import Quote, Take, allocate, call_auction, clear


def d(x):
    """dollars -> half-cents"""
    return round(x * 200)


def book(*rows):
    return [Quote(agent, side, d(price), qty) for agent, side, price, qty in rows]


def test_agreed_worked_example():
    quotes = book(('b1', 'buy', 33.00, 10), ('b2', 'buy', 32.50, 5), ('b3', 'buy', 31.00, 5), ('b4', 'buy', 29.50, 8),
                  ('a1', 'sell', 30.50, 8), ('a2', 'sell', 32.00, 5), ('a3', 'sell', 33.50, 5), ('a4', 'sell', 34.00, 10))
    volume, price, span, trades = call_auction(quotes, random.Random(0))
    assert volume == 13 and price == d(32.25) and span == (d(32.00), d(32.50))
    filled = {t.agent: t.quantity for t in trades}
    assert filled == {'b1': 10, 'b2': 3, 'a1': 8, 'a2': 5}
    resting = {q.agent: q.remaining for q in quotes if q.remaining}
    assert resting['b2'] == 2   # rests at 32.50 after trading at 32.25; book is 32.50 / 33.50
    best_bid = max(q.price for q in quotes if q.side == 'buy' and q.remaining)
    best_ask = min(q.price for q in quotes if q.side == 'sell' and q.remaining)
    assert (best_bid, best_ask) == (d(32.50), d(33.50))


def test_single_crossing_pair_trades_at_midpoint():
    volume, price, _, _ = call_auction(book(('x', 'buy', 40, 5), ('y', 'sell', 32, 5)), random.Random(0))
    assert volume == 5 and price == d(36)


def test_no_cross_no_trade():
    volume, price, _, trades = call_auction(book(('x', 'buy', 31, 5), ('y', 'sell', 32, 5)), random.Random(0))
    assert volume == 0 and price is None and trades == []


def test_random_books_satisfy_auction_properties():
    rng = random.Random(1)
    for _ in range(2000):
        quotes = [Quote(f'{side}{i}', side, 2 * rng.randint(3000, 3050), rng.randint(1, 20))
                  for i in range(rng.randint(1, 6)) for side in ('buy', 'sell') if rng.random() < .8]
        if not quotes:
            continue
        volume, price, span, trades = call_auction(quotes, rng)
        bought = sum(t.quantity for t in trades if t.side == 'buy')
        sold = sum(t.quantity for t in trades if t.side == 'sell')
        assert bought == sold == volume
        # V* is the maximum executable volume over all prices
        best = max(min(sum(q.quantity for q in quotes if q.side == 'buy' and q.price >= p),
                       sum(q.quantity for q in quotes if q.side == 'sell' and q.price <= p))
                   for p in {q.price for q in quotes})
        assert volume == best
        if volume:
            assert price % 1 == 0 and span[0] <= price <= span[1]
            for t in trades:
                q = next(q for q in quotes if q.agent == t.agent)
                assert (q.price >= price) if t.side == 'buy' else (q.price <= price)   # own limit or better
        # the resting book is never crossed
        bids = [q.price for q in quotes if q.side == 'buy' and q.remaining]
        asks = [q.price for q in quotes if q.side == 'sell' and q.remaining]
        if bids and asks:
            assert max(bids) < min(asks)
        # price priority: a better-priced order is filled fully before a worse one fills at all
        for side in ('buy', 'sell'):
            filled = [q for q in quotes if q.side == side and q.remaining < q.quantity]
            unfilled = [q for q in quotes if q.side == side and q.remaining == q.quantity]
            for f in filled:
                for u in unfilled:
                    assert (f.price >= u.price) if side == 'buy' else (f.price <= u.price)


def test_allocate_is_proportional_and_exact():
    rng = random.Random(2)
    for _ in range(2000):
        claims = [(i, rng.randint(1, 20)) for i in range(rng.randint(1, 5))]
        total = rng.randint(0, sum(w for _, w in claims))
        shares = allocate(total, claims, rng)
        weight = sum(w for _, w in claims)
        assert sum(shares.values()) == total
        for k, w in claims:
            assert 0 <= shares[k] <= w
            assert abs(shares[k] - total * w / weight) < 1


def test_phase2_pays_the_quote_and_walks_the_book():
    quotes = book(('a1', 'sell', 33, 5), ('a2', 'sell', 34, 5))
    result = clear(quotes, [Take('t', 'buy', d(100), 8)], random.Random(0))
    taker = [(t.quantity, t.price) for t in result.trades if t.agent == 't']
    assert taker == [(5, d(33)), (3, d(34))]
    assert result.buy_initiated == 8 and result.volume == 8


def test_phase2_bound_stops_the_order():
    quotes = book(('a1', 'sell', 33, 5), ('a2', 'sell', 34, 5))
    result = clear(quotes, [Take('t', 'buy', d(33.5), 8)], random.Random(0))
    assert result.buy_initiated == 5


def test_phase2_scarce_liquidity_is_shared_by_size():
    quotes = book(('a', 'sell', 33, 6))
    result = clear(quotes, [Take('big', 'buy', d(100), 10), Take('small', 'buy', d(100), 5)], random.Random(0))
    got = {t.agent: t.quantity for t in result.trades if t.taker}
    assert got == {'big': 4, 'small': 2}


def test_phase2_tied_quotes_share_by_size():
    quotes = book(('q1', 'sell', 33, 10), ('q2', 'sell', 33, 20))
    result = clear(quotes, [Take('t', 'buy', d(100), 9)], random.Random(0))
    got = {t.agent: t.quantity for t in result.trades if not t.taker}
    assert got == {'q1': 3, 'q2': 6}


def test_market_orders_never_net_against_each_other():
    result = clear([], [Take('b', 'buy', d(100), 5), Take('s', 'sell', d(-10), 5)], random.Random(0))
    assert result.trades == []


def test_resting_book_is_what_phase2_faced():
    quotes = book(('x', 'buy', 33, 10), ('y', 'sell', 32, 4), ('z', 'sell', 35, 5))
    result = clear(quotes, [Take('t', 'sell', d(-10), 20)], random.Random(0))
    assert ('x', 'buy', d(33), 6) in result.resting       # 4 crossed in phase 1, 6 rest
    assert result.phase1_volume == 4 and result.sell_initiated == 6
