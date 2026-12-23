"""Validate study artefacts and print a Markdown table. No data access required."""
import argparse
import itertools
import json
from pathlib import Path
from statistics import median

METHODS = ('tcz', 'pco', 'pco_grid', 'zstd_dict', 'openzl', 'parquet')
MODES = ('original', 'reduced', 'restored')
BLOCKS = (256, 4096)


def render(data: dict) -> str:
    out = ['| Trace | Block | Input | TCZ | Pco | Pco+ | Zdict | OZL | PQ | Gain, % |',
           '|---|---:|---|---:|---:|---:|---:|---:|---:|---:|']
    if set(data) != {'H100_llm', 'H100_diffusion', 'B200_llm', 'B200_diffusion'}:
        raise ValueError('incomplete GPU cohort')
    scores = {(b, m): [] for b in BLOCKS for m in MODES}
    for name, meta in data.items():
        if meta['train_last_us'] >= meta['test_first_us']:
            raise ValueError('training leak')
        measurements = meta['measurements']
        cells = {(r['block'], r['mode'], r['codec']): r for r in measurements}
        if len(cells) != len(measurements) or set(cells) != set(itertools.product(BLOCKS, MODES, METHODS)):
            raise ValueError('missing or duplicate measurement')
        for block, mode in scores:
            sizes = []
            for method in METHODS:
                r = cells[block, mode, method]
                if not r['exact']:
                    sizes.append(None)
                    continue
                digest = meta['reduced_sha256' if mode == 'reduced' else 'test_sha256']
                if r['table_sha256'] != digest or r['rows'] != meta['test_rows']:
                    raise ValueError('different test input')
                n = len(meta['columns'])-1-(len(meta['rules']) if mode == 'reduced' else 0)
                size = r['schema_framing_bytes'] + r['payload_bytes'] + r['correction_bytes']
                if r['bytes'] != size or r['channels'] != n or r['bits_per_value'] != round(8*size/n/r['rows'], 6):
                    raise ValueError('byte accounting mismatch')
                sizes.append(size)
            competitors = [v for v in sizes[1:] if v]
            gain = '—'
            if sizes[0] and competitors:
                value = 100 * (1 - sizes[0] / min(competitors))
                scores[block, mode].append(value)
                gain = f'{value:+.2f}'
            fields = [name, str(block), mode, *[str(v or 'FAIL') for v in sizes], gain]
            out.append('| ' + ' | '.join(fields) + ' |')
    out.extend(['', '| Block | Input | Median, % | Min…max, % | Wins / comparisons |', '|---:|---|---:|---:|---:|'])
    for (b, m), values in scores.items():
        if values:
            out.append(f'| {b} | {m} | {median(values):+.2f} | {min(values):+.2f}…{max(values):+.2f} | '
                       f'{sum(v > 0 for v in values)} / {len(values)} |')
    return '\n'.join(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpu', type=Path)
    print(render(json.loads(parser.parse_args().gpu.read_text())))
