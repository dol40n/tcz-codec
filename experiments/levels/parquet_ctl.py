"""Parquet dictionary benchmark."""
import json
import resource
import sys
import time

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq


def cpu():
    r = resource.getrusage(resource.RUSAGE_SELF)
    return r.ru_utime + r.ru_stime


def load(path):
    raw = open(path, 'rb').read()
    assert raw[:4] == b'TCZD'
    n = int.from_bytes(raw[4:8], 'little')
    rows = int.from_bytes(raw[8:16], 'little')
    kinds = raw[16:16 + n]
    at = 16 + n
    cols = []
    for k in kinds:
        w = np.frombuffer(raw, dtype='<u8', count=rows, offset=at)
        cols.append(w.view('<i8') if k == 0 else w.view('<f8'))
        at += 8 * rows
    return cols, rows


def main(src, out):
    cols, rows = load(src)
    names = [f'c{i}' for i in range(len(cols))]
    table = pa.Table.from_arrays([pa.array(c) for c in cols], names=names)
    res = dict(input=src, rows=rows, columns=len(cols), pyarrow=pa.__version__, variants={})
    chunks = {}
    for dic in (True, False):
        for comp in ('zstd', 'none'):
            name = f"{'dict' if dic else 'plain'}_{comp}"
            sink = pa.BufferOutputStream()
            c0, t0 = cpu(), time.perf_counter()
            pq.write_table(table, sink, row_group_size=rows, use_dictionary=dic, dictionary_pagesize_limit=1 << 30,
                           compression=comp, compression_level=19 if comp == 'zstd' else None, data_page_size=1,
                           write_batch_size=256, write_statistics=False, write_page_index=True)
            buf = sink.getvalue()
            wcpu, wwall = cpu() - c0, time.perf_counter() - t0
            c0 = cpu()
            back = pq.read_table(pa.BufferReader(buf))
            rcpu = cpu() - c0
            exact = all(np.array_equal(np.asarray(back.column(i).to_numpy()).view('<u8'), c.view('<u8')) for i, c in enumerate(cols))
            meta = pq.ParquetFile(pa.BufferReader(buf)).metadata
            assert meta.num_row_groups == 1
            chunks[name] = [meta.row_group(0).column(i).total_compressed_size for i in range(len(cols))]
            res['variants'][name] = dict(bytes=buf.size, exact=exact, write_cpu_s=round(wcpu, 2), write_wall_s=round(wwall, 3),
                                         read_cpu_s=round(rcpu, 2), dictionary_columns=sum(
                                             'RLE_DICTIONARY' in str(meta.row_group(0).column(i).encodings) for i in range(len(cols))))
            if not exact:
                raise SystemExit(f'{name}: read back differs')
    for comp in ('zstd', 'none'):
        d, p = chunks[f'dict_{comp}'], chunks[f'plain_{comp}']
        res['variants'][f'percol_min_{comp}'] = dict(
            bytes=res['variants'][f'dict_{comp}']['bytes'] - sum(max(0, a - b) for a, b in zip(d, p)),
            note='post hoc per-column minimum of dictionary and plain chunks, metadata not re-measured')
    res['peak_rss_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    json.dump(res, open(out, 'w'), indent=1)
    print(json.dumps({k: v['bytes'] for k, v in res['variants'].items()}))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
