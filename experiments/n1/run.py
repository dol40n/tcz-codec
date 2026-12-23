"""Run N1 in a fresh directory. One process per cell and repetition, one writer."""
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

from experiments.codecs import CODECS
from experiments.data import ROOT, Table, digest, pack, sha
from experiments.gpu import BLOCKS, project
from experiments.n1.experiment import rules_for
from experiments.source_id import CURRENT, group, harness, require
from experiments.n1.inputs import CONTROLS, KEYS, STUDY, load, train_count, validate_inputs

REPEATS = 3
METHODS = (*CODECS, 'virtual')
ENV = dict(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1',
           PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1')


def jobs(cases: dict):
    for rep in range(1, REPEATS+1):
        batch = [dict(case=case, mode=mode, block=b, codec=c, repeat=rep)
                 for case, desc in cases.items() if 'error' not in desc
                 for mode in desc['modes'] for c in METHODS for b in ((0,) if c == 'virtual' else BLOCKS)]
        random.Random(887+rep).shuffle(batch)
        yield from batch


def libraries(python: Path, requirements: str) -> dict:
    versions = json.loads(subprocess.check_output([str(python), '-B', '-c',
        'import json,importlib.metadata as m;print(json.dumps({d.name.lower():d.version for d in m.distributions()}))']))
    for line in (ROOT/requirements).read_text().splitlines():
        name, version = line.split('==')
        if versions.get(name.lower()) != version:
            raise ValueError(f'different dependency: {name}')
    return versions


def source_id(expected: str | None) -> dict:
    return dict(baseline_id=require(expected)['id'], harness_id=harness('n1')['id'],
                protocol_files=group([STUDY/'n1/candidates.json'])['files'])


def describe(table: Table) -> dict:
    return dict(rows=len(table.cols[0]), channels=len(table.cols)-1, sha256=table.fingerprint(),
                first_time=int(table.cols[0][0]), last_time=int(table.cols[0][-1]),
                time_sha256=sha(table.cols[0].tobytes()),
                nan_by_channel=[int(np.isnan(c).sum()) for c in table.cols[1:]],
                negative_zero=sum(int(np.sum(c.view('u8') == 2**63)) for c in table.cols[1:]))


def prepare(folder: Path, case: str, cache: Path) -> dict:
    notes = {}
    table = load(folder, case, notes)
    ntrain = train_count(case)
    training, test = table.subset(slice(ntrain)), table.subset(slice(ntrain, None))
    rules = rules_for(training)
    reduced = project(test, rules)
    np.savez(cache/f'{case}.npz', names=table.names, time=table.cols[0], values=np.stack(table.cols[1:]))
    return dict(notes=notes, names=table.names, input_sha256=table.fingerprint(), train=describe(training),
                test=describe(test), reduced=describe(reduced), rules=rules,
                modes=['original','reduced','restored'] if rules else ['reduced'])


def worker(task: dict, case: dict, cache: Path, vp: Path) -> dict:
    python = vp if task['codec'] == 'virtual' else sys.executable
    command = [str(python), '-B', '-m', 'experiments.n1.experiment', str(cache/(task['case']+'.npz')),
               case['input_sha256'], str(case['train']['rows']), task['mode'], task['codec'], str(task['block'])]
    try:
        result = subprocess.run(command, cwd=ROOT, env={**os.environ, **ENV}, capture_output=True, text=True,
                                timeout=240, errors='replace')
        if result.returncode:
            return dict(**task, exact=False, failed_at='process', error=f'{result.returncode}: {result.stderr[-450:]}')
        record = json.loads(result.stdout)
        return task | record
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        return dict(**task, exact=False, failed_at='worker', error=str(exc)[:400])


def run(folder: Path, out: Path, vp: Path, workers: int, expected: str | None):
    if not 1 <= workers <= 8:
        raise ValueError('1-8 workers')
    sources = source_id(expected)
    validate_inputs(folder)
    out.mkdir(exist_ok=False)
    info = dict(sources=sources, machine=platform.machine(), system=platform.platform(), cpu=platform.processor(),
                python=sys.version, env=ENV, core=libraries(Path(sys.executable), 'requirements-bench.txt'),
                virtual=libraries(vp, 'requirements-virtual.txt'), slots=workers, repeat=REPEATS,
                started_utc=datetime.now(timezone.utc).isoformat(), cases={})
    if Path('/proc/cpuinfo').exists():
        info['cpu'] = next((x.split(':')[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines()
                            if x.startswith('model name')), info['cpu'])
    with tempfile.TemporaryDirectory() as tmp:
        cache = Path(tmp)
        for name in KEYS+CONTROLS:
            try:
                info['cases'][name] = prepare(folder, name, cache)
            except (ValueError, KeyError, IndexError, OverflowError) as exc:
                info['cases'][name] = dict(error=str(exc))
            print('prepared', name, info['cases'][name].get('error','OK'), flush=True)
        tasks = list(jobs(info['cases']))
        info['job_count'] = len(tasks)
        info['run_id'] = sha(pack(info))
        (out/'lock.json').write_bytes(pack(info)+b'\n')  # freeze before the first compression
        print('locked', info['run_id'], len(tasks), flush=True)
        def execute(task):
            return worker(task, info['cases'][task['case']], cache, vp)
        with (out/'raw.jsonl').open('xb') as f, ThreadPoolExecutor(max_workers=workers) as pool:
            for i, record in enumerate(pool.map(execute, tasks), 1):
                f.write(pack(record)+b'\n')
                f.flush()
                if not record['exact']:
                    print('FAIL', i, record['case'], record['codec'], record.get('error','')[:120], flush=True)
                if i % 25 == 0:
                    print(i, '/', len(tasks), flush=True)
    if source_id(expected) != sources:
        raise RuntimeError('source changed during run')
    print('complete', len(tasks), digest(out/'raw.jsonl'), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--vp', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=5)
    parser.add_argument('--baseline', default=CURRENT, help='expected codec ID or prefix')
    args = parser.parse_args()
    run(args.inputs.resolve(), args.output.resolve(), args.vp.absolute(), args.workers, args.baseline)
