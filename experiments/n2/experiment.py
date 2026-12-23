"""N2 baseline experiments, including plain Zstd-19 on integer streams."""
import contextlib
import io
import json
import sys
import tempfile

import numpy as np
import zstandard as zs

from experiments import codecs
from src import tcz
from experiments.codecs import frame, integer_streams, read
from experiments.data import Table, pack
from experiments.n1 import experiment

RIVALS = ('pco', 'pco_grid', 'zstd', 'zstd_dict', 'openzl', 'parquet')
_train, _encode, _decode = codecs.train, codecs.encode, codecs.decode


def encode_plain(cols: list[np.ndarray], block: int) -> bytes:
    maps, data = tcz.internal(cols)
    out = bytearray(frame(pack([[m.kind, m.exp, m.div, m.flags] for m in maps])))
    compressor = zs.ZstdCompressor(level=19)
    for i in range(0, len(data), block):
        raw = bytearray()
        for base, step, encoded in integer_streams(data[i:i+block]):
            tcz.put_sv(raw, base)
            tcz.put_uv(raw, step)
            tcz.put_uv(raw, len(encoded))
            raw.extend(encoded)
        out.extend(frame(compressor.compress(bytes(raw))))
    return bytes(out)


def decode_plain(names: list[str], rows: int, block: int, blob: bytes) -> Table:
    stream = io.BytesIO(blob)
    maps = json.loads(read(stream))
    extras = [tcz.flt.n_extras(k, f) for k, _, _, f in maps]
    data = np.empty((len(maps)+sum(extras), rows), dtype='i8')
    for i in range(0, rows, block):
        n = min(rows-i, block)
        r = tcz.Reader(zs.ZstdDecompressor().decompress(read(stream)))
        for col in data:
            base, step = r.sv(), r.uv()
            col[i:i+n] = base + step * tcz.undelta(tcz.unvarints(r.take(r.uv()), n), 1)
        if r.pos != len(r.raw):
            raise ValueError('trailing integer data')
    if stream.read(1):
        raise ValueError('trailing bytes')
    side = iter(data[len(maps):])
    return Table(names, [tcz.flt.from_ints(*m, data[i], [next(side) for _ in range(extras[i])])
                         for i, m in enumerate(maps)])


def train(method, table):
    return None if method == 'zstd' else _train(method, table)


def encode(method, table, block, state):
    return encode_plain(table.cols, block) if method == 'zstd' else _encode(method, table, block, state)


def decode(method, names, rows, block, blob):
    return decode_plain(names, rows, block, blob) if method == 'zstd' else _decode(method, names, rows, block, blob)


codecs.train, codecs.encode, codecs.decode = train, encode, decode


if __name__ == '__main__':
    path, fingerprint, ntrain, mode, method, block = sys.argv[1:]
    with np.load(path, allow_pickle=False) as data:
        table = Table(data['names'].tolist(), [data['time'], *data['values']])
    if table.fingerprint() != fingerprint:
        raise ValueError('worker input changed')
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), contextlib.redirect_stdout(sys.stderr):
        result = experiment.measure(table, int(ntrain), mode, method, int(block))
    print(json.dumps(result, separators=(',', ':')))
