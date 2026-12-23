"""Re-encode the N1 or N2 inputs with this tree and compare the TCZ2 sizes with the recorded ones, byte for byte.

    python -m experiments.ablation.check_sizes INPUTS [--study n1|n2] [--only ett uci360] [--workers 4]

INPUTS holds the files of docs/results/<study>/candidates.json as <ID>.dat; missing files are skipped, present ones are
checked by SHA-256. Mode `full`, Zstd-19, blocks 256 and 4096. Every file is decoded and compared bit for bit.
"""
import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from src import tcz, tcz_validate
from experiments.data import ROOT, check, digest
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n1 import inputs as n1
from experiments.n2 import inputs as n2

BLOCKS = (256, 4096)
STUDIES = {'n1': n1, 'n2': n2}


def recorded_sizes(study: str) -> dict:
    """(set, block) -> bytes written by codec fb32cc50c311."""
    if study == 'n1':
        with (ROOT/'docs/results/ablation/fb32-default/summary.csv').open() as f:
            return {(r['case'], int(r['block'])): int(r['bytes']) for r in csv.DictReader(f)
                    if r['mode'] == 'full' and r['level'] == '19'}
    rows = map(json.loads, (ROOT/'docs/results/n2/main/raw.jsonl').read_text().splitlines())
    return {(r['case'], r['block']): r['bytes'] for r in rows if r['codec'] == 'tcz2'}


def measure(study: str, folder: Path, case: str) -> dict:
    table = STUDIES[study].load(folder, case, {})
    n = STUDIES[study].train_count(case)
    training = table.subset(slice(n))
    rules = rules_for(training)
    train, test = project(training, rules).cols, project(table.subset(slice(n, None)), rules).cols
    plan, grids = tcz_validate.learn(train, None, True)
    grids = grids + [(0, 1)] * (tcz.internal(test)[1].shape[1] - len(test))
    sizes = {}
    for block in BLOCKS:
        blob = tcz.encode(test, plan=plan, grids=grids, block_rows=block, level=19)
        check(test, tcz.decode(blob))
        sizes[block] = len(blob)
    return sizes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('--only', nargs='*')
    parser.add_argument('--study', choices=STUDIES, default='n1')
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    pinned = json.loads((ROOT/'docs/results'/args.study/'candidates.json').read_text())
    recorded, controls = recorded_sizes(args.study), STUDIES[args.study].CONTROLS
    cases = []
    for case in args.only or (*STUDIES[args.study].KEYS, *controls):
        path = args.inputs/f'{case}.dat'
        if case not in controls:
            if not path.exists():
                print(f'{case}: skipped, no {path.name}')
                continue
            if digest(path) != pinned[case]['sha256']:
                raise SystemExit(f'{case}: SHA-256 differs from candidates.json')
        cases.append(case)
    different = 0
    with ProcessPoolExecutor(args.workers) as pool:
        for case, sizes in zip(cases, pool.map(measure, [args.study]*len(cases), [args.inputs]*len(cases), cases)):
            for block, size in sizes.items():
                before = recorded[case, block]
                different += size != before
                print(f'{case:8} {block:5} {size:9} recorded {before:9} {"same" if size == before else f"{size-before:+d} B"}',
                      flush=True)
    print(f'{2*len(cases)} files, every one restored bit for bit; {different} sizes differ')
    return int(different > 0)


if __name__ == '__main__':
    raise SystemExit(main())
