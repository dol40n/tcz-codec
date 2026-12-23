"""Exact-ladder scale search: validation and paired statistics."""
import json
import statistics
import sys
from pathlib import Path

EXPECT = dict(hits=188, misses=146, checks_hit=772376, checks_miss_max=599826, scores_stock=61716, scores_ladder=27350)
D_P1_CPU = 5.2708


def fail(msg: str) -> None:
    print(json.dumps(dict(ok=False, why=msg)))
    sys.exit(2)


def decisions(run: Path, p1: Path) -> None:
    a, b = json.loads(run.read_text()), json.loads(p1.read_text())
    if a['decisions'] != b['decisions']:
        fail('decisions differ from P1 MIX32')
    ca, cb = a['summary']['counters'], b['summary']['counters']
    if ca != cb:
        fail(f'P1 counters differ: {[k for k in cb if ca.get(k) != cb[k]]}')
    lad = a['summary']['ladder']
    if lad['exact_ladder']:
        ok = (lad['ladder_hits'], lad['ladder_misses'], lad['ladder_checks_hit'], lad['scores']) == \
             (EXPECT['hits'], EXPECT['misses'], EXPECT['checks_hit'], EXPECT['scores_ladder']) and lad['ladder_checks_miss'] <= EXPECT['checks_miss_max']
    else:
        ok = lad['ladder_calls'] == 0 and lad['scores'] == EXPECT['scores_stock']
    if not ok:
        fail(f'ladder counters {lad}')
    print(json.dumps(dict(ok=True, ladder=lad['exact_ladder'], pairs=a['summary']['pairs'])))


def scalemap(sc: Path, p2: Path) -> None:
    s, d = json.loads(sc.read_text()), json.loads(p2.read_text())
    want = {r[0]: r[8] if r[8] is not None else [-1, 0] for r in d['choose_scale']}
    got = {r[0]: [r[1], r[2]] for r in s['rows']}
    if want != got:
        fail(f'(e, d) differ from P2 on columns {sorted(c for c in set(want) | set(got) if want.get(c) != got.get(c))[:20]}')
    ok = (s['hits'], s['misses'], s['checks_hit'], s['scores_stock'], s['scores_ladder']) == \
         (EXPECT['hits'], EXPECT['misses'], EXPECT['checks_hit'], EXPECT['scores_stock'], EXPECT['scores_ladder'])
    if not ok or s['checks_miss'] > EXPECT['checks_miss_max'] or s['failures'] or s['choose_scale_calls'] != 334:
        fail(f'scalecheck counts {[s[k] for k in ("hits", "misses", "checks_hit", "checks_miss", "scores_stock", "scores_ladder")]} failures {s["failures"][:5]}')
    print(json.dumps(dict(ok=True, columns=len(got), hits=s['hits'], misses=s['misses'], checks=s['checks_hit'] + s['checks_miss'])))


def proc(path: Path) -> dict:
    t = {}
    for line in path.read_text().splitlines():
        k, _, v = line.strip().partition(': ')
        t[k] = v
    w = t['Elapsed (wall clock) time (h:mm:ss or m:ss)'].split(':')
    return dict(proc_cpu_s=float(t['User time (seconds)']) + float(t['System time (seconds)']),
                proc_wall_s=float(w[-1]) + 60 * float(w[-2]), peak_rss_kib=int(t['Maximum resident set size (kbytes)']))


def metrics(rundir: Path, tag: str) -> dict:
    s = json.loads((rundir / f'{tag}.json').read_text())
    prep = s['phases']['prep_mapping_a0']
    m = dict(encode_cpu_s=s['encode_user_s'] + s['encode_sys_s'], encode_wall_s=s['encode_wall_s'],
             prep_cpu_s=prep['user_s'] + prep['sys_s'], prep_wall_s=prep['wall_s'],
             choose_scale_cpu_s=s['ladder']['choose_scale_cpu_ns'] / 1e9, choose_scale_wall_s=s['ladder']['choose_scale_wall_ns'] / 1e9,
             packing_cpu_s=s['phases']['block_packing']['user_s'] + s['phases']['block_packing']['sys_s'],
             ladder_checks=s['ladder']['ladder_checks_hit'] + s['ladder']['ladder_checks_miss'], scores=s['ladder']['scores'])
    m.update(proc(rundir / f'{tag}.time'))
    m['sha256'] = (rundir / f'{tag}.sha').read_text().split()[0]
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in m.items()}


def budget(used: str, wa: Path, wb: Path, limit: str) -> None:
    need = 6 * (proc(wa)['proc_cpu_s'] + proc(wb)['proc_cpu_s']) * 1.08 + 8
    print(json.dumps(dict(used_s=float(used), six_pairs_estimate_s=round(need, 1), limit_s=float(limit))))
    sys.exit(0 if float(used) + need <= float(limit) else 2)


def summary(rundir: Path, order: str, out: Path) -> None:
    runs = order.split()
    rows = [dict(run=r, mode=r[-1], **metrics(rundir, r)) for r in runs]
    pairs = []
    for i in range(1, 7):
        a = next(x for x in rows if x['run'] == f'p{i}_A')
        b = next(x for x in rows if x['run'] == f'p{i}_B')
        pairs.append(dict(pair=i, order='AB' if runs.index(f'p{i}_A') < runs.index(f'p{i}_B') else 'BA',
                          diff={k: round(a[k] - b[k], 4) for k in a if isinstance(a[k], (int, float)) and k not in ('ladder_checks', 'scores')}))
    keys = list(pairs[0]['diff'])
    stat = lambda v: dict(median=round(statistics.median(v), 4), min=round(min(v), 4), max=round(max(v), 4))
    measured = [x for x in rows if x['run'].startswith('p')]
    res = dict(order=runs, runs=rows, pairs=pairs,
               A={k: stat([x[k] for x in measured if x['mode'] == 'A']) for k in keys},
               B={k: stat([x[k] for x in measured if x['mode'] == 'B']) for k in keys},
               diff_A_minus_B={k: dict(**stat([p['diff'][k] for p in pairs]), positive=sum(p['diff'][k] > 0 for p in pairs)) for k in keys},
               sha_all=sorted({x['sha256'] for x in rows}))
    a_med = res['A']['encode_cpu_s']['median']
    res['reference_D_P1_cpu_s'] = D_P1_CPU
    res['extra_cost_mix32_over_D_P1_cpu_s'] = round(a_med - D_P1_CPU, 4)
    res['share_of_extra_cost_removed'] = round(res['diff_A_minus_B']['encode_cpu_s']['median'] / (a_med - D_P1_CPU), 4)
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(dict(diff=res['diff_A_minus_B']['encode_cpu_s'], share=res['share_of_extra_cost_removed'], sha=res['sha_all'])))


if __name__ == '__main__':
    cmd, a = sys.argv[1], sys.argv[2:]
    {'decisions': lambda: decisions(Path(a[0]), Path(a[1])), 'scalemap': lambda: scalemap(Path(a[0]), Path(a[1])),
     'budget': lambda: budget(a[0], Path(a[1]), Path(a[2]), a[3]), 'summary': lambda: summary(Path(a[0]), a[1], Path(a[2]))}[cmd]()
