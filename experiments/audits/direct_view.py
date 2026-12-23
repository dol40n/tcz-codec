"""Direct view: two diagnostic layouts in the existing TCZ2 format on Elec321 at B=256, after the fact.

ALL-DIRECT: every float64 column FLOAT_BITS with a FLOAT_VIEW record, the int64 time column INT with a Pcodec order-0
record; header grids (0,1), default flag, empty plan, no CRC. MIX38: the same payload bytes for 297 columns, and for the
38 columns with B.raw=false in the frozen block-probe selection the C256 type, both header grids and the K and corr records.
One Pcodec pass (one compression per column block, each decoded and compared bit for bit); no encode, no Zstd.
Usage: python -B -m experiments.audits.direct_view BINARY C256_DIR P1_DIR COST_JSON OUT_DIR
"""
import argparse
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pcodec
from pcodec import standalone as pco

from src import tcz, tcz_rs
from src import tcz_float as flt
from experiments.audits.block_probe import decoded_equal, grid_bytes, header_bytes, raw_records, type_bytes
from experiments.audits.rice_width import cpu, need, parse, records, run, sha, uvlen

SHA = dict(c256='203b2303b193046026ec27f36b23e6da589ac6ecaa866918c8214c8e5bc65ccd',
           binary='34b83cdbbd8407349d0cf9049f0499a9387ed89b9115e229ad6c299c474632dc',
           tczd='62c426081b1d4552a394322509f29803000bdce3c5cdb13192ef6b611a13aad7',
           selection='50b4d3a3fb46d1a7dcf8ef6b29ab8fa113e6a92089e64b08cd22203638db2d7b',
           columns='791fee8037e346ec7dc9718e2afa6259af8af47424d6054dcdfc7452e39554e5',
           log='fac406955797c1cde81c126d0b09403bcdb2985290869c26f39117c35dbc00e3',
           cost='e9d7abd98d9b22bf9133bd2a4d32405d8bdbbd5dfb766d961e5399df1da1f7d1')
ROWS, BLOCK, NCOLS, NINT, NBLOCKS, CPU_LIMIT = 65536, 256, 335, 545, 256, 180
C256_BYTES, N2_PCO_U32, N_PER, N_KEEP = 51306381, 43654615, 210, 38
VIEW_FLAGS = 1 << 6 | tcz.PCODEC << 4 | tcz.FLOAT_VIEW
INT_FLAGS = 1 << 6 | tcz.PCODEC << 4
CFG = pcodec.ChunkConfig()


def guard(stage: str) -> None:
    need(cpu() <= CPU_LIMIT, f'CPU limit {CPU_LIMIT} s exceeded at {stage}')


def record(flags: int, payload: bytes) -> bytes:
    b = bytearray([flags])
    tcz.put_uv(b, len(payload))
    return bytes(b + payload)


def build(types: list, grids: list, recs: list) -> bytes:
    out = bytearray(header_bytes(ROWS, types, grids))
    for rs in recs:
        body = bytearray()
        tcz.put_uv(body, BLOCK)
        for r in rs:
            body += r
        tcz.put_uv(out, len(body))
        out += body
    return bytes(out)


def balance(raw: bytes, h: dict) -> tuple[list, list]:
    blocks, _ = records(raw, h, False)
    for m, rows, items in blocks:
        need(rows == BLOCK and m == int(uvlen(rows)) + sum(1 + len(g) + int(uvlen(len(p))) + len(p) for _, _, g, p in items),
             'block balance does not close')
    need(h['start'] + sum(int(uvlen(m)) + m for m, _, _ in blocks) == len(raw), 'file balance does not close')
    return blocks, [m for m, _, _ in blocks]


def main(binary: Path, cdir: Path, p1: Path, cost_json: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    work = out / 'work'
    work.mkdir()
    log, t0, stage = dict(python=sys.version, numpy=np.__version__, pcodec=pcodec.__version__), time.perf_counter(), {}

    def mark(name, since):
        stage[name] = round(cpu() - since, 3)
        guard(name)

    try:
        t = cpu()
        need(pcodec.__version__ == '1.1.0', 'Pcodec version differs')
        for name, path in (('binary', binary), ('c256', cdir / 'C256.tcz'), ('selection', p1 / 'selection.json'),
                           ('columns', p1 / 'columns.json'), ('log', p1 / 'log.json'), ('cost', cost_json)):
            need(sha(path.read_bytes()) == SHA[name], f'{name} hash differs')
        rc = json.loads((cdir / 'RECEIPT.json').read_text())
        need(rc['sha256'] == SHA['c256'] and rc['binary_sha256'] == SHA['binary'] and rc['test_tczd_sha256'] == SHA['tczd'],
             'C256 RECEIPT differs')
        p1log = json.loads((p1 / 'log.json').read_text())
        need(p1log['ok'] and p1log['cost_json_sha256'] == SHA['cost'], 'P1 log')
        per = json.loads((p1 / 'selection.json').read_text())['per_column']
        keep = sorted(int(c) for c, v in per.items() if v['B']['raw'] is False)
        need(len(per) == N_PER and len(keep) == N_KEEP, f'KEEP38 has {len(keep)} columns')
        kj = json.dumps(dict(rule='per_column[c].B.raw == false in the block-probe selection.json (sha 50b4d3a3...)',
                             columns=keep)).encode()
        (out / 'keep38.json').write_bytes(kj)
        (out / 'keep38.json').chmod(0o444)
        log.update(keep38=keep, keep38_sha256=sha(kj))

        log['decode_c256'] = run(binary, ['decode', cdir / 'C256.tcz', work / 'test.tczd'])
        need(sha((work / 'test.tczd').read_bytes()) == SHA['tczd'], 'decoded TCZD hash differs')
        cols = tcz_rs.read_plain(work / 'test.tczd')
        c256 = (cdir / 'C256.tcz').read_bytes()
        need(len(c256) == C256_BYTES, 'C256 size')
        h = parse(c256)
        need(h['rows'] == ROWS and h['ncols'] == NCOLS and h['nint'] == NINT and h['plan'] == {} and h['options'] == 0
             and h['block_rows'] == BLOCK, 'C256 header')
        need(len(cols) == NCOLS and cols[0].dtype == np.int64 and all(c.dtype == np.float64 for c in cols[1:]),
             'expected int64 time and 334 float64 columns')
        need(all(tuple(h['types'][c])[0] == tcz.FLOAT_SCALED and h['types'][c][3] == flt.HAS_CORR for c in keep),
             'KEEP38 are not all FLOAT_SCALED with one correction')
        need(h['types'][0][0] == tcz.INT, 'time is not INT in C256')
        others = [c for c in range(NCOLS) if c not in keep]
        log['others'] = dict(count=len(others), int64=sum(cols[c].dtype == np.int64 for c in others),
                             float64=sum(cols[c].dtype == np.float64 for c in others))
        keys = [(c, -1) for c in range(NCOLS)] + [(c, k) for c, (kind, _, _, f) in enumerate(h['types'])
                                                  for k in range(flt.n_extras(kind, f))]
        extra_of = {c: j for j, (c, k) in enumerate(keys) if k >= 0}
        cblocks, _ = records(c256, h, False)
        crec = raw_records(cblocks)
        mark('0 inputs and C256', t)

        t = cpu()
        pay, inexact, tp = [[None] * NBLOCKS for _ in range(NCOLS)], 0, time.process_time()
        for c in range(NCOLS):
            col = cols[c]
            for b in range(NBLOCKS):
                a = np.ascontiguousarray(col[b * BLOCK:(b + 1) * BLOCK])
                p = pco.simple_compress(a, CFG)
                back = np.asarray(pco.simple_decompress(p))
                inexact += not (back.dtype == a.dtype and np.array_equal(back.view(np.int64), a.view(np.int64)))
                pay[c][b] = p
        need(inexact == 0, f'{inexact} Pcodec payloads do not decode bit for bit')
        lens = np.array([[len(p) for p in row] for row in pay])
        log['pcodec_pass'] = dict(calls_compress=NCOLS * NBLOCKS, calls_decode=NCOLS * NBLOCKS,
                                  cpu_s=round(time.process_time() - tp, 3), payload_sum=int(lens.sum()),
                                  payload_time=int(lens[0].sum()), payload_floats=int(lens[1:].sum()),
                                  p_lt_128=int((lens < 128).sum()), p_max=int(lens.max()), p_min=int(lens.min()),
                                  mac_guarantee_256=2220, within_guarantee=bool(lens.max() <= 2220),
                                  uvlen_counts={str(k): int((uvlen(lens) == k).sum()) for k in (1, 2, 3)},
                                  n2_cost_json_payload=N2_PCO_U32 - 4 * NCOLS * NBLOCKS)
        mark('1 Pcodec pass', t)

        t = cpu()
        direct = [[record(INT_FLAGS if c == 0 else VIEW_FLAGS, pay[c][b]) for c in range(NCOLS)] for b in range(NBLOCKS)]
        ad_types = [(tcz.INT, 0, 1, 0)] + [(tcz.FLOAT_BITS, 0, 1, 0)] * (NCOLS - 1)
        ad = build(ad_types, [(0, 1)] * NCOLS, direct)
        mx_types = [tuple(h['types'][c]) if c in keep else ad_types[c] for c in range(NCOLS)]
        mx_grids = [h['grids'][c] if c in keep else (0, 1) for c in range(NCOLS)] + [h['grids'][extra_of[c]] for c in keep]
        mx_recs = [[crec[b][1][c] if c in keep else direct[b][c] for c in range(NCOLS)] +
                   [crec[b][1][extra_of[c]] for c in keep] for b in range(NBLOCKS)]
        mx = build(mx_types, mx_grids, mx_recs)
        del direct, mx_recs
        files = {}
        for name, raw, types, nint in (('ALL-DIRECT', ad, ad_types, NCOLS), ('MIX38', mx, mx_types, NCOLS + len(keep))):
            hh = parse(raw)
            need(hh['types'] == [tuple(x) for x in types] and hh['nint'] == nint and hh['plan'] == {} and
                 hh['options'] == 0 and hh['rows'] == ROWS and all(s >= 1 for _, s in hh['grids']), f'{name} header')
            blocks, bodies = balance(raw, hh)
            files[name] = dict(raw=raw, h=hh, blocks=blocks, bodies=bodies)
        a_rec, m_rec = raw_records(files['ALL-DIRECT']['blocks']), raw_records(files['MIX38']['blocks'])
        mxkeys = [(c, -1) for c in range(NCOLS)] + [(c, 0) for c in keep]
        same_common = all(m_rec[b][1][c] == a_rec[b][1][c] for b in range(NBLOCKS) for c in others)
        same_keep = all(m_rec[b][1][c] == crec[b][1][c] and m_rec[b][1][NCOLS + i] == crec[b][1][extra_of[c]]
                        for b in range(NBLOCKS) for i, c in enumerate(keep))
        need(same_common and same_keep and all(mxkeys[NCOLS + i][0] == c for i, c in enumerate(keep)),
             'record identity check failed')
        log['identity'] = dict(common_297_records_equal_to_all_direct=NBLOCKS * len(others),
                               keep38_records_equal_to_c256=NBLOCKS * len(keep) * 2)
        mark('2 build, headers, balance, identity', t)

        t = cpu()
        for name, f in files.items():
            path = out / f'{name}.tcz'
            path.write_bytes(f['raw'])
            f['rust'] = run(binary, ['decode', path, work / 'back.tczd'])
            need(sha((work / 'back.tczd').read_bytes()) == SHA['tczd'], f'{name} Rust decode differs')
            (work / 'back.tczd').unlink()
            need(decoded_equal(f['raw'], cols), f'{name} Python decode differs')
            path.chmod(0o444)
            hb = f['h']['start']
            f['receipt'] = dict(file=path.name, bytes=len(f['raw']), sha256=sha(f['raw']), header_bytes=hb,
                                block_framing=sum(int(uvlen(m)) for m in f['bodies']),
                                block_bodies=sum(f['bodies']), rust_decode_sha256=SHA['tczd'], rust_roundtrip=True,
                                python_roundtrip=True, binary_sha256=SHA['binary'], source_c256=SHA['c256'],
                                keep38_sha256=log['keep38_sha256'], layout='diagnostic layout, not an encode')
            (out / f'RECEIPT-{name}.json').write_text(json.dumps(f['receipt'], indent=1))
        mark('3 decoders', t)

        t = cpu()
        gains = {}
        for c in keep:
            j = extra_of[c]
            ad_c = sum(len(a_rec[b][1][c]) for b in range(NBLOCKS)) + type_bytes(ad_types[c]) + grid_bytes((0, 1))
            mx_c = sum(len(crec[b][1][c]) + len(crec[b][1][j]) for b in range(NBLOCKS)) + type_bytes(h['types'][c]) + \
                grid_bytes(h['grids'][c]) + grid_bytes(h['grids'][j])
            gains[c] = dict(all_direct=ad_c, mix38=mx_c, gain=ad_c - mx_c, pco_payload=int(lens[c].sum()))
        fa, fm = files['ALL-DIRECT']['receipt'], files['MIX38']['receipt']
        need(fa['bytes'] - fm['bytes'] == sum(g['gain'] for g in gains.values()) + fa['block_framing'] - fm['block_framing'],
             'ALL-DIRECT - MIX38 balance does not close')
        total = int(lens.sum())
        recs = NCOLS * NBLOCKS
        need(lens.max() < 65536, 'a payload does not fit u16')
        top = sorted(gains.items(), key=lambda kv: -kv[1]['gain'])
        log['result'] = dict(
            all_direct=fa, mix38=fm, c256=C256_BYTES,
            pco_u32_this_run=total + 4 * recs, pco_u16_this_run=total + 2 * recs, pco_u32_n2=N2_PCO_U32,
            mix_minus_all_direct=fm['bytes'] - fa['bytes'], mix_minus_c256=fm['bytes'] - C256_BYTES,
            mix_minus_pco_u32=fm['bytes'] - total - 4 * recs, mix_minus_pco_u16=fm['bytes'] - total - 2 * recs,
            all_direct_minus_pco_u32=fa['bytes'] - total - 4 * recs, all_direct_minus_pco_u16=fa['bytes'] - total - 2 * recs,
            gains_sum=sum(g['gain'] for g in gains.values()), gains_positive=sum(g['gain'] > 0 for g in gains.values()),
            gains_positive_bytes=sum(g['gain'] for g in gains.values() if g['gain'] > 0),
            gains_negative_bytes=sum(g['gain'] for g in gains.values() if g['gain'] < 0),
            top5=[dict(column=c, **g) for c, g in top[:5]], top5_sum=sum(g['gain'] for _, g in top[:5]),
            review_bounds=dict(all_direct_upper=43571488, all_direct_lower=43485472, mix_upper=42966071, mix_lower=42889783))
        (out / 'keep38_gains.json').write_text(json.dumps({str(c): g for c, g in gains.items()}, indent=1))
        mark('4 gains', t)
        log['ok'] = True
    except Exception as exc:
        log.update(ok=False, stop=f'{type(exc).__name__}: {exc}'[:400])
    for f in ('test.tczd', 'back.tczd'):
        (work / f).unlink(missing_ok=True)
    log.update(stage_cpu_s=stage, cpu_s=round(cpu(), 2), wall_s=round(time.perf_counter() - t0, 2),
               peak_rss_self_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)
    (out / 'log.json').write_text(json.dumps(log, indent=1, default=int))
    print(json.dumps(dict(ok=log['ok'], stop=log.get('stop'), cpu_s=log['cpu_s'], result=log.get('result'))))
    if not log['ok']:
        sys.exit(2)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('binary', 'c256_dir', 'p1_dir', 'cost_json', 'out'):
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    main(a.binary, a.c256_dir, a.p1_dir, a.cost_json, a.out)
