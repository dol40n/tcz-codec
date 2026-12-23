"""Candidate TS1 against the stable encoders, with a training template, on control cases and on N1.

    python -m experiments.ts1.run controls OUT --tcz BIN --ts1 BIN [--blocks ...]
    python -m experiments.ts1.run n1 INPUTS OUT --tcz BIN --ts1 BIN [--only ...] [--blocks ...]

Per case and block size: the stable Python reference (training grids, plan by position, as in N2), the stable
native encoder (--plan-from), TS1 in Python and TS1 native. Every file is decoded and compared bit for bit
outside any timer; TS1 Python and native bytes must be equal. N2 sets are not used.
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs, tcz_validate
from experiments.tczp.pool_check import same
from experiments.ts1 import encode as ts1


def run_bin(binary: Path, *args) -> dict:
    r = subprocess.run([str(binary), *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f'{binary.name}: {r.returncode} {r.stderr[-300:]}')
    return json.loads(r.stdout) if r.stdout.strip() else {}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:12]


def compare(name: str, train: list, test: list, blocks, tcz_bin: Path, ts1_bin: Path, tmp: Path) -> list[dict]:
    plan, grids = tcz_validate.learn(train, None)
    nt = tcz.internal(train)[1].shape[1]
    template = tcz.encode(train, plan=plan, grids=grids + [(0, 1)] * (nt - len(grids)))
    (tmp / 'plan.tcz').write_bytes(template)
    tcz_rs.write_plain(tmp / 'test.tczd', test)
    extra = tcz.internal(test)[1].shape[1] - len(grids)
    tmpl = ts1.template_of(template)
    rows = []
    for block in blocks:
        out = dict(case=name, block=block, plan_learned=len(plan), test_rows=len(test[0]),
                   input_sha=sha(b''.join(np.ascontiguousarray(c).tobytes() for c in train + test)))
        files = {}
        try:
            files['python'] = tcz.encode(test, plan=plan, grids=grids + [(0, 1)] * extra, block_rows=block)
        except ValueError as exc:
            out['python_error'] = str(exc)
        r = run_bin(tcz_bin, 'encode', tmp / 'test.tczd', tmp / 'rs.tcz', '--plan-from', tmp / 'plan.tcz',
                    '--block-rows', block)
        files['rust'] = (tmp / 'rs.tcz').read_bytes()
        out['rust_plan_dropped'] = r['plan_dropped']
        info = {}
        files['ts1_python'] = ts1.encode(test, tmpl, block_rows=block, info=info)
        r = run_bin(ts1_bin, 'encode', tmp / 'test.tczd', tmp / 'ts1.tcz', '--plan-from', tmp / 'plan.tcz',
                    '--block-rows', block)
        files['ts1_rust'] = (tmp / 'ts1.tcz').read_bytes()
        out.update(ts1_plan_given=info['plan_given'], ts1_plan_dropped=info['plan_dropped'],
                   ts1_plan_used=info['plan_used'], ts1_rust_plan_dropped=r['plan_dropped'],
                   ts1_types_equal=[list(t) for t in info['types']] == r['types'],
                   ts1_identical=files['ts1_python'] == files['ts1_rust'],
                   train_types=[list(t) for t in tmpl[1]], ts1_types=[list(t) for t in info['types']])
        if not out['ts1_identical']:
            out['ts1_differences'] = differences(files['ts1_python'], files['ts1_rust'])
        if 'python' in files:
            out['python_misapplied'] = misapplied(tmpl[0], tmpl[1], ts1.template_of(files['python'])[1])
        out['template_plan'] = [[t, q.kind, list(q.sources)] for t, q in sorted(tmpl[0].items())]
        out['ts1_plan'] = [[t, q.kind, list(q.sources)] for t, q in sorted(ts1.template_of(files['ts1_python'])[0].items())]
        for key, raw in files.items():
            (tmp / 'x.tcz').write_bytes(raw)
            run_bin(tcz_bin, 'decode', tmp / 'x.tcz', tmp / 'x.tczd')
            out[key] = dict(bytes=len(raw), sha=sha(raw), exact_python=same(tcz.decode(raw), test),
                            exact_rust=same(tcz_rs.read_plain(tmp / 'x.tczd'), test))
        rows.append(out)
        print(name, block, {k: out[k]['bytes'] for k in files}, 'dropped', out['ts1_plan_dropped'],
              'identical', out['ts1_identical'], flush=True)
    return rows


def differences(a: bytes, b: bytes) -> dict:
    from experiments.tczp import pool
    ea, eb = pool.header(a)[0], pool.header(b)[0]
    out = dict(header_equal=a[:ea] == b[:eb])
    if not out['header_equal']:
        return out
    _, nint, plan = pool.header(a)
    chans, backends = set(), set()
    for x, y in zip(pool.blocks(a, ea), pool.blocks(b, eb)):
        if x == y:
            continue
        for (c, fx, _, px), (_, fy, _, py) in zip(pool.records(x, nint, plan)[1], pool.records(y, nint, plan)[1]):
            if (fx, px) != (fy, py):
                chans.add(c)
                backends |= {(fx >> 4) & 3, (fy >> 4) & 3}
    out.update(channels=sorted(chans), only_pcodec=backends <= {tcz.PCODEC} and bool(chans))
    return out


def misapplied(plan: dict, train_types: list, test_types: list) -> int:
    kept, _ = ts1.remap(plan, train_types, test_types)
    return sum(kept.get(t) != q for t, q in plan.items())


def walk(rng, n, sd=1.0, digits=2, start=0.0):
    return np.round(start + np.cumsum(rng.normal(0, sd, n)), digits)


def controls(n: int = 12000, split: int = 4000) -> list[tuple[str, list, list]]:
    rng = np.random.default_rng(26)
    u = walk(rng, n, 0.05, 1, 230)
    i = np.round(np.abs(5 + np.cumsum(rng.normal(0, 0.02, n))), 3)
    p = np.round(u * i, 2)
    t = np.arange(n, dtype=np.int64) * 10
    base = [t, u, i, p]
    cases = []

    def case(name, col_train, col_test, extra=None):
        cols = [np.concatenate([a, b]) for a, b in zip(col_train, col_test)]
        both = base + cols + (extra or [])
        cases.append((name, [c[:split] for c in both], [c[split:] for c in both]))

    m = n - split
    rational = np.round(rng.integers(1, 2000, m) * 500 / 703, 15 - 3)
    case('zeros in training', [np.zeros(split)], [rational])
    case('constant in training', [np.full(split, 5.0)], [walk(rng, m, 1, 2)])
    case('new active channel', [np.zeros(split)], [np.round(p[split:] * 0.3 + rng.normal(0, 0.01, m), 2)])
    gaps = walk(rng, n, 0.5, 2)
    test_gaps = gaps[split:].copy()
    test_gaps[rng.random(m) < 0.02] = np.nan
    case('NaN only in test', [gaps[:split]], [test_gaps])
    case('scale change', [walk(rng, split, 1, 1)], [walk(rng, m, 1, 3)])
    u_fine = np.concatenate([u[:split], np.round(u[split:] + rng.normal(0, 0.003, m), 2)])
    cases.append(('scale change under a predictor', [c[:split] for c in (t, u_fine, i, p)],
                  [c[split:] for c in (t, u_fine, i, np.round(u_fine * i, 2))]))
    u_gaps = u.copy()
    u_gaps[split:][rng.random(m) < 0.02] = np.nan
    cases.append(('NaN only in test under a predictor', [c[:split] for c in (t, u_gaps, i, p)],
                  [c[split:] for c in (t, u_gaps, i, p)]))
    derived = p / 1000 * 100
    case('correction appears', [np.round(derived[:split], 1)], [derived[split:]])
    case('raw bits to scaled', [rng.lognormal(0, 40, split)], [walk(rng, m, 1, 2)])
    case('scaled to raw bits', [walk(rng, split, 1, 2)], [rng.lognormal(0, 40, m)])
    case('scaled to noisy floats', [walk(rng, split, 1, 2)], [rng.normal(0, 1, m)])
    a_tr, b_tr = walk(rng, split, 1, 2), derived[:split] / 7
    a_te = derived[split:] / 3
    a_te[rng.random(m) < 0.01] = np.nan
    case('channel order', [a_tr, b_tr], [a_te, walk(rng, m, 1, 2)])
    return cases


def run_controls(out: Path, tcz_bin: Path, ts1_bin: Path, blocks):
    with tempfile.TemporaryDirectory() as t:
        rows = [r for name, train, test in controls()
                for r in compare(name, train, test, blocks, tcz_bin, ts1_bin, Path(t))]
    write(out, 'controls.jsonl', rows)


def run_n1(inputs: Path, out: Path, tcz_bin: Path, ts1_bin: Path, only, blocks):
    from experiments.data import Table
    from experiments.gpu import project
    from experiments.n1.experiment import rules_for
    from experiments.n1.inputs import CONTROLS, KEYS
    from experiments.n1.run import prepare
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for name in only or KEYS + CONTROLS:
            desc = prepare(inputs, name, tmp)
            with np.load(tmp / f'{name}.npz', allow_pickle=False) as d:
                table = Table(d['names'].tolist(), [d['time'], *d['values']])
            n = desc['train']['rows']
            rules = rules_for(table.subset(slice(n)))
            train, test = project(table.subset(slice(n)), rules), project(table.subset(slice(n, None)), rules)
            write(out, 'n1.jsonl', compare(name, train.cols, test.cols, blocks, tcz_bin, ts1_bin, tmp))


def write(out: Path, name: str, rows: list):
    out.mkdir(parents=True, exist_ok=True)
    with open(out / name, 'a') as fh:
        fh.write(''.join(json.dumps(r) + '\n' for r in rows))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('controls', 'n1'))
    ap.add_argument('paths', nargs='+', type=Path)
    ap.add_argument('--tcz', type=Path, required=True)
    ap.add_argument('--ts1', type=Path, required=True)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--blocks', nargs='*', type=int, default=[256, 1024, 4096])
    a = ap.parse_args()
    p = [x.resolve() for x in a.paths]
    if a.command == 'controls':
        run_controls(p[0], a.tcz.resolve(), a.ts1.resolve(), a.blocks)
    else:
        run_n1(p[0], p[1], a.tcz.resolve(), a.ts1.resolve(), a.only, a.blocks)
