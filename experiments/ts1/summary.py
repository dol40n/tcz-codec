"""Summary tables for TS1 experiments."""
import json
import statistics as st
import sys
from pathlib import Path

KEYS = ('python', 'rust', 'ts1_python', 'ts1_rust')


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in open(path)]


def pct(a: int, b: int) -> str:
    return f'{(a - b) / b * 100:+.2f}%'


def table(rows: list[dict]) -> str:
    out = ['| Case | Block | Python (N2) | Rust (N2) | TS1 | TS1 against Python | TS1 against Rust | Predictors in the template | Python applied to wrong channels | Rust dropped | TS1 dropped | TS1 Python = Rust |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|']
    for r in rows:
        py = r.get('python', {}).get('bytes')
        out.append(f"| {r['case']} | {r['block']} | {py or '—'} | {r['rust']['bytes']} | {r['ts1_python']['bytes']} | "
                   f"{pct(r['ts1_python']['bytes'], py) if py else '—'} | {pct(r['ts1_python']['bytes'], r['rust']['bytes'])} | "
                   f"{r['ts1_plan_given']} | {r.get('python_misapplied', '—')} | {r['rust_plan_dropped']} | "
                   f"{r['ts1_plan_dropped']} | {'yes' if r['ts1_identical'] else 'no ' + json.dumps(r.get('ts1_differences'))} |")
    return '\n'.join(out)


def overview(rows: list[dict]) -> dict:
    exact = sum(all(r[k]['exact_python'] and r[k]['exact_rust'] for k in KEYS if k in r) for r in rows)
    by_block = {}
    for b in sorted({r['block'] for r in rows}):
        sub = [r for r in rows if r['block'] == b]
        vs_py = [(r['ts1_python']['bytes'] - r['python']['bytes']) / r['python']['bytes'] * 100 for r in sub if 'python' in r]
        vs_rs = [(r['ts1_python']['bytes'] - r['rust']['bytes']) / r['rust']['bytes'] * 100 for r in sub]
        by_block[b] = dict(vs_python_median=round(st.median(vs_py), 3), vs_python_worst=round(max(vs_py), 3),
                           vs_python_best=round(min(vs_py), 3), vs_rust_median=round(st.median(vs_rs), 3),
                           vs_rust_worst=round(max(vs_rs), 3), vs_rust_best=round(min(vs_rs), 3),
                           larger_than_both=sum(r['ts1_python']['bytes'] > max(r['python']['bytes'], r['rust']['bytes'])
                                                for r in sub if 'python' in r))
    return dict(configs=len(rows), all_files_exact=exact, ts1_identical=sum(r['ts1_identical'] for r in rows),
                ts1_types_equal=sum(r['ts1_types_equal'] for r in rows),
                ts1_dropped_equal_native=sum(r['ts1_plan_dropped'] == r['ts1_rust_plan_dropped'] for r in rows),
                by_block=by_block)


def same_hashes(a: list[dict], b: list[dict]) -> dict:
    key = lambda r: (r['case'], r['block'])
    other = {key(r): r for r in b}
    out = {k: [0, 0] for k in KEYS}
    for r in a:
        o = other.get(key(r))
        if o is None:
            continue
        for k in KEYS:
            if k in r and k in o:
                out[k][0] += r[k]['sha'] == o[k]['sha']
                out[k][1] += 1
    return {k: f'{v[0]}/{v[1]}' for k, v in out.items()}


if __name__ == '__main__':
    rows = load(Path(sys.argv[1]))
    print(json.dumps(overview(rows), indent=1, ensure_ascii=False))
    if len(sys.argv) > 2:
        print('hashes equal:', same_hashes(rows, load(Path(sys.argv[2]))))
    print(table(rows))
