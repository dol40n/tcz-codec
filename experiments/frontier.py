"""Replicate both historical Frontier paths; isolate scale/plan vs implementation."""
import argparse
import json
import warnings
from dataclasses import asdict
from pathlib import Path

from src import tcz, tcz_rs
from experiments.data import ROOT, check, digest, frontier, sha


def inspect(blob: bytes) -> dict:
    r = tcz.Reader(blob[4:])
    rows, block, n, flags = (r.uv() for _ in range(4))
    if blob[:4] != tcz.MAGIC or flags:
        raise ValueError('expected TCZ2, no CRC')
    types, extras = [], []
    for index in range(n):
        k, e = r.take(2)
        d, f = (r.uv(), r.take(1)[0]) if k == tcz.FLOAT_SCALED else (1, 0)
        types.append([k, e, d, f])
        extras.extend([index] * tcz.flt.n_extras(k, f))
    owner = list(range(n)) + extras
    plan = tcz.read_plan(r, len(owner))
    grids = [(r.sv(), r.uv()) for _ in owner]
    streams = [0] * n
    blocks = []
    while r.pos < len(r.raw):
        part = tcz.Reader(r.take(r.uv()))
        blocks.append(part.uv())
        for i in tcz.disc.decode_order(len(owner), plan):
            start = part.pos
            if not part.take(1)[0] & 64:
                part.sv(), part.uv()
            part.take(part.uv())
            streams[owner[i]] += part.pos - start
        if part.pos != len(part.raw):
            raise ValueError('trailing stream data')
    return dict(rows=rows, block=block, blocks=blocks, types=types, plan={i: asdict(p) for i, p in plan.items()},
                grids=grids, stream_bytes=streams, framing_bytes=len(blob)-sum(streams))


def reproduce(folder: Path) -> dict:
    table, source = frontier(folder)
    common = dict(block_rows=4096, level=19, checksum=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('once')
        py = tcz.encode(table.cols, **common)
        prefix = tcz_rs.learn_plan(table.cols, rows=4096)
        native, ni = tcz_rs.encode(table.cols, prefix, **common)
        shared, si = tcz_rs.encode(table.cols, py, **common)
    report = ROOT / 'docs/results/early/tsdb-compare.json'
    old = json.loads(report.read_text())['pc']['dc_frontier']
    results = {}
    for name, blob in [('python', py), ('rust_prefix', native), ('rust_shared', shared)]:
        check(table.cols, tcz.decode(blob))
        check(table.cols, tcz_rs.decode(blob))
        results[name] = dict(bytes=len(blob), sha256=sha(blob), python_exact=True, rust_exact=True, **inspect(blob))
    a, b = results['python'], results['rust_prefix']
    delta = {name: x-y for name, x, y in zip(table.names, a['stream_bytes'], b['stream_bytes']) if x != y}
    return dict(input=source, settings=common, historical_report_sha256=digest(report),
                historical_sizes=[old[k]['bytes'] for k in ('tcz', 'tcz_native')],
                prefix_template_sha256=sha(prefix), archives=results, shared_identical=shared == py,
                plan_dropped=[ni['plan_dropped'], si['plan_dropped']],
                python_minus_prefix_stream_bytes=delta, framing_delta=a['framing_bytes']-b['framing_bytes'],
                warnings=sorted({f'{Path(w.filename).name}:{w.lineno}: {w.message}' for w in caught}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    print(json.dumps(reproduce(parser.parse_args().folder), indent=1))
