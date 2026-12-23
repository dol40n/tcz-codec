"""Diagnostic, outside the frozen N2 series: an exact byte balance of the Python TCZ2 and TCZP files against the
`pco` rival (Pcodec per float64 column and block, 4-byte frame) for one N2 set and block size.

Every byte of each file is assigned to one category, and the categories must sum to the file size. Per column,
a ladder separates the cost of the integer representation from TCZ's own coding choices:
  pco_float   Pcodec on the float64 column block (the rival's payload, without its frame)
  pco_ints    Pcodec on each internal int64 channel of the column (main, mask, correction), same block
  tcz_payload TCZ2 payloads of those channels (its delta order and backend choice)
  tcz_meta    TCZ2 per-record bytes of those channels (flags, grid, payload length)

Usage: PYTHONPATH=. python scripts/n2_cost_breakdown.py INPUTS CACHE CASE BLOCK OUT.json
"""
import argparse
import collections
import json
from pathlib import Path

import numpy as np
import pcodec
from pcodec import standalone

from src import tcz, tcz_float as flt, tcz_validate
from src import tcz_discover as disc
from experiments.data import Table
from experiments.tczp import pool
from experiments.ablation.cell import MODES
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n2.inputs import train_count
from experiments.n2.run import prepare

KIND = {flt.INT: 'int', flt.FLOAT_DEC: 'float_dec', flt.FLOAT_BITS: 'float_bits', flt.FLOAT_DEC_MASK: 'float_dec_mask',
        flt.FLOAT_SCALED: 'float_scaled'}


def uvlen(n: int) -> int:
    return len(pool.uv(n))


def role(key: tuple, types: list) -> str:
    col, k = key
    if k == -1:
        return 'time' if col == 0 else 'main'
    kind, _, _, flags = types[col]
    has_mask = kind == flt.FLOAT_DEC_MASK or (kind == flt.FLOAT_SCALED and flags & flt.HAS_MASK)
    return 'mask' if has_mask and k == 0 else 'correction'


def tcz2_balance(raw: bytes, keys: list, types: list) -> tuple[dict, dict]:
    start, nint, plan = pool.header(raw)
    cat = collections.Counter(header=start)
    per = collections.defaultdict(collections.Counter)
    for b in pool.blocks(raw, start):
        cat['block_length'] += uvlen(len(b))
        rows, recs = pool.records(b, nint, plan)
        cat['block_rows'] += uvlen(rows)
        for c, flags, grid, payload in recs:
            r = role(keys[c], types)
            cat[f'{r}_meta'] += 1 + len(grid) + uvlen(len(payload))
            cat[f'{r}_payload'] += len(payload)
            per[keys[c][0]]['tcz_meta'] += 1 + len(grid) + uvlen(len(payload))
            per[keys[c][0]]['tcz_payload'] += len(payload)
    assert sum(cat.values()) == len(raw), (sum(cat.values()), len(raw))
    return dict(cat), per


def tczp_balance(raw: bytes, keys: list, types: list) -> dict:
    r = tcz.Reader(raw[4:])
    hlen = r.uv()
    head = r.take(hlen)
    start, nint, plan = pool.header(head)
    groups = r.uv()
    cls = [r.uv() for _ in range(nint)]
    cat = collections.Counter(header=4 + uvlen(hlen) + hlen, class_table=r.pos - uvlen(hlen) - hlen)
    for _ in range(0, 1 << 62):
        if r.pos >= len(r.raw):
            break
        size = r.uv()
        cat['block_length'] += uvlen(size)
        b = tcz.Reader(r.take(size))
        rows = b.uv()
        cat['block_rows'] += uvlen(rows)
        recs = []
        for c in disc.decode_order(nint, plan):
            at = b.pos
            flags = b.take(1)[0]
            if not (flags >> 6) & 1:
                b.sv(), b.uv()
            recs.append((c, flags))
            cat[f'{role(keys[c], types)}_flags_grid'] += b.pos - at
        sizes = [0] * groups
        for c, flags in recs:
            sizes[cls[c]] += pool.poolable(flags)
        tags = [pool.SEPARATE] * groups
        cat['pool_flag'] += 1
        if b.take(1)[0]:
            for g in range(groups):
                if sizes[g] >= 2:
                    tags[g] = b.take(1)[0]
                    cat['pool_tags'] += 1
        for c, flags in recs:
            if not (pool.poolable(flags) and tags[cls[c]] != pool.SEPARATE):
                n = b.uv()
                b.take(n)
                cat[f'{role(keys[c], types)}_length'] += uvlen(n)
                cat[f'{role(keys[c], types)}_payload'] += n
        for g in range(groups):
            if tags[g] != pool.SEPARATE:
                n = b.uv()
                b.take(n)
                members = collections.Counter(role(keys[c], types) for c, f in recs
                                              if cls[c] == g and pool.poolable(f))
                cat['pool_length'] += uvlen(n)
                cat['pool_payload_' + '+'.join(sorted(members))] += n
        assert b.pos == len(b.raw)
    assert sum(cat.values()) == len(raw), (sum(cat.values()), len(raw))
    return dict(cat)


def main(inputs: Path, cache: Path, case: str, block: int) -> dict:
    prepare(inputs, case, cache)
    with np.load(cache/f'{case}.npz', allow_pickle=False) as d:
        table = Table(d['names'].tolist(), [d['time'], *d['values']])
    ntrain = train_count(case)
    rules = rules_for(table.subset(slice(ntrain)))
    train, test = project(table.subset(slice(ntrain)), rules), project(table.subset(slice(ntrain, None)), rules)
    plan, grids = tcz_validate.learn(train.cols, MODES['full'], True)
    maps, data = tcz.internal(test.cols)
    extra = data.shape[1] - len(grids)
    raw2 = tcz.encode(test.cols, plan=plan, grids=grids + [(0, 1)] * extra, block_rows=block, level=19)
    rawp = pool.repack(raw2)
    keys = pool.channel_keys(raw2)
    types = [(m.kind, m.exp, m.div, m.flags) for m in maps]
    t2, per = tcz2_balance(raw2, keys, types)
    tp = tczp_balance(rawp, keys, types)
    rows = len(test.cols[0])
    rival = collections.Counter()
    for i, col in enumerate(test.cols):
        for s in range(0, rows, block):
            n = len(standalone.simple_compress(np.ascontiguousarray(col[s:s + block]), pcodec.ChunkConfig()))
            per[i]['pco_float'] += n
            rival['frame'] += 4
            rival['time_payload' if i == 0 else 'main_payload'] += n
        for c, key in enumerate(keys):
            if key[0] != i:
                continue
            for s in range(0, rows, block):
                per[i]['pco_ints'] += len(standalone.simple_compress(np.ascontiguousarray(data[s:s + block, c]),
                                                                    pcodec.ChunkConfig()))
    by_kind = collections.defaultdict(collections.Counter)
    for i, m in enumerate(maps):
        k = 'time' if i == 0 else KIND[m.kind] + ('+mask' if m.kind == flt.FLOAT_SCALED and m.flags & flt.HAS_MASK else '') + \
            ('+corr' if m.kind == flt.FLOAT_SCALED and m.flags & flt.HAS_CORR else '')
        by_kind[k]['columns'] += 1
        by_kind[k].update(per[i])
    return dict(case=case, block=block, rows=rows, columns=len(maps), internal_channels=len(keys),
                plan_predictors=len(plan), tcz2_bytes=len(raw2), tczp_bytes=len(rawp), pco_bytes=sum(rival.values()),
                tcz2=t2, tczp=tp, pco=dict(rival), by_kind={k: dict(v) for k, v in by_kind.items()},
                columns_detail={i: dict(per[i], kind=list(types[i])) for i in range(len(maps))})


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('inputs', type=Path)
    ap.add_argument('cache', type=Path)
    ap.add_argument('case')
    ap.add_argument('block', type=int)
    ap.add_argument('out', type=Path)
    a = ap.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    res = main(a.inputs, a.cache, a.case, a.block)
    a.out.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != 'columns_detail'}, indent=1))
