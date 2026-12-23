"""Find a rational scale M for a float column automatically, and keep it only if it pays. Synthetic data.

    python -m experiments.rational_grid.bench26b OUT [--blocks ...] [--tcz BIN]

Each dataset has 32 768 rows: rows 0-4095 generate candidates, rows 4096-8191 choose among them, rows 8192-32767
are the test rows, encoded with the chosen mapping and measured. Nothing from the generator reaches the search;
the generator's scale is used only for the oracle variant `known`.

Why not the denominators of ratios: x_i / x_j = a_i / a_j, the scale cancels. So
  path a  continued fractions of the values (and of their first differences): x = n / m in lowest terms with m
          bounded by Legendre's condition for the measured precision; m divides the scale's denominator, so M is
          the LCM of the frequent denominators, merged while it stays under LCM_CAP;
  path b  a common step: the ratios to a reference value give a_j / a_0 in lowest terms, the LCM A of their
          denominators bounds a_0, the step is x_0 / A, and its continued fraction gives M = its denominator.
Candidates are checked on the choice rows with the real coder (single-column TCZ2 bytes) against the stable
mapping, the best decimal scale and raw bits; the smallest wins, ties to the stable mapping. Any M is kept only if
M < 2**53 and max|x| * M < 2**52; values off the scale go through the exception mask or the correction channel.
"""
import argparse
import collections
import hashlib
import json
import math
import subprocess
import tempfile
import time
from fractions import Fraction
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs
from src import tcz_float as flt
from experiments.rational_grid.bench26a import LIMIT, decimal_map, encode_maps, pco_rival, rational_map, same, walk_ints, written

FIT, CHOOSE, ROWS = 4096, 4096, 32768
TOL = 1e-14
LCM_CAP = 2 ** 24
MAX_CANDIDATES = 6
MIN_SHARE = 0.01


def denominators(vals: np.ndarray) -> collections.Counter:
    out = collections.Counter()
    for v in vals.tolist():
        if not math.isfinite(v) or abs(v) < 1e-300:
            continue
        bound = max(1, int(min(1e12, (1 / (2 * TOL * abs(v))) ** 0.5)))
        f = Fraction(v).limit_denominator(bound)
        if abs(float(f) - v) <= TOL * abs(v):
            out[f.denominator] += 1
    return out


def merge(counts: collections.Counter, total: int) -> list[int]:
    frequent = [m for m, c in counts.most_common() if c >= MIN_SHARE * total]
    found, lcm = [], 1
    for m in frequent:
        if m > 1 and m not in found:
            found.append(m)
        nxt = lcm * m // math.gcd(lcm, m)
        if nxt <= LCM_CAP:
            lcm = nxt
            if lcm > 1 and lcm not in found:
                found.append(lcm)
    return found


def path_a(fit: np.ndarray) -> list[int]:
    vals = fit[np.isfinite(fit)]
    uniq = np.unique(vals)
    out = merge(denominators(uniq), len(uniq))
    diffs = np.unique(np.diff(vals))
    for m in merge(denominators(diffs), len(diffs)):
        if m not in out:
            out.append(m)
    return out


def path_b(fit: np.ndarray, refs: int = 8, sample: int = 512) -> list[int]:
    vals = np.unique(fit[np.isfinite(fit) & (np.abs(fit) > 1e-300)])
    vals = vals[np.random.default_rng(0).permutation(len(vals))]
    if len(vals) < 2:
        return []
    out = []
    for x0 in vals[:refs].tolist():
        lcm = 1
        for x in vals[1:sample].tolist():
            r = x / x0
            bound = max(1, int(min(1e9, (1 / (2 * 2 * TOL * abs(r))) ** 0.5)))
            f = Fraction(r).limit_denominator(bound)
            if abs(float(f) - r) <= 2 * TOL * abs(r):
                lcm = lcm * f.denominator // math.gcd(lcm, f.denominator)
                if lcm > LCM_CAP:
                    break
        if lcm > LCM_CAP:
            continue
        step = abs(x0) / lcm
        bound = max(1, int(min(1e12, (1 / (2 * TOL * step)) ** 0.5)))
        s = Fraction(step).limit_denominator(bound)
        if s.numerator and abs(float(s) - step) <= TOL * step and s.denominator > 1 and s.denominator not in out:
            out.append(s.denominator)
    return out


def fits(col: np.ndarray, m: int) -> bool:
    vals = col[np.isfinite(col)]
    return m < 2 ** 53 and (not len(vals) or float(np.max(np.abs(vals))) * m < LIMIT)


def column_bytes(m: flt.Mapped, block: int) -> int:
    return len(encode_maps([m], block))


def choose(fit: np.ndarray, check: np.ndarray, block: int, paths=('a', 'b')) -> dict:
    t0 = time.perf_counter()
    cands = []
    if 'a' in paths:
        cands += [(m, 'a') for m in path_a(fit)]
    if 'b' in paths:
        cands += [(m, 'b') for m in path_b(fit) if m not in [c for c, _ in cands]]
    cands = [(m, how) for m, how in cands if fits(check, m) and fits(fit, m)][:MAX_CANDIDATES]
    search_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    options = {'auto': tcz.to_ints(check), 'raw': flt.Mapped(flt.FLOAT_BITS, ints=check.view(np.int64).copy())}
    dec = decimal_map(check)
    if dec is not None:
        options['decimal'] = dec
    for m, how in cands:
        r = rational_map(check, m, 0)
        if r is not None:
            options[f'M={m} ({how})'] = r
    sizes = {k: column_bytes(v, block) for k, v in options.items()}
    best = min(sizes, key=lambda k: (sizes[k], list(options).index(k)))
    pick = options[best]
    return dict(candidates=[[m, how] for m, how in cands], sizes=sizes, chosen=best, search_s=search_s,
                choose_s=time.perf_counter() - t0, type=[pick.kind, pick.exp, pick.div],
                scale=int(best.split('=')[1].split(' ')[0]) if best.startswith('M=') else None)


def apply(col: np.ndarray, pick: dict) -> flt.Mapped:
    kind, exp, div = pick['type']
    raw = flt.Mapped(flt.FLOAT_BITS, ints=col.view(np.int64).copy())
    if kind == flt.FLOAT_BITS:
        return raw
    return rational_map(col, div, exp) or raw


def datasets(n: int = ROWS) -> list[dict]:
    rng = np.random.default_rng(2627)
    walk = walk_ints(rng, n, 1, 4000) + 1999
    walk = np.clip(walk, 1, 4000)
    iid = rng.integers(1, 4000, n)
    sine = np.round(1000 + 800 * np.sin(np.arange(n) / 50)).astype(np.int64)
    plateau = np.repeat(rng.integers(1, 5000, n // 64 + 1), 64)[:n]
    t = np.arange(n, dtype=np.int64)
    out = []

    def add(name, cols, scales, note):
        out.append(dict(name=name, cols=[t, *cols], scales=[None, *scales], note=note))

    add('500/703 walk, 15 digits', [written(walk * 500 / 703, 15)], [(703, 0)], 'random walk multipliers')
    add('500/703 iid, 15 digits', [written(iid * 500 / 703, 15)], [(703, 0)], 'independent multipliers')
    add('7/3 sine, exact', [sine * 7 / 3], [(3, 0)], 'quantised sine, fl(a*7/3)')
    add('1/9973, 15 digits', [written(walk / 9973, 15)], [(9973, 0)], 'large prime denominator')
    add('1/360 plateaus, exact', [plateau / 360], [(360, 0)], 'piecewise constant multipliers')
    add('2/6 (alternative q)', [written(iid * 2 / 6, 15)], [(3, 0)], '2/6 = 1/3: several valid scales')
    add('numerator changes', [written(np.where(t < n // 2, walk * 500, walk * 300) / 703, 15)], [(703, 0)],
        '500/703, then 300/703: same q')
    add('scale changes', [written(np.where(t < n // 2, walk * 500 / 703, walk / 3), 15)], [(2109, 0)],
        '500/703, then 1/3: LCM 2109')
    add('offset', [written(12.5 + walk * 500 / 703, 15)], [(1406, 0)], '12.5 + a*500/703')
    add('scaled decimal', [written(iid * 0.0123456789, 15)], [(1, 10)], 'a * 0.0123456789')
    add('irrational', [walk * np.pi / 10], [None], 'a * pi/10: no rational scale')
    noisy = written(walk * 500 / 703 + rng.integers(-5, 6, n) * 1e-9, 15)
    add('rounding noise', [noisy], [(703, 0)], 'a*500/703 + 1e-9 steps')
    outl = written(walk * 500 / 703, 15)
    idx = rng.choice(n, n // 1000, replace=False)
    outl[idx] = rng.integers(1, 2 ** 53, len(idx)) / 2 ** 40
    add('outliers', [outl], [(703, 0)], '0.1% unrelated floats')
    add('no structure', [rng.integers(0, 2 ** 53, n) / 2 ** 53 * 1000], [None], 'uniform 53-bit floats')
    add('linked', [written(walk * 500 / 703, 15), written(walk * 300 / 703, 15)], [(703, 0), (703, 0)],
        'two columns of the same a; each searched alone')
    spec = written(walk * 500 / 703, 15)
    for at, v in zip(rng.choice(n, 64, replace=False), [np.nan, np.inf, -np.inf, -0.0, 5e-324] * 13):
        spec[at] = v
    add('specials', [spec], [(703, 0)], 'NaN, +-inf, -0.0, subnormal')
    add('decimal control', [np.round(walk / 100, 2)], [(1, 2)], 'a/100')
    return out


def run(out: Path, blocks, tcz_bin: Path | None):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory() as tdir:
        tmp = Path(tdir)
        for d in datasets():
            test = [c[FIT + CHOOSE:] for c in d['cols']]
            for block in blocks:
                picks = {}
                for i, c in enumerate(d['cols']):
                    if d['scales'][i] is None and not np.issubdtype(c.dtype, np.floating):
                        continue
                    if np.issubdtype(c.dtype, np.floating):
                        picks[i] = {p: choose(c[:FIT], c[FIT:FIT + CHOOSE], block, paths)
                                    for p, paths in (('found', 'ab'), ('found_a', 'a'), ('found_b', 'b'))}
                variants = {'auto': [tcz.to_ints(c) for c in test]}
                variants['raw'] = [m if i not in picks else flt.Mapped(flt.FLOAT_BITS, ints=c.view(np.int64).copy())
                                   for i, (c, m) in enumerate(zip(test, variants['auto']))]
                variants['decimal'] = [m if i not in picks else (decimal_map(c) or m)
                                       for i, (c, m) in enumerate(zip(test, variants['auto']))]
                variants['known'] = [m if i not in picks or not d['scales'][i] else
                                     (rational_map(c, *d['scales'][i]) or m)
                                     for i, (c, m) in enumerate(zip(test, variants['auto']))]
                for v in ('found', 'found_a', 'found_b'):
                    variants[v] = [m if i not in picks else apply(c, picks[i][v])
                                   for i, (c, m) in enumerate(zip(test, variants['auto']))]
                row = dict(dataset=d['name'], note=d['note'], block=block, test_rows=len(test[0]),
                           input_sha=hashlib.sha256(b''.join(c.tobytes() for c in d['cols'])).hexdigest()[:12],
                           pcodec=pco_rival(test, block),
                           search={str(i): {v: {k: p[v][k] for k in ('candidates', 'chosen', 'search_s', 'choose_s')}
                                            for v in p} for i, p in picks.items()})
                for name, maps in variants.items():
                    raw = encode_maps(maps, block)
                    ok_rs = None
                    if tcz_bin:
                        (tmp / 'x.tcz').write_bytes(raw)
                        subprocess.run([str(tcz_bin), 'decode', str(tmp / 'x.tcz'), str(tmp / 'x.tczd')],
                                       check=True, capture_output=True)
                        ok_rs = same(tcz_rs.read_plain(tmp / 'x.tczd'), test)
                    row[name] = dict(bytes=len(raw), sha=hashlib.sha256(raw).hexdigest()[:12],
                                     exact_python=same(tcz.decode(raw), test), exact_rust=ok_rs,
                                     types=[[m.kind, m.exp, m.div, m.flags] for m in maps])
                rows.append(row)
                print(d['name'], block, 'pco', row['pcodec'], {k: row[k]['bytes'] for k in variants},
                      {i: p['found']['chosen'] for i, p in picks.items()}, flush=True)
    (out / 'bench26b.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out', type=Path)
    ap.add_argument('--blocks', nargs='*', type=int, default=[256, 4096])
    ap.add_argument('--tcz', type=Path)
    a = ap.parse_args()
    run(a.out.resolve(), a.blocks, a.tcz.resolve() if a.tcz else None)
