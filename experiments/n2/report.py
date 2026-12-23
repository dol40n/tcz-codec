"""N2 report from lock.json + raw.jsonl (docs/results/n2/PROTOCOL.md).

Completeness first: every configuration planned in lock.json must have exactly the planned repeats, no
duplicates, every repeat exact, and the same size and archive SHA-256 in every repeat. Anything else makes
the report PRELIMINARY and is listed by kind (exactness error, run error, missing), never dropped silently.
A configuration enters a comparison only if it is complete.

TCZ files are charged the N1 archive framing that every rival carries (names, row count, rules), computed
from the lock, not borrowed from a rival record. Main summary: the eight sets never measured before the
freeze; also all nine real sets; synthetic controls apart."""
import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from experiments.data import pack
from experiments.n2.inputs import CONTROLS

PREVIEWED = {'elder799'}
NONDETERMINISTIC = {'virtual'}
MB = 1e6
MAX_REGRESSION_VS_TCZ2 = 1.0
MAX_REGRESSION_VS_RIVAL = 10.0
MIN_MEDIAN_VS_TCZ2_4096 = -0.25
COST = dict(encode_median=1.5, encode_worst=3.0, decode_median=1.25, decode_worst=1.5, rss_worst=1.5)


def framing(case: dict, block: int) -> int:
    names = [n for n in case['names'] if n not in case['rules']]
    header = dict(method='tcz', mode='reduced', block=block, names=names, rules={}, rows=case['test']['rows'])
    return len(pack(header)) + 8


def load(folder: Path) -> tuple[dict, dict, dict]:
    lock = json.loads((folder/'lock.json').read_text())
    planned = {}
    codecs = [*lock['tcz'], *lock['rivals']]
    for case, d in lock['cases'].items():
        if 'error' in d:
            continue
        for m in codecs:
            for b in lock['blocks']:
                planned[(case, m, b)] = d
        if lock.get('virtual_codec'):
            planned[(case, 'virtual', 0)] = d
    runs = defaultdict(list)
    for line in (folder/'raw.jsonl').read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            runs[(r['case'], r['codec'], r['block'])].append(r)
    return lock, planned, runs


def check(lock: dict, planned: dict, runs: dict) -> tuple[dict, dict]:
    repeats = set(range(1, lock['repeat'] + 1))
    problems = defaultdict(list)
    cells = {}
    for case, d in lock['cases'].items():
        if 'error' in d:
            problems['input not prepared'].append(f"{case}: {d['error'][:100]}")
    for k in sorted(set(runs) - set(planned), key=str):
        problems['unplanned record'].append(str(k))
    for k in sorted(planned, key=str):
        rs = runs.get(k, [])
        counts = Counter(r['repeat'] for r in rs)
        name = '/'.join(map(str, k))
        if dups := [rep for rep, n in counts.items() if n > 1]:
            problems['duplicate record'].append(f'{name} repeats {sorted(dups)}')
        if missing := repeats - set(counts):
            problems['missing'].append(f'{name} repeats {sorted(missing)}')
        bad = False
        for r in rs:
            if not r.get('exact'):
                kind = 'exactness error' if r.get('failed_at') == 'verify' else 'run error'
                problems[kind].append(f"{name} r{r['repeat']} at {r.get('failed_at')}: {r.get('error', '')[:120]}")
                bad = True
        if bad or missing or dups or not rs:
            continue
        varies = len({r['bytes'] for r in rs}) > 1 or len({r['archive_sha256'] for r in rs}) > 1
        if varies and k[1] not in NONDETERMINISTIC:
            problems['size or SHA-256 differs between repeats'].append(name)
            continue
        if any(r.get('bytes') is None for r in rs):
            problems['size accounting missing'].append(name)
            continue
        r0 = rs[0]
        med = lambda f: statistics.median(f(r) for r in rs)
        extra = framing(planned[k], k[2]) if k[1] in lock['tcz'] else 0
        sizes = sorted(r['bytes'] for r in rs)
        cells[k] = dict(bytes=int(statistics.median(sizes)) + extra, size_range=(sizes[0], sizes[-1]), values=r0['rows'] * r0['channels'],
                        train_cpu=med(lambda r: r['train']['cpu_s'] + r.get('pool_train', {}).get('cpu_s', 0)),
                        train_wall=med(lambda r: r['train']['wall_s'] + r.get('pool_train', {}).get('wall_s', 0)),
                        encode_cpu=med(lambda r: r['encode']['cpu_s']), encode_wall=med(lambda r: r['encode']['wall_s']),
                        read_cpu=med(lambda r: r['read']['cpu_s']), read_wall=med(lambda r: r['read']['wall_s']),
                        rss=max(r['peak_rss_bytes'] for r in rs), info=r0.get('encode_info'), framing=extra)
    for case in {k[0] for k in planned}:
        if not any(k[0] == case for k in cells):
            problems['set without any complete result'].append(case)
    for codec in {k[1] for k in planned}:
        if not any(k[1] == codec for k in cells):
            problems['method without any complete result'].append(codec)
    return cells, problems


def comparison(cells, sets, block, subject, reference, rivals=()) -> dict | None:
    pairs, excluded = [], []
    for case in sets:
        mine = cells.get((case, subject, block))
        if reference == 'rivals':
            ref = [cells[(case, m, block)]['bytes'] for m in rivals if (case, m, block) in cells]
            excluded += [f'{case}:{m}' for m in rivals if (case, m, block) not in cells]
            other = min(ref) if ref else None
        else:
            other = cells.get((case, reference, block), {}).get('bytes')
        if mine is None or other is None:
            return None
        pairs.append((case, mine['bytes'], other))
    if not pairs:
        return None
    adv = [100 * (1 - a / b) for _, a, b in pairs]
    worst = min(range(len(adv)), key=adv.__getitem__)
    return dict(median=statistics.median(adv), total=100 * (1 - sum(a for _, a, _ in pairs) / sum(b for *_, b in pairs)),
                wins=sum(x > 0 for x in adv), losses=sum(x < 0 for x in adv), n=len(adv),
                worst=adv[worst], worst_case=pairs[worst][0], excluded=excluded, per_set=dict(zip((p[0] for p in pairs), adv)))



def num(x: float, d: int = 2) -> str:
    return f'{x:+.{d}f}'


def report(folder: Path, main: Path | None = None) -> str:
    lock, planned, runs = load(folder)
    cells, problems = check(lock, planned, runs)
    own, complete = list(lock['tcz']), len(cells)
    if main is not None:
        base, base_planned, base_runs = load(main)
        base_cells, base_problems = check(base, base_planned, base_runs)
        cells = {**base_cells, **cells}
        fingerprints = lambda cases: {c: d.get('input_sha256') for c, d in cases.items()}
        if fingerprints(lock['cases']) != fingerprints(base['cases']):
            problems['inputs differ from the main series'].append(str(sorted(set(lock['cases']) ^ set(base['cases']))))
        lock = dict(lock, rivals=base['rivals'], cases=base['cases'])
        if base_problems:
            problems['main series incomplete'] = [f'{k}: {len(v)}' for k, v in base_problems.items()]
    total_runs = sum(len(v) for v in runs.values())
    expected = lock.get('planned', len(planned) * lock['repeat'])
    final = not problems and total_runs == expected
    real = [c for c in lock['cases'] if c not in CONTROLS and 'error' not in lock['cases'][c]]
    groups = [('Main sample: sets never measured before the freeze', [c for c in real if c not in PREVIEWED]),
              ('All real sets (including elder799, measured before the freeze)', real),
              ('Synthetic controls (apart)', [c for c in lock['cases'] if c in CONTROLS])]
    tcz = list(lock['tcz'])
    blocks = sorted(lock['blocks'], key=lambda b: (b not in (256, 4096), b))
    lines = [f'# N2 · {"FINAL" if final else "PRELIMINARY"} report of series `{lock.get("series", "main")}`', '',
             f'run_id `{lock["run_id"]}`. Records: {total_runs} of {expected} planned; complete configurations: '
             f'{complete} of {len(planned)}. Competitors: {", ".join(lock["rivals"]) or "—"}.', '']
    if problems:
        lines += ['## Missing data and errors', '']
        for kind, items in problems.items():
            lines.append(f'- **{kind}**: {len(items)}')
            lines += [f'  - {x}' for x in items[:12]] + ([f'  - ... and {len(items) - 12}'] if len(items) > 12 else [])
        lines.append('')
    pairs = [(t, 'rivals') for t in tcz] + ([('tczp', 'tcz2')] if {'tczp', 'tcz2'} <= set(tcz) else [])
    if main is not None:
        pairs = [(t, ref) for t in own for ref in ('rivals', 'tczp', 'tcz2')]
        tcz = own + ['tczp', 'tcz2']
    for title, sets in groups:
        if not sets:
            continue
        lines += [f'## {title}: {", ".join(sets)}', '',
                  '| Block | Comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) | '
                  'Competitors without a complete result (excluded) |',
                  '|---:|---|---:|---:|---:|---|---|']
        for b in blocks:
            for subject, ref in pairs:
                c = comparison(cells, sets, b, subject, ref, lock['rivals']) if lock['rivals'] or ref != 'rivals' else None
                label = f'{subject} against {"best competitor" if ref == "rivals" else ref}'
                if c is None:
                    lines.append(f'| {b} | {label} | incomplete data | | | | |')
                else:
                    lines.append(f"| {b} | {label} | {num(c['median'])} | {num(c['total'])} | {c['wins']} / {c['losses']} of {c['n']} | "
                                 f"{num(c['worst'])} ({c['worst_case']}) | {', '.join(c['excluded']) or '—'} |")
        lines.append('')
    lines += ['## By set', '']
    for b in blocks:
        lines += [f'### Block {b}', '', '| Set | Best competitor, B | ' + ' | '.join(f'{t}, B | {t}, %' for t in tcz) + ' |',
                  '|---|---:|' + '---:|---:|' * len(tcz)]
        for case in lock['cases']:
            rivals = {m: cells[(case, m, b)]['bytes'] for m in lock['rivals'] if (case, m, b) in cells}
            best = min(rivals, key=rivals.get) if rivals else None
            row = [case + (' *' if case in PREVIEWED else '') + (' (control)' if case in CONTROLS else ''),
                   f'{best} {rivals[best]:,}'.replace(',', ' ') if best else '—']
            for t in tcz:
                c = cells.get((case, t, b))
                row += ([f"{c['bytes']:,}".replace(',', ' '), num(100 * (1 - c['bytes'] / rivals[best])) if best else '—']
                        if c else ['none', '—'])
            lines.append('| ' + ' | '.join(row) + ' |')
        lines.append('')
    lines += ['\\* measured before the protocol was frozen; not in the main sample.', '',
              '## Cost, Python harness (median of repeats, then median of the main sample)', '',
              'MB/s is input bytes (8 per value) per second. To archive = training + encoding. Native speed is measured separately.', '',
              '| Block | Method | Training CPU, s | Training wall, s | Encoding CPU, MB/s | Encoding wall, MB/s | Decoding CPU, MB/s | '
              'Decoding wall, MB/s | To archive CPU, s | To archive wall, s | Peak RSS, MiB | Blocks with a pool |',
              '|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    fresh = groups[0][1]
    for b in blocks:
        for m in (*tcz, *lock['rivals']):
            rows = [cells[(c, m, b)] for c in fresh if (c, m, b) in cells]
            if not rows:
                continue
            md = lambda f: statistics.median(f(r) for r in rows)
            speed = lambda key: md(lambda r: 8 * r['values'] / r[key] / MB if r[key] > 0 else float('inf'))
            pooled = [r['info'] for r in rows if r.get('info') and 'pooled_blocks' in r['info']]
            share = (f"{sum(i['pooled_blocks'] for i in pooled) / sum(i['blocks'] for i in pooled):.0%}" if pooled else '—')
            lines.append(f"| {b} | {m} | {md(lambda r: r['train_cpu']):.2f} | {md(lambda r: r['train_wall']):.2f} | "
                         f"{speed('encode_cpu'):.1f} | {speed('encode_wall'):.1f} | {speed('read_cpu'):.1f} | {speed('read_wall'):.1f} | "
                         f"{md(lambda r: r['train_cpu'] + r['encode_cpu']):.2f} | {md(lambda r: r['train_wall'] + r['encode_wall']):.2f} | "
                         f"{max(r['rss'] for r in rows) / 2**20:.0f} | {share} |")
    if lock.get('virtual_codec'):
        virtual = [(c, cells.get((c, 'virtual', 0))) for c in lock['cases'] if (c, 'virtual', 0) in planned]
        lines += ['', 'Virtual (whole table, no blocks, outside the comparison): ' + ', '.join(
            (f"{c} {v['bytes']:,} B (repeats {v['size_range'][0]:,}…{v['size_range'][1]:,})".replace(',', ' ')
             if v else f'{c} incomplete data') for c, v in virtual) + '.']
    if main is None and {'tczp', 'tcz2'} <= set(tcz):
        lines += ['', '## TCZP acceptance criteria on size (thresholds in PROTOCOL.md)', '']
        exact_ok = not any(k in problems for k in ('exactness error',))
        c256 = comparison(cells, fresh, 256, 'tczp', 'rivals', lock['rivals'])
        c4096 = comparison(cells, fresh, 4096, 'tczp', 'rivals', lock['rivals'])
        p4096 = comparison(cells, fresh, 4096, 'tczp', 'tcz2')
        regress = [(b, s, v) for b in lock['blocks']
                   for s, v in ((comparison(cells, fresh, b, 'tczp', 'tcz2') or {}).get('per_set', {})).items()
                   if v < -MAX_REGRESSION_VS_TCZ2]
        versus = [(b, s, v) for b in (256, 4096) if b in lock['blocks']
                  for s, v in ((comparison(cells, fresh, b, 'tczp', 'rivals', lock['rivals']) or {}).get('per_set', {})).items()
                  if v < -MAX_REGRESSION_VS_RIVAL]
        verdict = lambda ok: 'yes' if ok else 'no'
        listed = lambda xs: f" ({', '.join(f'{s}@{b} {num(v)}%' for b, s, v in xs)})." if xs else '.'
        lines += [f'1. No exactness errors: {verdict(exact_ok)}.',
                  f"2. Median against the best competitor at 256 rows > 0: "
                  f"{verdict(c256 and c256['median'] > 0) if c256 else 'no data'} ({num(c256['median']) if c256 else '—'}%).",
                  f"3. At 4096 rows, median against the best competitor > 0 and against TCZ2 >= {num(MIN_MEDIAN_VS_TCZ2_4096)}%: "
                  + (f"{verdict(c4096['median'] > 0 and p4096['median'] >= MIN_MEDIAN_VS_TCZ2_4096)} "
                     f"({num(c4096['median'])}% and {num(p4096['median'])}%)." if c4096 and p4096 else 'no data.'),
                  f"4a. No set of the main sample where TCZP is larger than TCZ2 by more than {num(MAX_REGRESSION_VS_TCZ2, 1)[1:]}% "
                  f"(any block): {verdict(not regress)}" + listed(regress),
                  f"4b. No set of the main sample where TCZP is larger than the best exact competitor by more than "
                  f"{num(MAX_REGRESSION_VS_RIVAL, 0)[1:]}% (256 and 4096 rows): {verdict(not versus)}" + listed(versus),
                  '5. Cost: from the native measurement (`experiments.n2.native`), with its thresholds.',
                  '6. Independent block reading: a format property, tested separately.']
        if not final:
            lines.append('\nPreliminary report: the criteria are not assessed finally.')
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--main', type=Path, help='main-series folder, for a supplementary series')
    args = parser.parse_args()
    text = report(args.folder, args.main)
    (args.folder/'report.md').write_text(text)
    print(text)
