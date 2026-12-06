"""Game-level guarantees: accounting, paired seeds, the bots' rules, tools."""
from pathlib import Path

import pytest

from trading_simulator import (Game, MarketOrder, Order, Strategy, TradingEnv, compare, load_market,
                               quotes, run_games, score)
from trading_simulator.cards import TARGETS, payoff, valuation
from trading_simulator.evaluate import load_bot
from trading_simulator.market import encrypt, from_dict
from trading_simulator.replay import replay_data

ROOT = Path(__file__).resolve().parents[1]
MV = ROOT / 'bots' / 'mean_variance.py'
PRACTICE = load_market('practice')


class Quoter(Strategy):
    """Quotes a fixed half-spread around its own value."""
    def __init__(self, half=0.5, size=10):
        self.half, self.size = half, size

    def submit_orders(self, obs):
        return quotes(obs.valuation().mean, self.half, self.size)


def make_quoter(rng):
    return Quoter()


def play(strategy, seed=1, market=PRACTICE, **kw):
    return Game(market, seed, {'student': strategy}, record=True, **kw).play()


def test_payoff_and_zero_sum():
    result = play(Quoter())
    game = Game(PRACTICE, 1, {'student': Strategy()})
    assert result.payoff == payoff(game.deck)
    assert abs(sum(a['pnl'] for a in result.agents.values())) < 1e-9
    assert sum(a['inventory'] for a in result.agents.values()) == 0


def test_valuation_matches_brute_force_moments():
    from trading_simulator.cards import DECK
    v = valuation(())
    values = [c.value for c in DECK]
    mean = sum(values) / 52
    assert abs(v.mean - 5 * mean) < 1e-9
    assert abs(v.sd - 6.76) < 0.01
    assert valuation(tuple(DECK[:51])).variance == 0


def test_same_seed_same_game_and_salt_changes_it():
    a, b = play(Quoter()), play(Quoter())
    assert a == b
    assert Game(PRACTICE, 1, {}, salt='secret').deck != Game(PRACTICE, 1, {}).deck


def test_draws_do_not_depend_on_the_student_policy():
    """Paired comparisons: deck, packets and bot activations are the same whatever the student does."""
    quiet, busy = play(Strategy()), play(Quoter(0.1, 20))
    for r1, r2 in zip(quiet.rounds, busy.rounds):
        assert r1['card'] == r2['card']
        for aid in r1['agents']:
            assert r1['agents'][aid]['active'] == r2['agents'][aid]['active']
            assert r1['agents'][aid]['packet'] == r2['agents'][aid]['packet']


def test_best_quotes_exclude_your_own():
    result = play(Quoter(0.01, 1))     # always the best quote
    for r in result.rounds:
        others = [x for x in r['resting'] if x[0] != 'student']
        bids = [p for _, side, p, _ in others if side == 'buy']
        me = r['agents']['student']
        assert me['best_bid'] == (max(bids) if bids else None)


def test_background_market_orders_stay_within_the_cap():
    for seed in range(20):
        for r in play(Quoter(0.05, 20), seed).rounds:
            for aid, a in r['agents'].items():
                if a['kind'] in ('noise', 'momentum', 'reversal'):
                    for side, q, price, phase in a['fills']:
                        # buy no higher than value + X, sell no lower than value - X
                        if side == 'buy':
                            assert price <= r['public_mean'] + r['cap'] + 1e-9
                        else:
                            assert price >= r['public_mean'] - r['cap'] - 1e-9


def test_market_maker_quotes_lean_against_inventory():
    bot = next(b for b in PRACTICE.bots if b.type == 'market_maker')
    checked = 0
    pairs = [p for seed in range(5) for rounds in [play(Quoter(0.05, 20), seed).rounds]
             for p in zip(rounds, rounds[1:])]
    for prev, r in pairs:
        a = r['agents']['market_maker_1']
        if len(a['quotes']) == 2 and prev['agents']['market_maker_1']['inventory']:
            inv = prev['agents']['market_maker_1']['inventory']
            half = max(bot.min_half_spread, bot.k * a['sd'])
            mid = (a['quotes'][0][1] + a['quotes'][1][1]) / 2
            assert abs(mid - (a['mean'] - half * inv / bot.lean)) <= 0.011
            assert a['quotes'][0][2] == a['quotes'][1][2] == min(bot.size, 100 - abs(inv)) or \
                abs(inv) + bot.size <= 100
            checked += 1
    assert checked > 5


def test_momentum_and_reversal_read_the_published_price():
    game = Game(PRACTICE, 1, {})
    game.round = 30
    game.prices = [29.0] * 5 + [30.0, 31.0, 32.0, 31.5, 33.0, 33.5, 34.0, 33.0, 34.0, 35.0, 36.0, 36.5]
    mom = next(a for a in game.agents.values() if a.kind == 'momentum')
    rev = next(a for a in game.agents.values() if a.kind == 'reversal')
    assert mom.spec.lookback == 11 and rev.spec.lookback == 3
    # momentum, last 11 changes: 9 rises, 2 falls -> +7 x sensitivity 2 = 14 units
    assert game._background(mom) == [MarketOrder('buy', 14)]
    # reversal, last 3 changes: 3 rises -> sells 3 x sensitivity 3 = 9 units
    assert game._background(rev) == [MarketOrder('sell', 9)]
    game.prices.append(36.0)   # last 3: +1, +0.5, -0.5 -> net +1 -> reversal sells 3
    assert game._background(rev) == [MarketOrder('sell', 3)]
    # an odd lookback never ties, so an active trend trader always trades
    for a in (-1, 1):
        for b in (-1, 1):
            for c in (-1, 1):
                game.prices = [30.0, 30.0 + a, 30.0 + a + b, 30.0 + a + b + c]
                assert game._background(rev)
    # early in the game an even number of changes could tie: the oldest is dropped
    game.prices = [30.0, 31.0, 30.5]
    assert game._background(rev) == [MarketOrder('buy', 3)]


def test_a_round_without_trades_repeats_the_last_price():
    for seed in range(5):
        game = Game(PRACTICE, seed, {'student': Strategy()}, record=True)
        expected, last = [], None
        for r in game.play().rounds:
            last = r['price'] if r['price'] is not None else last
            if last is not None:
                expected.append(last)
        assert game.prices == expected


def test_order_validation():
    game = Game(PRACTICE, 1, {'student': Strategy()})
    me = game.agents['student']
    assert game._accept(me, [Order('buy', 33, 5), Order('sell', 32, 5)])[0] == []          # crossed own quotes
    assert game._accept(me, [MarketOrder('buy', 5), Order('sell', 32, 5)])[0] == []        # market + limit
    me.inventory = 95
    q, _, msgs = game._accept(me, [Order('buy', 30, 20), Order('sell', 35, 50)])
    assert [x.quantity for x in q] == [5, 20] and len(msgs) == 2
    q, _, _ = game._accept(me, [Order('buy', 30.019, 1), Order('sell', 30.021, 1)])
    assert [x.price for x in q] == [round(30.01 * 200), round(30.03 * 200)]   # bid rounds down, ask up


def test_parallel_matches_serial_and_isolation_matches_in_process():
    seeds = range(40)
    serial = run_games(MV, PRACTICE, seeds)
    parallel = run_games(MV, PRACTICE, seeds, workers=4)
    isolated = run_games(MV, PRACTICE, seeds[:10], isolate=True)
    assert serial == parallel
    assert isolated == serial[:10]


def test_bot_cannot_reach_the_game_when_isolated(tmp_path):
    spy = tmp_path / 'spy.py'
    spy.write_text('import sys\nfrom trading_simulator import Strategy\n'
                   'class S(Strategy):\n'
                   '    def submit_orders(self, obs):\n'
                   '        frame = sys._getframe(1)\n'
                   '        assert "self" not in frame.f_locals or not hasattr(frame.f_locals["self"], "deck")\n'
                   '        return []\n'
                   'def make_strategy(rng):\n    return S()\n')
    with pytest.raises(AssertionError):
        run_games(spy, PRACTICE, range(1))                    # in-process: the frame above is the game
    assert len(run_games(spy, PRACTICE, range(2), isolate=True)) == 2


def test_env_rewards_add_up_to_the_pnl_of_the_same_game():
    env, quoter = TradingEnv(PRACTICE), Quoter()
    obs, total, done = env.reset(seed=5), 0.0, False
    while not done:
        obs, reward, done, info = env.step(quoter.submit_orders(obs))
        total += reward
    expected = run_games(make_quoter, PRACTICE, [5])[0]['pnl']
    assert abs(total - info['pnl']) < 1e-9 and abs(info['pnl'] - expected) < 1e-9


def test_encrypted_market_round_trip_and_hidden_replay(tmp_path):
    data = PRACTICE.to_dict()
    assert from_dict(data) == PRACTICE
    path = tmp_path / 'secret.market'
    path.write_bytes(encrypt(data))
    assert b'market_maker' not in path.read_bytes()
    hidden = load_market(str(path))
    assert hidden.hidden and hidden.bots == PRACTICE.bots
    with pytest.raises(ValueError):
        load_market(str(path), {'cap.multiplier': 2})
    result = play(Quoter(), market=hidden)
    view = replay_data(result, hidden)
    assert all(set(r['agents']) == {'student'} for r in view['rounds'])
    assert all(x[0] == 'student' for r in view['rounds'] for x in r['resting'])
    assert 'market_maker_pnl' not in run_games(make_quoter, hidden, [1, 2])[0]


def test_overrides_and_published_markets():
    m = load_market('practice', {'cap.multiplier': 2, 'bots.0.activation': 0.6})
    assert m.cap(1) == 4.0 and m.bots[0].activation == 0.6
    ev = load_market('evaluation')
    assert ev.hidden and ev.population() == PRACTICE.population()
    assert [b.type for b in ev.bots] == [b.type for b in PRACTICE.bots]


def test_score_and_paired_compare():
    s = score([1.0, 3.0, 5.0], gamma=0.5)
    assert s['mean'] == 3 and abs(s['score'] - (3 - 0.5 * 4)) < 1e-12
    c = compare([2.0, 4.0, 6.0], [1.0, 3.0, 5.0], gamma=0.0)
    assert abs(c['difference'] - 1) < 1e-12 and c['se'] == 0


def test_bot_template_and_params_override():
    factory = load_bot(MV, {'size': 3})
    orders = factory(None).submit_orders(Game(PRACTICE, 1, {'student': Strategy()}).open_round()['student'])
    assert [o.quantity for o in orders] == [3, 3]
    with pytest.raises(ValueError):
        load_bot(MV, {'nonsense': 1})


def test_only_informed_traders_and_students_get_packets():
    for seed in range(10):
        for r in play(Strategy(), seed).rounds:
            for aid, a in r['agents'].items():
                if a['kind'] not in ('informed', 'student'):
                    assert a['packet'] == []


def test_informed_packets_have_random_lengths_in_range():
    bot = next(b for b in PRACTICE.bots if b.type == 'informed')
    lengths = set()
    for seed in range(30):
        g = Game(PRACTICE, seed, {})
        had = False
        for _ in range(51):
            g.open_round()
            a = g.agents['informed_1']
            if a.packet and not had and a.packet[-1].position < 52:     # a new packet, not cut by the deck end
                lengths.add(len(a.packet))
            had = bool(a.packet)
            g.close_round({})
    assert lengths <= set(range(bot.packet_min, bot.packet_max + 1)) and len(lengths) >= 5


def test_informed_trader_quotes_like_the_market_maker_around_its_own_value():
    bot = next(b for b in PRACTICE.bots if b.type == 'informed')
    checked = with_packet = 0
    for seed in range(10):
        inv = 0
        for r in play(Quoter(0.5, 10), seed).rounds:
            a = r['agents']['informed_1']
            value = a['mean'] if a['packet'] else r['public_mean']
            half = max(bot.min_half_spread, bot.k * r['public_sd'])
            centre = value - half * inv / bot.lean
            quotes = {side: (price, q) for side, price, q in a['quotes']}
            assert a['market'] == []
            if 'buy' in quotes:
                assert centre - half - 0.011 <= quotes['buy'][0] <= centre - half + 1e-9
                assert quotes['buy'][1] == min(bot.size, 100 - inv)
            if 'sell' in quotes:
                assert centre + half - 1e-9 <= quotes['sell'][0] <= centre + half + 0.011
                assert quotes['sell'][1] == min(bot.size, 100 + inv)
            checked += 1
            with_packet += bool(a['packet'])
            inv = a['inventory']
    assert checked > 400 and with_packet > 50
