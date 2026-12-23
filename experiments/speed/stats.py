"""Summarize runs and paired differences."""
import json
import statistics
import sys
from pathlib import Path

from experiments.speed.check_backends import proc, strict

PAIRS = (('B', 'A'), ('B', 'D'), ('A', 'D'))


def metrics(rundir: Path, tag: str) -> dict:
    s = strict((rundir / f'{tag}.json').read_text())
    ph = s['phases']
    cpu = lambda k: ph[k]['user_s'] + ph[k]['sys_s']
    rd = strict((rundir / f'{tag}.read.json').read_text())
    m = dict(bytes=s['bytes'], encode_cpu_s=s['encode_user_s'] + s['encode_sys_s'], encode_wall_s=s['encode_wall_s'],
             prep_cpu_s=cpu('prep_mapping_a0'), probes_cpu_s=cpu('probes_b_refine'), packing_cpu_s=cpu('block_packing'),
             packing_wall_s=ph['block_packing']['wall_s'], choose_scale_cpu_s=s['ladder']['choose_scale_cpu_ns'] / 1e9,
             encode_rss_kib_inproc=s['peak_rss_kib_after_encode'],
             read_cpu_s=rd['decode_user_s'] + rd['decode_sys_s'], read_wall_s=rd['decode_wall_s'], read_rss_kib_inproc=rd['peak_rss_kib'])
    m.update({f'proc_{k}': v for k, v in proc(rundir / f'{tag}.time').items()})
    m.update({f'read_proc_{k}': v for k, v in proc(rundir / f'{tag}.read.time').items()})
    m['sha256'] = (rundir / f'{tag}.sha').read_text().split()[0]
    m['read_checksum'] = rd['checksum']
    return {k: round(v, 5) if isinstance(v, float) else v for k, v in m.items()}


def stat(v: list) -> dict:
    return dict(median=round(statistics.median(v), 5), min=round(min(v), 5), max=round(max(v), 5))


def summary(rundir: Path, order: str, out: Path) -> None:
    tags = order.split()
    runs = {t: dict(run=t, mode=t[-1], **metrics(rundir, t)) for t in tags}
    rounds = sorted({t.split('_')[0] for t in tags if t.startswith('r')}, key=lambda r: int(r[1:]))
    keys = [k for k, v in runs[tags[0]].items() if isinstance(v, (int, float)) and k not in ('read_checksum',)]
    by_round = []
    for r in rounds:
        seq = [t[-1] for t in tags if t.startswith(r + '_')]
        row = dict(round=r, order=''.join(seq))
        for x, y in PAIRS:
            a, b = runs[f'{r}_{x}'], runs[f'{r}_{y}']
            row[f'{x}-{y}'] = {k: round(a[k] - b[k], 5) for k in keys}
            row[f'{x}/{y}'] = {k: round(a[k] / b[k], 5) for k in keys if b[k]}
        by_round.append(row)
    measured = [v for t, v in runs.items() if t.startswith('r')]
    per_mode = {m: {k: stat([x[k] for x in measured if x['mode'] == m]) for k in keys} for m in 'DAB'}
    for m in 'DAB':
        for k in keys:
            p = per_mode[m][k]
            p['spread_rel'] = round((p['max'] - p['min']) / p['median'], 5) if p['median'] else None
    paired = {}
    for x, y in PAIRS:
        for kind in ('-', '/'):
            name = f'{x}{kind}{y}'
            paired[name] = {}
            for k in keys:
                v = [row[name][k] for row in by_round if k in row[name]]
                if v:
                    paired[name][k] = dict(**stat(v), below=sum(1 for z in v if (z < 0 if kind == '-' else z < 1)), n=len(v))
    position = {m: {} for m in 'DAB'}
    for row in by_round:
        for i, m in enumerate(row['order']):
            position[m].setdefault(str(i + 1), []).append(runs[f'{row["round"]}_{m}']['encode_cpu_s'])
    D, A, B = (per_mode[m]['bytes']['median'] for m in 'DAB')
    cpu = {m: per_mode[m]['encode_cpu_s']['median'] for m in 'DAB'}
    extra_cpu = [row['A-D']['encode_cpu_s'] for row in by_round]
    removed = [-row['B-A']['encode_cpu_s'] / e for row, e in zip(by_round, extra_cpu)] if all(e > 0 for e in extra_cpu) else []
    res = dict(order=tags, rounds=by_round, runs=list(runs.values()), per_mode=per_mode, paired=paired,
               encode_cpu_by_position=position, sha_by_mode={m: sorted({x['sha256'] for x in runs.values() if x['mode'] == m}) for m in 'DAB'},
               bytes=dict(D=D, A=A, B=B, kept_share=round((D - B) / (D - A), 6) if D > A else None),
               share_of_A_extra_cpu_removed_by_B=stat(removed) if removed else None,
               medians_encode_cpu_s=cpu)
    out.write_text(json.dumps(res, indent=1))
    show = {n: paired[n]['encode_cpu_s'] for n in ('B-A', 'B-D', 'A-D')}
    print(json.dumps(dict(encode_cpu=show, read_cpu={n: paired[n]['read_cpu_s'] for n in ('B-A', 'B-D')},
                          bytes=res['bytes'], sha=res['sha_by_mode'])))


if __name__ == '__main__':
    summary(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
