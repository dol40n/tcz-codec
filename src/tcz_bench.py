#!/usr/bin/env python3
"""Compare TCZ with strong lossless baselines on a multichannel numeric table, block by block."""

import argparse
import csv
import io
import itertools
import json
import time
import zipfile
from pathlib import Path

import numpy as np
import zstandard

from src import tcz
from src import telemetry_bench as uci

try:
    import pcodec
    from pcodec import standalone as pco
except ImportError:
    pcodec = None


def load_uci(path: Path, rows: int) -> tuple[list[str], list[np.ndarray]]:
    raw = path.read_bytes()
    if uci.hashlib.sha256(raw).hexdigest() != uci.UCI_SHA256:
        raise ValueError('UCI ZIP SHA-256 mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as z, z.open(uci.MEMBER) as m:
        stream = io.TextIOWrapper(m, encoding='ascii', newline='')
        data = np.array(list(itertools.islice(uci.iter_numeric_rows(stream), rows)), dtype=np.int64)
    return list(uci.CHANNELS), [data[:, i] for i in range(data.shape[1])]


def load_csv(path: Path, rows: int, delimiter: str) -> tuple[list[str], list[np.ndarray]]:
    """Numeric columns of a CSV; rows with a non-numeric field in a kept column are dropped."""
    with path.open(newline='', encoding='utf-8', errors='replace') as f:
        reader = csv.reader(f, delimiter=delimiter)
        header = next(reader)
        body = list(itertools.islice(reader, rows * 2))
    keep = []
    for j in range(len(header)):
        try:
            [float(r[j]) for r in body[:200]]
            keep.append(j)
        except (ValueError, IndexError):
            pass
    good = []
    for r in body:
        try:
            good.append([float(r[j]) for j in keep])
        except (ValueError, IndexError):
            continue
    data = np.array(good[:rows], dtype=np.float64)
    return [header[j] for j in keep], [data[:, i] for i in range(len(keep))]


def zstd19(col: np.ndarray) -> int:
    ints = tcz.to_ints(col).ints
    return 2 + min(len(zstandard.compress(tcz.varints(tcz.delta(ints, o)), 19)) for o in (0, 1, 2))


def pcodec_bytes(col: np.ndarray) -> int:
    return len(pco.simple_compress(np.ascontiguousarray(col), pcodec.ChunkConfig()))


def run(names: list[str], cols: list[np.ndarray], block_rows: int) -> dict:
    rows = len(cols[0])
    res = {'rows': rows, 'block_rows': block_rows, 'channels': len(cols),
           'raw_float64_bytes': rows * len(cols) * 8}
    t = time.perf_counter()
    blob = tcz.encode(cols, block_rows=block_rows)
    res['tcz_encode_s'] = round(time.perf_counter() - t, 2)
    t = time.perf_counter()
    back = tcz.decode(blob)
    res['tcz_decode_s'] = round(time.perf_counter() - t, 2)
    for a, b in zip(cols, back):
        a = np.asarray(a)
        if not np.array_equal(a.view(np.int64) if a.dtype.kind == 'f' else a,
                              b.view(np.int64) if b.dtype.kind == 'f' else b):
            raise AssertionError('TCZ round trip failed')
    res['tcz'] = len(blob)
    res['tcz_no_prediction'] = len(tcz.encode(cols, block_rows=block_rows, discover=False))
    res['zstd19_delta_varint'] = sum(zstd19(c[i:i + block_rows]) for c in cols for i in range(0, rows, block_rows))
    if pcodec is not None:
        res['pcodec'] = sum(pcodec_bytes(np.asarray(c[i:i + block_rows]))
                            for c in cols for i in range(0, rows, block_rows))
    best_base = min(res.get('pcodec', 1 << 62), res['zstd19_delta_varint'])
    res['tcz_saving_vs_best_baseline_pct'] = round(100 * (1 - res['tcz'] / best_base), 2)
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument('--uci-zip', type=Path)
    src.add_argument('--csv', type=Path)
    ap.add_argument('--delimiter', default=',')
    ap.add_argument('--rows', type=int, default=131_072)
    ap.add_argument('--block-rows', type=int, nargs='+', default=[64, 256, 1024, 4096, 65536])
    args = ap.parse_args()
    names, cols = load_uci(args.uci_zip, args.rows) if args.uci_zip else load_csv(args.csv, args.rows, args.delimiter)
    report = {'columns': names, 'results': [run(names, cols, b) for b in args.block_rows]}
    print(json.dumps(report, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
