"""Diagnostic, outside the frozen N2 series: why the native CLI and the Python reference write different TCZ2
files for the same N2 test rows and the same learned plan.

The two encoders differ in three inputs, and this script swaps them one at a time inside the Python encoder:
  grids    Python takes the value grids from the training rows; the CLI recomputes them on the test file's start.
  mapping  Python maps every test column to integers afresh; the CLI pins each column to its training type.
  plan     Python applies the plan by internal channel index; the CLI re-indexes it to the pinned layout and drops
           predictors whose columns changed type or scale.
The last step uses all three CLI inputs (read from the CLI's own file) and must reproduce the CLI's file byte for
byte; if it does, the steps before it decompose the whole difference. TCZP is a repack of the TCZ2 file in both
implementations, so `pool` repacks each step's file with the Python reference.

Usage: PYTHONPATH=. python scripts/n2_python_rust.py INPUTS CACHE TCZ_BINARY [case ...] [--blocks 256 4096]
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from src import tcz, tcz_float as flt, tcz_rs, tcz_validate
from experiments.data import Table
from experiments.tczp import pool
from experiments.ablation.cell import MODES
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n2.inputs import train_count
from experiments.n2.run import prepare


def head(raw: bytes) -> dict:
    r = tcz.Reader(raw[4:])
    rows, block_rows, ncols, options = r.uv(), r.uv(), r.uv(), r.uv()
    types = []
    for _ in range(ncols):
        kind, exp = r.take(2)
        div, flags = (r.uv(), r.take(1)[0]) if kind == flt.FLOAT_SCALED else (1, 0)
        types.append((kind, exp, div, flags))
    nint = ncols + sum(flt.n_extras(k, f) for k, _, _, f in types)
    plan = tcz.read_plan(r, nint)
    grids = [(r.sv(), r.uv()) for _ in range(nint)]
    return dict(types=types, plan=plan, grids=grids, nint=nint)


def forced(col: np.ndarray, t: tuple) -> flt.Mapped:
    kind, e, d, flags = t
    col = np.asarray(col)
    if kind == flt.INT:
        return flt.Mapped(flt.INT, ints=col.astype(np.int64))
    col = col.astype(np.float64)
    bits = col.view(np.int64)
    if kind == flt.FLOAT_BITS:
        return flt.Mapped(flt.FLOAT_BITS, ints=bits.copy())
    code = np.zeros(len(col), dtype=np.int64)
    for k, b in flt.SPECIAL_BITS.items():
        code[bits == b] = k
    normal = code == 0
    k, corr = flt.split(col[normal], e, d)
    has_mask = kind == flt.FLOAT_DEC_MASK or (kind == flt.FLOAT_SCALED and flags & flt.HAS_MASK)
    has_corr = kind == flt.FLOAT_SCALED and flags & flt.HAS_CORR
    full_k = np.zeros(len(col), dtype=np.int64)
    full_k[normal] = k
    if has_mask:
        idx = np.maximum.accumulate(np.where(normal, np.arange(len(col)), -1))
        full_k = np.where(idx >= 0, full_k[np.maximum(idx, 0)], k[0] if len(k) else 0)
    extras = [code] if has_mask else []
    if has_corr:
        full_corr = np.zeros(len(col), dtype=np.int64)
        full_corr[normal] = corr
        extras.append(full_corr)
    return flt.Mapped(kind, e, d, flags, full_k, extras)


def encode(cols, plan, grids, block, types=None) -> bytes:
    original = tcz.to_ints
    if types is not None:
        it = iter(types)
        tcz.to_ints = lambda col: forced(col, next(it))
    try:
        return tcz.encode(cols, plan=plan, grids=grids, block_rows=block, level=19)
    finally:
        tcz.to_ints = original


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:12]


def roles(types) -> list:
    out = [(i, -1) for i in range(len(types))]
    for i, (kind, _, _, flags) in enumerate(types):
        if kind == flt.FLOAT_DEC_MASK or (kind == flt.FLOAT_SCALED and flags & flt.HAS_MASK):
            out.append((i, 1))
        if kind == flt.FLOAT_SCALED and flags & flt.HAS_CORR:
            out.append((i, 2))
    return out


def case_report(inputs: Path, cache: Path, binary: Path, case: str, blocks: list[int]) -> list[dict]:
    prepare(inputs, case, cache)
    with np.load(cache/f'{case}.npz', allow_pickle=False) as d:
        table = Table(d['names'].tolist(), [d['time'], *d['values']])
    ntrain = train_count(case)
    rules = rules_for(table.subset(slice(ntrain)))
    train, test = project(table.subset(slice(ntrain)), rules), project(table.subset(slice(ntrain, None)), rules)
    plan, grids = tcz_validate.learn(train.cols, MODES['full'], True)
    train_types = [(m.kind, m.exp, m.div, m.flags) for m in tcz.internal(train.cols)[0]]
    py_types = [(m.kind, m.exp, m.div, m.flags) for m in tcz.internal(test.cols)[0]]
    extra = tcz.internal(test.cols)[1].shape[1] - len(grids)
    train_extra = tcz.internal(train.cols)[1].shape[1] - len(grids)
    train_grids = grids + [(0, 1)] * train_extra
    out = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        (tmp/'plan.tcz').write_bytes(tcz.encode(train.cols, plan=plan, grids=train_grids))
        tcz_rs.write_plain(tmp/'test.tczd', test.cols)
        for block in blocks:
            r = json.loads(subprocess.run([str(binary), 'encode', str(tmp/'test.tczd'), str(tmp/'rs.tcz'), '--plan-from',
                                           str(tmp/'plan.tcz'), '--block-rows', str(block), '--level', '19'],
                                          check=True, capture_output=True, text=True).stdout)
            rs = (tmp/'rs.tcz').read_bytes()
            h = head(rs)
            py_roles, tr_roles, rs_roles = roles(py_types), roles(train_types), roles(h['types'])
            moved = sum(1 for ch, p in plan.items()
                        if any(c >= len(py_roles) or c >= len(tr_roles) or py_roles[c] != tr_roles[c] or
                               py_types[py_roles[c][0]][:3] != train_types[tr_roles[c][0]][:3] for c in (ch, *p.sources)))
            steps = {}
            steps['python'] = encode(test.cols, plan, grids + [(0, 1)] * extra, block)
            steps['+grids'] = encode(test.cols, plan, None, block)
            steps['+mapping'] = encode(test.cols, plan, None, block, h['types'])
            steps['+plan (= CLI inputs)'] = encode(test.cols, h['plan'], None, block, h['types'])
            steps['CLI inputs, training grids'] = encode(
                test.cols, h['plan'], [train_grids[tr_roles.index(x)] if x in tr_roles else (0, 1) for x in rs_roles], block,
                h['types'])
            alone = dict(grids=steps['+grids'],
                         mapping=encode(test.cols, plan, [train_grids[tr_roles.index(x)] if x in tr_roles else (0, 1)
                                                          for x in rs_roles], block, h['types']))
            out.append(dict(
                case=case, block=block, rust=len(rs), rust_sha=sha(rs), dropped=r['plan_dropped'],
                predictors=len(plan), predictors_cli=len(h['plan']), predictors_python_moved=moved,
                columns=len(py_types),
                python_vs_training_type=sum(a != b for a, b in zip(py_types, train_types)),
                cli_vs_training_type=sum(a != b for a, b in zip(h['types'], train_types)),
                python_vs_cli_type=sum(a != b for a, b in zip(py_types, h['types'])),
                nint=dict(training=len(tr_roles), python=len(py_roles), cli=len(rs_roles)),
                grids_changed=sum(a != b for a, b in zip(h['grids'], [train_grids[tr_roles.index(x)] if x in tr_roles else (0, 1)
                                                                       for x in rs_roles])),
                steps={k: (len(v), sha(v)) for k, v in steps.items()},
                alone={k: len(v) for k, v in alone.items()},
                reproduced=steps['+plan (= CLI inputs)'] == rs,
                pool={k: len(pool.repack(steps[k])) for k in ('python', '+grids', '+mapping', '+plan (= CLI inputs)')}))
            print(json.dumps(out[-1]), flush=True)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('inputs', type=Path)
    ap.add_argument('cache', type=Path)
    ap.add_argument('binary', type=Path)
    ap.add_argument('cases', nargs='*', default=['elec321', 'kelmarsh', 'bitbrains'])
    ap.add_argument('--blocks', type=int, nargs='+', default=[256, 4096])
    a = ap.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    for c in a.cases:
        case_report(a.inputs, a.cache, a.binary.resolve(), c, a.blocks)


def per_column(inputs: Path, cache: Path, binary: Path, case: str, block: int) -> list[dict]:
    prepare(inputs, case, cache)
    with np.load(cache/f'{case}.npz', allow_pickle=False) as d:
        table = Table(d['names'].tolist(), [d['time'], *d['values']])
    ntrain = train_count(case)
    rules = rules_for(table.subset(slice(ntrain)))
    train, test = project(table.subset(slice(ntrain)), rules), project(table.subset(slice(ntrain, None)), rules)
    plan, grids = tcz_validate.learn(train.cols, MODES['full'], True)
    train_types = [(m.kind, m.exp, m.div, m.flags) for m in tcz.internal(train.cols)[0]]
    extra = tcz.internal(test.cols)[1].shape[1] - len(grids)
    train_extra = tcz.internal(train.cols)[1].shape[1] - len(grids)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        (tmp/'plan.tcz').write_bytes(tcz.encode(train.cols, plan=plan, grids=grids + [(0, 1)] * train_extra))
        tcz_rs.write_plain(tmp/'test.tczd', test.cols)
        subprocess.run([str(binary), 'encode', str(tmp/'test.tczd'), str(tmp/'rs.tcz'), '--plan-from', str(tmp/'plan.tcz'),
                        '--block-rows', str(block), '--level', '19'], check=True, capture_output=True)
        rs = (tmp/'rs.tcz').read_bytes()
    py = tcz.encode(test.cols, plan=plan, grids=grids + [(0, 1)] * extra, block_rows=block, level=19)

    def column_bytes(raw: bytes) -> tuple[list, dict]:
        start, nint, p = pool.header(raw)
        keys = pool.channel_keys(raw)
        out = {}
        for b in pool.blocks(raw, start):
            for c, flags, grid, payload in pool.records(b, nint, p)[1]:
                out[keys[c][0]] = out.get(keys[c][0], 0) + 1 + len(grid) + len(pool.uv(len(payload))) + len(payload)
        return head(raw)['types'], out

    py_types, py_bytes = column_bytes(py)
    cli_types, cli_bytes = column_bytes(rs)
    return [dict(column=i, train=train_types[i], python=py_types[i], cli=cli_types[i], python_bytes=py_bytes[i],
                 cli_bytes=cli_bytes[i]) for i in range(len(train_types))]
