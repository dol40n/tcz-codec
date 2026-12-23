"""TCZ2 files whose Pcodec streams hold the wrong number type, for the strict-type decoder check.

The files are written by the stable encoder with Pcodec's compressor swapped for one that stores the values in
another type, so lengths and (with `checksum=True`) the CRCs are consistent: only the number type is wrong.
`int` streams must be int64, `float` streams (float views) must be float64; a swapped float view is written
without the encoder's round-trip check, which would otherwise drop it.
"""
import subprocess
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from src import tcz

SWAPS = {
    'int': {'float64 values': lambda x: x.astype(np.float64), 'float64 bits': lambda x: x.view(np.float64),
            'uint64 bits': lambda x: x.view(np.uint64), 'int32 values': lambda x: x.astype(np.int32),
            'float32 values': lambda x: x.astype(np.float32)},
    'float': {'int64 bits': lambda x: x.view(np.int64), 'uint64 bits': lambda x: x.view(np.uint64),
              'float32 values': lambda x: x.astype(np.float32)},
}
SOURCE = {'int': np.int64, 'float': np.float64}


def table(n: int = 3000) -> list:
    rng = np.random.default_rng(5)
    walk = np.cumsum(rng.integers(-3, 4, n)).astype(np.int64)
    ratio = (np.abs(walk) + 1) * 500 / 703
    return [walk, np.round(np.cumsum(rng.normal(size=n)), 2), ratio, walk * 3 + 1]


@contextmanager
def swapped(target: str, convert):
    real = tcz._pco.simple_compress

    def fake(x, config):
        x = np.asarray(x)
        return real(np.ascontiguousarray(convert(x)) if x.dtype == SOURCE[target] else x, config)

    view = tcz.raw.float_view

    def fake_view(col):
        return real(np.ascontiguousarray(convert(col.view(np.float64))), tcz.pcodec.ChunkConfig())

    if target == 'float':
        tcz.raw.float_view = fake_view
    else:
        tcz._pco.simple_compress = fake
    try:
        yield
    finally:
        tcz._pco.simple_compress = real
        tcz.raw.float_view = view


@contextmanager
def views_forced():
    """Raw-float channels always written as float views, so every file has float64 streams to swap."""
    real = tcz.encode_channel

    def forced(data, c, plan, grids, level, allow, use_grid, raw_float, only=None, sizes=None):
        return real(data, c, plan, grids, level, allow, use_grid, raw_float, {('view',)} if raw_float else only, sizes)

    tcz.encode_channel = forced
    try:
        yield
    finally:
        tcz.encode_channel = real


def files(cols=None, block_rows: int = 512):
    """(target, swap, checksum, bytes) for every swap, plus the correct files as (None, None, checksum, bytes)."""
    cols = table() if cols is None else cols
    enc = lambda checksum: tcz.encode(cols, block_rows=block_rows, allow=(tcz.PCODEC,), checksum=checksum)
    with views_forced():
        for checksum in (False, True):
            yield None, None, checksum, enc(checksum)
            for target, swaps in SWAPS.items():
                for name, convert in swaps.items():
                    with swapped(target, convert):
                        raw = enc(checksum)
                    yield target, name, checksum, raw


def python_reads(decode, raw: bytes, cols) -> str:
    try:
        out = decode(raw)
    except ValueError:
        return 'error'
    except Exception as e:
        return f'crash {type(e).__name__}'
    same = all(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64)) for a, b in zip(out, cols))
    return 'exact' if same else 'different'


def rust_reads(binary: Path, raw: bytes, cols, tmp: Path) -> str:
    from src import tcz_rs
    (tmp / 'x.tcz').write_bytes(raw)
    p = subprocess.run([str(binary), 'decode', str(tmp / 'x.tcz'), str(tmp / 'x.tczd')], capture_output=True)
    if p.returncode:
        return 'error' if p.returncode == 1 else f'crash {p.returncode}'
    out = tcz_rs.read_plain(tmp / 'x.tczd')
    same = all(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64)) for a, b in zip(out, cols))
    return 'exact' if same else 'different'
