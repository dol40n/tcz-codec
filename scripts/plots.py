"""Draw docs/images/*.svg from the measurements in docs/results.

    pip install matplotlib && python -m scripts.plots
"""
import csv
import json
import re
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use('svg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
RESULTS, OUT = ROOT/'docs/results', ROOT/'docs/images'
BLUE, ORANGE, GREY = '#257de0', '#f47230', '#c4c4c4'
INK, MUTED = '#191919', '#666666'
plt.rcParams.update({
    'svg.hashsalt': 'tcz', 'svg.fonttype': 'path', 'font.family': 'DejaVu Sans', 'font.size': 9,
    'text.color': INK, 'axes.labelcolor': MUTED, 'xtick.color': MUTED, 'ytick.color': INK, 'axes.edgecolor': GREY,
    'axes.spines.top': False, 'axes.spines.right': False, 'axes.titlesize': 10, 'axes.titlelocation': 'left',
    'axes.grid': True, 'grid.color': '#ececec', 'axes.axisbelow': True})
CONTROLS = {'white', 'walk'}


def save(fig, name: str) -> None:
    fig.savefig(OUT/f'{name}.svg', metadata={'Date': None}, facecolor='white')
    plt.close(fig)


def n2_gains() -> dict:
    """(set, block) -> gain of TCZ2 over the best competitor in percent; the largest size seen in the repeats.
    TCZ2 is charged the same schema framing as the competitors."""
    rows = [json.loads(x) for x in (RESULTS/'n2/main/raw.jsonl').read_text().splitlines()]
    sizes: dict = {}
    frame = {(r['case'], r['block']): r['schema_framing_bytes'] for r in rows if r['codec'] == 'pco'}
    for r in rows:
        if r['codec'] != 'virtual' and r.get('exact'):
            sizes.setdefault((r['case'], r['block'], r['codec']), []).append(r['bytes'])
    out = {}
    for case, block in {(c, b) for c, b, _ in sizes}:
        rivals = [max(sizes[case, block, m]) for m in ('pco', 'pco_grid', 'zstd', 'zstd_dict', 'openzl', 'parquet')]
        out[case, block] = 100*(1 - (max(sizes[case, block, 'tcz2']) + frame[case, block])/min(rivals))
    return out


def n1_gains() -> dict:
    """The same for N1 with codec fb32cc50c311, from the recorded scoreboard."""
    out = {}
    for line in (RESULTS/'ablation/scoreboard-fb32.md').read_text().splitlines():
        cells = [x.strip() for x in line.split('|')]
        if len(cells) > 7 and cells[2] in ('256', '4096') and re.match(r'^[+-]\d', cells[6]):
            out[cells[1].split()[0], int(cells[2])] = float(cells[6])
    return out


def bars(ax, items: list) -> None:
    items = sorted(items, key=lambda x: x[1])
    values = [v for _, v in items]
    ax.barh(range(len(items)), values, height=0.62, color=[BLUE if v >= 0 else ORANGE for v in values])
    ax.set_yticks(range(len(items)), [k for k, _ in items])
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.grid(axis='y', visible=False)
    for i, v in enumerate(values):
        ax.annotate(f'{v:+.1f}', (v, i), xytext=(3 if v >= 0 else -3, 0), textcoords='offset points',
                    ha='left' if v >= 0 else 'right', va='center', fontsize=8, color=INK)


def gain_by_set() -> None:
    first, second = n1_gains(), n2_gains()
    fig, axes = plt.subplots(2, 2, figsize=(9, 7.4), sharex=True, layout='constrained')
    for row, (name, data) in enumerate((('N1', first), ('N2', second))):
        for col, block in enumerate((256, 4096)):
            ax = axes[row, col]
            bars(ax, [(c + ('*' if c in CONTROLS else ''), v) for (c, b), v in data.items() if b == block])
            ax.set_title(f'{name}, blocks of {block:,} rows')
            ax.set_xlim(-30, 45)
    for ax in axes[1]:
        ax.set_xlabel('size reduction against the best exact competitor, %')
    fig.suptitle('TCZ2 against the best of six alternatives. Left of zero TCZ2 is larger. * synthetic control',
                 x=0.01, ha='left', fontsize=10)
    save(fig, 'gain-by-set')


def block_size() -> None:
    data = n2_gains()
    blocks = (64, 256, 1024, 4096)
    main = sorted({c for c, _ in data} - CONTROLS - {'elder799'})
    fig, axes = plt.subplots(2, 4, figsize=(9, 4.4), sharex=True, sharey=True, layout='constrained')
    for ax, case in zip(axes.flat, main):
        y = [data[case, b] for b in blocks]
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.plot(range(4), y, color=BLUE, lw=2, marker='o', ms=5)
        ax.set_title(case)
        ax.set_xticks(range(4), [str(b) for b in blocks])
        for i in (0, 3):
            ax.annotate(f'{y[i]:+.1f}', (i, y[i]), xytext=(0, 7), textcoords='offset points', ha='center', fontsize=8)
        ax.set_ylim(-32, 32)
        ax.margins(x=0.14)
    fig.supxlabel('rows per block', fontsize=9, color=MUTED)
    fig.supylabel('reduction against the best competitor, %', fontsize=9, color=MUTED)
    save(fig, 'block-size')


def ablation() -> None:
    with (RESULTS/'ablation/search-modes/summary.csv').open() as f:
        size = {(r['case'], r['mode'], r['level'], r['block']): int(r['bytes']) for r in csv.DictReader(f)}
    cases = [c for c in dict.fromkeys(k[0] for k in size) if c not in CONTROLS]

    def change(a, b):
        return [(c, 100*(size[c, *a, '4096']/size[c, *b, '4096'] - 1)) for c in cases]
    panels = ((('linear', '19'), ('none', '19'), 'Linear predictors'),
              (('full', '19'), ('linear', '19'), 'Nonlinear predictors on top'),
              (('full', '19'), ('full', '3'), 'Zstd level 19 instead of 3'))
    order = [c for c, _ in sorted(change(*panels[0][:2]), key=lambda x: -x[1])]
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.6), sharex=True, sharey=True, layout='constrained')
    for ax, (a, b, title) in zip(axes, panels):
        values = dict(change(a, b))
        ax.barh(range(len(order)), [values[c] for c in order], height=0.62, color=BLUE)
        for i, c in enumerate(order):
            ax.annotate(f'{values[c]:.2f}'.replace('-0.00', '0.00'), (min(values[c], 0), i), xytext=(-3, 0),
                        textcoords='offset points', ha='right', va='center', fontsize=8)
        ax.set_yticks(range(len(order)), order)
        ax.set_title(title)
        ax.set_xlim(-15, 0.5)
        ax.grid(axis='y', visible=False)
    fig.supxlabel('change of the TCZ2 file size, %, blocks of 4,096 rows', fontsize=9, color=MUTED)
    save(fig, 'ablation')


def report_table() -> dict:
    """(codec, block) -> medians of encoding and decoding MB per CPU second over the main sample."""
    speeds: dict = {}
    for line in (RESULTS/'n2/native/report.md').read_text().splitlines():
        cells = [x.strip() for x in line.split('|')]
        if len(cells) > 9 and cells[3] in ('tcz', 'tczp') and '*' not in cells[1] and cells[1] not in CONTROLS:
            speeds.setdefault((cells[3], int(cells[2])), []).append([float(cells[i].split('/')[0]) for i in (6, 7)])
    return {k: [st.median(x) for x in zip(*v)] for k, v in speeds.items()}


def speed() -> None:
    data = report_table()
    blocks = (64, 256, 1024, 4096)
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), layout='constrained')
    for ax, i, title in zip(axes, (0, 1), ('Encoding', 'Decoding')):
        for shift, codec, name, color in ((-0.19, 'tcz', 'TCZ2', BLUE), (0.19, 'tczp', 'TCZP (experimental)', ORANGE)):
            y = [data[codec, b][i] for b in blocks]
            ax.bar([x + shift for x in range(4)], y, width=0.34, color=color, label=name)
            for x, v in enumerate(y):
                ax.annotate(f'{v:.1f}' if i == 0 else f'{v:.0f}', (x + shift, v), xytext=(0, 2),
                            textcoords='offset points', ha='center', fontsize=8)
        ax.set_xticks(range(4), [str(b) for b in blocks])
        ax.set_title(f'{title}, MB per CPU second')
        ax.set_xlabel('rows per block')
        ax.grid(axis='x', visible=False)
    axes[0].legend(frameon=False, loc='upper left', ncols=2, fontsize=8)
    axes[0].set_ylim(0, 1.25*max(data[k][0] for k in data))
    save(fig, 'native-speed')


def trade_off() -> None:
    """Median native encoding speed against median size over the N1 sets, for three encoder settings."""
    points: dict = {}
    for name, column in (('zstd-gate', 7),):
        for line in (RESULTS/f'native/{name}/compare.md').read_text().splitlines():
            c = [x.strip() for x in line.split('|')]
            if len(c) > 8 and c[2] in ('256', '4096') and c[1] not in CONTROLS:
                base, change = int(c[4].replace(' ', '').replace('\u00a0', '')), float(c[5].rstrip('%').replace('−', '-'))
                points.setdefault((c[2], 'level '+c[3]), {})[c[1]] = (base, float(c[6]))
                if c[3] == '19':
                    points.setdefault((c[2], 'level 19, gate'), {})[c[1]] = (base*(1 + change/100), float(c[column]))
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.2), sharey=True, sharex=True, layout='constrained')
    for ax, block in zip(axes, ('256', '4096')):
        ref = points[block, 'level 19']
        for name, offset, side in (('level 19', (0, -20), 'center'), ('level 19, gate', (0, 20), 'center'),
                                   ('level 3', (9, 0), 'left')):
            p = points[block, name]
            x = st.median(v for _, v in p.values())
            y = st.median(100*(b/ref[c][0] - 1) for c, (b, _) in p.items())
            ax.plot(x, y, 'o', ms=9, color=BLUE)
            ax.annotate(f'{name}\n{x:.1f} MB/s, {y:+.2f}%', (x, y), xytext=offset, textcoords='offset points',
                        ha=side, va='center', fontsize=8)
        ax.set_title(f'Blocks of {int(block):,} rows')
        ax.set_xlabel('encoding speed, MB per CPU second (median)')
        ax.set_xlim(0, 45)
        ax.set_ylim(-0.5, 2)
    axes[0].set_ylabel('size against level 19, %\n(median)')
    save(fig, 'trade-off')


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for draw in (gain_by_set, block_size, ablation, speed, trade_off):
        draw()
    print('wrote', ', '.join(sorted(p.name for p in OUT.glob('*.svg'))))
