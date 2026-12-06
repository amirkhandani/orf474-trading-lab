"""Write a standalone HTML replay of one game: every round, both clearing
phases, the book and what was published. On the evaluation market (hidden)
the replay shows only what your own bot could see."""
import json
from pathlib import Path

from .evaluate import _factory, as_spec, play_one
from .market import load_market

WEB = Path(__file__).parent / 'web'


def replay_data(result, market, label='Your bot'):
    rounds = result.rounds
    agents = result.agents
    if market.hidden:
        rounds = [dict(r, agents={'student': r['agents']['student']},
                       resting=[x for x in r['resting'] if x[0] == 'student'])
                  for r in rounds]
        agents = {'student': agents['student']}
    return dict(market=market.name, hidden=market.hidden, seed=result.seed, bot=label,
                payoff=result.payoff, targets=list(market.targets), rounds=rounds, final=agents)


def page(title, body, data, *, extra_css='', extra_js=''):
    """A self-contained HTML page around the replay viewer."""
    css = (WEB / 'replay.css').read_text() + extra_css
    js = (WEB / 'replay.js').read_text() + extra_js
    blob = json.dumps(data, separators=(',', ':'), allow_nan=False).replace('<', '\\u003c')
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{css}</style></head><body>{body}'
            f'<script id="data" type="application/json">{blob}</script><script>{js}</script></body></html>')


def write_replay(bot, market='practice', seed=0, output='replay.html', *, params=None, label=None):
    market = load_market(market) if isinstance(market, str) else market
    spec = as_spec(bot)
    if params is not None and hasattr(spec, 'path'):
        spec = type(spec)(spec.path, params)
    result = play_one(market, seed, _factory(spec), record=True)
    label = label or (Path(spec.path).stem if hasattr(spec, 'path') else 'Your bot')
    data = replay_data(result, market, label)
    body = ('<main class="rp-page"><div id="replay"></div></main>'
            '<script>window.addEventListener("DOMContentLoaded",()=>'
            'mountReplay(document.getElementById("replay"),JSON.parse(document.getElementById("data").textContent)))</script>')
    Path(output).write_text(page(f'Trading Lab replay: {label}, seed {seed}', body, data))
    return Path(output), result
