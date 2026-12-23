#!/usr/bin/env python3
"""Validation study for TCZ: held-out test rows, ablation against Pcodec/Zstd with the same
integer normalisation, bit-exact round trips, byte overheads, and drift over long recordings.

Everything learned (predictor plan, default grids) comes from the first `--train` rows only;
every size is measured on the rows after them.
"""

import argparse
import io
import json
import time
import zipfile
from pathlib import Path

import numpy as np
import zstandard

from src import tcz, tcz_bench, tcz_discover as disc
from src import telemetry_bench as uci

try:
    import pcodec
    from pcodec import standalone as pco
except ImportError:
    pcodec = None

EXCLUDE = {'unix_ts', 'NSM', 'messageid', 'timestamp', 'ts'}
LEVEL = 19


def load_uci_floats(path: Path, rows: int, gaps: bool) -> tuple[list[str], list[np.ndarray]]:
    """UCI as the float64 values in the text file; with `gaps` missing rows ('?') stay as NaN."""
    raw = path.read_bytes()
    if uci.hashlib.sha256(raw).hexdigest() != uci.UCI_SHA256:
        raise ValueError('UCI ZIP SHA-256 mismatch')
    out = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z, z.open(uci.MEMBER) as m:
        lines = io.TextIOWrapper(m, encoding='ascii', newline='')
        next(lines)
        for line in lines:
            fields = line.rstrip('\r\n').split(';')[2:]
            if '?' in fields or '' in fields:
                if gaps:
                    out.append([np.nan] * len(fields))
            else:
                out.append([float(f) for f in fields])
            if len(out) >= rows:
                break
    data = np.array(out, dtype=np.float64)
    return list(uci.CHANNELS), [data[:, i] for i in range(data.shape[1])]


def load(spec: str, rows: int) -> tuple[str, list[str], list[np.ndarray]]:
    name, path = spec.split('=', 1)
    if name.startswith('uci'):
        names, cols = load_uci_floats(Path(path), rows, gaps=name.endswith('gaps'))
    else:
        names, cols = tcz_bench.load_csv(Path(path), rows, ',')
    keep = [i for i, n in enumerate(names) if n.strip('﻿') not in EXCLUDE]
    return name, [names[i] for i in keep], [np.asarray(cols[i], dtype=np.float64) for i in keep]


def internal(cols: list[np.ndarray]) -> np.ndarray:
    return tcz.internal(cols)[1]


def learn(train: list[np.ndarray], kinds, gram: bool = True) -> tuple[dict, list]:
    """Plan and default grids from training rows; exception channels never take part."""
    tr, ncols = internal(train), len(train)
    plan = {} if kinds == 'none' else disc.discover(tr, measure=tcz.quick_bytes, kinds=kinds, gram=gram)
    plan = {t: p for t, p in plan.items() if t < ncols and all(s < ncols for s in p.sources)}
    return plan, [disc.grid(tr[:, c]) for c in range(ncols)]


def checked(cols: list[np.ndarray], learned: tuple | None = None, **kw) -> int:
    """Encoded size after a bit-exact round trip check (float bits compared, NaN payloads included)."""
    if learned is not None:
        plan, grids = learned
        kw.update(plan=plan, grids=grids + [(0, 1)] * (internal(cols).shape[1] - len(grids)))
    blob = tcz.encode(cols, level=LEVEL, **kw)
    for a, b in zip(cols, tcz.decode(blob)):
        if not np.array_equal(a.view(np.int64), np.asarray(b, dtype=np.float64).view(np.int64)):
            raise AssertionError('lossy round trip')
    return len(blob)


def raw_baselines(cols: list[np.ndarray], block: int) -> dict:
    rows = len(cols[0])
    blocks = [(c, i) for c in cols for i in range(0, rows, block)]
    res = {'zstd19_raw_float64': sum(2 + len(zstandard.compress(np.ascontiguousarray(c[i:i + block]).tobytes(), LEVEL))
                                     for c, i in blocks)}
    if pcodec is not None:
        res['pcodec_raw_float64'] = sum(2 + len(pco.simple_compress(np.ascontiguousarray(c[i:i + block]),
                                                                    pcodec.ChunkConfig())) for c, i in blocks)
    return res


def ablation(test, block: int, plans: dict) -> dict:
    res = raw_baselines(test, block)
    backends = {'zstd19': (tcz.ZSTD,)} | ({'pcodec': (tcz.PCODEC,)} if pcodec else {})
    for label, allow in backends.items():
        kw = dict(block_rows=block, allow=allow)
        res[f'{label}_normalised'] = checked(test, plan={}, use_grid=False, **kw)
        res[f'{label}_normalised_step'] = checked(test, plans['none'], **kw)
        res[f'{label}_linear'] = checked(test, plans['linear'], **kw)
        res[f'{label}_formulas'] = checked(test, plans['all'], **kw)
    res['mixed_backends_normalised_step'] = checked(test, plans['none'], block_rows=block)
    res['mixed_backends_linear'] = checked(test, plans['linear'], block_rows=block)
    res['tcz_full'] = checked(test, plans['all'], block_rows=block)
    plain = [k for k in res if k.endswith(('raw_float64', 'normalised', 'normalised_step'))]
    res['best_without_prediction'] = min(res[k] for k in plain)
    res['tcz_vs_best_without_prediction_pct'] = round(100 * (res['tcz_full'] / res['best_without_prediction'] - 1), 2)
    return res


def overhead(test, block: int, learned: tuple) -> dict:
    out = {}
    plan, grids = learned
    grids = grids + [(0, 1)] * (internal(test).shape[1] - len(grids))
    for crc in (False, True):
        blob = tcz.encode(test, block_rows=block, level=LEVEL, plan=plan, grids=grids, checksum=crc)
        stats = {}
        tcz.decode(blob, stats)
        out['with_crc32' if crc else 'no_checksum'] = stats | {'total': len(blob)}
    return out


def overfit(test, block: int, learned: tuple) -> dict:
    """Plan from the training rows versus a plan learned in the middle of the test rows."""
    mid = len(test[0]) // 2
    own = learn([c[mid:mid + 2048] for c in test], None)
    sizes = {'train_plan': checked(test, learned, block_rows=block),
             'plan_learned_mid_test': checked(test, own, block_rows=block),
             'no_plan': checked(test, ({}, learned[1]), block_rows=block)}
    sizes['train_plan_vs_mid_plan_pct'] = round(100 * (sizes['train_plan'] / sizes['plan_learned_mid_test'] - 1), 2)
    return sizes


def drift(cols, train_rows: int, segments: int, block: int, learned: tuple) -> list:
    edges = np.linspace(train_rows, len(cols[0]), segments + 1).astype(int)
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        seg = [c[a:b] for c in cols]
        with_plan = checked(seg, learned, block_rows=block)
        no_plan = checked(seg, ({}, learned[1]), block_rows=block)
        own = checked(seg, learn([c[:2048] for c in seg], None), block_rows=block)
        out.append({'rows': [int(a), int(b)], 'tcz_train_plan': with_plan, 'tcz_segment_plan': own,
                    'tcz_no_prediction': no_plan,
                    'prediction_gain_pct': round(100 * (with_plan / no_plan - 1), 2),
                    'train_plan_vs_segment_plan_pct': round(100 * (with_plan / own - 1), 2)})
    return out


KIND = {disc.PROD: 'a*b', disc.RATIO: 'a/b', disc.HYPOT: 'sqrt(a2+b2)', disc.HYPOT_RATIO: 'sqrt(a2+b2)/c',
        disc.LINEAR: 'linear', disc.PROD3: 'a*b*c'}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('datasets', nargs='+', help='NAME=PATH; names starting with uci read the UCI ZIP '
                                                '(uci_gaps keeps missing rows as NaN), others a CSV')
    ap.add_argument('--train', type=int, default=2048)
    ap.add_argument('--test', type=int, default=262_144)
    ap.add_argument('--blocks', type=int, nargs='+', default=[4096, 256])
    ap.add_argument('--small-block-test', type=int, default=65_536)
    ap.add_argument('--drift-segments', type=int, default=0)
    ap.add_argument('--drift-rows', type=int, default=0)
    args = ap.parse_args()
    report = {}
    for spec in args.datasets:
        t0 = time.perf_counter()
        name, names, cols = load(spec, max(args.train + args.test, args.drift_rows))
        n_train = min(args.train, len(cols[0]) // 4)
        train = [c[:n_train] for c in cols]
        test = [c[n_train:n_train + args.test] for c in cols]
        plans = {k: learn(train, kinds) for k, kinds in
                 (('none', 'none'), ('linear', {disc.LINEAR}), ('all', None))}
        entry = {'columns': names, 'train_rows': n_train, 'test_rows': len(test[0]),
                 'nan_values': int(sum(np.isnan(c).sum() for c in cols)),
                 'plan': {names[t]: [KIND[p.kind], [names[i] for i in p.sources]] for t, p in plans['all'][0].items()},
                 'ablation': {}}
        for block in args.blocks:
            part = test if block >= 1024 else [c[:args.small_block_test] for c in test]
            entry['ablation'][block] = ablation(part, block, plans) | {'test_rows': len(part[0])}
        entry['overfit'] = overfit(test, args.blocks[0], plans['all'])
        entry['overhead'] = overhead(test, args.blocks[0], plans['all'])
        if args.drift_segments:
            entry['drift'] = drift(cols, n_train, args.drift_segments, args.blocks[0], plans['all'])
        entry['seconds'] = round(time.perf_counter() - t0, 1)
        report[name] = entry
        print(json.dumps({name: entry}, indent=1), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
