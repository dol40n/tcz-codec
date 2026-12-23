"""Size comparisons and paired statistics."""
import json
import statistics as st
import sys
from pathlib import Path

RIVALS = {
    'elec321': dict(D_P4=43570281, B_P4=42856317, pco_hist=43657723, pco_grid_hist=55063638, tczp_hist=49686662, zstd_hist=58388997),
    'kelmarsh': dict(D_P4=59200858, B_P4=59207908, pco_hist=59265699, pco_grid_hist=57613842, tczp_hist=52351046, zstd_hist=58603821),
}
TARGET = {'elec321': 'B_P4', 'kelmarsh': 'pco_grid_hist'}


def proc(path):
    t = {}
    for line in Path(path).read_text().splitlines():
        k, _, v = line.strip().rpartition(':')
        t[k.strip()] = v.strip()
    return dict(user_sys_s=float(t['User time (seconds)']) + float(t['System time (seconds)']),
                peak_rss_kib=int(t['Maximum resident set size (kbytes)']))


def run(d, w, tag):
    out = {}
    for op in ('w', 'r'):
        j = json.loads((d / 'runs' / f'{w}.{tag}.{op}.json').read_text())
        p = proc(d / 'runs' / f'{w}.{tag}.{op}.time')
        for k, v in j.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[f'{op}_{k}'] = v
        out[f'{op}_proc_s'] = p['user_sys_s']
        out[f'{op}_peak_rss_kib'] = p['peak_rss_kib']
    out['sha'] = (d / 'runs' / f'{w}.{tag}.sha').read_text().strip()
    return out


def summ(xs):
    return dict(median=round(st.median(xs), 5), min=round(min(xs), 5), max=round(max(xs), 5))


def main(d, outp):
    d = Path(d)
    res = {}
    for w in ('elec321', 'kelmarsh'):
        warm = {m: run(d, w, f'warm_{m}') for m in ('direct', 'rule', 'rule_nof', 'hindsight')}
        sizes = {m: warm[m]['w_bytes'] for m in warm}
        pq = json.loads((d / 'out' / f'parquet_{w}.json').read_text()) if (d / 'out' / f'parquet_{w}.json').exists() else None
        controls = dict(RIVALS[w], D_LV01=sizes['direct'])
        if pq:
            controls.update({f'parquet_{k}': v['bytes'] for k, v in pq['variants'].items()})
        vs = {m: {k: round(100 * (v - s) / v, 3) for k, v in controls.items()} for m, s in sizes.items()}
        rounds, metrics = [], {}
        for i in range(1, 7):
            a, b = run(d, w, f'r{i}_direct'), run(d, w, f'r{i}_rule')
            rounds.append(dict(round=i, order='DL' if i % 2 else 'LD', direct=a, rule=b))
            for k in a:
                if k != 'sha' and isinstance(a[k], (int, float)):
                    metrics.setdefault(k, []).append((a[k], b[k]))
        paired = {}
        for k, pairs in metrics.items():
            diff = [y - x for x, y in pairs]
            ratio = [y / x for x, y in pairs if x]
            paired[k] = dict(direct=summ([x for x, _ in pairs]), rule=summ([y for _, y in pairs]), rule_minus_direct=summ(diff),
                             rule_over_direct=summ(ratio) if ratio else None, rounds_rule_lower=sum(t < 0 for t in diff))
        target = controls[TARGET[w]]
        res[w] = dict(sizes=sizes, columns={m: [warm[m]['w_columns_direct'], warm[m]['w_columns_formula'], warm[m]['w_columns_dict']] for m in warm},
                      header={m: warm[m]['w_header'] for m in warm}, controls=controls, saving_pct=vs,
                      target=dict(rival=TARGET[w], bytes=target, minus15=round(0.85 * target), rule_bytes=sizes['rule'],
                                  rule_saving_pct=vs['rule'][TARGET[w]], pass15=sizes['rule'] <= 0.85 * target),
                      direct_check=json.loads((d / 'out' / f'{w}.direct_check.json').read_text()),
                      warm={m: {k: v for k, v in warm[m].items()} for m in warm}, paired=paired,
                      sha_by_mode={m: warm[m]['sha'] for m in warm}, parquet=pq)
    Path(outp).write_text(json.dumps(res, indent=1))
    for w, r in res.items():
        print(w, r['sizes'], r['target'])


if __name__ == '__main__':
    main(*sys.argv[1:3])
