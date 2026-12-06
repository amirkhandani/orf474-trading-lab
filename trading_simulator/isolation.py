"""Run a submitted bot in its own process, for grading.

The game process holds the deck and the other bots; the bot process only
ever receives Observation, ExecutionReport and GameEnd objects. Replies from
the bot process are plain JSON, never pickles, so bot code cannot run inside
the game process.
"""
import json
import multiprocessing
import random

from .interface import MarketOrder, Order, Strategy


def _encode(orders):
    out = []
    for o in orders or []:
        if isinstance(o, MarketOrder):
            out.append(dict(type='market', side=o.side, quantity=o.quantity, bound=o.bound))
        elif isinstance(o, Order):
            out.append(dict(type='limit', side=o.side, price=o.price, quantity=o.quantity))
        else:
            out.append(dict(type='invalid'))
    return json.dumps(out)


def _decode(text):
    orders = []
    for d in json.loads(text):
        if not isinstance(d, dict) or d.get('type') not in ('market', 'limit'):
            orders.append(None)
        elif d['type'] == 'market':
            orders.append(MarketOrder(str(d['side']), d['quantity'], d['bound']))
        else:
            orders.append(Order(str(d['side']), d['price'], d['quantity']))
    return orders


def _serve(connection, spec):
    from .evaluate import _factory
    factory, strategy = _factory(spec), None
    while True:
        command, payload = connection.recv()
        try:
            if command == 'stop':
                return
            if command == 'new':
                rng = random.Random()
                rng.setstate(payload)
                strategy = factory(rng)
                connection.send_bytes(b'ok')
            elif command == 'start':
                strategy.on_game_start(payload)
            elif command == 'orders':
                connection.send_bytes(_encode(strategy.submit_orders(payload)).encode())
            elif command == 'execution':
                strategy.on_execution(payload)
            elif command == 'end':
                strategy.on_game_end(payload)
        except Exception as error:  # report, then keep serving
            connection.send_bytes(json.dumps({'error': f'{type(error).__name__}: {error}'}).encode())
            if command in ('new', 'orders'):
                continue


class _Proxy(Strategy):
    def __init__(self, owner):
        self.owner = owner

    def on_game_start(self, observation):
        self.owner.send('start', observation)

    def submit_orders(self, observation):
        return _decode(self.owner.ask('orders', observation))

    def on_execution(self, report):
        self.owner.send('execution', report)

    def on_game_end(self, result):
        self.owner.send('end', result)


class IsolatedBot:
    def __init__(self, spec):
        context = multiprocessing.get_context('spawn')
        self.connection, child = context.Pipe()
        self.process = context.Process(target=_serve, args=(child, spec), daemon=True)
        self.process.start()

    def send(self, command, payload):
        self.connection.send((command, payload))
        if self.connection.poll():          # a hook raised: surface it now
            self._check(self.connection.recv_bytes())

    def ask(self, command, payload):
        self.connection.send((command, payload))
        return self._check(self.connection.recv_bytes())

    @staticmethod
    def _check(reply):
        text = reply.decode()
        if text.startswith('{'):
            raise RuntimeError('bot raised ' + json.loads(text)['error'])
        return text

    def new_game(self, rng):
        self.ask('new', rng.getstate())
        return _Proxy(self)

    def close(self):
        try:
            self.connection.send(('stop', None))
        except (BrokenPipeError, OSError):
            pass
        self.process.join(timeout=5)
        if self.process.is_alive():
            self.process.kill()
