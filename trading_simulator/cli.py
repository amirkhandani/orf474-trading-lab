"""Trading Lab command line.

  run      evaluate one or more bots on common seeds and print scores
  replay   write an HTML page that explains one game round by round
  data     export one row per decision to CSV
  encrypt  (instructor) encrypt a market JSON file
"""
import argparse
import json
import os
from pathlib import Path
import sys

from .evaluate import GAMMA, BotFile, compare, run_games, score
from .market import encrypt, load_market


def _overrides(items):
    out = {}
    for item in items:
        if '=' not in item:
            raise SystemExit(f'--set expects FIELD=VALUE, got {item!r}')
        key, raw = item.split('=', 1)
        try:
            out[key] = json.loads(raw)
        except json.JSONDecodeError:
            out[key] = raw
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m trading_simulator', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)

    def common(p, many=False):
        p.add_argument('bots' if many else 'bot', nargs='+' if many else None, help='bot file(s)')
        p.add_argument('--market', default='practice', help='practice (default), evaluation, or a file')
        p.add_argument('--set', nargs='+', default=[], metavar='FIELD=VALUE',
                       help='market overrides, e.g. cap.multiplier=2 bots.0.activation=0.5')
        p.add_argument('--params', type=Path, help='JSON file overriding the bot PARAMS')

    run = sub.add_parser('run', help='score bots on common seeds')
    common(run, many=True)
    run.add_argument('--games', type=int, default=1000)
    run.add_argument('--seed', type=int, default=0, help='first seed (seeds are consecutive)')
    run.add_argument('--workers', type=int, default=os.cpu_count() or 1)
    run.add_argument('--gamma', type=float, default=GAMMA, help='score = mean - gamma x variance')
    run.add_argument('--csv', type=Path, help='write per-game results here')
    run.add_argument('--isolate', action='store_true', help='run bots in separate processes (grading)')
    run.add_argument('--salt-file', type=Path, help=argparse.SUPPRESS)

    replay = sub.add_parser('replay', help='explain one game round by round (HTML)')
    common(replay)
    replay.add_argument('--seed', type=int, default=0)
    replay.add_argument('--output', type=Path, default=Path('replay.html'))

    data = sub.add_parser('data', help='export decision data to CSV')
    common(data)
    data.add_argument('--games', type=int, default=100)
    data.add_argument('--seed', type=int, default=0)
    data.add_argument('--output', type=Path, default=Path('decisions.csv'))

    enc = sub.add_parser('encrypt', help=argparse.SUPPRESS)
    enc.add_argument('source', type=Path)
    enc.add_argument('destination', type=Path)

    args = parser.parse_args(argv)
    if args.command == 'encrypt':
        args.destination.write_bytes(encrypt(json.loads(args.source.read_text())))
        print(f'wrote {args.destination}')
        return

    market = load_market(args.market, _overrides(args.set))
    params = json.loads(args.params.read_text()) if args.params else None

    if args.command == 'replay':
        from .replay import write_replay
        path, result = write_replay(BotFile(args.bot, params), market, args.seed, args.output)
        print(f'P&L {result.agents["student"]["pnl"]:.2f} on seed {args.seed}. Open {path} in a browser.')
        return
    if args.command == 'data':
        from .data import decision_data
        path, n = decision_data(BotFile(args.bot, params), market,
                                range(args.seed, args.seed + args.games), args.output)
        print(f'wrote {n} rows to {path}')
        return

    salt = args.salt_file.read_text().strip() if args.salt_file else ''
    seeds = range(args.seed, args.seed + args.games)
    print(f'{market.name} market · {args.games} games from seed {args.seed} · '
          f'score = mean − {args.gamma:g} × variance', file=sys.stderr)
    results = {}
    for i, bot in enumerate(args.bots):
        label = Path(bot).stem if args.bots.count(bot) == 1 else f'{Path(bot).stem}#{i + 1}'
        results[label] = run_games(BotFile(bot, params), market, seeds, workers=args.workers,
                                   salt=salt, isolate=args.isolate)
    print(f'\n{"bot":28} {"score":>9} {"± se":>7} {"mean P&L":>9} {"± se":>7} {"SD":>8}')
    for bot, rows in results.items():
        s = score([r['pnl'] for r in rows], args.gamma)
        print(f'{bot:28} {s["score"]:9.2f} {s["score_se"]:7.2f} {s["mean"]:9.2f} '
              f'{s["mean_se"]:7.2f} {s["sd"]:8.2f}')
    if len(results) > 1:
        first, *rest = results
        print(f'\nPaired score differences vs {first} (same seeds):')
        for bot in rest:
            c = compare([r['pnl'] for r in results[bot]], [r['pnl'] for r in results[first]], args.gamma)
            z = 'identical' if c['z'] is None else f'z = {c["z"]:.1f}'
            print(f'  {bot:26} {c["difference"]:+9.2f} ± {c["se"]:.2f}  ({z})')
    if not market.hidden:
        first = next(iter(results.values()))
        kinds = [k for k in first[0] if k.endswith('_pnl')]
        if kinds:
            print(f'\nBackground bots, mean P&L per game by type ({next(iter(results))} run):')
            for k in kinds:
                print(f'  {k[:-4]:14} {sum(r[k] for r in first) / len(first):9.2f}')
    if args.csv:
        import csv
        with open(args.csv, 'w', newline='') as handle:
            fields = ['bot'] + list(next(iter(results.values()))[0])
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for bot, rows in results.items():
                writer.writerows(dict(r, bot=bot) for r in rows)
        print(f'\nper-game results: {args.csv}')


if __name__ == '__main__':
    main()
