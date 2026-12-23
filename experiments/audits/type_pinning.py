"""Type pinning: the same elec321 N2 reduced test rows encoded by the pinned Rust binary WITHOUT
--plan-from, so its own to_ints(None) chooses every mapping (scale, or raw bits when pco_len says so). Records the
archive U, its header, framing and every record (size, flags, view/int branch, sha of the full record slice).
Usage: python -m experiments.audits.type_pinning INPUTS BINARY KEEP_DIR OUT
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs
from experiments.data import Table
from experiments.tczp import pool
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n2.inputs import train_count, validate_inputs
from experiments.n2.run import describe, prepare
from experiments.audits.scale_switch_file import same_bits
from experiments.audits.scale_switch import BINARY_SHA, BLOCK, CASE, INPUT_SHA, LEVEL, REDUCED_SHA, cpu, sha, types_of


def run(binary: Path, args: list) -> tuple[str, float, float]:
    w, c = time.perf_counter(), cpu()
    p = subprocess.run([str(binary), *args], check=True, capture_output=True, text=True)
    return p.stdout, time.perf_counter() - w, cpu() - c


def layout(raw: bytes) -> dict:
    start, nint, plan = pool.header(raw)
    keys = pool.channel_keys(raw)
    r = tcz.Reader(raw[start:])
    recs, framing, b = [], 0, 0
    while r.pos < len(r.raw):
        at = r.pos
        body = r.take(r.uv())
        framing += r.pos - at - len(body)
        rows, items = pool.records(body, nint, plan)
        framing += len(pool.uv(rows))
        for c, flags, grid, payload in items:
            whole = bytes([flags]) + bytes(grid) + pool.uv(len(payload)) + bytes(payload)
            col, extra = keys[c]
            recs.append(dict(col=col, block=b, extra=extra, size=len(whole), flags=flags,
                             view=extra < 0 and flags & 15 == 8, sha=sha(whole)[:16]))
        b += 1
    return dict(header=start, framing=framing, plan_entries=len(plan), nint=nint, records=recs, blocks=b)


def main(inputs: Path, binary: Path, keep: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    keep.mkdir(parents=True, exist_ok=False)
    t0 = cpu()
    if sha(binary.read_bytes()) != BINARY_SHA:
        raise SystemExit('binary hash differs')
    validate_inputs(inputs)
    log = dict(case=CASE, block=BLOCK, level=LEVEL, python=sys.version, binary_sha256=BINARY_SHA)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        info = prepare(inputs, CASE, tmp)
        if info['input_sha256'] != INPUT_SHA:
            raise SystemExit('input table hash differs')
        with np.load(tmp/f'{CASE}.npz', allow_pickle=False) as d:
            table = Table(d['names'].tolist(), [d['time'], *d['values']])
        ntrain = train_count(CASE)
        rules = rules_for(table.subset(slice(ntrain)))
        test = project(table.subset(slice(ntrain, None)), rules)
        if describe(test)['sha256'] != REDUCED_SHA:
            raise SystemExit('reduced test hash differs')
        tcz_rs.write_plain(tmp/'test.tczd', test.cols)
        log.update(input_sha256=INPUT_SHA, reduced_sha256=REDUCED_SHA, rules=len(rules), columns=len(test.cols),
                   rows=len(test.cols[0]), test_tczd_sha256=sha((tmp/'test.tczd').read_bytes()),
                   prepare_cpu_s=cpu() - t0)
        u = keep/'U.tcz'
        cmd = ['encode', str(tmp/'test.tczd'), str(u), '--block-rows', str(BLOCK), '--level', str(LEVEL)]
        stdout, wall, spent = run(binary, cmd)
        blob = u.read_bytes()
        _, dwall, dspent = run(binary, ['decode', str(u), str(tmp/'U.back')])
        rust_ok = same_bits(test.cols, tcz_rs.read_plain(tmp/'U.back'))
        bench, _, _ = run(binary, ['bench', str(u), '--repeat', '5'])
        c = cpu()
        py_ok = same_bits(test.cols, tcz.decode(blob))
        py_cpu = cpu() - c
    lay = layout(blob)
    if lay['plan_entries']:
        raise SystemExit('plan is not empty')
    total = lay['header'] + lay['framing'] + sum(r['size'] for r in lay['records'])
    res = dict(size=len(blob), sha256=sha(blob), with_schema=len(blob) + 3109, plan_entries=lay['plan_entries'],
               header=lay['header'], framing=lay['framing'], records=sum(r['size'] for r in lay['records']),
               parts_sum_equals_size=total == len(blob), nint=lay['nint'], blocks=lay['blocks'],
               bits_rust=rust_ok, bits_python=py_ok,
               timing=dict(note='single run on one PC, not a benchmark', encode_wall_s=wall, encode_cpu_s=spent,
                           encoder=json.loads(stdout), rust_decode_wall_s=dwall, rust_decode_cpu_s=dspent,
                           rust_bench=json.loads(bench), python_decode_cpu_s=py_cpu),
               command='tcz ' + ' '.join(['encode', 'test.tczd', 'U.tcz', *cmd[3:]]),
               types=[list(t) for t in types_of(blob)], total_cpu_s=cpu() - t0)
    (out/'records.json').write_text(json.dumps(lay['records']))
    (out/'log.json').write_text(json.dumps(log | res, indent=1, default=str))
    receipt = dict(file='U.tcz', bytes=len(blob), sha256=sha(blob), binary_sha256=BINARY_SHA, input_sha256=INPUT_SHA,
                   reduced_sha256=REDUCED_SHA, test_tczd_sha256=log['test_tczd_sha256'], command=res['command'],
                   bits_rust=rust_ok, bits_python=py_ok)
    (keep/'RECEIPT.json').write_text(json.dumps(receipt, indent=1))
    for f in (keep/'U.tcz', keep/'RECEIPT.json'):
        os.chmod(f, 0o444)
    if not (rust_ok and py_ok and res['parts_sum_equals_size']):
        raise SystemExit(f'check failed: rust {rust_ok}, python {py_ok}, parts {res["parts_sum_equals_size"]}')
    print(json.dumps({k: res[k] for k in ('size', 'sha256', 'with_schema', 'plan_entries', 'header', 'framing',
                                          'records', 'parts_sum_equals_size', 'bits_rust', 'bits_python',
                                          'total_cpu_s')}))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('inputs', 'binary', 'keep', 'out'):
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    main(a.inputs, a.binary.resolve(), a.keep, a.out)
