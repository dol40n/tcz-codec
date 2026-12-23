"""Scale switch: would a per-column switch at the first block b* where the trained decimal scale needs a
correction have paid off on elec321, N2 development window, reduced table, B=4096, native fb32 TCZ2 with the trained
--plan-from template (no predictors)? Research diagnostic only: no new format, no mixed archive is written.

Frozen rule (written before any of these numbers were computed):
  * columns: template type FLOAT_DEC (kind 1);
  * events per block, in row order, at the trained scale M = d*10^e: 'nan_payload' (NaN outside the special codes),
    'mask' (any special code), 'range' (|x|*M >= 2^52 over the rows seen so far), 'corr' (bits(x) != bits(fl(k/M)));
  * b* = first block with a 'corr' event, only if no other event came first; otherwise the rule does not fire;
  * at b*, candidate A = record bytes of the column in a one-block file of rows of block b* encoded by the pinned
    binary with the same template; candidate P = direct Pcodec float64 (ChunkConfig default) of block b* + a 4-byte
    frame; switch iff P < A (m = 0, ties keep TCZ);
  * nothing after block b* is read for the decision.
Usage: python -m experiments.audits.scale_switch INPUTS BINARY PERCOL COST OUT
"""
import argparse
import hashlib
import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pcodec
from pcodec import standalone

from src import tcz, tcz_rs, tcz_validate
from src import tcz_float as flt
from experiments.data import Table
from experiments.tczp import pool
from experiments.ablation.cell import MODES
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n2.inputs import train_count, validate_inputs
from experiments.n2.run import describe, prepare

CASE, BLOCK, LEVEL, FRAME = 'elec321', 4096, 19, 4
BINARY_SHA = '34b83cdbbd8407349d0cf9049f0499a9387ed89b9115e229ad6c299c474632dc'
INPUT_SHA = 'b31a1c50699755c79c89a2615d7b807ea31b11d45e4036f3162cc046d0fa1f25'
REDUCED_SHA = 'e780c0ba20698d4150290a1174e773453aa7eef9a714a23e9935cb8841e3ce37'
BASE_SIZE, BASE_SHA = 27549360, '7b0fcafbac54ca1a46c1243cff424e25f88a013879a00e7ef838b00e31166d38'
SPECIAL = np.array([0x7FF8000000000000, 0x7FF0000000000000, 0xFFF0000000000000, 0x8000000000000000,
                    0xFFF8000000000000], dtype=np.uint64)
LIMIT = 4503599627370496.0


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def cpu() -> float:
    s, c = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    return s.ru_utime + s.ru_stime + c.ru_utime + c.ru_stime


def types_of(raw: bytes) -> list[tuple]:
    r = tcz.Reader(raw[4:])
    _, _, ncols, _ = r.uv(), r.uv(), r.uv(), r.uv()
    out = []
    for _ in range(ncols):
        kind, exp = r.take(1)[0], r.take(1)[0]
        div, flags = (r.uv(), r.take(1)[0]) if kind == flt.FLOAT_SCALED else (1, 0)
        out.append((kind, exp, div, flags))
    return out


def per_block(raw: bytes) -> dict:
    start, nint, plan = pool.header(raw)
    keys = pool.channel_keys(raw)
    out = {}
    for b, body in enumerate(pool.blocks(raw, start)):
        for c, flags, grid, payload in pool.records(body, nint, plan)[1]:
            k = (keys[c][0], b)
            out[k] = out.get(k, 0) + 1 + len(grid) + len(pool.uv(len(payload))) + len(payload)
    return out


def encode(binary: Path, cols: list, template: Path, tmp: Path, name: str) -> tuple[bytes, float]:
    plain, blob = tmp/f'{name}.tczd', tmp/f'{name}.tcz'
    tcz_rs.write_plain(plain, cols)
    t = cpu()
    subprocess.run([str(binary), 'encode', str(plain), str(blob), '--plan-from', str(template),
                    '--block-rows', str(BLOCK), '--level', str(LEVEL)], check=True, capture_output=True)
    spent = cpu() - t
    raw = blob.read_bytes()
    subprocess.run([str(binary), 'decode', str(blob), str(tmp/f'{name}.back')], check=True, capture_output=True)
    back = tcz_rs.read_plain(tmp/f'{name}.back')
    if len(back) != len(cols) or not all(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64))
                                         for a, b in zip(cols, back)):
        raise SystemExit(f'{name}: decoded file differs from its input')
    return raw, spent


def pco_block(x: np.ndarray) -> int:
    payload = standalone.simple_compress(np.ascontiguousarray(x, dtype=np.float64), pcodec.ChunkConfig())
    back = standalone.simple_decompress(payload)
    if not np.array_equal(np.asarray(back).view(np.uint64), x.view(np.uint64)):
        raise SystemExit('pcodec round trip differs')
    return len(payload)


def events(col: np.ndarray, kind: tuple, nblocks: int, stop_at_corr: bool = True) -> dict:
    _, e, d, _ = kind
    m = np.float64(d) * np.float64(float(10 ** e))
    first, big = {}, 0.0
    for b in range(nblocks):
        x = col[b*BLOCK:(b+1)*BLOCK]
        bits = x.view(np.uint64)
        special = np.isin(bits, SPECIAL)
        if np.any(np.isnan(x) & ~special):
            first.setdefault('nan_payload', b)
        if np.any(special):
            first.setdefault('mask', b)
        v = x[~special & ~np.isnan(x)]
        if v.size:
            big = max(big, float(np.max(np.abs(v))))
        if big * m >= LIMIT:
            first.setdefault('range', b)
        elif v.size:
            k = np.rint(v * m)
            if np.any((k / m).view(np.uint64) != v.view(np.uint64)):
                first.setdefault('corr', b)
        if stop_at_corr and 'corr' in first:
            break
    return first


def decide(table_cols: list, c: int, kind: tuple, nblocks: int, binary: Path, template: Path, tmp: Path,
           cache: dict) -> dict:
    ev = events(table_cols[c], kind, nblocks)
    others = [b for k, b in ev.items() if k != 'corr']
    if 'corr' not in ev or (others and min(others) <= ev['corr']):
        return dict(fired=False, events=ev)
    b = ev['corr']
    if b not in cache:
        rows = slice(b*BLOCK, (b+1)*BLOCK)
        raw, spent = encode(binary, [x[rows] for x in table_cols], template, tmp, f'window{b}')
        cache[b] = dict(bytes=per_block(raw), types=types_of(raw), sha=sha(raw), size=len(raw), cpu_s=spent)
    t = cpu()
    p = pco_block(table_cols[c][b*BLOCK:(b+1)*BLOCK])
    a = cache[b]['bytes'][(c, 0)]
    return dict(fired=True, events=ev, bstar=b, A=a, P=p + FRAME, P_payload=p, P_view=1 + len(pool.uv(p)) + p,
                pco_cpu_s=cpu() - t,
                window_type=cache[b]['types'][c], switch=p + FRAME < a)


def main(inputs: Path, binary: Path, percol: Path, cost: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    log = dict(case=CASE, block=BLOCK, level=LEVEL, frame=FRAME, pcodec=pcodec.__version__, python=sys.version)
    t0 = cpu()
    if sha(binary.read_bytes()) != BINARY_SHA:
        raise SystemExit('binary hash differs')
    validate_inputs(inputs)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        info = prepare(inputs, CASE, tmp)
        if info['input_sha256'] != INPUT_SHA or info['reduced']['sha256'] != REDUCED_SHA:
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
        template = tmp/'plan.tcz'
        template.write_bytes(tcz.encode(train.cols, plan=plan, grids=grids + [(0, 1)] * extra))
        trained = types_of(template.read_bytes())
        log.update(input_sha256=INPUT_SHA, reduced_sha256=REDUCED_SHA, binary_sha256=BINARY_SHA,
                   template_sha256=sha(template.read_bytes()), prepare_cpu_s=cpu() - t0, rules=len(rules),
                   columns=len(test.cols), rows=len(test.cols[0]))

        base, base_cpu = encode(binary, test.cols, template, tmp, 'base')
        log.update(base_size=len(base), base_sha256=sha(base), base_encode_cpu_s=base_cpu)
        if len(base) != BASE_SIZE or sha(base) != BASE_SHA:
            (out/'log.json').write_text(json.dumps(log, indent=1))
            raise SystemExit('base archive differs from 7b0fcafb...: stop and explain before comparing')
        R = per_block(base)
        nblocks = -(-len(test.cols[0]) // BLOCK)
        base_types = types_of(base)

        t = cpu()
        P, PV = {}, {}
        for c in range(1, len(test.cols)):
            for b in range(nblocks):
                n = pco_block(test.cols[c][b*BLOCK:(b+1)*BLOCK])
                P[(c, b)], PV[(c, b)] = n + FRAME, 1 + len(pool.uv(n)) + n
        log['pco_all_blocks_cpu_s'] = cpu() - t

        t = cpu()
        cache, rule = {}, {}
        for c in range(1, len(test.cols)):
            if trained[c][0] == flt.FLOAT_DEC:
                rule[c] = decide(test.cols, c, trained[c], nblocks, binary, template, tmp, cache)
        log['rule_cpu_s_total'] = cpu() - t
        log['windows'] = {b: dict(sha256=w['sha'], size=w['size'], cpu_s=w['cpu_s']) for b, w in cache.items()}

        fired = sorted((c for c, r in rule.items() if r['fired']), key=lambda c: (rule[c]['bstar'], c))
        with_tail = [c for c in fired if rule[c]['bstar'] < nblocks - 1]
        probes = sorted({fired[0], with_tail[-1]}) if fired and with_tail else fired[:1]
        tail_check = []
        for c in probes:
            b = rule[c]['bstar']
            cols = [x.copy() for x in test.cols]
            for x in cols:
                x[(b+1)*BLOCK:] = x[(b+1)*BLOCK:][::-1].copy()
            again = decide(cols, c, trained[c], nblocks, binary, template, tmp, {})
            same = {k: again[k] == rule[c][k] for k in ('bstar', 'A', 'P', 'switch')}
            tail_check.append(dict(column=c, bstar=b, same=same, again={k: again.get(k) for k in same}))
        log['tail_check'] = tail_check

        for c, r in rule.items():
            r['events_full'] = events(test.cols[c], trained[c], nblocks, stop_at_corr=False)

    pc = {d['column']: d for d in json.loads(percol.read_text())}
    cd = json.loads(cost.read_text())['columns_detail']
    rows = []
    for c in range(1, len(base_types)):
        Rc = [R.get((c, b), 0) for b in range(nblocks)]
        Pc = [P[(c, b)] for b in range(nblocks)]
        PVc = [PV[(c, b)] for b in range(nblocks)]
        r = rule.get(c, dict(fired=False))
        bs = r.get('bstar')
        row = dict(column=c, trained=list(trained[c]), base_type=list(base_types[c]), percol=dict(
            train=pc[c]['train'], python=pc[c]['python'], cli=pc[c]['cli'], cli_bytes=pc[c]['cli_bytes']),
            R_blocks=Rc, P_blocks=Pc, Pview_blocks=PVc, R=sum(Rc), P=sum(Pc), cost_P=cd[str(c)]['pco_float'] + FRAME * nblocks,
            rule={k: v for k, v in r.items() if k != 'window_type'} | (
                {'window_type': list(r['window_type'])} if 'window_type' in r else {}))
        if bs is not None:
            row.update(at_bstar=Rc[bs] - Pc[bs], tail=sum(Rc[bs+1:]) - sum(Pc[bs+1:]), tail_blocks=nblocks - 1 - bs,
                       window_minus_base=r['A'] - Rc[bs])
            row['both'] = row['at_bstar'] + row['tail']
        row['whole'] = row['R'] - row['P']
        rows.append(row)
    (out/'columns.json').write_text(json.dumps(rows))
    checks = dict(R_equals_percol=sum(r['R'] == r['percol']['cli_bytes'] for r in rows),
                  P_equals_cost=sum(r['P'] == r['cost_P'] for r in rows), columns=len(rows),
                  base_types_equal_percol_cli=sum(list(r['base_type']) == list(r['percol']['cli']) for r in rows))
    log.update(checks=checks, total_cpu_s=cpu() - t0)
    (out/'log.json').write_text(json.dumps(log, indent=1, default=str))
    print(json.dumps(dict(base=log['base_size'], checks=checks, fired=len(fired), cpu=log['total_cpu_s'])))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('inputs', 'binary', 'percol', 'cost', 'out'):
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    main(a.inputs, a.binary.resolve(), a.percol, a.cost, a.out)
