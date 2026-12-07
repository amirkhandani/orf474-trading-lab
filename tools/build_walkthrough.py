"""Build docs/WALKTHROUGH.html: the student guide (docs/GUIDE.md) as one offline
page, with a real recorded game replay and real simulation results.

    python -m pip install -e '.[docs]'
    python tools/build_walkthrough.py
"""
import argparse
import html
import math
from pathlib import Path
import re

import markdown

from trading_simulator import load_bot, load_market, run_games, score
from trading_simulator.evaluate import play_one
from trading_simulator.replay import page, replay_data

ROOT = Path(__file__).resolve().parents[1]
BOT = ROOT / 'bots' / 'mean_variance.py'


HERO = '<div class="hero-stage" id="hero"></div>'   # the opening animation, placed after the guide's intro text


def prepare(text):
    """Python-Markdown needs a blank line before a list and 4-space nesting."""
    out = []
    item = re.compile(r'^\s*([-*]|\d+\.)\s')
    for line in text.splitlines():
        indent = len(line) - len(line.lstrip(' '))
        if indent and indent % 2 == 0 and indent < 8 and item.match(line):
            line = ' ' * (indent * 2) + line.lstrip(' ')
        prev = out[-1] if out else ''
        if item.match(line) and prev.strip() and not item.match(prev) and not prev.startswith(' '):
            out.append('')
        out.append(line)
    return '\n'.join(out)


def dollars(x):
    return ('−$' if x < 0 else '$') + f'{abs(x):,.2f}'


def histogram_svg(pnls, bins=36):
    lo, hi = math.floor(min(pnls) / 10) * 10, math.ceil(max(pnls) / 10) * 10
    width = (hi - lo) / bins
    counts = [0] * bins
    for x in pnls:
        counts[min(bins - 1, int((x - lo) / width))] += 1
    W, H, L, B, T = 640, 210, 40, 26, 24
    top = max(counts)
    x = lambda v: L + (W - L - 10) * (v - lo) / (hi - lo)
    y = lambda c: T + (H - T - B) * (1 - c / top)
    parts = [f'<svg viewBox="0 0 {W} {H}" class="rp-chart" role="img" aria-label="Histogram of P&amp;L per game">']
    for i, c in enumerate(counts):
        left = lo + i * width
        cls = 's-loss' if left + width <= 0 else 's-gain'
        parts.append(f'<rect x="{x(left) + 0.5:.1f}" y="{y(c):.1f}" width="{x(left + width) - x(left) - 1:.1f}" '
                     f'height="{H - B - y(c):.1f}" class="{cls}"><title>${left:.0f} to ${left + width:.0f}: {c} games</title></rect>')
    step = 50 if hi - lo > 200 else 25
    for v in range(int(math.ceil(lo / step) * step), int(hi) + 1, step):
        parts.append(f'<text x="{x(v):.1f}" y="{H - 8}" class="rp-axis" text-anchor="middle">{"−" if v < 0 else ""}${abs(v)}</text>')
    mean = sum(pnls) / len(pnls)
    parts.append(f'<line x1="{x(mean):.1f}" x2="{x(mean):.1f}" y1="{T}" y2="{H - B}" class="rp-cursor"/>')
    parts.append(f'<text x="{x(mean):.1f}" y="{T - 8}" class="rp-axis" text-anchor="middle">mean ${mean:.0f}</text>')
    parts.append(f'<line x1="{L}" x2="{W - 10}" y1="{H - B}" y2="{H - B}" class="rp-zero"/></svg>')
    return ''.join(parts)


EXAMPLE_BIDS = [(33.00, 10), (32.50, 5), (31.00, 5), (29.50, 8)]    # the guide's worked example
EXAMPLE_ASKS = [(30.50, 8), (32.00, 5), (33.50, 5), (34.00, 10)]


def auction_svg(bids=EXAMPLE_BIDS, asks=EXAMPLE_ASKS):
    """Textbook supply and demand steps for the worked example: quantity across, price up."""
    W, H, L, R, T, B = 760, 340, 58, 110, 16, 40
    qmax = max(sum(q for _, q in bids), sum(q for _, q in asks)) + 2
    plo, phi = 29.0, 34.5
    x = lambda q: L + (W - L - R) * q / qmax
    y = lambda p: T + (H - T - B) * (phi - p) / (phi - plo)
    out = [f'<svg viewBox="0 0 {W} {H}" class="rp-chart auction" role="img" aria-label="Supply and demand in the worked example">']
    for p in range(30, 35):
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y(p):.1f}" y2="{y(p):.1f}" class="rp-grid"/>'
                   f'<text x="{L - 6}" y="{y(p) + 4:.1f}" class="rp-axis" text-anchor="end">${p:.0f}</text>')
    for q in range(0, qmax + 1, 5):
        out.append(f'<text x="{x(q):.1f}" y="{H - B + 16}" class="rp-axis" text-anchor="middle">{q}</text>')
    out.append(f'<line x1="{L}" x2="{W - R}" y1="{H - B}" y2="{H - B}" class="rp-zero"/>'
               f'<line x1="{L}" x2="{L}" y1="{T}" y2="{H - B}" class="rp-zero"/>'
               f'<text x="{(L + W - R) / 2:.0f}" y="{H - 6}" class="rp-axis-name" text-anchor="middle">quantity (units)</text>'
               f'<text x="14" y="{(T + H - B) / 2:.0f}" class="rp-axis-name" text-anchor="middle" transform="rotate(-90 14 {(T + H - B) / 2:.0f})">price</text>')

    def steps(orders, cls, label, dy):
        pts, q = [], 0
        for p, size in orders:
            pts += [(q, p), (q + size, p)]
            q += size
        d = 'M' + ' L'.join(f'{x(a):.1f},{y(b):.1f}' for a, b in pts)
        # vertical risers between levels are part of the step curve
        out.append(f'<path d="{d}" class="{cls}"/>')
        q = 0
        for p, size in orders:
            out.append(f'<text x="{x(q) + 3:.1f}" y="{y(p) + 14:.1f}" class="auction-lab">{size} at ${p:.2f}</text>')
            q += size
        last_q, last_p = pts[-1]
        out.append(f'<text x="{x(last_q) + 8:.1f}" y="{y(last_p) + 4:.1f}" class="auction-name {cls}-t">{label}</text>')

    steps(bids, 'auction-demand', 'demand (bids)', 0)
    steps(asks, 'auction-supply', 'supply (asks)', 0)
    # the crossing: 13 units, any price from $32.00 to $32.50, trade at $32.25
    out.append(f'<line x1="{x(13):.1f}" x2="{x(13):.1f}" y1="{y(32.5):.1f}" y2="{y(32.0):.1f}" class="auction-range"/>'
               f'<line x1="{x(13):.1f}" x2="{x(13):.1f}" y1="{y(32.0):.1f}" y2="{H - B}" class="auction-drop"/>'
               f'<circle cx="{x(13):.1f}" cy="{y(32.25):.1f}" r="5" class="auction-dot"/>'
               f'<line x1="{x(13):.1f}" y1="{y(32.25):.1f}" x2="{x(16.3):.1f}" y2="{y(32.25):.1f}" class="auction-drop"/>'
               f'<text x="{x(16.5):.1f}" y="{y(32.25) + 4:.1f}" class="auction-note">13 units trade at $32.25</text>'
               f'<text x="{x(16.5):.1f}" y="{y(32.25) + 19:.1f}" class="auction-sub">the middle of $32.00–$32.50</text></svg>')
    return ''.join(out)


def results_block(rows):
    pnls = [r['pnl'] for r in rows]
    s = score(pnls)
    loss = sum(p < 0 for p in pnls) / len(pnls)
    kinds = [('noise', 'Noise'), ('momentum', 'Momentum'), ('reversal', 'Reversal'),
             ('market_maker', 'Market maker'), ('informed', 'Informed')]
    bots = ''.join(f'<tr><td>{label}</td><td class="num">{dollars(sum(r[k + "_pnl"] for r in rows) / len(rows))}</td></tr>'
                   for k, label in kinds)
    return f'''
<div class="results">
  <figure class="rp-card"><figcaption><b>P&amp;L per game</b>, {s["games"]:,} practice-market games</figcaption>{histogram_svg(pnls)}</figure>
  <div>
    <table class="rp-table"><tbody>
      <tr><td>Mean P&amp;L per game</td><td class="num">${s["mean"]:.2f} ± {s["mean_se"]:.2f}</td></tr>
      <tr><td>Standard deviation</td><td class="num">${s["sd"]:.2f}</td></tr>
      <tr><td>Games with a loss</td><td class="num">{loss:.0%}</td></tr>
      <tr><td><b>Score</b> = mean − 0.01 × variance</td><td class="num"><b>{s["score"]:.2f} ± {s["score_se"]:.2f}</b></td></tr>
    </tbody></table>
    <h4>Mean P&amp;L per game of the other traders</h4>
    <table class="rp-table"><tbody>{bots}</tbody></table>
    <p class="rp-muted">The market is zero-sum: everyone's P&amp;L adds to zero in every game.</p>
    <p class="rp-muted">How to read these numbers: each ± is one standard error, roughly SD / √games, so it shrinks as you run more games.
    The score is the mean minus 0.01 × SD²: here ${s["mean"]:.2f} − 0.01 × ${s["sd"]:.2f}² = {s["score"]:.2f}.</p>
  </div>
</div>'''


def _round(x, digits=2):
    return f'{x:.{digits}f}' if isinstance(x, float) else repr(x)


def _obj(o, digits=2):
    """A dataclass as Python-style text, with floats rounded (to cents by default)."""
    fields = ', '.join(f'{k}={_round(getattr(o, k), digits)}' for k in o.__dataclass_fields__)
    return f'{type(o).__name__}({fields})'


def trace_block(market, seed, round_):
    """What the starting bot sees, sends and gets back in one real round."""
    log = {}

    class Tracer:
        def __init__(self, inner):
            self.inner = inner

        def on_game_start(self, obs):
            self.inner.on_game_start(obs)

        def submit_orders(self, obs):
            orders = self.inner.submit_orders(obs)
            if obs.round in (round_, round_ + 1):
                log[obs.round] = dict(obs=obs, orders=orders)
            return orders

        def on_execution(self, report):
            if report.round == round_:
                log['report'] = report

        def on_game_end(self, result):
            pass

    bot = load_bot(BOT)
    play_one(market, seed, lambda rng: Tracer(bot(rng)))
    obs, orders, report, nxt = log[round_]['obs'], log[round_]['orders'], log['report'], log[round_ + 1]['obs']
    value = obs.valuation()
    lam, h = 0.005, 1.0
    res = value.mean - lam * value.variance * obs.inventory
    cards = ', '.join(c.label for c in obs.revealed[-3:])
    lines = [
        f'# 1. Before deciding: the Observation passed to submit_orders in round {round_}',
        f'obs.round              {obs.round}                  # card {obs.round} ({obs.revealed[-1].label}) was just revealed',
        f'obs.revealed[-3:]      ({cards})',
        f'obs.private_cards      {obs.private_cards}' + ('                  # no packet this round' if not obs.private_cards else ''),
        f'obs.cash               {obs.cash:.2f}',
        f'obs.inventory          {obs.inventory}',
        f'obs.valuation()        Valuation(mean={value.mean:.2f}, variance={value.variance:.2f})',
        f'obs.market[-1]         {_obj(obs.market[-1])}',
        '',
        '# 2. The MV bot\'s arithmetic (risk_aversion 0.005, half_spread 1.00, size 10)',
        f'reservation = {value.mean:.2f} − 0.005 × {value.variance:.2f} × ({obs.inventory}) = {res:.2f}',
        f'returns  {", ".join(_obj(o, 4) for o in orders)}',
        '',
        f'# 3. After the round: the ExecutionReport passed to on_execution',
        f'report.orders          ({", ".join(_obj(o) for o in report.orders)})   # bid rounded down, ask up',
    ] + [f'report.fills[{i}]        {_obj(f)}' for i, f in enumerate(report.fills)] + [
        f'report.messages        {report.messages}',
        f'report.cash            {report.cash:.2f}',
        f'report.inventory       {report.inventory}',
        f'report.market          {_obj(report.market)}',
        '',
        f'# 4. Next round: the same facts arrive in the new Observation',
        f'obs.round              {nxt.round}                  # card {nxt.round} ({nxt.revealed[-1].label}) was just revealed',
        f'obs.cash, obs.inventory  {nxt.cash:.2f}, {nxt.inventory}',
        f'obs.market[-1]         {_obj(nxt.market[-1])}',
        f'obs.valuation().mean   {nxt.valuation().mean:.2f}',
    ]
    return f'<pre class="code"><code>{html.escape(chr(10).join(lines))}</code></pre>'


def sections(body):
    """Split rendered HTML at h2 headings; return (intro, [(id, title, html)])."""
    pieces = re.split(r'(<h2>.*?</h2>)', body)
    intro, out = pieces[0], []
    for i in range(1, len(pieces), 2):
        title = re.sub('<.*?>', '', pieces[i])
        slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
        out.append((slug, title, f'<h2 id="{slug}">{pieces[i][4:-5]}</h2>' + pieces[i + 1]))
    return intro, out


DRAFT = ('<p class="draft"><b>Draft for instructors.</b> The schedule, deliverables, market parameters and '
         'grading details are all provisional.</p>')


def build(output, games, seed, start=1, draft=True):
    market = load_market('practice')
    print(f'simulating {games} practice games...', flush=True)
    rows = run_games(str(BOT), market, range(games), workers=8)
    result = play_one(market, seed, load_bot(BOT), record=True)
    replay = replay_data(result, market, 'Starting MV bot')
    replay['start'] = start

    text = prepare((ROOT / 'docs' / 'GUIDE.md').read_text())
    body = markdown.markdown(text, extensions=['tables', 'fenced_code'])
    body = body.replace('<!-- replay -->', '<div id="replay"></div>')
    body = body.replace('<!-- results -->', results_block(rows))
    body = body.replace('<!-- auction -->', '<figure class="auction-fig">' + auction_svg() + '</figure>')
    body = body.replace('<!-- trace -->', trace_block(market, seed, 11))
    body = body.replace('<!-- template -->', f'<pre class="code"><code>{html.escape(BOT.read_text())}</code></pre>')
    intro, parts = sections(body)
    intro = f'<header class="hero">{DRAFT if draft else ""}{intro.strip()}{HERO}</header>'
    nav = ''.join(f'<a href="#{slug}">{html.escape(title)}</a>' for slug, title, _ in parts)
    content = intro + ''.join(f'<section>{part}</section>' for _, _, part in parts)
    shell = f'''
<aside class="nav"><a class="brand" href="#top"><span>T</span>Trading Lab<small>ORF 474</small></a>{nav}
<p class="foot">Built from the Trading Lab engine; the replay and results are real simulations.</p></aside>
<main class="guide" id="top">{content}</main>
<script>window.addEventListener("DOMContentLoaded",()=>{{const d=JSON.parse(document.getElementById("data").textContent);
mountHeroResponsive(document.getElementById("hero"),d);mountReplay(document.getElementById("replay"),d);}})</script>'''
    css = (ROOT / 'tools' / 'guide.css').read_text()
    hero = (ROOT / 'tools' / 'hero.js').read_text()
    Path(output).write_text(page('Trading Lab · ORF 474', shell, replay, extra_css=css, extra_js=hero))
    print(f'wrote {output} ({Path(output).stat().st_size / 1e6:.1f} MB)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=str(ROOT / 'docs' / 'WALKTHROUGH.html'))
    parser.add_argument('--games', type=int, default=2000)
    parser.add_argument('--seed', type=int, default=17, help='seed of the replayed game')
    parser.add_argument('--start', type=int, default=10, help='round the replay opens on')
    parser.add_argument('--final', action='store_true', help='leave out the draft banner (the student version)')
    args = parser.parse_args()
    build(args.output, args.games, args.seed, args.start, draft=not args.final)
