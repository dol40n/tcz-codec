"""summary.csv and table.md from raw.jsonl. Sizes are deterministic; times are medians."""
import csv
import io
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

from experiments.data import ROOT
from experiments.n1.inputs import CONTROLS, KEYS
from experiments.ablation.cell import LEVELS, MODES

BLOCKS = (4096, 256)
CONFIGS = [(m, lv) for m in MODES for lv in LEVELS]
LABEL = {'none': 'no predictor', 'linear': 'linear', 'full': 'full search'}
N1 = ROOT/'docs/results/n1/summary.csv'


def load(raw: Path) -> tuple[dict, list]:
    cells, failures = defaultdict(list), []
    for line in raw.read_text().splitlines():
        r = json.loads(line)
        (cells[(r['case'], r['mode'], r['level'], r['block'])] if r['exact'] else failures).append(r)
    return cells, failures


def summarise(cells: dict) -> dict:
    out = {}
    for key, rs in cells.items():
        sizes = {r['bytes'] for r in rs}
        if len(sizes) != 1 or len({r['archive_sha256'] for r in rs}) != 1:
            raise ValueError(f'non-deterministic archive {key}')
        med = lambda stage, f: st.median(r[stage][f] for r in rs)
        r0 = rs[0]
        out[key] = dict(repeats=len(rs), bytes=r0['bytes'], bits_per_value=r0['bits_per_value'],
                        plan=r0['plan_kinds'], plan_bytes=r0['parts'].get('plan', 0),
                        train_cpu_s=med('train', 'cpu_s'), encode_cpu_s=med('encode', 'cpu_s'),
                        read_cpu_s=med('read', 'cpu_s'), train_wall_s=med('train', 'wall_s'),
                        encode_wall_s=med('encode', 'wall_s'), read_wall_s=med('read', 'wall_s'),
                        peak_rss_bytes=st.median(r['peak_rss_bytes'] for r in rs),
                        codec_rss_bytes=st.median(r['peak_rss_bytes'] - r['rss_after_load_bytes'] for r in rs),
                        warnings=sorted({w for r in rs for w in r['warnings']}))
    return out


def pct(x: float, ref: float) -> float:
    return 100 * (x / ref - 1)


def fmt(v: float) -> str:
    return f'{v:+.2f}%'.replace('-', '−')


def num(v: float, digits: int = 2) -> str:
    return f'{v:.{digits}f}'


def n1_payload() -> dict:
    with N1.open() as f:
        return {(r['case'], int(r['block'])): int(r['payload_bytes']) for r in csv.DictReader(f)
                if r['codec'] == 'tcz' and r['mode'] == 'reduced' and r['block'] != 'native'}


def report(summary: dict, failures: list, lock: dict) -> str:
    cases = [c for c in KEYS + CONTROLS if any(k[0] == c for k in summary)]
    real = [c for c in cases if c in KEYS]
    complete = [c for c in real if all((c, m, lv, b) in summary for m, lv in CONFIGS for b in BLOCKS)]
    w = io.StringIO()
    p = lambda *a: print(*a, file=w)
    p('# Plan search mode x Zstd level\n')
    p(f'Codec `{lock["sources"]["baseline_id"][:12]}`, harness `{lock["sources"]["harness_id"][:12]}`, '
      f'run `{lock["run_id"][:12]}`. Machine: {lock["machine"]}, {lock["system"]}; {lock["slots"]} parallel '
      f'processes, {lock["repeat"]} repeats per configuration. Inputs, train/test split and duplicate removal as in N1 (`reduced`).')
    p(f'Real sets: {len(real)}, complete in every configuration: {len(complete)}; controls `*` are not in the medians. '
      f'Failed runs: {len(failures)}.\n')
    p('Modes: **no predictor**: empty plan, only normalisation, grid and backend choice; **linear**: LINEAR predictors only; '
      '**full search**: as in N1. Backends Zstd/Rice/Pcodec, chosen per channel and block as in N1; only the Zstd level changes. '
      'Size is the whole TCZ2 file (time column included), without the N1 outer framing. Every file was decoded and compared bit for bit.\n')
    for block in BLOCKS:
        p(f'## Size, block {block}\n')
        p('Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.\n')
        p('| Set | Full, Z19, B | ' + ' | '.join(f'{LABEL[m]}, Z{lv}' for m, lv in CONFIGS if (m, lv) != ('full', 19)) + ' |')
        p('|---|---:|' + '---:|' * (len(CONFIGS) - 1))
        for c in cases:
            ref = summary.get((c, 'full', 19, block))
            if ref is None:
                continue
            row = [fmt(pct(summary[(c, m, lv, block)]['bytes'], ref['bytes'])) if (c, m, lv, block) in summary else '—'
                   for m, lv in CONFIGS if (m, lv) != ('full', 19)]
            p(f'| {c}{"*" if c in CONTROLS else ""} | {ref["bytes"]:,} | '.replace(',', ' ') + ' | '.join(row) + ' |')
        p()
        p('Median and range over the real sets:\n')
        p('| Configuration | Median against full, Z19 | Range |')
        p('|---|---:|---|')
        for m, lv in CONFIGS:
            if (m, lv) == ('full', 19):
                continue
            d = [pct(summary[(c, m, lv, block)]['bytes'], summary[(c, 'full', 19, block)]['bytes']) for c in complete]
            p(f'| {LABEL[m]}, Z{lv} | {fmt(st.median(d))} | {fmt(min(d))} … {fmt(max(d))} |')
        p()
        p('Contribution of each step at equal Zstd level (minus: the step shrinks the file):\n')
        p('| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |')
        p('|---|---:|---:|---|---:|')
        for a, b, name in (('none', 'linear', 'linear links against no predictor'),
                           ('linear', 'full', 'nonlinear search against linear')):
            for lv in LEVELS:
                d = [pct(summary[(c, b, lv, block)]['bytes'], summary[(c, a, lv, block)]['bytes']) for c in complete]
                p(f'| {name} | {lv} | {fmt(st.median(d))} | {fmt(min(d))} … {fmt(max(d))} | {sum(x <= -0.5 for x in d)} of {len(d)} |')
        d = {m: [pct(summary[(c, m, 3, block)]['bytes'], summary[(c, m, 19, block)]['bytes']) for c in complete] for m in MODES}
        for m in MODES:
            p(f'| Zstd-3 against Zstd-19, {LABEL[m]} | — | {fmt(st.median(d[m]))} | {fmt(min(d[m]))} … {fmt(max(d[m]))} | — |')
        p()
        p(f'## Time and memory, block {block}\n')
        p('Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process '
          '(interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so '
          'the memory of the encoder itself is not isolated by this measurement.\n')
        p('| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |')
        p('|---|---:|---:|---:|---:|---:|')
        for m, lv in CONFIGS:
            rs = [summary[(c, m, lv, block)] for c in complete]
            per = [1e6 * (summary[(c, m, lv, block)]['train_cpu_s'] + summary[(c, m, lv, block)]['encode_cpu_s'])
                   / (lock['cases'][c]['reduced']['rows'] * lock['cases'][c]['reduced']['channels']) for c in complete]
            p(f'| {LABEL[m]}, Z{lv} | {num(st.median(r["train_cpu_s"] for r in rs))} | '
              f'{num(st.median(r["encode_cpu_s"] for r in rs))} | {num(st.median(r["read_cpu_s"] for r in rs), 3)} | '
              f'{num(st.median(per))} | '
              f'{num(st.median(r["peak_rss_bytes"] for r in rs) / 2**20, 0)} |')
        p()
    p('## Plans under full search\n')
    p('| Set | Channels | Predictors in the plan | Plan bytes |')
    p('|---|---:|---|---:|')
    for c in cases:
        r = summary.get((c, 'full', 19, 4096))
        if r:
            kinds = ', '.join(f'{k} {v}' for k, v in sorted(r['plan'].items())) or 'none'
            lin = summary[(c, 'linear', 19, 4096)]['plan']
            p(f'| {c}{"*" if c in CONTROLS else ""} | {lock["cases"][c]["reduced"]["channels"]} | {kinds} '
              f'(linear mode: {sum(lin.values())}) | {r["plan_bytes"]} |')
    p()
    ref = n1_payload()
    same = [k for k in ref if (k[0], 'full', 19, k[1]) in summary and summary[(k[0], 'full', 19, k[1])]['bytes'] == ref[k]]
    diff = sorted(k for k in ref if (k[0], 'full', 19, k[1]) in summary and k not in same)
    p('## Check against N1\n')
    p(f'The TCZ file size for full search, Zstd-19 equals `payload_bytes` of TCZ in N1 in {len(same)} cases of {len(same) + len(diff)}'
      + (': differences ' + ', '.join(f'{c}/{b}: {summary[(c, "full", 19, b)]["bytes"]} against {ref[(c, b)]}' for c, b in diff) if diff else '')
      + '. Sizes are compared, not contents: N1 stores the hash of the archive with its own framing. N1 ran on codec '
      'f8df72a5ff3a, before the negative-zero fix, which is why uci501 has no N1 reference.')
    warns = sorted({w for r in summary.values() for w in r['warnings']})
    if warns:
        p('\nWarnings: ' + '; '.join(f'`{x}`' for x in warns))
    if failures:
        p('\nFailed runs: ' + '; '.join(f'{f["case"]}/{f["mode"]}/Z{f["level"]}/{f["block"]}: {f.get("error", "")[:120]}'
                                          for f in failures))
    p('\n## Reproduce\n')
    p('Environment and inputs are described in docs/reproducibility.md (`inputs` is the folder with the pinned `*.dat` files). '
      'Sizes are deterministic and must match to the byte; times depend on the machine and its load.\n')
    p('```bash\npython -B -m experiments.ablation.run "$INPUTS" "$OUT" --workers 6 '
      f'--baseline {lock["sources"]["baseline_id"]}\n'
      'python -B -m experiments.ablation.report "$OUT"\n```')
    return w.getvalue()


def write_csv(summary: dict, path: Path) -> None:
    fields = ['case', 'mode', 'level', 'block', 'repeats', 'bytes', 'bits_per_value', 'plan_bytes', 'plan',
              'train_cpu_s', 'encode_cpu_s', 'read_cpu_s', 'train_wall_s', 'encode_wall_s', 'read_wall_s',
              'peak_rss_bytes', 'codec_rss_bytes']
    with path.open('w', newline='') as f:
        out = csv.writer(f)
        out.writerow(fields)
        for (c, m, lv, b), r in sorted(summary.items()):
            out.writerow([c, m, lv, b] + [json.dumps(r[k], sort_keys=True) if k == 'plan' else r[k] for k in fields[4:]])


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    cells, failures = load(folder/'raw.jsonl')
    summary = summarise(cells)
    write_csv(summary, folder/'summary.csv')
    (folder/'table.md').write_text(report(summary, failures, json.loads((folder/'lock.json').read_text())))
