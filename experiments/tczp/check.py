"""TCZP2 checks: the Python reference (container.py) against the native port (rust/src/v2.rs), both ways.

    python -m experiments.tczp.check specials OUT --tczp BIN
    python -m experiments.tczp.check cross INPUTS OUT --tcz BIN --tczp BIN [--only ...] [--blocks ...]
    python -m experiments.tczp.check damage OUT --tczp BIN [--trials N]
    python -m experiments.tczp.check cost INPUTS OUT --tcz BIN --tczp BIN [--only ...] [--blocks ...] [--repeat R]

`specials` and `cross`: both sides write the same TCZP2 bytes (with and without block checksums), read each
other's files bit for bit, read old TCZP files, and decode every block alone from the header bytes, its index
and its own bytes written to separate files. `damage`: damaged files of named kinds; every outcome of both
readers is counted. `cost`: bytes, native write and read time and peak memory of TCZP, TCZP2 without and with
block checksums, one process at a time.
"""
import argparse
import json
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs
from experiments.tczp import pool
from experiments.tczp.pool_check import native, same, specials_table
from experiments.tczp import container as c2


def blockwise(raw: bytes, cols: list, tczp_bin: Path, tmp: Path) -> dict:
    """Every block decoded alone by both sides from separate header and block files."""
    header, blocks = c2.locate(raw)
    spans = native(tczp_bin, 'locate', tmp / 'f.tczp2')
    assert spans['header'] == len(header) and [b - a for a, b in spans['blocks']] == [len(b) for b in blocks]
    (tmp / 'header.bin').write_bytes(header)
    head = c2.parse_header(raw)
    n = len(blocks)
    pick = range(n) if n <= SAMPLE else sorted({*range(20), *range(n - 20, n),
                                                 *np.random.default_rng(n).choice(n, SAMPLE - 40, replace=False).tolist()})
    py_ok = rs_ok = True
    for i in pick:
        (tmp / 'block.bin').write_bytes(blocks[i])
        part = c2.decode_block(header, i, blocks[i])
        start = i * head['block_rows']
        want = [c[start:start + c2.expected_rows(head, i)] for c in cols]
        py_ok &= same(part, want)
        native(tczp_bin, 'block', tmp / 'header.bin', i, tmp / 'block.bin', tmp / 'part.tczd')
        rs_ok &= same(tcz_rs.read_plain(tmp / 'part.tczd'), want)
    return dict(blocks=n, blocks_alone=len(pick), python_blockwise=py_ok, rust_blockwise=rs_ok)


SAMPLE = 200


def check_file(name: str, tcz2: bytes, cols: list, tczp_bin: Path, tmp: Path, level: int) -> list[dict]:
    (tmp / 'in.tcz').write_bytes(tcz2)
    v1 = pool.repack(tcz2, level, 2048)
    (tmp / 'v1.tczp').write_bytes(v1)
    native(tczp_bin, 'decode', tmp / 'v1.tczp', tmp / 'back.tczd')
    old = dict(old_python=same(c2.decode(v1), cols), old_rust=same(tcz_rs.read_plain(tmp / 'back.tczd'), cols))
    out = []
    for checksums in (True, False):
        flag = [] if checksums else ['--no-crc']
        py = c2.wrap(v1, checksums)
        native(tczp_bin, 'repack', tmp / 'in.tcz', tmp / 'f.tczp2', '--level', level, '--format', 2, *flag)
        rs = (tmp / 'f.tczp2').read_bytes()
        native(tczp_bin, 'wrap', tmp / 'v1.tczp', tmp / 'w.tczp2', *flag)
        native(tczp_bin, 'decode', tmp / 'f.tczp2', tmp / 'back.tczd')
        (tmp / 'f.tczp2').write_bytes(py)
        row = dict(case=name, checksums=checksums, tczp_bytes=len(v1), tczp2_bytes=len(py),
                   identical=py == rs == (tmp / 'w.tczp2').read_bytes(),
                   rust_reads_python=None, python_reads_rust=same(c2.decode(rs), cols), **old)
        native(tczp_bin, 'decode', tmp / 'f.tczp2', tmp / 'back.tczd')
        row['rust_reads_python'] = same(tcz_rs.read_plain(tmp / 'back.tczd'), cols)
        row.update(blockwise(py, cols, tczp_bin, tmp))
        out.append(row)
    return out


KEYS_OK = ('identical', 'rust_reads_python', 'python_reads_rust', 'old_python', 'old_rust', 'python_blockwise',
           'rust_blockwise')


def specials(out: Path, tczp_bin: Path):
    cols = specials_table()
    rows = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for block in (64, 256, 1024, 4096):
            for level in (3, 19):
                raw = tcz.encode(cols, block_rows=block, level=level, checksum=False)
                rows += [dict(r, block=block, level=level) for r in check_file('specials', raw, cols, tczp_bin, tmp, level)]
    write(out, 'specials.jsonl', rows)


def n1_files(inputs: Path, only, tmp: Path, tcz_bin: Path, blocks, level: int = 19):
    """(set, block, source, TCZ2 bytes, test columns) for the N1 sets, as `pool_check.cross`."""
    from src import tcz_validate
    from experiments.data import Table
    from experiments.gpu import project
    from experiments.n1.experiment import rules_for
    from experiments.n1.inputs import CONTROLS, KEYS
    from experiments.n1.run import prepare
    for name in only or KEYS + CONTROLS:
        desc = prepare(inputs, name, tmp)
        with np.load(tmp / f'{name}.npz', allow_pickle=False) as d:
            table = Table(d['names'].tolist(), [d['time'], *d['values']])
        n = desc['train']['rows']
        rules = rules_for(table.subset(slice(n)))
        train, test = project(table.subset(slice(n)), rules), project(table.subset(slice(n, None)), rules)
        plan, grids = tcz_validate.learn(train.cols, None)
        nt = tcz.internal(train.cols)[1].shape[1]
        extra = tcz.internal(test.cols)[1].shape[1] - len(grids)
        (tmp / 'plan.tcz').write_bytes(tcz.encode(train.cols, plan=plan, grids=grids + [(0, 1)] * (nt - len(grids))))
        tcz_rs.write_plain(tmp / 'test.tczd', test.cols)
        for block in blocks:
            yield name, block, 'python', tcz.encode(test.cols, plan=plan, grids=grids + [(0, 1)] * extra,
                                                    block_rows=block, level=level), test.cols
            native(tcz_bin, 'encode', tmp / 'test.tczd', tmp / 'rs.tcz', '--plan-from', tmp / 'plan.tcz',
                   '--block-rows', block, '--level', level)
            yield name, block, 'rust', (tmp / 'rs.tcz').read_bytes(), test.cols


def cross(inputs: Path, out: Path, tcz_bin: Path, tczp_bin: Path, only, blocks):
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for name, block, source, raw, cols in n1_files(inputs, only, tmp, tcz_bin, blocks):
            rows = [dict(r, block=block, tcz2_from=source) for r in check_file(name, raw, cols, tczp_bin, tmp, 19)]
            print(name, block, source, [all(r[k] for k in KEYS_OK) for r in rows], flush=True)
            write(out, 'cross.jsonl', rows)


# ---------------- damage ----------------
def body_fields(head: dict, body: bytes) -> dict:
    """Offsets in a block body: the channel flag bytes, the pool flag byte and the pool tags."""
    r = tcz.Reader(body)
    r.uv()
    flags = []
    for _ in head['order']:
        flags.append(r.pos)
        f = r.take(1)[0]
        if not (f >> 6) & 1:
            r.sv(), r.uv()
    return dict(flags=flags, pool_flag=r.pos, pooled=body[r.pos] == 1)


def rebuild(head_bytes: bytes, bodies: list[bytes], checksums: bool, fix_header: bool = True) -> bytes:
    """A TCZP2 file from header bytes (checksum recomputed when `fix_header`) and block bodies."""
    pre = head_bytes[:-4]
    hcrc = zlib.crc32(pre) if fix_header else struct.unpack('<I', head_bytes[-4:])[0]
    out = bytearray(pre + struct.pack('<I', hcrc))
    for i, b in enumerate(bodies):
        out += pool.uv(len(b)) + b + (struct.pack('<I', c2.block_crc(hcrc, i, b)) if checksums else b'')
    return bytes(out)


def damaged(good: bytes, other: bytes, checksums: bool, rng, trials: int):
    """(kind, bytes) of damaged files. Kinds ending in '+crc' recompute every checksum after the change, as a
    writer with a bug would: only the structural checks can catch those."""
    head = c2.parse_header(good)
    header, blocks = c2.locate(good)
    _, bodies = c2.parse(good)
    other_blocks = c2.locate(other)[1]
    n = len(bodies)
    for k in sorted(set(rng.integers(0, len(good), trials // 4).tolist()) | set(range(len(header) + 8))):
        yield 'truncated', good[:k]
    for _ in range(trials // 4):
        bad = bytearray(good)
        for at in rng.integers(0, len(good), int(rng.integers(1, 4))):
            bad[at] ^= int(rng.integers(1, 256))
        yield 'flipped', bytes(bad)
    for at in range(len(header)):
        bad = bytearray(good)
        bad[at] ^= int(rng.integers(1, 256))
        yield 'header byte', bytes(bad)
    splice = lambda order: header + b''.join(blocks[i] for i in order)
    for i in range(n - 1):
        yield 'swapped neighbours', splice([*range(i), i + 1, i, *range(i + 2, n)])
    for i in range(n):
        yield 'dropped block', splice([j for j in range(n) if j != i])
        yield 'repeated block', splice([*range(i + 1), i, *range(i + 1, n)])
        yield 'block of another file', header + b''.join(blocks[:i]) + other_blocks[i] + b''.join(blocks[i + 1:])
        yield 'extra block at the end', good + blocks[i]
        hb = bytearray(blocks[i])
        hb[-1] ^= 1 << int(rng.integers(0, 8))
        yield 'block checksum or last byte', header + b''.join(blocks[:i]) + bytes(hb) + b''.join(blocks[i + 1:])
        for delta in (-1, 1):
            ln = len(bodies[i]) + delta
            fake = pool.uv(ln) + blocks[i][len(pool.uv(len(bodies[i]))):]
            yield 'block length', header + b''.join(blocks[:i]) + fake + b''.join(blocks[i + 1:])
        f = body_fields(head, bodies[i])
        for value in [2, 3, 128, 255] + rng.integers(2, 256, 4).tolist():
            b = bytearray(bodies[i])
            b[f['pool_flag']] = value
            yield 'pool flag+crc', rebuild(header, bodies[:i] + [bytes(b)] + bodies[i + 1:], checksums)
        for at in rng.choice(f['flags'], min(4, len(f['flags'])), replace=False):
            for value in rng.integers(0, 256, 3).tolist():
                b = bytearray(bodies[i])
                if b[at] == value:
                    continue
                b[at] = value
                yield 'channel flags+crc', rebuild(header, bodies[:i] + [bytes(b)] + bodies[i + 1:], checksums)
    yield 'trailing byte', good + b'\0'
    for value in range(2, 256, 17):
        bad = bytearray(header)
        bad[4] = value
        yield 'options+crc', rebuild(bytes(bad), bodies, checksums)
    bad = bytearray(header)
    bad[4] ^= BLOCK_FLIP
    yield 'checksum flag flipped', bytes(bad) + b''.join(blocks)
    yield 'checksum flag flipped+crc', rebuild(bytes(bad), bodies, not checksums)
    cls_at = len(header) - 8 - len(b''.join(pool.uv(g) for g in head['cls']))
    for j in range(len(head['cls'])):
        for g in {0, (head['cls'][j] + 1) % head['groups']} - {head['cls'][j]}:
            bad = bytearray(header[:cls_at]) + b''.join(pool.uv(g if k == j else x) for k, x in enumerate(head['cls']))
            bad += header[-8:]
            yield 'class table', bytes(bad) + b''.join(blocks)
            yield 'class table+crc', rebuild(bytes(bad), bodies, checksums)


BLOCK_FLIP = c2.BLOCK_CRC


def verdict_rust(tczp_bin: Path, path: Path, out: Path, cols: list) -> str:
    r = subprocess.run([str(tczp_bin), 'decode', str(path), str(out)], capture_output=True, text=True, timeout=120)
    if r.returncode == 0:
        return 'exact' if same(tcz_rs.read_plain(out), cols) else 'different'
    return 'error' if r.returncode == 1 else f'crash {r.returncode}'


def verdict_python(blob: bytes, cols: list) -> str:
    try:
        return 'exact' if same(c2.decode(blob), cols) else 'different'
    except ValueError:
        return 'error'
    except Exception as exc:
        return f'{type(exc).__name__}'


def damage(out: Path, tczp_bin: Path, trials: int):
    cols = specials_table(3000)
    other = specials_table(3000)
    other[0] = other[0][::-1].copy()
    rng = np.random.default_rng(11)
    result = {}
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        v1, v1_other = pool.encode(cols, block_rows=256, level=3), pool.encode(other, block_rows=256, level=3)
        result['regression_395'] = regression_395(cols, tczp_bin, tmp)
        for checksums in (True, False):
            good, alt = c2.wrap(v1, checksums), c2.wrap(v1_other, checksums)
            counts = {}
            for kind, blob in damaged(good, alt, checksums, rng, trials):
                (tmp / 'bad.tczp2').write_bytes(blob)
                rs = verdict_rust(tczp_bin, tmp / 'bad.tczp2', tmp / 'out.tczd', cols)
                py = verdict_python(blob, cols)
                key = f'{kind}: rust {rs}; python {py}'
                if rs != py:
                    (out / 'disagree').mkdir(parents=True, exist_ok=True)
                    (out / 'disagree' / f'{len(list((out / "disagree").iterdir()))}.tczp2').write_bytes(blob)
                counts[key] = counts.get(key, 0) + 1
            result['with block checksums' if checksums else 'without block checksums'] = dict(
                file_bytes=len(good), cases=sum(counts.values()), outcomes=dict(sorted(counts.items())))
            print(checksums, json.dumps(counts, indent=1), flush=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'damage.json').write_text(json.dumps(result, indent=1))


def regression_395(cols: list, tczp_bin: Path, tmp: Path) -> dict:
    """A regression case from the TCZP damage series: a pool flag byte that is neither 0 nor 1.
    The frozen reference `pool.decode` reads it; both TCZP2 readers must reject it, in TCZP and TCZP2 files."""
    good = pool.encode(cols, block_rows=256, level=3)
    rng = np.random.default_rng(11)
    cuts = sorted(set(rng.integers(0, len(good), 1000).tolist()) | set(range(0, 64)))
    for trial in range(1000):
        bad = bytearray(good)
        for at in rng.integers(0, len(good), int(rng.integers(1, 4))):
            bad[at] ^= int(rng.integers(1, 256))
        changed = [i for i in range(len(good)) if good[i] != bad[i]]
        if changed == [8817, 11707, 14925]:
            break
    else:
        raise RuntimeError('damaged file not reproduced: the TCZP file differs from the damage series')
    bad = bytes(bad)
    (tmp / 'r395.tczp').write_bytes(bad)
    rs = verdict_rust(tczp_bin, tmp / 'r395.tczp', tmp / 'out.tczd', cols)
    bad_bodies = None
    try:
        _, bad_bodies = c2.parse_v1(bad)
    except ValueError:
        pass
    as_v2 = None
    if bad_bodies is not None:
        b2 = c2.wrap(good, True)
        h2 = c2.locate(b2)[0]
        blob = rebuild(h2, bad_bodies, True)
        (tmp / 'r395.tczp2').write_bytes(blob)
        as_v2 = dict(rust=verdict_rust(tczp_bin, tmp / 'r395.tczp2', tmp / 'out.tczd', cols),
                     python=verdict_python(blob, cols))
    try:
        frozen = 'exact' if same(pool.decode(bad), cols) else 'different'
    except Exception:
        frozen = 'error'
    return dict(changed_bytes=changed, flipped_trial=trial, cases_before=len(cuts), file_bytes=len(good),
                frozen_pool_decode=frozen, rust_tczp=rs,
                python_tczp=verdict_python(bad, cols), tczp2_with_recomputed_checksums=as_v2)


# ---------------- cost ----------------
def timed(binary: Path, *args) -> dict:
    """`native` with the peak resident memory measured by GNU time: `ru_maxrss` of a program started from
    Python on Linux carries the parent's peak."""
    r = subprocess.run(['/usr/bin/time', '-f', 'PEAK %M', str(binary), *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f'{binary.name} {args[0]}: {r.returncode} {r.stderr[-300:]}')
    out = json.loads(r.stdout)
    out['peak_rss_bytes'] = int(r.stderr.rsplit('PEAK ', 1)[1].split()[0]) * 1024
    return out


def cost(inputs: Path, out: Path, tcz_bin: Path, tczp_bin: Path, only, blocks, repeat: int):
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for name, block, source, raw, cols in n1_files(inputs, only, tmp, tcz_bin, blocks):
            if source != 'python':
                continue
            (tmp / 'in.tcz').write_bytes(raw)
            row = dict(case=name, block=block, tcz2_bytes=len(raw), values=len(cols) * len(cols[0]))
            for label, extra in (('tczp', []), ('tczp2_nocrc', ['--format', 2, '--no-crc']), ('tczp2_crc', ['--format', 2])):
                writes = [timed(tczp_bin, 'repack', tmp / 'in.tcz', tmp / f'{label}.f', '--level', 19, *extra)
                          for _ in range(repeat)]
                bench = timed(tczp_bin, 'bench', tmp / f'{label}.f', '--repeat', repeat)
                native(tczp_bin, 'decode', tmp / f'{label}.f', tmp / 'back.tczd')
                row[label] = dict(bytes=writes[0]['bytes'], exact=same(tcz_rs.read_plain(tmp / 'back.tczd'), cols),
                                  write_wall_s=sorted(w['wall_s'] for w in writes)[repeat // 2],
                                  write_peak_rss=max(w['peak_rss_bytes'] for w in writes),
                                  read_wall_s=bench['wall_s'], read_peak_rss=bench['peak_rss_bytes'],
                                  read_mvalues_s=bench['million_values_per_s'])
            print(name, block, {k: row[k]['bytes'] for k in ('tczp', 'tczp2_nocrc', 'tczp2_crc')}, flush=True)
            write(out, 'cost.jsonl', [row])


def write(out: Path, name: str, rows: list):
    out.mkdir(parents=True, exist_ok=True)
    with open(out / name, 'a') as fh:
        fh.write(''.join(json.dumps(r) + '\n' for r in rows))
    if name != 'cost.jsonl':
        print({k: f'{sum(bool(r[k]) for r in rows)}/{len(rows)}' for k in KEYS_OK})


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('specials', 'cross', 'damage', 'cost'))
    ap.add_argument('paths', nargs='+', type=Path)
    ap.add_argument('--tcz', type=Path)
    ap.add_argument('--tczp', type=Path, required=True)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--blocks', nargs='*', type=int, default=[64, 256, 1024, 4096])
    ap.add_argument('--trials', type=int, default=2000)
    ap.add_argument('--repeat', type=int, default=5)
    a = ap.parse_args()
    p = [x.resolve() for x in a.paths]
    if a.command == 'specials':
        specials(p[0], a.tczp.resolve())
    elif a.command == 'cross':
        cross(p[0], p[1], a.tcz.resolve(), a.tczp.resolve(), a.only, a.blocks)
    elif a.command == 'damage':
        damage(p[0], a.tczp.resolve(), a.trials)
    else:
        cost(p[0], p[1], a.tcz.resolve(), a.tczp.resolve(), a.only, a.blocks, a.repeat)
