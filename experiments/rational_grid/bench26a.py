"""Does a known rational scale M = q * 10**e pay off as a TCZ2 representation? Synthetic data only.

    python -m experiments.rational_grid.bench26a OUT [--rows N] [--blocks ...] [--tcz BIN]

Every TCZ variant runs the same stable pipeline (plan discovery on its own internal channels, grids, block
coder); only the float mapping of the structured columns differs:
  auto      the stable choice (`tcz.to_ints`)
  decimal   the best scale d * 10**e with d = 1 (k plus correction channel)
  rational  the known scale q * 10**e (TCZ2 `div` = q); a correction channel wherever fl(k / M) != x
  raw       the float64 bits
The rival is Pcodec Auto (FloatMult and the rest left to Pcodec) per column per block, plus a 4-byte frame.
Files are TCZ2 as the stable format defines it; each is decoded by the stable Python decoder and, with --tcz, by
the stable native decoder, and compared bit for bit. Generators use only integer randomness, IEEE arithmetic
and correctly rounded decimal printing, so the data are the same on every platform.
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs
from src import tcz_discover as disc
from src import tcz_float as flt
from experiments.ts1.encode import build

LIMIT = 2 ** 52


def written(values: np.ndarray, digits: int) -> np.ndarray:
    return np.array([float(f'{v:.{digits}g}') for v in values.tolist()])


def walk_ints(rng, n: int, lo: int, hi: int, step: int = 3) -> np.ndarray:
    return np.clip(lo + np.cumsum(rng.integers(-step, step + 1, n)), lo, hi).astype(np.int64)


def datasets(n: int) -> list[dict]:
    rng = np.random.default_rng(2626)
    a = walk_ints(rng, n, 1, 4000)
    b = walk_ints(rng, n, 1, 4000)
    rat = lambda k, p, q: k * p / q
    out = []

    def add(name, cols, scales, note):
        out.append(dict(name=name, cols=cols, scales=scales, note=note))

    t = np.arange(n, dtype=np.int64)
    exact = rat(a, 500, 703)
    add('rational, exact', [t, exact], [None, (703, 0)], 'a*500/703 as fl(a*p/q) (17 digits)')
    add('rational, 15 digits', [t, written(exact, 15)], [None, (703, 0)], 'a*500/703 written with 15 digits')
    add('decimal', [t, np.round(a / 100, 2)], [None, (1, 2)], 'a/100: a plain decimal column (control)')
    add('mixed', [t, written(exact, 15), written(rat(b, 1, 3), 15), np.round(b / 10, 1)],
        [None, (703, 0), (3, 0), (1, 1)], 'three columns: 500/703, 1/3 and decimal')
    noisy = written(exact + rng.integers(-5, 6, n) * 1e-9, 15)
    add('rounding noise', [t, noisy], [None, (703, 0)], 'a*500/703 + noise of 1e-9 steps, 15 digits')
    half = n // 2
    prec = np.concatenate([written(exact[:half], 15), written(exact[half:], 10)])
    add('precision change', [t, prec], [None, (703, 0)], '15 digits, then 10 digits from the middle')
    regime = np.concatenate([written(exact[:half], 15), written(rat(a[half:], 1, 3), 15)])
    add('regime change', [t, regime], [None, (703, 0)], 'scale 500/703, then 1/3 from the middle')
    outl = written(exact, 15)
    idx = rng.choice(n, n // 1000, replace=False)
    outl[idx] = rng.integers(1, 2 ** 53, len(idx)) / 2 ** 40
    add('outliers', [t, outl], [None, (703, 0)], '0.1% of values replaced by unrelated floats')
    noise = rng.integers(0, 2 ** 53, n) / 2 ** 53 * 1000
    add('no rational structure', [t, noise], [None, (703, 0)], 'uniform 53-bit floats; a wrong scale forced')
    linked = [t, written(exact, 15), written(rat(a, 300, 703), 15)]
    add('linked rational', linked, [None, (703, 0), (703, 0)], 'a*500/703 and a*300/703: the same a')
    spec = written(exact, 15)
    for at, v in zip(rng.choice(n, 40, replace=False), [np.nan, np.inf, -np.inf, -0.0, 5e-324] * 8):
        spec[at] = v
    add('specials', [t, spec], [None, (703, 0)], 'NaN, +-inf, -0.0 and a subnormal among the values')
    big = written(rat(a, 500, 703) * 1e9, 15)
    add('near the limit', [t, big], [None, (703, 0)], 'values ~1e12 with M = 703: k ~ 1e15 < 2**52')
    return out


def rational_map(col: np.ndarray, q: int, e: int) -> flt.Mapped | None:
    if q * 10 ** e >= 2 ** 53:
        return None
    bits = col.view(np.int64)
    code = np.zeros(len(col), dtype=np.int64)
    for k, b in flt.SPECIAL_BITS.items():
        code[bits == b] = k
    if np.any(np.isnan(col) & (code == 0)):
        return None
    vals = col[code == 0]
    if len(vals) and float(np.max(np.abs(vals))) * flt.scale(e, q) >= LIMIT:
        return None
    k, corr = flt.split(vals, e, q)
    return build(len(col), code, e, q, k, corr)


def decimal_map(col: np.ndarray) -> flt.Mapped | None:
    vals = col[np.isfinite(col)]
    best = None
    for e in range(16):
        if len(vals) and float(np.max(np.abs(vals))) * 10.0 ** e >= LIMIT:
            break
        k, corr = flt.split(vals[:flt.SAMPLE], e, 1)
        score = disc.cost(k) + disc.cost(corr)
        if best is None or score < best[0] - 1e-9:
            best = (score, e)
    return None if best is None else rational_map(col, 1, best[1])


def encode_maps(maps: list, block_rows: int, level: int = 19, learn_rows: int = 2048) -> bytes:
    data = flt.stack(maps)
    rows = len(data)
    learn = data[:max(block_rows, learn_rows)]
    plan = disc.discover(learn, measure=tcz.quick_bytes, sample=learn_rows) if rows else {}
    grids = [disc.grid(learn[:, c]) if rows else (0, 1) for c in range(data.shape[1])]
    allow = (tcz.ZSTD, tcz.RICE, tcz.PCODEC)
    raw_float = {i for i, m in enumerate(maps) if m.kind == flt.FLOAT_BITS}
    out = bytearray(tcz.MAGIC)
    for v in (rows, block_rows, len(maps), 0):
        tcz.put_uv(out, v)
    for m in maps:
        out += bytes((m.kind, m.exp))
        if m.kind == flt.FLOAT_SCALED:
            tcz.put_uv(out, m.div)
            out.append(m.flags)
    tcz.write_plan(out, plan)
    for base, step in grids:
        tcz.put_sv(out, base)
        tcz.put_uv(out, step)
    for start in range(0, rows, block_rows):
        block = tcz.encode_block(data[start:start + block_rows], plan, grids, level, allow, True, raw_float)
        tcz.put_uv(out, len(block))
        out += block
    return bytes(out)


def pco_rival(cols: list, block: int) -> int:
    return sum(4 + len(tcz._pco.simple_compress(np.ascontiguousarray(c[i:i + block]), tcz.pcodec.ChunkConfig()))
               for i in range(0, len(cols[0]), block) for c in cols)


def same(a: list, b: list) -> bool:
    return len(a) == len(b) and all(np.array_equal(np.asarray(x).view(np.int64), np.asarray(y).view(np.int64))
                                    for x, y in zip(a, b))


def describe(m: flt.Mapped) -> dict:
    corr = m.extras[-1] if m.kind == flt.FLOAT_SCALED and m.flags & flt.HAS_CORR else None
    out = dict(type=[m.kind, m.exp, m.div, m.flags])
    if corr is not None:
        nz = corr[corr != 0]
        out.update(corr_nonzero=round(len(nz) / len(corr), 4), corr_max_ulp=int(np.abs(corr).max()))
    return out


def run(out: Path, rows: int, blocks, tcz_bin: Path | None, save: bool = False):
    out.mkdir(parents=True, exist_ok=True)
    if save:
        (out / 'files').mkdir(exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for d in datasets(rows):
            cols = d['cols']
            tag = d['name'].replace(' ', '_').replace(',', '')
            if save:
                tcz_rs.write_plain(out / 'files' / f'{tag}.tczd', cols)
            variants = {'auto': [tcz.to_ints(c) for c in cols]}
            variants['raw'] = [tcz.to_ints(c) if s is None else flt.Mapped(flt.FLOAT_BITS, ints=c.view(np.int64).copy())
                               for c, s in zip(cols, d['scales'])]
            for name, fn in (('decimal', decimal_map), ('rational', None)):
                maps = []
                for c, s in zip(cols, d['scales']):
                    m = None if s is None else (decimal_map(c) if fn else rational_map(c, *s))
                    maps.append(m or tcz.to_ints(c))
                variants[name] = maps
            for block in blocks:
                row = dict(dataset=d['name'], note=d['note'], rows=rows, block=block, pcodec=pco_rival(cols, block),
                           input_sha=hashlib.sha256(b''.join(c.tobytes() for c in cols)).hexdigest()[:12])
                for name, maps in variants.items():
                    raw = encode_maps(maps, block)
                    if save:
                        (out / 'files' / f'{tag}.{block}.{name}.tcz').write_bytes(raw)
                    ok_py = same(tcz.decode(raw), cols)
                    ok_rs = None
                    if tcz_bin:
                        (tmp / 'x.tcz').write_bytes(raw)
                        subprocess.run([str(tcz_bin), 'decode', str(tmp / 'x.tcz'), str(tmp / 'x.tczd')], check=True,
                                       capture_output=True)
                        ok_rs = same(tcz_rs.read_plain(tmp / 'x.tczd'), cols)
                    row[name] = dict(bytes=len(raw), sha=hashlib.sha256(raw).hexdigest()[:12], exact_python=ok_py,
                                     exact_rust=ok_rs, columns=[describe(m) for m, s in zip(maps, d['scales']) if s])
                results.append(row)
                print(d['name'], block, 'pco', row['pcodec'], {k: row[k]['bytes'] for k in variants},
                      all(row[k]['exact_python'] and row[k]['exact_rust'] is not False for k in variants), flush=True)
    (out / 'bench26a.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in results))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out', type=Path)
    ap.add_argument('--rows', type=int, default=24000)
    ap.add_argument('--blocks', nargs='*', type=int, default=[256, 4096])
    ap.add_argument('--tcz', type=Path)
    ap.add_argument('--save', action='store_true', help='keep every file and the columns (TCZD) in OUT/files')
    a = ap.parse_args()
    run(a.out.resolve(), a.rows, a.blocks, a.tcz.resolve() if a.tcz else None, a.save)
