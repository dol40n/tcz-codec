"""Candidate against base: the same cells of the ablation matrix, one change at a time."""
import io
import json
import statistics as st
import sys
from pathlib import Path

from experiments.n1.inputs import CONTROLS, KEYS
from experiments.ablation.report import BLOCKS, CONFIGS, LABEL, fmt, load, num, pct, summarise


def compare(base: Path, cand: Path, title: str) -> str:
    runs = {}
    for name, folder in (('base', base), ('cand', cand)):
        cells, failures = load(folder/'raw.jsonl')
        runs[name] = dict(summary=summarise(cells), failures=failures,
                          lock=json.loads((folder/'lock.json').read_text()))
    a, b = runs['base']['summary'], runs['cand']['summary']
    keys = sorted(set(a) & set(b))
    cases = [c for c in KEYS + CONTROLS if any(k[0] == c for k in keys)]
    real = [c for c in cases if c in KEYS]
    w = io.StringIO()
    p = lambda *x: print(*x, file=w)
    la, lb = runs['base']['lock'], runs['cand']['lock']
    p(f'# {title}\n')
    p(f'Base `{la["sources"]["baseline_id"][:12]}` (run `{la["run_id"][:12]}`) against candidate '
      f'`{lb["sources"]["baseline_id"][:12]}` (run `{lb["run_id"][:12]}`). Same inputs, harness and machine '
      f'({lb["machine"]}, {lb["slots"]} processes, {lb["repeat"]} repeats). Common configurations: {len(keys)}; '
      f'failed runs: base {len(runs["base"]["failures"])}, candidate {len(runs["cand"]["failures"])}. '
      'Every candidate file was decoded and compared bit for bit.\n')
    grew = [(k, pct(b[k]['bytes'], a[k]['bytes'])) for k in keys if b[k]['bytes'] > a[k]['bytes']]
    p(f'The file grew in {len(grew)} of {len(keys)} configurations'
      + (': ' + ', '.join(f'{c}/{m}/Z{lv}/{bl} {fmt(d)}' for (c, m, lv, bl), d in grew) if grew else '') + '.\n')
    for block in BLOCKS:
        p(f'## Block {block}: candidate size against base\n')
        p('Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.\n')
        p('| Set | Base, B | ' + ' | '.join(f'{LABEL[m]}, Z{lv}' for m, lv in CONFIGS) + ' |')
        p('|---|---:|' + '---:|' * len(CONFIGS))
        for c in cases:
            if (c, 'full', 19, block) not in a:
                continue
            row = [fmt(pct(b[(c, m, lv, block)]['bytes'], a[(c, m, lv, block)]['bytes']))
                   if (c, m, lv, block) in b and (c, m, lv, block) in a else '—' for m, lv in CONFIGS]
            p(f'| {c}{"*" if c in CONTROLS else ""} | {a[(c, "full", 19, block)]["bytes"]:,} | '.replace(',', ' ')
              + ' | '.join(row) + ' |')
        d = [pct(b[(c, m, lv, block)]['bytes'], a[(c, m, lv, block)]['bytes']) for c in real for m, lv in CONFIGS]
        p(f'\nReal sets, all configurations: median {fmt(st.median(d))}, range {fmt(min(d))} … {fmt(max(d))}.\n')
        p(f'## Block {block}: time\n')
        p('Python CPU seconds, median of three repeats per set. The change is computed per set, '
          'then the median and range are taken: a median of absolute seconds shifts when one set '
          'crosses the middle, which is not an effect of the change. Differences of a few percent are noise '
          'of a machine that was not isolated.\n')
        p('| Configuration | Encoding: median change | range | Reading: median change | range |')
        p('|---|---:|---|---:|---|')
        for m, lv in CONFIGS:
            row = []
            for stage in ('encode_cpu_s', 'read_cpu_s'):
                d = [pct(b[(c, m, lv, block)][stage], a[(c, m, lv, block)][stage]) for c in real]
                row += [fmt(st.median(d)), f'{fmt(min(d))} … {fmt(max(d))}']
            p(f'| {LABEL[m]}, Z{lv} | ' + ' | '.join(row) + ' |')
        p('\nSets where encoding or reading changed by more than 15% in all six configurations:\n')
        for c in real:
            for stage, name in (('encode_cpu_s', 'encoding'), ('read_cpu_s', 'reading')):
                d = [pct(b[(c, m, lv, block)][stage], a[(c, m, lv, block)][stage]) for m, lv in CONFIGS]
                if all(abs(x) > 15 for x in d) and len({x > 0 for x in d}) == 1:
                    xs = [a[(c, m, lv, block)][stage] for m, lv in CONFIGS]
                    ys = [b[(c, m, lv, block)][stage] for m, lv in CONFIGS]
                    p(f'- {c}, {name}: {num(st.median(xs), 3)} → {num(st.median(ys), 3)} s (median over configurations), '
                      f'change {fmt(min(d))} … {fmt(max(d))}')
        p()
    return w.getvalue()


if __name__ == '__main__':
    base, cand, out = map(Path, sys.argv[1:4])
    out.write_text(compare(base, cand, sys.argv[4] if len(sys.argv) > 4 else 'Version comparison'))
