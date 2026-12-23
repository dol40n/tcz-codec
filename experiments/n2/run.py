"""Run N2 in a fresh directory: rivals through n2.experiment, TCZ variants through ablation.cell,
one process per cell and repetition, one writer. Everything that decides a result is frozen in lock.json
before the first compression; a rerun with the same --out resumes from raw.jsonl."""
import argparse
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from experiments.data import ROOT, digest, pack, sha
from experiments.n1.experiment import rules_for
from experiments.n1.run import ENV, describe, libraries
from experiments.gpu import project
from experiments.source_id import CURRENT, group, harness, require
from experiments.n2.experiment import RIVALS
from experiments.n2.inputs import CONTROLS, KEYS, STUDY, load, train_count, validate_inputs

BLOCKS = (256, 4096, 64, 1024)
REPEATS = 3
TCZ = {'tcz2': {}, 'tcz2_gate': {'allow': [1, 3, 2, 9]}, 'tczp': {'container': 'pool'}}
SUPPLEMENT = {'tczp_train': {'container': 'pool', 'pool_classes': 'train'}}
SERIES = {'main': dict(tcz=TCZ, rivals=RIVALS, virtual=True), 'train_classes': dict(tcz=SUPPLEMENT, rivals=(), virtual=False)}
TIMEOUT = 3600


def source_id(expected: str | None) -> dict:
    protocol = group([STUDY/'candidates.json', STUDY/'PROTOCOL.md'])
    return dict(baseline_id=require(expected)['id'], harness_id=harness('n1', 'n2', 'ablation', 'tczp')['id'],
                protocol_files=protocol['files'])


def prepare(folder: Path, case: str, cache: Path) -> dict:
    notes = {}
    table = load(folder, case, notes)
    ntrain = train_count(case)
    training, test = table.subset(slice(ntrain)), table.subset(slice(ntrain, None))
    rules = rules_for(training)
    np.savez(cache/f'{case}.npz', names=table.names, time=table.cols[0], values=np.stack(table.cols[1:]))
    return dict(notes=notes, names=table.names, input_sha256=table.fingerprint(), train=describe(training),
                test=describe(test), reduced=describe(project(test, rules)), rules=rules)


def jobs(cases: dict, blocks, series: dict):
    for rep in range(1, REPEATS + 1):
        batch = [dict(case=c, codec=m, block=b, repeat=rep) for c, d in cases.items() if 'error' not in d
                 for m in (*series['tcz'], *series['rivals']) for b in blocks]
        if series['virtual']:
            batch += [dict(case=c, codec='virtual', block=0, repeat=rep) for c, d in cases.items() if 'error' not in d]
        random.Random(5000 + rep).shuffle(batch)
        yield from batch


def key(task: dict) -> tuple:
    return task['case'], task['codec'], task['block'], task['repeat']


def worker(task: dict, case: dict, cache: Path, vp: Path) -> dict:
    data = [str(cache/f'{task["case"]}.npz'), case['input_sha256'], str(case['train']['rows'])]
    variants = {**TCZ, **SUPPLEMENT}
    if task['codec'] in variants:
        command = [sys.executable, '-B', '-m', 'experiments.ablation.cell', *data, 'full', '19', str(task['block']),
                   json.dumps(variants[task['codec']], sort_keys=True)]
    else:
        python = vp if task['codec'] == 'virtual' else sys.executable
        command = [str(python), '-B', '-m', 'experiments.n2.experiment', *data, 'reduced', task['codec'],
                   str(task['block'])]
    try:
        result = subprocess.run(command, cwd=ROOT, env={**os.environ, **ENV}, capture_output=True, text=True,
                                timeout=TIMEOUT, errors='replace')
        if result.returncode:
            return dict(**task, exact=False, failed_at='process', error=f'{result.returncode}: {result.stderr[-450:]}')
        return task | json.loads(result.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        return dict(**task, exact=False, failed_at='worker', error=str(exc)[:400])


def run(folder: Path, out: Path, vp: Path, workers: int, blocks: tuple, name: str = 'main',
        expected: str | None = CURRENT):
    series = SERIES[name]
    if not 1 <= workers <= 8:
        raise ValueError('1-8 workers')
    validate_inputs(folder)
    sources = source_id(expected)
    out.mkdir(parents=True, exist_ok=True)
    lock_path, raw_path = out/'lock.json', out/'raw.jsonl'
    with tempfile.TemporaryDirectory() as tmp:
        cache = Path(tmp)
        cases = {}
        for case in (*KEYS, *CONTROLS):
            try:
                cases[case] = prepare(folder, case, cache)
            except (ValueError, KeyError, IndexError, OverflowError) as exc:
                cases[case] = dict(error=str(exc))
            print('prepared', case, cases[case].get('error', 'OK'), flush=True)
        info = dict(sources=sources, core=libraries(Path(sys.executable), 'requirements-bench.txt'),
                    virtual=libraries(vp, 'requirements-virtual.txt'), env=ENV, repeat=REPEATS, blocks=list(blocks),
                    series=name, tcz=series['tcz'], rivals=list(series['rivals']), virtual_codec=series['virtual'],
                    cases=cases)
        info['planned'] = sum(1 for _ in jobs(cases, blocks, series))
        info['run_id'] = sha(pack(info))
        if lock_path.exists():
            if json.loads(lock_path.read_text())['run_id'] != info['run_id']:
                raise ValueError('frozen N2 lock differs from the current sources, inputs or settings')
        else:
            lock_path.write_bytes(pack(info) + b'\n')
        meta = dict(machine=platform.machine(), system=platform.platform(), python=sys.version, slots=workers,
                    started_utc=datetime.now(timezone.utc).isoformat())
        with (out/'sessions.jsonl').open('a') as f:
            f.write(json.dumps(meta) + '\n')
        done = set()
        if raw_path.exists():
            done = {key(json.loads(line)) for line in raw_path.read_text().splitlines() if line.strip()}
        tasks = [t for t in jobs(cases, blocks, series) if key(t) not in done]
        print('locked', info['run_id'], 'planned', info['planned'], 'remaining', len(tasks), flush=True)
        with raw_path.open('ab') as f, ThreadPoolExecutor(max_workers=workers) as pool:
            for i, record in enumerate(pool.map(lambda t: worker(t, cases[t['case']], cache, vp), tasks), 1):
                f.write(pack(record) + b'\n')
                f.flush()
                if not record['exact']:
                    print('FAIL', record['case'], record['codec'], record['block'], record.get('error', '')[:160],
                          flush=True)
                if i % 25 == 0:
                    print(i, '/', len(tasks), flush=True)
    if source_id(expected) != sources:
        raise RuntimeError('source changed during run')
    print('complete', digest(raw_path), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--vp', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=6)
    parser.add_argument('--blocks', type=int, nargs='+', default=list(BLOCKS))
    parser.add_argument('--series', choices=sorted(SERIES), default='main')
    parser.add_argument('--baseline', default=CURRENT, help='expected codec ID or prefix')
    args = parser.parse_args()
    run(args.inputs.resolve(), args.output.resolve(), args.vp.absolute(), args.workers, tuple(args.blocks), args.series,
        args.baseline)
