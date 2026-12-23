"""Paired comparison of BACKEND-3 with and without SCORE-BOUND."""
import json
import sys
from pathlib import Path

from experiments.speed.check_backends import strict
from experiments.speed.stats import metrics, stat


def summary(rundir: Path, order: str, prefix: str, out: Path) -> None:
    tags = [t for t in order.split()]
    runs = {}
    for t in tags:
        tag = prefix + t
        m = metrics(rundir, tag)
        m['bound'] = strict((rundir / f'{tag}.json').read_text())['bound']
        runs[t] = dict(run=tag, mode=t[-1], **m)
    keys = [k for k, v in runs[tags[0]].items() if isinstance(v, (int, float)) and k != 'read_checksum']
    pairs = []
    for i in range(1, 7):
        b, c = runs[f'p{i}_B'], runs[f'p{i}_C']
        pairs.append(dict(pair=i, order='BC' if tags.index(f'p{i}_B') < tags.index(f'p{i}_C') else 'CB',
                          diff={k: round(b[k] - c[k], 5) for k in keys}, ratio={k: round(c[k] / b[k], 5) for k in keys if b[k]}))
    measured = [v for t, v in runs.items() if t.startswith('p')]
    full_b = {v['bound']['scores_full'] for v in runs.values() if v['mode'] == 'B'}
    full_c = {(v['bound']['scores_full'], v['bound']['scores_skipped']) for v in runs.values() if v['mode'] == 'C'}
    res = dict(order=tags, runs=list(runs.values()), pairs=pairs,
               B={k: stat([x[k] for x in measured if x['mode'] == 'B']) for k in keys},
               C={k: stat([x[k] for x in measured if x['mode'] == 'C']) for k in keys},
               diff_B_minus_C={k: dict(**stat([p['diff'][k] for p in pairs]), positive=sum(p['diff'][k] > 0 for p in pairs)) for k in keys},
               ratio_C_over_B={k: stat([p['ratio'][k] for p in pairs if k in p['ratio']]) for k in keys},
               bound_counts=dict(B_full=sorted(full_b), C_full_skipped=sorted(full_c)),
               bound_consistent=len(full_b) == 1 and len(full_c) == 1 and sum(next(iter(full_c))) == next(iter(full_b)),
               sha=sorted({v['sha256'] for v in runs.values()}))
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(dict(encode_cpu=res['diff_B_minus_C']['encode_cpu_s'], choose_scale=res['diff_B_minus_C']['choose_scale_cpu_s'],
                          sha=res['sha'], bound=res['bound_counts'], consistent=res['bound_consistent'])))
    if not res['bound_consistent'] or len(res['sha']) != 1:
        sys.exit(2)


if __name__ == '__main__':
    summary(Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4]))
