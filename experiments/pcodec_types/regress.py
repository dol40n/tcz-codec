"""Correct archives of past versions still read the same with the strict Pcodec check.

    python -m experiments.pcodec_types.regress prep N1_INPUTS COLS_DIR          (test columns of the N1 sets + specials)
    PYTHONPATH=TREE python -m experiments.pcodec_types.regress encode COLS_DIR OUT_DIR   (any version's tcz.encode)
    python -m experiments.pcodec_types.regress native COLS_DIR OUT_DIR BIN         (archives of a native encoder)
    python -m experiments.pcodec_types.regress check COLS_DIR ARCHIVE_DIR... --old OLD_TREE --tcz BIN --out F.jsonl
    python -m experiments.pcodec_types.regress swaps OLD_TREE BIN OUT.jsonl         (`cases`: wrong number types)

`encode` only uses `tcz.encode` of the tree on PYTHONPATH, so it runs unchanged with every version. `check` reads
every archive with this tree's Python decoder, with the old tree's Python decoder (another process) and with the
native decoder, and compares each with the columns bit for bit.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

BLOCKS = (64, 256, 1024, 4096)


def prep(inputs: Path, out: Path):
    from experiments.data import Table
    from experiments.gpu import project
    from experiments.tczp.pool_check import specials_table
    from experiments.n1.experiment import rules_for
    from experiments.n1.inputs import CONTROLS, KEYS
    from experiments.n1.run import prepare
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for name in KEYS + CONTROLS:
            desc = prepare(inputs, name, tmp)
            with np.load(tmp / f'{name}.npz', allow_pickle=False) as d:
                table = Table(d['names'].tolist(), [d['time'], *d['values']])
            n = desc['train']['rows']
            test = project(table.subset(slice(n, None)), rules_for(table.subset(slice(n))))
            np.savez(out / f'{name}.npz', *test.cols)
    np.savez(out / 'specials.npz', *specials_table())


def load(path: Path) -> list:
    with np.load(path, allow_pickle=False) as d:
        return [d[f'arr_{i}'] for i in range(len(d.files))]


def encode(cols_dir: Path, out: Path):
    from src import tcz
    out.mkdir(parents=True, exist_ok=True)
    for f in sorted(cols_dir.glob('*.npz')):
        cols = load(f)
        for block in BLOCKS:
            for checksum in ((False, True) if f.stem == 'specials' else (False,)):
                raw = tcz.encode(cols, block_rows=block, checksum=checksum)
                (out / f'{f.stem}.{block}.{int(checksum)}.tcz').write_bytes(raw)
        print(f.stem, flush=True)


def native(cols_dir: Path, out: Path, binary: Path):
    from src import tcz_rs
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        for f in sorted(cols_dir.glob('*.npz')):
            tcz_rs.write_plain(Path(t) / 'x.tczd', load(f))
            for block in BLOCKS:
                subprocess.run([str(binary), 'encode', t + '/x.tczd', str(out / f'{f.stem}.{block}.0.tcz'),
                                '--block-rows', str(block)], check=True, capture_output=True)


def swaps(old_tree: Path, binary: Path, out: Path):
    from src import tcz
    from experiments.pcodec_types import cases
    cols = cases.table()
    rows = []
    with tempfile.TemporaryDirectory() as t:
        made = list(cases.files(cols))
        for i, (_, _, _, raw) in enumerate(made):
            (Path(t) / f'{i}.tcz').write_bytes(raw)
        old = old_reads(old_tree, [Path(t) / f'{i}.tcz' for i in range(len(made))])
        want = reads(lambda r: cols, b'', cols)[1]
        for i, (target, name, crc, raw) in enumerate(made):
            o = old[str(Path(t) / f'{i}.tcz')]
            rows.append(dict(stream=target, stored_as=name, checksum=crc, bytes=len(raw),
                             new_python=cases.python_reads(tcz.decode, raw, cols),
                             rust=cases.rust_reads(binary, raw, cols, Path(t)),
                             old_python='error' if o.startswith('error') else 'exact' if o == want else 'different'))
    out.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    print(json.dumps(rows[-1]))


def reads(decode, raw: bytes, cols):
    try:
        out = decode(raw)
    except Exception as e:
        return f'error {type(e).__name__}: {e}', None
    h = hashlib.sha256(b''.join(np.asarray(x).view(np.int64).tobytes() for x in out)).hexdigest()
    ok = len(out) == len(cols) and all(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64))
                                       for a, b in zip(out, cols))
    return ('exact' if ok else 'different'), h


def old_reads(old_tree: Path, files: list) -> dict:
    code = ('import sys,json,hashlib,numpy as np\nfrom src import tcz\nout={}\n'
            'for p in sys.argv[1:]:\n'
            '    try:\n        d=tcz.decode(open(p,"rb").read())\n'
            '        out[p]=hashlib.sha256(b"".join(np.asarray(x).view(np.int64).tobytes() for x in d)).hexdigest()\n'
            '    except Exception as e:\n        out[p]="error "+type(e).__name__\n'
            'print(json.dumps(out))\n')
    p = subprocess.run([sys.executable, '-B', '-W', 'ignore', '-c', code, *map(str, files)], cwd=old_tree,
                       env={'PYTHONPATH': str(old_tree)}, capture_output=True, text=True, check=True)
    return json.loads(p.stdout)


def check(cols_dir: Path, archives: list, old_tree: Path, binary: Path, out: Path):
    from src import tcz, tcz_rs
    rows = []
    with tempfile.TemporaryDirectory() as t:
        for adir in archives:
            files = sorted(adir.glob('*.tcz'))
            old = old_reads(old_tree, files)
            for f in files:
                cols = load(cols_dir / (f.name.split('.')[0] + '.npz'))
                new, h = reads(tcz.decode, f.read_bytes(), cols)
                p = subprocess.run([str(binary), 'decode', str(f), t + '/x.tczd'], capture_output=True)
                rust = reads(lambda _: tcz_rs.read_plain(Path(t) / 'x.tczd'), b'', cols)[0] if not p.returncode else 'error'
                rows.append(dict(snapshot=adir.name, file=f.name, sha=hashlib.sha256(f.read_bytes()).hexdigest()[:16],
                                 new_python=new, rust=rust, old_same_output=old[str(f)] == h))
            print(adir.name, len(files), flush=True)
    out.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    bad = [r for r in rows if r['new_python'] != 'exact' or r['rust'] != 'exact' or not r['old_same_output']]
    print(json.dumps(dict(files=len(rows), bad=len(bad), first_bad=bad[:5])))


if __name__ == '__main__':
    cmd, *a = sys.argv[1:]
    if cmd == 'prep':
        prep(Path(a[0]), Path(a[1]))
    elif cmd == 'encode':
        encode(Path(a[0]), Path(a[1]))
    elif cmd == 'native':
        native(Path(a[0]), Path(a[1]), Path(a[2]))
    elif cmd == 'swaps':
        swaps(Path(a[0]), Path(a[1]), Path(a[2]))
    else:
        i = a.index('--old')
        check(Path(a[0]), [Path(x) for x in a[1:i]], Path(a[i + 1]), Path(a[a.index('--tcz') + 1]),
              Path(a[a.index('--out') + 1]))
