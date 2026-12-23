#!/usr/bin/env python3
"""Compare TCZ with NVIDIA nvCOMP GPU codecs on identical data: bytes, GPU compress/decompress
throughput (data already on the GPU), host-to-GPU copy time, and a bit-for-bit round trip.

Each codec gets two inputs: the raw columns (float64 bits, int64 timestamps) and the same
integer normalisation TCZ uses (src.tcz.internal), so a gap cannot come from preprocessing alone.
Columns are compressed one buffer per column.
Needs: pip install nvidia-nvcomp-cu12 cupy-cuda12x, and rust/ built for the native TCZ figures.
"""

import argparse
import json
import statistics
import time
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs
from src.tsdb_compare import load

CODECS = [('Cascaded', {'data_type': '<i8'}), ('Bitcomp', {}), ('ANS', {}), ('LZ4', {}),
          ('Zstd', {}), ('GDeflate', {'algorithm_type': 5})]
REPEATS = 5


def gpu_codec(nv, cp, name: str, opts: dict, cols: list[np.ndarray], chunk: int) -> dict:
    dev = [cp.asarray(np.ascontiguousarray(c)) for c in cols]
    kinds = {c.dtype.kind for c in cols}
    if name == 'Bitcomp':
        opts = {'data_type': '<f8' if kinds == {'f'} else '<i8'}
    codec = nv.Codec(algorithm=name, uncomp_chunk_size=chunk, **opts)
    arrays = [nv.as_array(d) for d in dev]

    def timed(fn):
        runs, out = [], None
        for _ in range(REPEATS):
            cp.cuda.runtime.deviceSynchronize()
            t = time.perf_counter()
            out = fn()
            cp.cuda.runtime.deviceSynchronize()
            runs.append(time.perf_counter() - t)
        return statistics.median(runs), out

    enc_s, comp = timed(lambda: [codec.encode(a) for a in arrays])
    dec_s, back = timed(lambda: [codec.decode(c) for c in comp])
    raw = sum(c.nbytes for c in cols)
    lossless = all(np.array_equal(cp.asnumpy(cp.asarray(b)).view(np.uint8), np.ascontiguousarray(c).view(np.uint8))
                   for b, c in zip(back, cols))
    return {'bytes': int(sum(c.buffer_size for c in comp)), 'compress_gb_s': round(raw / enc_s / 1e9, 2),
            'decompress_gb_s': round(raw / dec_s / 1e9, 2), 'lossless': lossless}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('datasets', nargs='+', help='NAME=CSV with ts (Unix ms) as first column')
    ap.add_argument('--rows', type=int, default=524_288)
    ap.add_argument('--chunk', type=int, nargs='+', default=[65536, 1 << 20])
    args = ap.parse_args()
    import cupy as cp
    import nvidia.nvcomp as nv
    props = cp.cuda.runtime.getDeviceProperties(0)
    for spec in args.datasets:
        ds, path = spec.split('=', 1)
        _, ts, cols = load(Path(path))
        columns = [ts[:args.rows]] + [c[:args.rows] for c in cols]
        raw = sum(c.nbytes for c in columns)
        out = {'gpu': props['name'].decode(), 'rows': len(columns[0]), 'channels': len(columns), 'raw_bytes': raw}
        host = np.concatenate([np.ascontiguousarray(c).view(np.uint8) for c in columns])
        cp.cuda.runtime.deviceSynchronize()
        t = time.perf_counter()
        cp.asarray(host)
        cp.cuda.runtime.deviceSynchronize()
        out['host_to_gpu_gb_s'] = round(raw / (time.perf_counter() - t) / 1e9, 2)
        blob, info = tcz_rs.encode(columns)
        p = Path(f'/tmp/gpu_compare_{ds}.tcz')
        p.write_bytes(blob)
        out['tcz_native'] = {'bytes': len(blob), 'compress_gb_s_cpu_1_thread': round(raw / info['cpu_s'] / 1e9, 3),
                             'decompress_gb_s_cpu_4_threads': round(raw / tcz_rs.bench(p, 4)['wall_s'] / 1e9, 2)}
        p.unlink()
        normalised = list(tcz.internal(columns)[1].T)
        for name, opts in CODECS:
            for chunk in args.chunk:
                for label, data in (('raw', columns), ('normalised', normalised)):
                    try:
                        out[f'{name}_{label}_chunk{chunk // 1024}k'] = gpu_codec(nv, cp, name, dict(opts), data, chunk)
                    except Exception as exc:
                        out[f'{name}_{label}_chunk{chunk // 1024}k'] = {'error': f'{type(exc).__name__}: {exc}'[:300]}
        print(json.dumps({ds: out}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
