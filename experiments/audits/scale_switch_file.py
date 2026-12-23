"""Scale switch, whole file: a real TCZ2 archive of the elec321 N2 reduced window written by the pinned Rust
binary, with the trained template changed only in the pins of the columns chosen by the frozen rule.

Frozen rule: the event scan of screen.py gives b*; the column moves to FLOAT_BITS iff P_blocks[b*] (direct Pcodec + 4)
< R_blocks[b*] (that block's records in the base archive, i.e. with the type, scale and grids of the whole column).
The decision is read from columns.json of the Q1-screen run: valid for reproducing the size, not for the CPU of a
finished selection. The template is rebuilt by the standard Python serializer from the training rows; the chosen
columns are mapped with the standard raw-bits mapping instead of a scale, the plan stays empty.
Usage: python -m experiments.audits.scale_switch_file INPUTS BINARY COLUMNS_JSON OUT
"""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs, tcz_validate
from src import tcz_float as flt
from experiments.data import Table
from experiments.tczp import pool
from experiments.ablation.cell import MODES
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n2.inputs import train_count, validate_inputs
from experiments.n2.run import describe, prepare
from experiments.audits.scale_switch import (BASE_SHA, BASE_SIZE, BINARY_SHA, BLOCK, CASE, INPUT_SHA, LEVEL, REDUCED_SHA, cpu, sha,
                     types_of)

COLUMNS_SHA = '935a81c3b5bb5590b1aa69ce27890da312add6443c5c150db392d156a77e5a03'


def chosen(rows: list[dict]) -> list[int]:
    out = []
    for r in rows:
        if r['rule'].get('fired'):
            b = r['rule']['bstar']
            if r['P_blocks'][b] < r['R_blocks'][b]:
                out.append(r['column'])
    return sorted(out)


def template(train: list, plan: dict, pick: set) -> bytes:
    original = tcz.to_ints
    marked = {id(train[c]) for c in pick}

    def mapped(col):
        if id(col) in marked:
            return flt.Mapped(flt.FLOAT_BITS, ints=np.asarray(col, dtype=np.float64).view(np.int64).copy())
        return original(col)

    tcz.to_ints = mapped
    try:
        maps, data = tcz.internal(train)
        grids = [tcz.disc.grid(data[:, c]) for c in range(len(train))]
        blob = tcz.encode(train, plan=plan, grids=grids + [(0, 1)] * (data.shape[1] - len(train)))
    finally:
        tcz.to_ints = original
    return blob


def same_bits(a: list, b: list) -> bool:
    def eq(x, y):
        x, y = np.asarray(x), np.asarray(y)
        if x.dtype.kind == 'f':
            return y.dtype.kind == 'f' and np.array_equal(x.astype(np.float64).view(np.int64),
                                                          y.astype(np.float64).view(np.int64))
        return y.dtype.kind in 'iu' and np.array_equal(x, y)
    return len(a) == len(b) and all(eq(x, y) for x, y in zip(a, b))


def layout(raw: bytes) -> dict:
    start, nint, plan = pool.header(raw)
    keys = pool.channel_keys(raw)
    rec, view, framing = {}, {}, 0
    r = tcz.Reader(raw[start:])
    nblocks = 0
    while r.pos < len(r.raw):
        at = r.pos
        body = r.take(r.uv())
        framing += r.pos - at - len(body)
        rows, items = pool.records(body, nint, plan)
        framing += len(pool.uv(rows))
        for c, flags, grid, payload in items:
            col, extra = keys[c]
            size = 1 + len(grid) + len(pool.uv(len(payload))) + len(payload)
            rec[(col, nblocks, extra)] = (size, bytes(payload), flags)
            if extra < 0:
                view[(col, nblocks)] = flags & 15 == 8
        nblocks += 1
    return dict(header=start, framing=framing, records=rec, view=view, nblocks=nblocks)


def run(binary: Path, args: list) -> tuple[str, float, float]:
    w, c = time.perf_counter(), cpu()
    p = subprocess.run([str(binary), *args], check=True, capture_output=True, text=True)
    return p.stdout, time.perf_counter() - w, cpu() - c


def main(inputs: Path, binary: Path, columns: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    t0 = cpu()
    if sha(binary.read_bytes()) != BINARY_SHA or sha(columns.read_bytes()) != COLUMNS_SHA:
        raise SystemExit('binary or columns.json hash differs')
    pick = chosen(json.loads(columns.read_text()))
    log = dict(case=CASE, block=BLOCK, level=LEVEL, chosen=pick, n_chosen=len(pick), python=sys.version)
    validate_inputs(inputs)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        info = prepare(inputs, CASE, tmp)
        if info['input_sha256'] != INPUT_SHA:
            raise SystemExit('input table hash differs')
        with np.load(tmp/f'{CASE}.npz', allow_pickle=False) as d:
            table = Table(d['names'].tolist(), [d['time'], *d['values']])
        ntrain = train_count(CASE)
        rules = rules_for(table.subset(slice(ntrain)))
        train, test = project(table.subset(slice(ntrain)), rules), project(table.subset(slice(ntrain, None)), rules)
        if describe(test)['sha256'] != REDUCED_SHA:
            raise SystemExit('reduced test hash differs')
        plan, grids = tcz_validate.learn(train.cols, MODES['full'], True)
        if plan:
            raise SystemExit('expected an empty plan')
        extra = tcz.internal(train.cols)[1].shape[1] - len(grids)
        old_t = tcz.encode(train.cols, plan=plan, grids=grids + [(0, 1)] * extra)
        new_t = template(train.cols, plan, set(pick))
        old_types, new_types = types_of(old_t), types_of(new_t)
        changed = [c for c in range(len(old_types)) if old_types[c] != new_types[c]]
        if changed != pick or any(new_types[c] != (flt.FLOAT_BITS, 0, 1, 0) for c in pick):
            raise SystemExit(f'template types changed outside the chosen columns: {changed}')
        if not same_bits(train.cols, tcz.decode(new_t)):
            raise SystemExit('new template does not decode (Python)')
        (tmp/'old.tcz').write_bytes(old_t)
        (tmp/'new.tcz').write_bytes(new_t)
        tcz_rs.write_plain(tmp/'train.tczd', train.cols)
        run(binary, ['decode', str(tmp/'new.tcz'), str(tmp/'train.back')])
        if not same_bits(train.cols, tcz_rs.read_plain(tmp/'train.back')):
            raise SystemExit('new template does not decode (Rust)')
        log.update(template_old_sha256=sha(old_t), template_new_sha256=sha(new_t), template_new_bytes=len(new_t))

        tcz_rs.write_plain(tmp/'test.tczd', test.cols)
        files, timing = {}, {}
        for name, tpl in (('base', 'old.tcz'), ('q1file', 'new.tcz')):
            stdout, wall, spent = run(binary, ['encode', str(tmp/'test.tczd'), str(tmp/f'{name}.tcz'), '--plan-from',
                                               str(tmp/tpl), '--block-rows', str(BLOCK), '--level', str(LEVEL)])
            files[name] = (tmp/f'{name}.tcz').read_bytes()
            timing[name] = dict(encode_wall_s=wall, encode_cpu_s=spent, encoder=json.loads(stdout))
        if len(files['base']) != BASE_SIZE or sha(files['base']) != BASE_SHA:
            raise SystemExit('base archive differs from 7b0fcafb...')
        blob = files['q1file']
        (out/'q1file.tcz.sha256').write_text(sha(blob) + '\n')

        _, wall, spent = run(binary, ['decode', str(tmp/'q1file.tcz'), str(tmp/'q1file.back')])
        rust_ok = same_bits(test.cols, tcz_rs.read_plain(tmp/'q1file.back'))
        bench, _, _ = run(binary, ['bench', str(tmp/'q1file.tcz'), '--repeat', '5'])
        bench_base, _, _ = run(binary, ['bench', str(tmp/'base.tcz'), '--repeat', '5'])
        c = cpu()
        back = tcz.decode(blob)
        py_cpu = cpu() - c
        py_ok = same_bits(test.cols, back)
        timing['q1file'].update(rust_decode_wall_s=wall, rust_decode_cpu_s=spent, rust_bench=json.loads(bench),
                                python_decode_cpu_s=py_cpu)
        timing['base'].update(rust_bench=json.loads(bench_base))
        if not (rust_ok and py_ok):
            raise SystemExit(f'decoded values differ: rust {rust_ok}, python {py_ok}')

    L = {k: layout(v) for k, v in files.items()}
    nb = L['base']['nblocks']
    cols = {}
    same_records = 0
    for c in range(1, len(old_types)):
        rows = {}
        for k in ('base', 'q1file'):
            rec = L[k]['records']
            rows[k] = [sum(v[0] for key, v in rec.items() if key[0] == c and key[1] == b) for b in range(nb)]
        if c not in pick:
            a = {key: v for key, v in L['base']['records'].items() if key[0] == c}
            b = {key: v for key, v in L['q1file']['records'].items() if key[0] == c}
            same_records += a == b
        cols[c] = dict(base=rows['base'], q1file=rows['q1file'], type_base=list(types_of(files['base'])[c]),
                       type_q1file=list(types_of(blob)[c]),
                       view_blocks=[L['q1file']['view'][(c, b)] for b in range(nb)] if c in pick else None)
    res = dict(size=len(blob), sha256=sha(blob), base_size=len(files['base']), base_sha256=sha(files['base']),
               header=dict(base=L['base']['header'], q1file=L['q1file']['header']),
               framing=dict(base=L['base']['framing'], q1file=L['q1file']['framing']),
               records=dict(base=sum(v[0] for v in L['base']['records'].values()),
                            q1file=sum(v[0] for v in L['q1file']['records'].values())),
               unchosen_columns_identical_records=same_records, unchosen_columns=len(old_types) - 1 - len(pick),
               view_blocks=sum(sum(v['view_blocks']) for v in cols.values() if v['view_blocks']),
               chosen_blocks=len(pick) * nb, bits_rust=rust_ok, bits_python=py_ok, timing=timing,
               total_cpu_s=cpu() - t0)
    (out/'columns.json').write_text(json.dumps(cols))
    (out/'log.json').write_text(json.dumps(log | res, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ('size', 'sha256', 'header', 'framing', 'records', 'view_blocks',
                                          'chosen_blocks', 'unchosen_columns_identical_records', 'total_cpu_s')}))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('inputs', 'binary', 'columns', 'out'):
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    main(a.inputs, a.binary.resolve(), a.columns, a.out)
