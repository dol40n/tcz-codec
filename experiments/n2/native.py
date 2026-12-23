"""N2 native cost: TCZ2 (`tcz`) and TCZP (`tczp`) binaries on the N2 test rows, Zstd-19, plan learned on the
training rows by the Python reference (the same `full` plan as the main series).

Quiet-machine rule (docs/results/n2/PROTOCOL.md): the run takes an exclusive lock and refuses to start while any other study,
benchmark or build process runs; the load average is recorded with every measurement and the report flags
measurements taken while the machine was not idle. Every file is decoded by the binary that wrote it and
compared bit for bit. Native file hashes are compared with the main-series Python archives for reference only: the
CLI takes the value grid from the first rows of the file, the main series from the training rows.

Reported apart: training (Python plan learning, CPU and wall), encoding, decoding (CPU and wall), the full time
from input to archive (training + encoding), and peak resident memory of encoder and decoder.
"""
import argparse
import fcntl
import hashlib
import json
import os
import statistics as st
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs, tcz_validate
from experiments.data import Table
from experiments.ablation.cell import MODES
from experiments.ablation.rust_bench import child as rusage_child, exact
from experiments.gpu import project, timed
from experiments.n1.experiment import rules_for
from experiments.n2.inputs import CONTROLS, KEYS, train_count, validate_inputs
from experiments.n2.report import COST, PREVIEWED
from experiments.n2.run import prepare

LOCK = Path(tempfile.gettempdir())/'tcz-speed.lock'
BUSY = ('experiments.', 'cargo', 'rustc')
LEVEL = 19
IDLE_LOAD = 1.5
TIME = '/usr/bin/time'


def others() -> list[str]:
    mine = {os.getpid(), os.getppid()}
    found = []
    for d in Path('/proc').glob('[0-9]*'):
        try:
            if int(d.name) in mine:
                continue
            cmd = (d/'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
        except (OSError, ValueError):
            continue
        if any(b in cmd for b in BUSY):
            found.append(f'{d.name}: {cmd[:120]}')
    return found


def child(command: list[str]) -> tuple[str, int]:
    if not (sys.platform.startswith('linux') and Path(TIME).exists()):
        return rusage_child(command)
    with tempfile.NamedTemporaryFile('r') as fh:
        stdout, _ = rusage_child([TIME, '-f', '%M', '-o', fh.name, *command])
        return stdout, int(fh.read().split()[-1]) * 1024


def bench(binary: Path, blob: Path, repeat: int) -> dict:
    stdout, rss = child([str(binary), 'bench', str(blob), '--repeat', str(repeat)])
    return json.loads(stdout) | {'decode_rss_bytes': rss}


def run(inputs: Path, out: Path, binaries: dict, repeat: int, blocks: list[int], reference: Path | None):
    validate_inputs(inputs)
    out.mkdir(parents=True, exist_ok=False)
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('another speed measurement holds the lock')
        if busy := others():
            raise SystemExit('machine not quiet:\n' + '\n'.join(busy))
        (out/'lock.json').write_text(json.dumps(dict(
            binaries={k: dict(path=str(v), sha256=hashlib.sha256(v.read_bytes()).hexdigest()) for k, v in binaries.items()},
            repeat=repeat, blocks=blocks, level=LEVEL, mode='full', cpus=os.cpu_count(), started=time.time()), indent=1))
        rows = []
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            for case in (*KEYS, *CONTROLS):
                prepare(inputs, case, tmp)
                with np.load(tmp/f'{case}.npz', allow_pickle=False) as d:
                    table = Table(d['names'].tolist(), [d['time'], *d['values']])
                ntrain = train_count(case)
                rules = rules_for(table.subset(slice(ntrain)))
                train, test = project(table.subset(slice(ntrain)), rules), project(table.subset(slice(ntrain, None)), rules)
                learned = [timed(lambda: tcz_validate.learn(train.cols, MODES['full'], True)) for _ in range(3)]
                plan, grids = learned[0][0]
                training = dict(cpu_s=st.median(x[1]['cpu_s'] for x in learned), wall_s=st.median(x[1]['wall_s'] for x in learned))
                extra = tcz.internal(train.cols)[1].shape[1] - len(grids)
                (tmp/f'{case}.plan').write_bytes(tcz.encode(train.cols, plan=plan, grids=grids + [(0, 1)] * extra))
                tcz_rs.write_plain(tmp/f'{case}.tczd', test.cols)
                for block in blocks:
                    for rep in range(repeat):
                        order = list(binaries.items())[::1 if rep % 2 else -1]
                        for who, binary in order:
                            blob = tmp/f'{who}.bin'
                            load = os.getloadavg()[0]
                            stdout, rss = child([str(binary), 'encode', str(tmp/f'{case}.tczd'), str(blob), '--plan-from',
                                                 str(tmp/f'{case}.plan'), '--block-rows', str(block), '--level', str(LEVEL)])
                            r = json.loads(stdout) | dict(case=case, block=block, repeat=rep, who=who, load=load,
                                                          encode_rss_bytes=rss, train=training,
                                                          sha256=hashlib.sha256(blob.read_bytes()).hexdigest())
                            if rep == 0:
                                r['exact'] = exact(binary, blob, test.cols, tmp)
                                r['decode'] = bench(binary, blob, repeat) | dict(load=os.getloadavg()[0])
                            rows.append(r)
                    print(case, block, flush=True)
                (out/'raw.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    (out/'report.md').write_text(report(rows, reference))


def report(rows: list[dict], reference: Path | None = None) -> str:
    cell = {}
    for r in rows:
        cell.setdefault((r['case'], r['block'], r['who']), []).append(r)
    py = {}
    if reference is not None:
        for line in (reference/'raw.jsonl').read_text().splitlines():
            x = json.loads(line)
            if x.get('exact') and x['codec'] in ('tcz2', 'tczp'):
                py[(x['case'], x['block'], {'tcz2': 'tcz', 'tczp': 'tczp'}[x['codec']])] = x['archive_sha256']
    keys = sorted(cell, key=lambda k: ((*KEYS, *CONTROLS).index(k[0]), k[1], k[2]))
    bad = [k for k in keys if cell[k][0].get('exact') is not True]
    noisy = [k for k in keys if max(r['load'] for r in cell[k]) > IDLE_LOAD or cell[k][0]['decode']['load'] > IDLE_LOAD]
    same = [k for k in keys if k in py and py[k] == cell[k][0]['sha256']]
    out = ['# N2: native cost of TCZ2 and TCZP (Zstd-19, `full` plan)', '',
           f'Configurations: {len(keys)}; inexact decodes: {len(bad)}; measurements at load > {IDLE_LOAD}: {len(noisy)}'
           + (f'; files equal the Python reference in {len(same)} of {sum(k in py for k in keys)}' if py else '') + '.',
           'MB/s is input bytes (8 per value) per second, median of the repeats. Training is Python plan learning, once per set.',
           'Cost only: sizes for comparison come from the main series. The native CLI takes the value grid from the first '
           'rows of the file, the Python reference from the training rows, so bytes may differ slightly; equality is informational.', '',
           '| Set | Block | Codec | Bytes | Training CPU / wall, s | Encoding CPU / wall, MB/s | Decoding CPU / wall, MB/s | '
           'To archive CPU / wall, s | Peak RSS encoding / decoding, MiB |', '|---|---:|---|---:|---:|---:|---:|---:|---:|']
    stats = {}
    for k in keys:
        rs, mb = cell[k], 8 * cell[k][0]['values'] / 1e6
        enc = {m: st.median(r[m] for r in rs) for m in ('cpu_s', 'wall_s')}
        dec = rs[0]['decode']
        tr = rs[0]['train']
        stats[k] = dict(enc=enc['cpu_s'], dec=dec['cpu_s'], rss=max(rs[0]['encode_rss_bytes'], dec['decode_rss_bytes']))
        out.append(f"| {k[0]}{' *' if k[0] in PREVIEWED else ''} | {k[1]} | {k[2]} | {rs[0]['bytes']:,} | "
                   .replace(',', ' ') + f"{tr['cpu_s']:.2f} / {tr['wall_s']:.2f} | {mb / enc['cpu_s']:.1f} / {mb / enc['wall_s']:.1f} | "
                   f"{mb / dec['cpu_s']:.1f} / {mb / dec['wall_s']:.1f} | {tr['cpu_s'] + enc['cpu_s']:.2f} / "
                   f"{tr['wall_s'] + enc['wall_s']:.2f} | {rs[0]['encode_rss_bytes'] / 2**20:.0f} / {dec['decode_rss_bytes'] / 2**20:.0f} |")
    out += ['', '## Criterion 5: cost of TCZP relative to TCZ2 (main sample, all blocks)', '']
    ratio = {m: [stats[(c, b, 'tczp')][m] / stats[(c, b, 'tcz')][m] for c, b, w in keys
                 if w == 'tcz' and c not in CONTROLS and c not in PREVIEWED and (c, b, 'tczp') in stats]
             for m in ('enc', 'dec', 'rss')}
    if all(ratio.values()):
        checks = [('Encoding, CPU', 'enc', COST['encode_median'], COST['encode_worst']),
                  ('Decoding, CPU', 'dec', COST['decode_median'], COST['decode_worst']),
                  ('Peak memory', 'rss', None, COST['rss_worst'])]
        ok = True
        for label, m, med, worst in checks:
            got_med, got_worst = st.median(ratio[m]), max(ratio[m])
            passed = (med is None or got_med <= med) and got_worst <= worst
            ok &= passed
            x = lambda v: f'{v:.2f}'
            out.append(f"- {label}: median {x(got_med)}×{f' (limit {x(med)}×)' if med else ''}, worst {x(got_worst)}× "
                       f"(limit {x(worst)}×): {'yes' if passed else 'no'}.")
        verdict = 'met' if ok and not bad and not noisy else ('not met' if not ok else 'not assessed (errors or noise)')
        out.append(f'\nCriterion 5 {verdict}.')
    else:
        out.append('No TCZ2/TCZP pairs in the main sample: criterion not assessed.')
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('inputs', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--tcz', type=Path, required=True)
    ap.add_argument('--tczp', type=Path, required=True)
    ap.add_argument('--repeat', type=int, default=5)
    ap.add_argument('--blocks', type=int, nargs='+', default=[256, 4096, 64, 1024])
    ap.add_argument('--reference', type=Path, help='main-series folder; native hashes are compared with it')
    a = ap.parse_args()
    run(a.inputs.resolve(), a.output.resolve(), {'tcz': a.tcz.resolve(), 'tczp': a.tczp.resolve()}, a.repeat, a.blocks,
        a.reference)
