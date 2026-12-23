"""TS1.2 variants against TS1.1 and the stable native encoder, with a training template, on controls and N1.

    python -m experiments.ts12.run controls OUT --tcz BIN [--blocks ...]
    python -m experiments.ts12.run n1 INPUTS OUT --tcz BIN [--only ...] [--blocks ...]

Per case and block size: the stable native encoder (--plan-from; the current base), then every variant of
`ts12.encode` (ts1.1 is TS1.1). Each file is decoded by the stable Python and native decoders and compared
bit for bit outside the timers. Timing: one untraced run (choice and total encode time); memory: the choice
alone repeated under tracemalloc (peak Python and numpy allocations; block coding is the same code in every
variant), which also checks that the choice is deterministic. Training and test columns are hashed (SHA-256).
"""
import argparse
import hashlib
import json
import tempfile
import time
import tracemalloc
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs, tcz_validate
from experiments.tczp.pool_check import same
from experiments.ts1 import encode as ts1
from experiments.ts1 import run as ts1run
from experiments.ts12 import encode as t2


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:12]


def compare(name: str, train: list, test: list, blocks, tcz_bin: Path, tmp: Path) -> list[dict]:
    plan, grids = tcz_validate.learn(train, None)
    nt = tcz.internal(train)[1].shape[1]
    template = tcz.encode(train, plan=plan, grids=grids + [(0, 1)] * (nt - len(grids)))
    (tmp / 'plan.tcz').write_bytes(template)
    tcz_rs.write_plain(tmp / 'test.tczd', test)
    tmpl = ts1.template_of(template)
    rows = []
    for block in blocks:
        out = dict(case=name, block=block, plan_learned=len(tmpl[0]), test_rows=len(test[0]),
                   train_sha=sha(b''.join(np.ascontiguousarray(c).tobytes() for c in train)),
                   test_sha=sha(b''.join(np.ascontiguousarray(c).tobytes() for c in test)),
                   template_sha=sha(template), train_types=[list(t) for t in tmpl[1]])
        files = {}
        t0 = time.perf_counter()
        r = ts1run.run_bin(tcz_bin, 'encode', tmp / 'test.tczd', tmp / 'rs.tcz', '--plan-from', tmp / 'plan.tcz',
                           '--block-rows', block)
        files['base'] = (tmp / 'rs.tcz').read_bytes()
        out['base'] = dict(plan_dropped=r['plan_dropped'], wall_s=round(time.perf_counter() - t0, 4))
        for v in t2.VARIANTS:
            info = {}
            t0 = time.perf_counter()
            raw = t2.encode(test, tmpl, block, v, info=info)
            wall = time.perf_counter() - t0
            tracemalloc.start()
            again = [ts1.type_of(m) for m in t2.choose(test, tmpl, block, v)]
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            files[v] = raw
            out[v] = dict(encode_s=round(wall, 4), choose_s=round(info['choose_s'], 4), choose_peak_bytes=peak,
                          deterministic=again == info['types'], plan_used=info['plan_used'],
                          plan_dropped=info['plan_dropped'],
                          chosen=info['chosen'], costs=info['costs'], types=[list(t) for t in info['types']])
        for key, raw in files.items():
            (tmp / 'x.tcz').write_bytes(raw)
            ts1run.run_bin(tcz_bin, 'decode', tmp / 'x.tcz', tmp / 'x.tczd')
            out[key].update(bytes=len(raw), sha=sha(raw), exact_python=same(tcz.decode(raw), test),
                            exact_rust=same(tcz_rs.read_plain(tmp / 'x.tczd'), test))
        rows.append(out)
        print(name, block, {k: out[k]['bytes'] for k in files}, flush=True)
    return rows


def extra_controls(n: int = 12000, split: int = 4000) -> list:
    rng = np.random.default_rng(262)
    walk = ts1run.walk
    u = walk(rng, n, 0.05, 1, 230)
    i = np.round(np.abs(5 + np.cumsum(rng.normal(0, 0.02, n))), 3)
    t = np.arange(n, dtype=np.int64) * 10
    m = n - split
    out = []

    def targets(src):
        return [np.round(src * i, 2), np.round(src * 1.5 + 2, 2), np.round(src * i * 0.3, 2)]

    def add(name, src):
        cols = [t, src, i, *targets(src)]
        out.append((name, [c[:split] for c in cols], [c[split:] for c in cols]))

    fine = np.concatenate([u[:split], np.round(u[split:] + rng.normal(0, 0.003, m), 2)])
    add('one source, three targets, scale change', fine)
    rational = np.round(u * 703 / 500) * 500 / 703
    alone = np.concatenate([u[:split], rational[split:]])
    add('one source, three targets, raw cheaper alone', alone)
    half = split + m // 2
    add('regime change under a predictor', np.concatenate([u[:half], rational[half:]]))
    single = [t, alone, i, np.round(alone * i, 2)]
    out.append(('one source, one target, raw cheaper alone', [c[:split] for c in single], [c[split:] for c in single]))
    return out


def run_controls(out: Path, tcz_bin: Path, blocks):
    with tempfile.TemporaryDirectory() as t:
        for name, train, test in ts1run.controls() + extra_controls():
            write(out, 'controls.jsonl', compare(name, train, test, blocks, tcz_bin, Path(t)))


def run_n1(inputs: Path, out: Path, tcz_bin: Path, only, blocks):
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
            write(out, 'n1.jsonl', compare(name, train.cols, test.cols, blocks, tcz_bin, tmp))


def write(out: Path, name: str, rows: list):
    out.mkdir(parents=True, exist_ok=True)
    with open(out / name, 'a') as fh:
        fh.write(''.join(json.dumps(r) + '\n' for r in rows))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('controls', 'n1'))
    ap.add_argument('paths', nargs='+', type=Path)
    ap.add_argument('--tcz', type=Path, required=True)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--blocks', nargs='*', type=int, default=[64, 256, 1024, 4096])
    a = ap.parse_args()
    p = [x.resolve() for x in a.paths]
    if a.command == 'controls':
        run_controls(p[0], a.tcz.resolve(), a.blocks)
    else:
        run_n1(p[0], p[1], a.tcz.resolve(), a.only, a.blocks)
