"""OpenZL gap: byte accounting of the Python TCZ2 vs OpenZL gap on Kelmarsh N2 reduced at B=256 and B=4096.

OpenZL 0.3.0 runs exactly as in N2 (experiments/codecs.py): uint64 views of every column, graph Compress(),
a fresh CCtx per block, a u32 length before every block. Three bodies per B: ALL (the N2 control, checked
by size and SHA-256 against the N2 log), A (214 FLOAT_SCALED+HAS_CORR columns of Python TCZ2), D (the other
49, time included). TCZ figures come only from the saved cost_kelmarsh_*.json; TCZ is not rebuilt.
Only sizes, hashes and checksums are written, no client data.
Usage: python -B -m experiments.audits.openzl_gap INPUTS COST_DIR OUT_DIR
"""
import argparse
import hashlib
import io
import json
import resource
import sys
import tempfile
import time
import zlib
from pathlib import Path

import numpy as np

from src import tcz_float as flt
from experiments.codecs import frame, read
from experiments.data import Table, check, digest
from experiments.gpu import project
from experiments.n1.experiment import archive, rules_for, unpack, verify_table
from experiments.n2.inputs import STUDY, train_count
from experiments.n2.run import describe, prepare

CASE, ROWS, COLUMNS = 'kelmarsh', 50512, 263
CPU_LIMIT = 300
INPUT_SHA = 'a87a57332296319fbf0a12f7cd84dafcfff665b4e49418f0393b7551ad56e2e8'
REDUCED_SHA = '613430a99ddd08fadd36bbe30b349515d3a2bf9bd7fc02b69eb183681779dc0f'
COST_SHA = {256: 'db2c5b4f8257ac4ea41c9de82472a98ae2b75ec55c961e9249cd25945e5e39e4',
            4096: 'b666f5152c855ee472985111744c8bb39b73b5377b75e2a8e57735150aeb0261'}
CONTROL = {
    256: dict(tcz=53476905, tcz_raw=53467815, o_all=59839603, ozl=59848696, T_A=48748070, T_D=4714891, H=4854,
              gap=-6371791, sha='7b771309810ed9a4e835e87d5fc4ac221d58ca9ce1b208742995e2794fa8354a'),
    4096: dict(tcz=47747430, tcz_raw=47738339, o_all=43955461, ozl=43964555, T_A=44019179, T_D=3715218, H=3942,
               gap=3782875, sha='27ce32e3405f794a1939d0e7f41b8a3f30742e56f5c117a58cb0d9064d1c0d87'),
}
DELTA_SUM = 10154666


class Stop(Exception):
    pass


def cpu() -> float:
    s = resource.getrusage(resource.RUSAGE_SELF)
    return s.ru_utime + s.ru_stime


def guard(stage: str) -> None:
    if cpu() > CPU_LIMIT:
        raise Stop(f'CPU limit {CPU_LIMIT} s exceeded at {stage}')


def need(ok: bool, what: str) -> None:
    if not ok:
        raise Stop(what)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def groups(costs: dict) -> tuple[list[int], list[int]]:
    split = {}
    for block, cost in costs.items():
        cd = cost['columns_detail']
        need(sorted(map(int, cd)) == list(range(COLUMNS)), f'columns_detail {block}: wrong index set')
        split[block] = [tuple(cd[str(i)]['kind']) for i in range(COLUMNS)]
    need(split[256] == split[4096], 'column types differ between B=256 and B=4096')
    a = [i for i, k in enumerate(split[4096]) if k[0] == flt.FLOAT_SCALED and k[3] & flt.HAS_CORR]
    return a, [i for i in range(COLUMNS) if i not in a]


def tcz_terms(cost: dict, a: list, d: list) -> dict:
    cd, t = cost['columns_detail'], cost['tcz2']
    total = lambda idx: sum(cd[str(i)]['tcz_payload'] + cd[str(i)]['tcz_meta'] for i in idx)
    return dict(T_A=total(a), T_D=total(d), H=t['header'] + t['block_length'] + t['block_rows'], raw=cost['tcz2_bytes'])


def graph():
    from openzl import ext as z
    g = z.Compressor()
    g.set_parameter(z.CParam.FormatVersion, z.MAX_FORMAT_VERSION)
    g.select_starting_graph(z.graphs.Compress()(g))
    return g


def body(cols: list[np.ndarray], block: int) -> tuple[bytes, list[int], list[str]]:
    from openzl import ext as z
    g = graph()
    out, sizes, crcs = bytearray(), [], []
    for i in range(0, ROWS, block):
        ctx = z.CCtx()
        ctx.ref_compressor(g)
        part = ctx.compress([z.Input(z.Type.Numeric, np.ascontiguousarray(x[i:i+block]).view('u8')) for x in cols])
        out.extend(frame(part))
        sizes.append(len(part))
        crcs.append(f'{zlib.crc32(part):08x}')
    return bytes(out), sizes, crcs


def unbody(blob: bytes, count: int, block: int) -> list[np.ndarray]:
    from openzl import ext as z
    stream, ctx = io.BytesIO(blob), z.DCtx()
    cols = [np.empty(ROWS, dtype='u8') for _ in range(count)]
    for i in range(0, ROWS, block):
        n = min(block, ROWS - i)
        outputs = ctx.decompress(read(stream))
        need(len(outputs) == count, f'decoded {len(outputs)} arrays, expected {count}')
        for c, o in zip(cols, outputs):
            v = np.frombuffer(o.content.as_bytes(), dtype='u8')
            need(v.shape == (n,), 'decoded array length mismatch')
            c[i:i+n] = v
    need(not stream.read(1), 'trailing bytes after the last block')
    return cols


def measure(test: Table, reduced: Table, rules: dict, a: list, d: list, block: int, terms: dict) -> dict:
    ctrl, rec = CONTROL[block], dict(block=block, blocks=-(-ROWS // block))
    t = cpu()
    data, comp = archive(test, 'reduced', 'openzl', block, rules, None)
    rec['all_encode_cpu_s'] = cpu() - t
    need(len(data) == ctrl['ozl'] and sha(data) == ctrl['sha'], f'B={block}: full OpenZL archive differs from N2')
    need(comp['payload_bytes'] == ctrl['o_all'], f'B={block}: O_all differs from N2')
    start = comp['schema_framing_bytes']
    payload = data[start:start + comp['payload_bytes']]
    t = cpu()
    roundtrip = {}
    verify_table(reduced, unpack(data), roundtrip)
    rec['all_decode_cpu_s'] = cpu() - t
    need(roundtrip['time_exact'] and roundtrip['masks_exact'] and roundtrip['table_sha256'] == REDUCED_SHA,
         f'B={block}: ALL roundtrip failed')
    rec.update(ozl_total=len(data), ozl_sha256=sha(data), O_all=len(payload), ozl_schema=len(data) - len(payload),
               all_roundtrip=roundtrip)
    guard(f'ALL {block}')

    t = cpu()
    mine, sizes_all, crc_all = body(reduced.cols, block)
    rec['all_body_cpu_s'] = cpu() - t
    need(mine == payload, f'B={block}: re-made ALL body differs from the N2 payload (call sequence not faithful)')
    rec.update(sizes_all=sizes_all, crc_all=crc_all)
    guard(f'ALL body {block}')

    parts = {}
    for name, idx in (('A', a), ('D', d)):
        t = cpu()
        blob, sizes, crcs = body([reduced.cols[i] for i in idx], block)
        enc = cpu() - t
        t = cpu()
        back = unbody(blob, len(idx), block)
        dec = cpu() - t
        parts[name] = back
        rec.update({f'O_{name}': len(blob), f'sha_{name}': sha(blob), f'sizes_{name}': sizes, f'crc_{name}': crcs,
                    f'{name}_encode_cpu_s': enc, f'{name}_decode_cpu_s': dec})
        guard(f'{name} {block}')

    cols = [None] * COLUMNS
    for name, idx in (('A', a), ('D', d)):
        for i, v in zip(idx, parts[name]):
            cols[i] = v.view('i8') if i == 0 else v.view('f8')
    need(all(c is not None for c in cols), 'assembly left a column empty')
    rebuilt = Table(reduced.names, cols)
    check(reduced.cols, rebuilt.cols)
    need(rebuilt.fingerprint() == REDUCED_SHA, f'B={block}: A+D assembly hash differs')
    rec['ad_roundtrip'] = dict(exact=True, table_sha256=REDUCED_SHA, arrays=dict(A=len(a), D=len(d)))

    tcz_schema = ctrl['tcz'] - terms['raw']
    need(rec['ozl_schema'] - tcz_schema == 3, f'B={block}: outer schema difference is not 3 B')
    S = rec['O_A'] + rec['O_D'] - rec['O_all']
    per_block = [x + y - z for x, y, z in zip(rec['sizes_A'], rec['sizes_D'], rec['sizes_all'])]
    need(sum(per_block) + 4 * rec['blocks'] == S, 'per-block S does not add up')
    four = dict(A=terms['T_A'] - rec['O_A'], D=terms['T_D'] - rec['O_D'], S=S, H=terms['H'] - 3)
    gap = ctrl['tcz'] - rec['ozl_total']
    need(gap == ctrl['gap'], f'B={block}: TCZ-OZL gap differs from control')
    need(sum(four.values()) == gap, f'B={block}: four terms {sum(four.values())} != gap {gap}')
    q = np.percentile(per_block, [0, 25, 50, 75, 100]).tolist()
    rec.update(tcz_total=ctrl['tcz'], tcz_schema=tcz_schema, **terms, S=S, S_without_second_u32=S - 4 * rec['blocks'],
               terms=four, gap=gap, per_block_S_core=dict(quantiles=q, negative=sum(x < 0 for x in per_block),
                                                          total=sum(per_block)))
    return rec


def main(inputs: Path, cost_dir: Path, out: Path) -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_LIMIT + 30, CPU_LIMIT + 60))
    out.mkdir(parents=True, exist_ok=False)
    from importlib.metadata import version
    from openzl import ext as z
    log = dict(case=CASE, python=sys.version, numpy=np.__version__, openzl=version('openzl'),
               openzl_format_version=int(z.MAX_FORMAT_VERSION), graph='Compress', stage='start')
    t0, w0 = cpu(), time.perf_counter()
    try:
        need(log['openzl'] == '0.3.0', 'OpenZL version is not 0.3.0')
        costs = {}
        for block in (256, 4096):
            raw = (cost_dir / f'cost_kelmarsh_{block}.json').read_bytes()
            need(sha(raw) == COST_SHA[block], f'cost_kelmarsh_{block}.json hash differs')
            costs[block] = json.loads(raw)
            need(costs[block]['block'] == block and costs[block]['rows'] == ROWS, 'cost file header differs')
        a, d = groups(costs)
        need(len(a) == 214 and len(d) == 49 and 0 in d, 'unexpected A/D split')
        log.update(A=a, D=d, cost_sha256={str(k): v for k, v in COST_SHA.items()})
        terms = {}
        for block in (256, 4096):
            terms[block] = tcz_terms(costs[block], a, d)
            for k in ('T_A', 'T_D', 'H'):
                need(terms[block][k] == CONTROL[block][k], f'B={block}: {k} differs from control')
            need(terms[block]['raw'] == CONTROL[block]['tcz_raw'] == sum(terms[block][k] for k in ('T_A', 'T_D', 'H')),
                 f'B={block}: TCZ terms do not add to the file size')

        pinned = json.loads((STUDY / 'candidates.json').read_text())[CASE]
        source = inputs.resolve(strict=True) / f'{CASE}.dat'
        need(source.is_file() and not source.is_symlink() and source.stat().st_size == pinned['bytes'], 'input size')
        need(digest(source) == pinned['sha256'], 'kelmarsh.dat SHA-256 differs')
        log['stage'] = 'prepare'
        t = cpu()
        with tempfile.TemporaryDirectory() as tmp:
            info = prepare(inputs, CASE, Path(tmp))
            with np.load(Path(tmp) / f'{CASE}.npz', allow_pickle=False) as data:
                table = Table(data['names'].tolist(), [data['time'], *data['values']])
        need(info['input_sha256'] == INPUT_SHA and info['reduced']['sha256'] == REDUCED_SHA, 'lock hashes differ')
        ntrain = train_count(CASE)
        test = table.subset(slice(ntrain, None))
        rules = rules_for(table.subset(slice(ntrain)))
        reduced = project(test, rules)
        desc = describe(reduced)
        need(desc['sha256'] == REDUCED_SHA and len(reduced.cols) == COLUMNS and desc['rows'] == ROWS, 'reduced differs')
        need(reduced.cols[0].dtype == np.int64 and all(c.dtype == np.float64 for c in reduced.cols[1:]), 'dtypes')
        log.update(input_sha256=INPUT_SHA, reduced_sha256=REDUCED_SHA, prepare_cpu_s=cpu() - t,
                   nan_values=sum(desc['nan_by_channel']), negative_zero=desc['negative_zero'],
                   names_sha256=sha(json.dumps(reduced.names).encode()))
        guard('prepare')

        results = {}
        for block in (256, 4096):
            log['stage'] = f'B={block}'
            results[block] = measure(test, reduced, rules, a, d, block, terms[block])
        change = {k: results[4096]['terms'][k] - results[256]['terms'][k] for k in ('A', 'D', 'S', 'H')}
        need(sum(change.values()) == DELTA_SUM, f'change sum {sum(change.values())} != {DELTA_SUM}')
        log.update(results={str(b): r for b, r in results.items()}, change_4096_minus_256=change, stage='done', ok=True)
    except Exception as exc:
        log.update(ok=False, stop=f'{type(exc).__name__}: {exc}'[:400])
    log.update(cpu_s=cpu() - t0, wall_s=time.perf_counter() - w0,
               peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)
    (out / 'log.json').write_text(json.dumps(log, indent=1, sort_keys=True))
    print(json.dumps(dict(ok=log['ok'], stop=log.get('stop'), cpu_s=round(log['cpu_s'], 1))))
    if not log['ok']:
        sys.exit(2)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('inputs', type=Path)
    p.add_argument('cost_dir', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    main(args.inputs, args.cost_dir, args.out)
