"""Gram solver checks: same plan on every machine, and size against `lstsq` on adversarial channels.

    python -m experiments.ablation.gram_check plans CSV_DIR OUT.json   # linear plans, both solvers, CSV heads + stress
    python -m experiments.ablation.gram_check sizes OUT.md              # TCZ2 bytes, both solvers, stress cases
"""
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

from src import tcz
from src import tcz_discover as disc


def stress(seed: int) -> dict:
    """Near-collinear, duplicated, constant, badly scaled and huge channels."""
    r = np.random.default_rng(seed)
    n = 6000
    walk = np.cumsum(r.integers(-50, 51, n))
    big = 2 ** 39 + walk * 1000
    t = np.arange(n)
    s1 = np.round(1000 * np.sin(t / 50)).astype(np.int64)
    s2 = np.round(1000 * np.sin(t / 50 + 1e-6)).astype(np.int64)
    f = np.round(np.cumsum(r.normal(size=n)), 3)
    return {
        'near_collinear': [walk, walk + r.integers(-1, 2, n), 3 * walk + r.integers(-1, 2, n) + 7, r.integers(0, 100, n)],
        'exact_copies': [walk, walk.copy(), walk.copy(), 3 * walk + 5, r.integers(0, 9, n)],
        'constant_and_near': [np.full(n, 42), np.where(r.random(n) < 0.001, 43, 42), walk,
                              walk + np.where(r.random(n) < 0.002, 1, 0), 5 * walk - 3],
        'scales': [walk * 10 ** 9 + r.integers(0, 10, n), walk, r.integers(-3, 4, n), walk * 10 ** 9 // 7 + walk,
                   (walk * 10 ** 9 + walk) // 3],
        'big_ints': [big, big + r.integers(-5, 6, n), 2 ** 52 + walk, 2 ** 61 + walk, -(2 ** 62) + walk, big * 2 - walk],
        'offset_small_var': [10 ** 11 + r.integers(0, 3, n), 10 ** 11 + walk % 5,
                             2 * (10 ** 11 + r.integers(0, 3, n)) + walk % 5],
        'almost_identical': [s1, s2, s1 + s2, s1 - s2 + r.integers(0, 2, n), np.round(1000 * np.cos(t / 50)).astype(np.int64)],
        'floats_derived': [f, np.round(f * 1.5, 3), np.round(f / 3, 6), np.round(f * 1.5 + f / 3, 6)],
    }


def tables(csv_dir: Path | None) -> dict:
    out = {}
    for p in sorted(csv_dir.glob('*.csv')) if csv_dir else []:
        with open(p, newline='') as fh:
            rows = list(csv.reader(fh))[1:2049]
        cols = []
        for j in range(1, len(rows[0])):
            try:
                v = np.array([float(r[j]) if r[j] not in ('', 'NA', 'nan') else np.nan for r in rows])
            except ValueError:
                continue
            whole = np.all(np.isfinite(v)) and np.all(v == np.round(v)) and np.abs(v).max() < 2 ** 53
            cols.append(v.astype(np.int64) if whole else v)
        out[p.stem] = cols
    for seed in range(5):
        out |= {f'{k}/{seed}': v for k, v in stress(seed).items()}
    return out


def plan_of(cols, gram: bool):
    data = tcz.internal(cols)[1][:2048]
    t0 = time.process_time()
    plan = disc.discover(data, measure=tcz.quick_bytes, kinds={disc.LINEAR}, gram=gram)
    return plan, time.process_time() - t0, data


def plans(csv_dir: Path, out: Path):
    res = {}
    for name, cols in tables(csv_dir).items():
        for gram in (False, True):
            plan, cpu, _ = plan_of(cols, gram)
            res[f'{name}/{"gram" if gram else "lstsq"}'] = dict(cpu_s=round(cpu, 3), plan={
                str(k): [p.kind, list(p.sources), list(p.weights), p.shift, p.intercept] for k, p in sorted(plan.items())})
    out.write_text(json.dumps(res, indent=1))


def sizes(out: Path):
    lines = ['| Case | lstsq, B | Gram, B | Difference | CPU lstsq, s | CPU Gram, s |', '|---|---:|---:|---:|---:|---:|']
    for name, cols in tables(None).items():
        row = []
        for gram in (False, True):
            plan, cpu, data = plan_of(cols, gram)
            grids = [disc.grid(data[:, c]) for c in range(data.shape[1])]
            blob = tcz.encode(cols, plan=plan, grids=grids, block_rows=1024)
            back = tcz.decode(blob)
            if not all(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64)) for a, b in zip(cols, back)):
                raise AssertionError(name)
            row.append((len(blob), cpu))
        (a, ca), (b, cb) = row
        lines.append(f'| {name} | {a} | {b} | {100 * (b / a - 1):+.2f}% | {ca:.3f} | {cb:.3f} |')
    out.write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    if sys.argv[1] == 'plans':
        plans(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        sizes(Path(sys.argv[2]))
