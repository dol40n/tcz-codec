"""Original codecs for the replication. All frames and dictionaries are charged."""
import io
import json
import struct

import numpy as np
import pcodec
from pcodec import standalone as pco
import zstandard as zs

from src import tcz, tcz_validate
from experiments.data import Table, pack

CODECS = ('tcz', 'pco', 'pco_grid', 'zstd_dict', 'openzl', 'parquet')
DICT_BYTES = 16384


def frame(data: bytes) -> bytes:
    return struct.pack('<I', len(data)) + data


def read(stream: io.BytesIO) -> bytes:
    size, = struct.unpack('<I', stream.read(4))
    data = stream.read(size)
    if len(data) != size:
        raise ValueError('short frame')
    return data


def integer_streams(data: np.ndarray):
    for col in data.T:
        base, step = tcz.disc.grid(col)
        yield base, step, tcz.varints(tcz.delta((col - base) // step, 1))


def train(method: str, table: Table):
    if method in ('tcz', 'pco_grid'):
        return tcz_validate.learn(table.cols, None if method == 'tcz' else 'none')
    if method == 'zstd_dict':
        _, data = tcz.internal(table.cols)
        samples = [v for i in range(0, len(data), 256) for _, _, v in integer_streams(data[i:i+256])]
        return zs.train_dictionary(DICT_BYTES, samples).as_bytes()
    return None


def encode_dict(cols: list[np.ndarray], block: int, dictionary: bytes) -> bytes:
    maps, data = tcz.internal(cols)
    out = bytearray(frame(dictionary) + frame(pack([[m.kind, m.exp, m.div, m.flags] for m in maps])))
    compressor = zs.ZstdCompressor(level=19, dict_data=zs.ZstdCompressionDict(dictionary))
    for i in range(0, len(data), block):
        raw = bytearray()
        for base, step, encoded in integer_streams(data[i:i+block]):
            tcz.put_sv(raw, base)
            tcz.put_uv(raw, step)
            tcz.put_uv(raw, len(encoded))
            raw.extend(encoded)
        out.extend(frame(compressor.compress(raw)))
    return bytes(out)


def decode_dict(stream: io.BytesIO, rows: int, block: int) -> list[np.ndarray]:
    decoder = zs.ZstdDecompressor(dict_data=zs.ZstdCompressionDict(read(stream)))
    maps = json.loads(read(stream))
    extras = [tcz.flt.n_extras(k, f) for k, _, _, f in maps]
    data = np.empty((len(maps)+sum(extras), rows), dtype='i8')
    for i in range(0, rows, block):
        n = min(rows-i, block)
        r = tcz.Reader(decoder.decompress(read(stream)))
        for col in data:
            base, step = r.sv(), r.uv()
            col[i:i+n] = base + step * tcz.undelta(tcz.unvarints(r.take(r.uv()), n), 1)
        if r.pos != len(r.raw):
            raise ValueError('trailing integer data')
    side = iter(data[len(maps):])
    return [tcz.flt.from_ints(*m, data[i], [next(side) for _ in range(extras[i])]) for i, m in enumerate(maps)]


def encode(method: str, table: Table, block: int, state) -> bytes:
    cols = table.cols
    if method in ('tcz', 'pco_grid'):
        plan, grids = state
        # Same rule as tcz_validate: auxiliary streams use unit default grids.
        extra = tcz.internal(cols)[1].shape[1]-len(cols)
        allow = (tcz.ZSTD, tcz.RICE, tcz.PCODEC) if method == 'tcz' else (tcz.PCODEC,)
        return tcz.encode(cols, plan=plan, grids=grids+[(0, 1)]*extra, block_rows=block, level=19, allow=allow)
    if method == 'zstd_dict':
        return encode_dict(cols, block, state)
    if method == 'parquet':
        import pyarrow as pa
        import pyarrow.parquet as pq
        sink = pa.BufferOutputStream()
        pq.write_table(pa.Table.from_arrays(cols, names=table.names), sink, row_group_size=block,
                       compression='zstd', compression_level=19, write_statistics=False)
        return sink.getvalue().to_pybytes()
    if method == 'openzl':
        from openzl import ext as z
        graph = z.Compressor()
        graph.set_parameter(z.CParam.FormatVersion, z.MAX_FORMAT_VERSION)
        graph.select_starting_graph(z.graphs.Compress()(graph))
    out = bytearray()
    for i in range(0, len(cols[0]), block):
        part = [np.ascontiguousarray(x[i:i+block]) for x in cols]
        if method == 'pco':
            for x in part:
                out.extend(frame(pco.simple_compress(x, pcodec.ChunkConfig())))
        elif method == 'openzl':
            ctx = z.CCtx()
            ctx.ref_compressor(graph)
            out.extend(frame(ctx.compress([z.Input(z.Type.Numeric, x.view('u8')) for x in part])))
        else:
            raise ValueError('unknown codec')
    return bytes(out)


def decode(method: str, names: list[str], rows: int, block: int, blob: bytes) -> Table:
    stream = io.BytesIO(blob)
    if method in ('tcz', 'pco_grid'):
        return Table(names, tcz.decode(blob))
    if method == 'parquet':
        import pyarrow.parquet as pq
        tab = pq.read_table(stream, use_threads=False)
        return Table(tab.column_names, [x.to_numpy() for x in tab.columns])
    if method == 'zstd_dict':
        cols = decode_dict(stream, rows, block)
    else:
        cols = [np.empty(rows, dtype='f8' if i else 'i8') for i in range(len(names))]
        if method == 'openzl':
            from openzl import ext as z
            ctx = z.DCtx()
        for i in range(0, rows, block):
            if method == 'pco':
                values = [np.asarray(pco.simple_decompress(read(stream))) for _ in names]
            elif method == 'openzl':
                outputs = ctx.decompress(read(stream))
                values = [np.frombuffer(o.content.as_bytes(), dtype=c.dtype) for o, c in zip(outputs, cols, strict=True)]
            else:
                raise ValueError('unknown codec')
            for c, v in zip(cols, values, strict=True):
                if v.shape != c[i:i+block].shape or v.dtype != c.dtype:
                    raise ValueError('decoded stream schema mismatch')
                c[i:i+block] = v
    if stream.read(1):
        raise ValueError('trailing frames')
    return Table(names, cols)
