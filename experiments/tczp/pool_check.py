"""TCZP: native (rust/) against the Python reference (pool.py), both ways, plus damaged files.

    python -m experiments.tczp.pool_check cross INPUTS OUT --tcz BIN --tczp BIN [--only ...] [--blocks ...]
    python -m experiments.tczp.pool_check specials OUT --tczp BIN
    python -m experiments.tczp.pool_check damage OUT --tczp BIN [--trials N]

`cross`: for every N1 set, block size and Zstd level, TCZ2 files from both encoders (Python with the trained
plan and grids, Rust with the plan template) are repacked by both sides; the TCZP bytes must be equal and each
side must decode the other's file bit for bit.
"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs, tcz_validate
from experiments.data import Table
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n1.inputs import CONTROLS, KEYS
from experiments.n1.run import prepare
from experiments.tczp import pool


def same(a: list, b: list) -> bool:
    return len(a) == len(b) and all(np.array_equal(np.asarray(x).view(np.int64), np.asarray(y).view(np.int64))
                                    for x, y in zip(a, b))


def native(binary: Path, *args) -> dict:
    r = subprocess.run([str(binary), *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f'{binary.name} {args[0]}: {r.returncode} {r.stderr[-300:]}')
    return json.loads(r.stdout) if r.stdout.strip() else {}


def check_pair(name: str, tcz2: bytes, cols: list, tczp_bin: Path, tmp: Path, level: int) -> dict:
    """Both repacks of one TCZ2 file and both cross decodes."""
    (tmp / 'in.tcz').write_bytes(tcz2)
    info = {}
    py = pool.repack(tcz2, level, 2048, info)
    native(tczp_bin, 'repack', tmp / 'in.tcz', tmp / 'rs.tczp', '--level', level)
    rs = (tmp / 'rs.tczp').read_bytes()
    (tmp / 'py.tczp').write_bytes(py)
    native(tczp_bin, 'decode', tmp / 'py.tczp', tmp / 'back.tczd')
    return dict(case=name, tcz2_bytes=len(tcz2), tczp_bytes=len(py), identical=py == rs,
                rust_reads_python=same(tcz_rs.read_plain(tmp / 'back.tczd'), cols),
                python_reads_rust=same(pool.decode(rs), cols),
                pooled_blocks=info['pooled_blocks'], blocks=info['blocks'])


def cross(inputs: Path, out: Path, tcz_bin: Path, tczp_bin: Path, only, blocks, levels):
    rows = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for name in only or KEYS + CONTROLS:
            desc = prepare(inputs, name, tmp)
            with np.load(tmp / f'{name}.npz', allow_pickle=False) as d:
                table = Table(d['names'].tolist(), [d['time'], *d['values']])
            n = desc['train']['rows']
            rules = rules_for(table.subset(slice(n)))
            train, test = project(table.subset(slice(n)), rules), project(table.subset(slice(n, None)), rules)
            plan, grids = tcz_validate.learn(train.cols, None)
            extra = tcz.internal(test.cols)[1].shape[1] - len(grids)
            template = tmp / 'plan.tcz'
            template.write_bytes(tcz.encode(train.cols, plan=plan, grids=grids + [(0, 1)] * (tcz.internal(train.cols)[1].shape[1] - len(grids))))
            tcz_rs.write_plain(tmp / 'test.tczd', test.cols)
            for block in blocks:
                for level in levels:
                    py2 = tcz.encode(test.cols, plan=plan, grids=grids + [(0, 1)] * extra, block_rows=block, level=level)
                    native(tcz_bin, 'encode', tmp / 'test.tczd', tmp / 'rs.tcz', '--plan-from', template,
                           '--block-rows', block, '--level', level)
                    for source, raw in (('python', py2), ('rust', (tmp / 'rs.tcz').read_bytes())):
                        r = check_pair(name, raw, test.cols, tczp_bin, tmp, level)
                        rows.append(dict(r, block=block, level=level, tcz2_from=source))
                        print(name, block, level, source, r['identical'], r['rust_reads_python'], r['python_reads_rust'], flush=True)
    write(out, rows, ('identical', 'rust_reads_python', 'python_reads_rust'))


def specials_table(n: int = 5000) -> list:
    rng = np.random.default_rng(7)
    nan_payload = np.frombuffer(np.array([0x7FF8_0000_0000_1234, 0xFFF0_0000_0000_0001, 0x7FF0_0000_DEAD_BEEF],
                                         dtype=np.uint64).tobytes(), dtype=np.float64)
    special = np.concatenate([nan_payload, [np.inf, -np.inf, -0.0, 0.0, 5e-324, -5e-324, 2.2250738585072009e-308,
                                            np.finfo(np.float64).max, -np.finfo(np.float64).max]])
    walk = np.round(np.cumsum(rng.normal(size=n)), 2)
    a = walk.copy()
    a[rng.choice(n, 60, replace=False)] = rng.choice(special, 60)
    b = np.round(walk * 1.5 + rng.normal(size=n) * 0.01, 2)
    b[::97] = -0.0
    c = rng.choice(special, n)
    d = np.where(rng.random(n) < 0.02, np.nan, np.round(np.cumsum(rng.normal(size=n)), 3))
    i64 = np.iinfo(np.int64)
    e = rng.integers(i64.min, i64.max, n, dtype=np.int64, endpoint=True)
    f = np.cumsum(rng.integers(-3, 4, n)).astype(np.int64)
    return [a, b, c, d, e, f, f * 2 + 1, np.full(n, 7, dtype=np.int64)]


def specials(out: Path, tczp_bin: Path):
    cols = specials_table()
    rows = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for block in (64, 256, 1024, 4096):
            for level in (3, 19):
                raw = tcz.encode(cols, block_rows=block, level=level)
                rows.append(dict(check_pair('specials', raw, cols, tczp_bin, tmp, level), block=block, level=level))
    write(out, rows, ('identical', 'rust_reads_python', 'python_reads_rust'))


def damage(out: Path, tczp_bin: Path, trials: int):
    """Truncated and byte-flipped files: the native decoder must fail cleanly or decode; never crash."""
    cols = specials_table(3000)
    rng = np.random.default_rng(11)
    counts = {}
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        good = pool.encode(cols, block_rows=256, level=3)
        cuts = sorted(set(rng.integers(0, len(good), trials // 2).tolist()) | set(range(0, 64)))
        cases = [('truncated', good[:k]) for k in cuts]
        for _ in range(trials // 2):
            bad = bytearray(good)
            for at in rng.integers(0, len(good), int(rng.integers(1, 4))):
                bad[at] ^= int(rng.integers(1, 256))
            cases.append(('flipped', bytes(bad)))
        for kind, blob in cases:
            (tmp / 'bad.tczp').write_bytes(blob)
            r = subprocess.run([str(tczp_bin), 'decode', str(tmp / 'bad.tczp'), str(tmp / 'out.tczd')],
                               capture_output=True, text=True, timeout=60)
            if r.returncode == 0:
                verdict = 'decoded, exact' if same(tcz_rs.read_plain(tmp / 'out.tczd'), cols) else 'decoded, different'
            elif r.returncode == 1:
                verdict = 'error'
            else:
                verdict = f'crash {r.returncode}'
            try:
                py = 'exact' if same(pool.decode(blob), cols) else 'different'
            except ValueError:
                py = 'ValueError'
            except Exception as exc:
                py = type(exc).__name__
            key = f'{kind}: rust {verdict}; python {py}'
            counts[key] = counts.get(key, 0) + 1
    out.mkdir(parents=True, exist_ok=True)
    (out / 'damage.json').write_text(json.dumps(dict(file_bytes=len(good), cases=len(cases), outcomes=counts), indent=1))
    print(json.dumps(counts, indent=1))


def write(out: Path, rows: list, keys: tuple):
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'cross.jsonl', 'a') as fh:
        fh.write(''.join(json.dumps(r) + '\n' for r in rows))
    print({k: f'{sum(bool(r[k]) for r in rows)}/{len(rows)}' for k in keys})


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('cross', 'specials', 'damage'))
    ap.add_argument('paths', nargs='+', type=Path)
    ap.add_argument('--tcz', type=Path)
    ap.add_argument('--tczp', type=Path, required=True)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--blocks', nargs='*', type=int, default=[64, 256, 1024, 4096])
    ap.add_argument('--levels', nargs='*', type=int, default=[3, 19])
    ap.add_argument('--trials', type=int, default=2000)
    a = ap.parse_args()
    if a.command == 'cross':
        cross(a.paths[0].resolve(), a.paths[1].resolve(), a.tcz.resolve(), a.tczp.resolve(), a.only, a.blocks, a.levels)
    elif a.command == 'specials':
        specials(a.paths[0].resolve(), a.tczp.resolve())
    else:
        damage(a.paths[0].resolve(), a.tczp.resolve(), a.trials)
