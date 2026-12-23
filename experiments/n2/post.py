"""Independent analysis of N2 results against the study protocol."""
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

from experiments.n2.report import (MAX_REGRESSION_VS_RIVAL, MAX_REGRESSION_VS_TCZ2, MIN_MEDIAN_VS_TCZ2_4096,
                                 PREVIEWED, framing)

CONTROLS = ('white', 'walk')
FOCUS = ('kelmarsh', 'gpuz', 'elec321', 'bitbrains')


def pct(x: float) -> str:
    return f'{x:+.2f}'


def load(folder: Path):
    lock = json.loads((folder/'lock.json').read_text())
    runs = defaultdict(list)
    for line in (folder/'raw.jsonl').read_text().splitlines():
        r = json.loads(line)
        runs[(r['case'], r['codec'], r['block'])].append(r)
    return lock, runs


def audit(lock, runs) -> tuple[list[str], dict]:
    cases = [c for c, d in lock['cases'].items() if 'error' not in d]
    codecs = [*lock['tcz'], *lock['rivals']]
    planned = {(c, m, b) for c in cases for m in codecs for b in lock['blocks']}
    if lock.get('virtual_codec'):
        planned |= {(c, 'virtual', 0) for c in cases}
    reps = set(range(1, lock['repeat'] + 1))
    total = sum(map(len, runs.values()))
    lines = [f"run_id `{lock['run_id']}`, series `{lock.get('series')}`: records {total}, "
             f"planned {lock.get('planned')}; configurations planned {len(planned)} recorded {len(runs)}."]
    issues = Counter()
    for k in sorted(planned | set(runs), key=str):
        rs = runs.get(k, [])
        got = Counter(r['repeat'] for r in rs)
        if k not in planned:
            issues['unplanned'] += 1
        if set(got) != reps:
            issues['missing repeats'] += 1
        if any(v > 1 for v in got.values()):
            issues['duplicates'] += 1
    lines.append('Completeness: ' + (', '.join(f'{k} {v}' for k, v in issues.items()) or
                                         'every configuration is present with exactly repeats 1-3, no duplicates or extras') + '.')
    outcome = Counter((k[1], 'exact' if r.get('exact') else f"error: {r.get('failed_at')}") for k, rs in runs.items() for r in rs)
    lines.append('Outcomes by method: ' + '; '.join(f'{m} {o} {n}' for (m, o), n in sorted(outcome.items())) + '.')
    sizes, varied = {}, []
    for k, rs in runs.items():
        if not all(r.get('exact') for r in rs):
            continue
        extra = framing(lock['cases'][k[0]], k[2]) if k[1] in lock['tcz'] else 0
        observed = sorted({r['bytes'] + extra for r in rs})
        sizes[k] = observed
        if len({r['archive_sha256'] for r in rs}) > 1 and k[1] != 'virtual':
            varied.append(f"{'/'.join(map(str, k))}: " + ', '.join(f"repeat {r['repeat']} {r['bytes']:,} B"
                                                                     .replace(',', ' ') for r in sorted(rs, key=lambda r: r['repeat'])))
    lines.append('Deterministic methods with different archives between repeats: ' + ('; '.join(varied) or 'none') + '.')
    return lines, sizes


def compare(sizes, rivals, sets, block, a, b, pick=max):
    out = {}
    for c in sets:
        if (c, a, block) not in sizes:
            return None
        mine = pick(sizes[(c, a, block)])
        if b == 'rivals':
            ref = [min(sizes[(c, m, block)]) for m in rivals if (c, m, block) in sizes]
            other = min(ref) if ref else None
        else:
            other = pick(sizes[(c, b, block)]) if (c, b, block) in sizes else None
        if other is None:
            return None
        out[c] = (100 * (1 - mine / other), mine, other)
    return out


def row(label, res) -> str:
    if not res:
        return f'| {label} | no data | | | |'
    adv = [v[0] for v in res.values()]
    total = 100 * (1 - sum(v[1] for v in res.values()) / sum(v[2] for v in res.values()))
    worst = min(res, key=lambda c: res[c][0])
    return (f'| {label} | {pct(st.median(adv))} | {pct(total)} | {sum(x > 0 for x in adv)} / {sum(x < 0 for x in adv)} '
            f'| {pct(res[worst][0])} ({worst}) |')


def main(folder: Path, supplement: Path | None) -> str:
    lock, runs = load(folder)
    lines, sizes = audit(lock, runs)
    rivals = lock['rivals']
    cases = [c for c in lock['cases'] if 'error' not in lock['cases'][c]]
    real = [c for c in cases if c not in CONTROLS]
    groups = [('Main sample (8 sets)', [c for c in real if c not in PREVIEWED]),
              ('All 9 real sets', real), ('Synthetic controls', [c for c in cases if c in CONTROLS])]
    extra_codecs = []
    if supplement:
        slock, sruns = load(supplement)
        slines, ssizes = audit(slock, sruns)
        lines += ['', 'Supplementary series:'] + slines
        sizes.update(ssizes)
        extra_codecs = list(slock['tcz'])
    out = ['# N2: independent post-analysis', '', *lines, '',
           'If the size varied between repeats, the comparison takes the largest one seen (the worst for TCZ); '
           'the "smaller size" row shows the sensitivity.', '']
    pairs = [('tczp', 'rivals'), ('tcz2', 'rivals'), ('tcz2_gate', 'rivals'), ('tczp', 'tcz2')]
    pairs += [(x, ref) for x in extra_codecs for ref in ('rivals', 'tczp', 'tcz2')]
    for title, sets in groups:
        out += [f'## {title}', '', '| Block, comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) |',
                '|---|---:|---:|---:|---|']
        for b in (256, 4096, 64, 1024):
            for a, ref in pairs:
                name = f"{b}: {a} against {'best competitor' if ref == 'rivals' else ref}"
                res = compare(sizes, rivals, sets, b, a, ref)
                out.append(row(name, res))
                if any(len(sizes.get((c, a, b), [])) > 1 for c in sets):
                    out.append(row(name + ' (smaller size)', compare(sizes, rivals, sets, b, a, ref, min)))
        out.append('')
    fresh = groups[0][1]
    tcz_ok = all(r.get('exact') for k, rs in runs.items() if k[1] in lock['tcz'] for r in rs)
    c256, c4096 = compare(sizes, rivals, fresh, 256, 'tczp', 'rivals'), compare(sizes, rivals, fresh, 4096, 'tczp', 'rivals')
    p4096 = compare(sizes, rivals, fresh, 4096, 'tczp', 'tcz2')
    reg_a = [(b, c, v[0]) for b in lock['blocks'] for c, v in (compare(sizes, rivals, fresh, b, 'tczp', 'tcz2') or {}).items()
             if v[0] < -MAX_REGRESSION_VS_TCZ2]
    reg_b = [(b, c, v[0]) for b in (256, 4096) for c, v in (compare(sizes, rivals, fresh, b, 'tczp', 'rivals') or {}).items()
             if v[0] < -MAX_REGRESSION_VS_RIVAL]
    yes = lambda ok: 'met' if ok else 'NOT met'
    med = lambda r: st.median(v[0] for v in r.values())
    out += ['## TCZP acceptance criteria on size', '',
            f'1. No exactness errors in the TCZ variants: {yes(tcz_ok)}. (The frozen report also counts errors of the competitor Virtual '
            'and therefore says no; the criterion is about TCZ.)',
            f'2. Median against the best competitor at 256 rows > 0: {yes(med(c256) > 0)} ({pct(med(c256))}%).',
            f'3. At 4096 rows: against the competitor {pct(med(c4096))}% > 0, against TCZ2 {pct(med(p4096))}% >= '
            f'{pct(MIN_MEDIAN_VS_TCZ2_4096)}%: {yes(med(c4096) > 0 and med(p4096) >= MIN_MEDIAN_VS_TCZ2_4096)}.',
            f'4a. TCZP is not larger than TCZ2 by more than {MAX_REGRESSION_VS_TCZ2:.0f}% (any block): {yes(not reg_a)}'
            + (': ' + ', '.join(f'{c}@{b} {pct(v)}%' for b, c, v in reg_a) if reg_a else '') + '.',
            f'4b. TCZP is not larger than the best competitor by more than {MAX_REGRESSION_VS_RIVAL:.0f}% (256 and 4096): {yes(not reg_b)}'
            + (': ' + ', '.join(f'{c}@{b} {pct(v)}%' for b, c, v in reg_b) if reg_b else '') + '.', '']
    out += ['## Four sets in detail', '',
            '| Set | Block | Best competitor | Bytes | TCZ2, % | TCZP, % | TCZP against TCZ2, % | Blocks with a pool |',
            '|---|---:|---|---:|---:|---:|---:|---:|']
    for c in FOCUS:
        for b in (64, 256, 1024, 4096):
            rv = {m: min(sizes[(c, m, b)]) for m in rivals if (c, m, b) in sizes}
            best = min(rv, key=rv.get)
            t2, tp = sizes.get((c, 'tcz2', b)), sizes.get((c, 'tczp', b))
            info = [r.get('encode_info') or {} for r in runs.get((c, 'tczp', b), [])][:1]
            share = f"{info[0]['pooled_blocks']}/{info[0]['blocks']}" if info and 'blocks' in info[0] else '—'
            span = lambda vals: '…'.join(dict.fromkeys(pct(v) for v in sorted(vals)))
            f = lambda s: span(100 * (1 - x / rv[best]) for x in s) if s else 'none'
            g = span(100 * (1 - x / y) for x in tp for y in t2) if tp and t2 else 'none'
            out.append(f'| {c} | {b} | {best} | {rv[best]:,} | '.replace(',', ' ') + f'{f(t2)} | {f(tp)} | {g} | {share} |')
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    text = main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
    print(text)
