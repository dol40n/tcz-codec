"""Python access to the native TCZ2 codec in rust/ (build: cd rust && cargo build --release).

Plan discovery stays in Python: `learn_plan` writes a small TCZ2 file whose header carries the plan,
and the native encoder reuses it for any amount of data from the same kind of device.
"""

import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import tcz

BIN = Path(__file__).resolve().parent.parent / 'rust' / 'target' / 'release' / 'tcz'


def write_plain(path: Path, cols: list[np.ndarray]) -> None:
    """TCZD: b'TCZD', u32 ncols, u64 rows, kind byte per column (0 int64, 1 float64), columns as LE words."""
    rows = len(cols[0]) if cols else 0
    floats = [np.asarray(c).dtype.kind == 'f' for c in cols]
    with open(path, 'wb') as f:
        f.write(b'TCZD' + np.uint32(len(cols)).tobytes() + np.uint64(rows).tobytes() + bytes(map(int, floats)))
        for c, fl in zip(cols, floats):
            f.write(np.ascontiguousarray(c, dtype='<f8' if fl else '<i8').tobytes())


def read_plain(path: Path) -> list[np.ndarray]:
    raw = Path(path).read_bytes()
    if raw[:4] != b'TCZD':
        raise ValueError('not a TCZD file')
    ncols = int(np.frombuffer(raw[4:8], '<u4')[0])
    rows = int(np.frombuffer(raw[8:16], '<u8')[0])
    at, cols = 16 + ncols, []
    for k in raw[16:16 + ncols]:
        cols.append(np.frombuffer(raw[at:at + 8 * rows], '<f8' if k else '<i8'))
        at += 8 * rows
    return cols


def run(*args) -> str:
    return subprocess.run([str(BIN), *map(str, args)], check=True, capture_output=True, text=True).stdout


def learn_plan(columns: list[np.ndarray], rows: int = 4096, **options) -> bytes:
    """Template for `encode --plan-from`: plan, grids and column types learned on the first `rows` rows.
    `options` go to `tcz.encode`; with raw_fallback=True the template pins the columns it switched to raw bits."""
    return tcz.encode([np.asarray(c)[:rows] for c in columns], block_rows=rows, **options)


def encode(columns: list[np.ndarray], plan: bytes | None = None, level: int = 19, block_rows: int = 4096,
           checksum: bool = False) -> tuple[bytes, dict]:
    """Encode natively; returns the file and the encoder's own timing (wall_s, cpu_s)."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        write_plain(d / 'in.tczd', columns)
        (d / 'plan.tcz').write_bytes(plan if plan is not None else learn_plan(columns))
        extra = ['--checksum'] if checksum else []
        info = json.loads(run('encode', d / 'in.tczd', d / 'out.tcz', '--plan-from', d / 'plan.tcz',
                              '--level', level, '--block-rows', block_rows, *extra))
        return (d / 'out.tcz').read_bytes(), info


def decode(raw: bytes, threads: int = 1) -> list[np.ndarray]:
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'a.tcz').write_bytes(raw)
        run('decode', d / 'a.tcz', d / 'a.tczd', '--threads', threads)
        return read_plain(d / 'a.tczd')


def bench(path: Path, threads: int = 1, repeat: int = 7) -> dict:
    """Median full decode of a file already on disk: wall_s, cpu_s, million_values_per_s."""
    return json.loads(run('bench', path, '--threads', threads, '--repeat', repeat))
