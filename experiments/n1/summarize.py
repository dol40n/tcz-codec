"""Audit every planned N1 cell and report medians. Never silently rank failed trials."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from experiments.data import digest, pack, sha
from experiments.n1.inputs import CONTROLS, KEYS
from experiments.n1.run import BLOCKS, REPEATS, jobs


def validate(lock: dict, records: list[dict]) -> None:
    if lock['run_id'] != sha(pack({k:v for k,v in lock.items() if k != 'run_id'})):
        raise ValueError('lock hash mismatch')
    if set(lock['cases']) != set(KEYS+CONTROLS) or lock['repeat'] != REPEATS:
        raise ValueError('wrong cohort or repetitions')
    cases = {k:lock['cases'][k] for k in KEYS+CONTROLS}
    for d in cases.values():
        if 'error' in d:
            continue
        modes = ['original','reduced','restored'] if d['rules'] else ['reduced']
        if d['modes'] != modes or d['train']['last_time'] >= d['test']['first_time']:
            raise ValueError('modes or training leak')
        if d['reduced']['rows'] != d['test']['rows'] or d['reduced']['time_sha256'] != d['test']['time_sha256']:
            raise ValueError('different time axis')
        if not d['rules'] and d['reduced']['sha256'] != d['test']['sha256']:
            raise ValueError('invalid alias')
    if len(records) != lock['job_count']:
        raise ValueError('incomplete run')
    for task, r in zip(jobs(cases), records, strict=True):
        if any(r[k] != v for k,v in task.items()):
            raise ValueError(f'wrong or duplicate job: {task}')
        if not r['exact']:
            if not r.get('error'):
                raise ValueError('missing diagnostics')
            continue
        d = cases[r['case']]['reduced' if r['mode']=='reduced' else 'test']
        if (r['expected_sha256'] != d['sha256'] or r['table_sha256'] != d['sha256']
                or not r['time_exact'] or not r['masks_exact'] or r['rows'] != d['rows'] or r['channels'] != d['channels']):
            raise ValueError('lossless check or input mismatch')
        total = sum(r[key] for key in ('payload_bytes','schema_framing_bytes','correction_bytes'))
        if total != r['bytes'] or r['bits_per_value'] != round(8*total/r['rows']/r['channels'], 8):
            raise ValueError('size accounting mismatch')
        if bool(r['correction_bytes']) != (r['mode'] == 'restored'):
            raise ValueError('missing or unexpected corrections')


def combine(records: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for r in records:
        groups[(r['case'],r['mode'],r['block'],r['codec'])].append(r)
    summaries = []
    for (case, mode, block, codec), runs in sorted(groups.items()):
        if sorted(r['repeat'] for r in runs) != list(range(1, REPEATS+1)):
            raise ValueError('missing or duplicate repeat')
        row = dict(case=case, mode=mode, block=block or 'native', codec=codec,
                   exact_repeats=sum(r['exact'] for r in runs), samples_with_size=sum('bytes' in r for r in runs))
        for field in ['bytes','bits_per_value','schema_framing_bytes','correction_bytes','payload_bytes']:
            values = [r[field] for r in runs if field in r]
            row[field] = median(values) if len(values)==REPEATS else None
            if field == 'bytes':
                row.update(min_bytes=min(values,default=None), max_bytes=max(values,default=None))
        for step in ['train','encode','read']:
            for clock in ['cpu_s','wall_s']:
                values = [r[step][clock] for r in runs if step in r]
                row[f'{step}_{clock}'] = median(values) if len(values)==REPEATS else None
        row['peak_rss_bytes'] = max((r['peak_rss_bytes'] for r in runs if 'peak_rss_bytes' in r), default=None)
        summaries.append(row)
    return summaries


def rank(cases: dict, summaries: list[dict]) -> list[dict]:
    groups = defaultdict(dict)
    for row in summaries:
        if row['block'] in BLOCKS and row['exact_repeats'] == REPEATS:
            groups[row['case'],row['mode'],row['block']][row['codec']] = row['bytes']
    comparisons = []
    for name in KEYS+CONTROLS:
        case = cases[name]
        for b in BLOCKS:
            for mode in ['original','reduced','restored']:
                actual = mode if case.get('rules') else 'reduced'
                sizes = groups[name,actual,b]
                best = min((c for c in sizes if c != 'tcz'),key=sizes.get,default=None)
                tc = sizes.get('tcz')
                gain = 100*(1-tc/sizes[best]) if tc and best else None
                comparisons.append(dict(case=name, mode=mode, measured_as=actual, block=b, tcz=tc,
                                        winner=best, other=sizes.get(best), gain_pct=gain,
                                        alternatives=len(sizes)-int(tc is not None)))
    return comparisons


def markdown(comparisons: list[dict]) -> str:
    out = ['# N1 results (codec f8df72a5ff3a)', '',
           'One vote per real set. Plus means the TCZ archive is smaller. The alternative is the best of the exact configurations. '
           'Methods that failed any of the three repeats are not ranked. Controls are marked `*`.', '',
           '## Main check: duplicates removed, block 4096', '',
           '| Set | TCZ, B | Alternative | Bytes | Gain |', '|---|---:|---|---:|---:|']
    for r in comparisons:
        if (r['mode'], r['block']) != ('reduced',4096):
            continue
        gain = 'no comparison' if r['gain_pct'] is None else f"{r['gain_pct']:+.2f}%"
        label = r['case'] + ('*' if r['case'] in CONTROLS else '')
        out.append(f"| {label} | {r['tcz'] or '—'} | {r['winner'] or '—'} | {r['other'] or '—'} | {gain} |")
    out += ['', '## Real sets with a valid comparison', '',
            '| Block | Input | Valid | Wins | Median of the valid | Range | Losses |',
            '|---:|---|---:|---:|---:|---|---|']
    for b in BLOCKS:
        for mode in ('original','reduced','restored'):
            scores = {r['case']:r['gain_pct'] for r in comparisons if r['block']==b and r['mode']==mode
                      and r['case'] in KEYS and r['gain_pct'] is not None}
            if not scores:
                continue
            vals = scores.values()
            losses = ', '.join(k for k,v in scores.items() if v<0)
            out.append(f'| {b} | {mode} | {len(vals)}/10 | {sum(x>0 for x in vals)} | {median(vals):+.2f}% | '
                       f'{min(vals):+.2f}…{max(vals):+.2f}% | {losses or "—"} |')
    out += ['', 'Without duplicates `original` and `restored` refer to the same `reduced` measurement '
            'and are not additional independent results. All variants: [comparisons](comparisons.csv), '
            '[sizes and resources](summary.csv), [failures](failures.jsonl).']
    return '\n'.join(out)+'\n'


def csv_out(path: Path, rows: list[dict]) -> None:
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def write_report(lock_file: Path, raw: bytes, out: Path) -> None:
    lock = json.loads(lock_file.read_bytes())
    records = [json.loads(line) for line in raw.splitlines()]
    validate(lock, records)
    rows = combine(records)
    comparisons = rank(lock['cases'], rows)
    out.mkdir(parents=True, exist_ok=False)
    (out/'lock.json').write_bytes(lock_file.read_bytes())
    for rep in range(1,REPEATS+1):
        data = b''.join(pack(r)+b'\n' for r in records if r['repeat']==rep)
        (out/f'repeat-{rep}.jsonl').write_bytes(data)
    if b''.join(p.read_bytes() for p in sorted(out.glob('repeat-*.jsonl'))) != raw:
        raise ValueError('split changed raw bytes')
    failures = [r for r in records if not r['exact']]
    (out/'failures.jsonl').write_bytes(b''.join(pack(r)+b'\n' for r in failures))
    csv_out(out/'summary.csv', rows)
    csv_out(out/'comparisons.csv', comparisons)
    (out/'table.md').write_text(markdown(comparisons))
    receipt = dict(run_id=lock['run_id'], jobs=len(records), failures=Counter(r['codec'] for r in failures),
                   raw_sha256=sha(raw), analysis_sha256=digest(Path(__file__)),
                   sha256={p.name:digest(p) for p in sorted(out.iterdir())})
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('checked',len(records),'trials, mismatches:',dict(receipt['failures']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    raw = args.folder/'raw.jsonl'
    content = raw.read_bytes() if raw.is_file() else b''.join(p.read_bytes() for p in sorted(args.folder.glob('repeat-*.jsonl')))
    write_report(args.folder/'lock.json', content, args.output)
