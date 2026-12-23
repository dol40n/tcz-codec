"""Wins and losses of TCZ series against the best exact rival of N1, per set and block.

Advantage = 100 * (1 - TCZ bytes / best rival bytes), on the same reduced input. The TCZ total is the N1
TCZ archive with its payload replaced by the series' file (rules and corrections are the same). Rivals:
Pcodec, Pcodec with the TCZ grid, Zstd with a dictionary, OpenZL, Parquet; Virtual is left out (no block).
"""
import argparse
import csv
import statistics
from pathlib import Path

N1 = Path(__file__).resolve().parents[2]/'docs/results/n1/summary.csv'
RIVALS = ('pco', 'pco_grid', 'zstd_dict', 'openzl', 'parquet')
CONTROLS = {'white', 'walk'}


def n1_table() -> tuple[dict, dict]:
    rivals, framing = {}, {}
    with N1.open() as f:
        for r in csv.DictReader(f):
            if r['mode'] != 'reduced' or r['block'] == 'native':
                continue
            key = (r['case'], int(r['block']))
            if r['codec'] == 'tcz':
                framing[key] = int(r['bytes']) - int(r['payload_bytes'])
            elif r['codec'] in RIVALS:
                rivals.setdefault(key, {})[r['codec']] = (int(r['bytes']), r['exact_repeats'] == r['samples_with_size'])
    return rivals, framing


def series(path: Path, mode: str, level: int) -> dict:
    with (path/'summary.csv').open() as f:
        return {(r['case'], int(r['block'])): int(r['bytes']) for r in csv.DictReader(f)
                if r['mode'] == mode and int(r['level']) == level}


def board(paths: list[Path], labels: list[str], mode: str = 'linear', level: int = 19) -> str:
    rivals, framing = n1_table()
    runs = [series(p, mode, level) for p in paths]
    lines = [f'Mode `{mode}`, Zstd-{level}. Gain = 100 * (1 - TCZ / best exact competitor); plus means TCZ is smaller.',
             '', '| Set | Block | Best competitor | Bytes | ' + ' | '.join(f'{x}, bytes | {x}, %' for x in labels) + ' |',
             '|---|---:|---|---:|' + '---:|---:|' * len(labels)]
    gains = {(b, i): [] for b in (256, 4096) for i in range(len(runs))}
    for key in sorted(rivals, key=lambda k: (k[1], k[0])):
        exact = {k: v for k, (v, ok) in rivals[key].items() if ok}
        note = '' if len(exact) == len(rivals[key]) else ' *'
        note += ' (control)' if key[0] in CONTROLS else ''
        name = min(exact, key=exact.get)
        cells = []
        for i, run in enumerate(runs):
            if key not in run:
                cells.append('— | —')
                continue
            total = run[key] + framing[key]
            gain = 100 * (1 - total / exact[name])
            if not note:
                gains[(key[1], i)].append(gain)
            cells.append(f'{total:,} | '.replace(',', ' ') + f'{gain:+.2f}')
        lines.append(f'| {key[0]}{note} | {key[1]} | {name} | {exact[name]:,} | '.replace(',', ' ') + ' | '.join(cells) + ' |')
    lines += ['', '| Block | ' + ' | '.join(labels) + ' |', '|---|' + '---|' * len(labels)]
    for b in (256, 4096):
        cells = []
        for i in range(len(runs)):
            g = gains[(b, i)]
            cells.append((f'median {statistics.median(g):+.2f}%' + f', wins {sum(x > 0 for x in g)} of {len(g)}') if g else '—')
        lines.append(f'| {b} | ' + ' | '.join(cells) + ' |')
    lines += ['', '\\* Some competitors did not restore this set exactly in N1 (the shared normalisation lost the sign of a zero); '
              'it is compared with the exact ones only and is not in the median. Controls (white noise, random walk) are not in the median.']
    return '\n'.join(lines) + '\n'


def resources(path: Path, mode: str = 'linear', level: int = 19) -> str:
    """Python cost per set: MB/s of input (8 bytes per value) over CPU seconds, peak RSS of the process."""
    with (path/'summary.csv').open() as f:
        rows = [r for r in csv.DictReader(f) if r['mode'] == mode and int(r['level']) == level]
    lines = ['| Set | Block | Values | Bytes | Bits/value | Training, s | Encoding, MB/s | Reading, MB/s | Peak process RSS, MiB |',
             '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in sorted(rows, key=lambda r: (int(r['block']), r['case'])):
        values = 8 * int(r['bytes']) / float(r['bits_per_value'])
        mb = 8 * values / 1e6
        lines.append(f"| {r['case']} | {r['block']} | {values:,.0f} | {int(r['bytes']):,} | ".replace(',', ' ')
                     + f"{float(r['bits_per_value']):.2f} | {float(r['train_cpu_s']):.2f} | {mb / float(r['encode_cpu_s']):.2f} | "
                       f"{mb / float(r['read_cpu_s']):.1f} | {int(r['peak_rss_bytes']) / 2 ** 20:.0f} |")
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('series', nargs='+', help='LABEL=DIR with summary.csv of an ablation series')
    parser.add_argument('--mode', default='linear')
    parser.add_argument('--level', type=int, default=19)
    parser.add_argument('--resources', action='store_true', help='cost table of the first series instead')
    args = parser.parse_args()
    labels, paths = zip(*(s.split('=', 1) for s in args.series))
    if args.resources:
        print(resources(Path(paths[0]), args.mode, args.level), end='')
    else:
        print(board([Path(p) for p in paths], list(labels), args.mode, args.level), end='')
