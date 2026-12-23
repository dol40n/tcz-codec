"""Native encoder A/B: two tcz binaries on the N1 test rows, same templates, runs interleaved.

Every output is decoded by the base binary and compared bit for bit with the input. Speed is
input bytes (8 per value) over encoder CPU seconds, median of the repeats.
"""
import argparse
import hashlib
import json
import os
import statistics as st
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs, tcz_validate
from src import tcz_discover as disc
from experiments.data import Table
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n1.inputs import CONTROLS, KEYS
from experiments.n1.run import prepare
from experiments.ablation.report import num

CONFIGS = [(block, level) for block in (256, 4096) for level in (3, 19)]


def cases(inputs: Path, tmp: Path, only: list[str] | None):
    for name in only or KEYS + CONTROLS:
        desc = prepare(inputs, name, tmp)
        with np.load(tmp / f'{name}.npz', allow_pickle=False) as d:
            table = Table(d['names'].tolist(), [d['time'], *d['values']])
        n = desc['train']['rows']
        rules = rules_for(table.subset(slice(n)))
        train, test = project(table.subset(slice(n)), rules), project(table.subset(slice(n, None)), rules)
        plan, grids = tcz_validate.learn(train.cols, {disc.LINEAR})
        extra = tcz.internal(train.cols)[1].shape[1] - len(grids)
        (tmp / f'{name}.plan').write_bytes(tcz.encode(train.cols, plan=plan, grids=grids + [(0, 1)] * extra))
        tcz_rs.write_plain(tmp / f'{name}.tczd', test.cols)
        yield name, test.cols


def child(command: list[str]) -> tuple[str, int]:
    with tempfile.TemporaryFile() as fh:
        proc = subprocess.Popen(command, stdout=fh, stderr=subprocess.PIPE)
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, command, stderr=proc.stderr.read())
        proc.stderr.close()
        fh.seek(0)
        rss = usage.ru_maxrss * (1 if os.uname().sysname == 'Darwin' else 1024)
        return fh.read().decode(), rss


def encode(binary: Path, args: list[str], name: str, tmp: Path, block: int, level: int, out: Path) -> dict:
    stdout, rss = child([str(binary), 'encode', str(tmp / f'{name}.tczd'), str(out), '--plan-from',
                         str(tmp / f'{name}.plan'), '--block-rows', str(block), '--level', str(level), *args])
    return json.loads(stdout) | {'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'encode_rss_bytes': rss}


def exact(base: Path, blob: Path, cols: list, tmp: Path) -> bool:
    subprocess.run([str(base), 'decode', str(blob), str(tmp / 'back.tczd')], check=True, capture_output=True)
    back = tcz_rs.read_plain(tmp / 'back.tczd')
    return len(back) == len(cols) and all(
        np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64)) for a, b in zip(cols, back))


def decode_speed(binary: Path, blob: Path) -> dict:
    stdout, rss = child([str(binary), 'bench', str(blob), '--repeat', '5'])
    return json.loads(stdout) | {'rss_bytes': rss}


def run(inputs: Path, out: Path, base: Path, cand: Path, cand_args: list[str], repeat: int, only, metric: str,
        blocks=(256, 4096), levels=(3, 19), own=False):
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for name, cols in cases(inputs, tmp, only):
            for block, level in [(b, lv) for b in blocks for lv in levels]:
                for rep in range(repeat):
                    for who, binary, args in (('base', base, []), ('cand', cand, cand_args))[::1 if rep % 2 else -1]:
                        blob = tmp / f'{who}.tcz'
                        r = encode(binary, args, name, tmp, block, level, blob)
                        if rep == 0:
                            r['exact'] = exact(binary if own else base, blob, cols, tmp)
                            r['decode'] = decode_speed(binary, blob)
                        rows.append(dict(case=name, block=block, level=level, repeat=rep, who=who, **r))
                print(name, block, level, flush=True)
    (out / 'raw.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    (out / 'lock.json').write_text(json.dumps(dict(
        base=str(base), base_sha256=hashlib.sha256(base.read_bytes()).hexdigest(), cand=str(cand),
        cand_sha256=hashlib.sha256(cand.read_bytes()).hexdigest(), cand_args=cand_args, repeat=repeat, metric=metric,
        blocks=list(blocks), levels=list(levels), own_decoder=own),
        indent=1))
    (out / 'compare.md').write_text(report(rows, cand_args, metric))


def report(rows: list[dict], cand_args: list[str], metric: str = 'cpu_s') -> str:
    cell = {}
    for r in rows:
        cell.setdefault((r['case'], r['block'], r['level'], r['who']), []).append(r)
    keys = sorted({k[:3] for k in cell}, key=lambda k: ((KEYS + CONTROLS).index(k[0]), k[1], k[2]))
    bad = sum(1 for r in rows if r.get('exact') is False)
    same = sum(cell[k + ('base',)][0]['sha256'] == cell[k + ('cand',)][0]['sha256'] for k in keys)
    out = [f'# Native encoder: candidate against base {" ".join(cand_args)}\n',
           f'Configurations: {len(keys)}; identical bytes in {same}; inexact decodes: {bad}. Speed is input bytes '
           f'(8 per value) per {"CPU second" if metric == "cpu_s" else "wall-clock second"} of the encoder, median '
           'of the repeats; base and candidate runs alternate.\n',
           '| Set | Block | Zstd | Base, B | Size | Base, MB/s | Candidate, MB/s | Speed-up |', '|---|---:|---:|---:|---:|---:|---:|---:|']
    gains = []
    for k in keys:
        b, c = cell[k + ('base',)], cell[k + ('cand',)]
        mb = 8 * b[0]['values'] / 1e6
        sb, sc = mb / st.median(r[metric] for r in b), mb / st.median(r[metric] for r in c)
        gains.append(sc / sb)
        size = 100 * (c[0]['bytes'] / b[0]['bytes'] - 1)
        out.append(f'| {k[0]} | {k[1]} | {k[2]} | {b[0]["bytes"]:,} | '.replace(',', ' ') +
                   f'{num(size, 2)}% | {num(sb, 1)} | {num(sc, 1)} | {num(sc / sb, 2)}× |')
    out.append(f'\nSpeed-up: median {num(st.median(gains), 2)}×, range {num(min(gains), 2)}…{num(max(gains), 2)}×.')
    dec = [(k, cell[k + (who,)][0]['decode']) for k in keys for who in ('base', 'cand') if 'decode' in cell[k + (who,)][0]]
    if dec:
        speed = {who: [8 * cell[k + (who,)][0]['values'] / 1e6 / cell[k + (who,)][0]['decode']['cpu_s']
                       for k in keys if cell[k + (who,)][0]['decode']['cpu_s'] > 0] for who in ('base', 'cand')}
        out.append(f'Decoding, one thread, MB per CPU second (median over configurations): base '
                   f'{num(st.median(speed["base"]), 1)}, candidate {num(st.median(speed["cand"]), 1)}; '
                   f'candidate range {num(min(speed["cand"]), 1)}…{num(max(speed["cand"]), 1)}.')
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('inputs', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--base', type=Path, required=True)
    ap.add_argument('--cand', type=Path, required=True)
    ap.add_argument('--cand-args', default='', help='extra encoder flags, e.g. --cand-args="--threads 4"')
    ap.add_argument('--repeat', type=int, default=5)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--metric', choices=('cpu_s', 'wall_s'), default='cpu_s')
    ap.add_argument('--blocks', nargs='*', type=int, default=[256, 4096])
    ap.add_argument('--levels', nargs='*', type=int, default=[3, 19])
    ap.add_argument('--own-decoder', action='store_true', help='check each file with the decoder of the binary that wrote it')
    a = ap.parse_args()
    run(a.inputs.resolve(), a.output.resolve(), a.base.resolve(), a.cand.resolve(), a.cand_args.split(), a.repeat, a.only,
        a.metric, a.blocks, a.levels, a.own_decoder)
