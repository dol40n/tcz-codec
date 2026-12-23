"""Ablation of plan search and Zstd level on the N1 inputs: one process per cell and repetition, one writer."""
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

from experiments.data import ROOT, digest, pack, sha
from experiments.n1.inputs import CONTROLS, KEYS, validate_inputs
from experiments.n1.run import ENV, prepare
from experiments.source_id import CURRENT, harness, require
from experiments.ablation.cell import LEVELS, MODES

BLOCKS = (256, 4096)
REPEATS = 3


def source_id(expected: str | None) -> dict:
    tools = harness('ablation', 'n1')
    return dict(baseline_id=require(expected)['id'], harness_id=tools['id'], harness_files=tools['files'])


def jobs(cases: dict):
    for rep in range(1, REPEATS + 1):
        batch = [dict(case=case, mode=mode, level=level, block=block, repeat=rep)
                 for case, desc in cases.items() if 'error' not in desc
                 for mode in MODES for level in LEVELS for block in BLOCKS]
        random.Random(3000 + rep).shuffle(batch)
        yield from batch


def worker(task: dict, case: dict, cache: Path, opts: str) -> dict:
    command = [sys.executable, '-B', '-m', 'experiments.ablation.cell', str(cache/f'{task["case"]}.npz'),
               case['input_sha256'], str(case['train']['rows']), task['mode'], str(task['level']), str(task['block']),
               opts]
    try:
        result = subprocess.run(command, cwd=ROOT, env={**os.environ, **ENV}, capture_output=True, text=True,
                                timeout=1800, errors='replace')
        if result.returncode:
            return dict(**task, exact=False, failed_at='process', error=f'{result.returncode}: {result.stderr[-450:]}')
        return task | json.loads(result.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        return dict(**task, exact=False, failed_at='worker', error=str(exc)[:400])


def run(folder: Path, out: Path, workers: int, only: list[str] | None, expected: str, opts: str):
    sources = source_id(expected)
    validate_inputs(folder)
    out.mkdir(parents=True, exist_ok=False)
    info = dict(sources=sources, machine=platform.machine(), system=platform.platform(), cpu=platform.processor(),
                python=sys.version, env=ENV, slots=workers, repeat=REPEATS, modes=list(MODES), levels=LEVELS,
                blocks=BLOCKS, encode_opts=json.loads(opts), started_utc=datetime.now(timezone.utc).isoformat(), cases={})
    with tempfile.TemporaryDirectory() as tmp:
        cache = Path(tmp)
        for name in only or KEYS + CONTROLS:
            try:
                desc = prepare(folder, name, cache)
                desc.pop('modes')
                info['cases'][name] = desc
            except (ValueError, KeyError, IndexError, OverflowError) as exc:
                info['cases'][name] = dict(error=str(exc))
            print('prepared', name, info['cases'][name].get('error', 'OK'), flush=True)
        tasks = list(jobs(info['cases']))
        info['job_count'] = len(tasks)
        info['run_id'] = sha(pack(info))
        (out/'lock.json').write_bytes(pack(info) + b'\n')
        print('locked', info['run_id'], len(tasks), flush=True)
        with (out/'raw.jsonl').open('xb') as f, ThreadPoolExecutor(max_workers=workers) as pool:
            for i, record in enumerate(pool.map(lambda t: worker(t, info['cases'][t['case']], cache, opts), tasks), 1):
                f.write(pack(record) + b'\n')
                f.flush()
                if not record['exact']:
                    print('FAIL', i, record['case'], record['mode'], record.get('error', '')[:160], flush=True)
                if i % 24 == 0:
                    print(i, '/', len(tasks), flush=True)
    if source_id(expected) != sources:
        raise RuntimeError('source changed during run')
    print('complete', len(tasks), digest(out/'raw.jsonl'), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--workers', type=int, default=3)
    parser.add_argument('--only', nargs='*')
    parser.add_argument('--baseline', default=CURRENT, help='expected codec ID or prefix')
    parser.add_argument('--encode-opts', default='{}', help='JSON keyword arguments for tcz.encode')
    args = parser.parse_args()
    run(args.inputs.resolve(), args.output.resolve(), args.workers, args.only, args.baseline,
        json.dumps(json.loads(args.encode_opts), sort_keys=True))
