"""Compare TCZ2 column queries with and without cross-channel prediction."""
import argparse
import csv
import hashlib
import io
import itertools
import json
import random
import statistics as st
import subprocess
import time
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs, tcz_validate
from experiments.data import Table
from experiments.column_queries import ingest, schema
from experiments.column_queries import layout

ROOT = Path(__file__).resolve().parents[2]
TRAIN, LEVEL = 2048, 19
GROUPS, SEED, WIDTH = 100, 42, 4
EXPECTED_ROWS = {'gpuz': 78928, 'psm': 132481, 'h100': 45000}
METRICS = ('full', 'walk', 'ideal_free', 'ideal_ptr4')


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_eval(csv_path: Path, schema_path: Path) -> list[np.ndarray]:
    return ingest.read(csv_path, schema.load(schema_path)).cols


def load_h100(csv_path: Path) -> tuple[list[np.ndarray], dict]:
    ref = json.loads((ROOT / 'docs/results/gpu/gpu.json').read_text())['H100_llm']
    raw = csv_path.read_bytes()
    reader = csv.reader(io.StringIO(raw.decode('utf-8')))
    names = next(reader)
    rows = list(reader)
    stamps = [r[0] for r in rows]
    try:
        ts = np.array([int(s) for s in stamps], dtype=np.int64)
    except ValueError:
        ts = np.array(stamps, dtype='datetime64[us]').view('i8')
    values = np.array([[float(x) if x else np.nan for x in r[1:]] for r in rows]).T
    keep = [i for i, n in enumerate(names[1:]) if n not in ref['rules']]
    absent = sorted(set(ref['columns'][1:]) - set(names[1:]))
    if set(absent) - set(ref['rules']):
        raise ValueError(f'local H100 copy lacks kept columns: {absent}')
    reduced = Table(['timestamp_us', *[names[1 + i] for i in keep]], [ts, *[values[i] for i in keep]])
    test = reduced.subset(slice(ref['train_rows'], None))
    info = dict(csv=str(csv_path), csv_sha256=sha(raw), absent_columns=absent, reduced_columns=len(reduced.names),
                expected_reduced_sha256=ref['reduced_sha256'], local_reduced_sha256=test.fingerprint())
    info['verified'] = info['expected_reduced_sha256'] == info['local_reduced_sha256']
    return reduced.cols, info


def templates(train: list[np.ndarray]) -> tuple[bytes, bytes]:
    plan, grids = tcz_validate.learn(train, None, True)
    grids = grids + [(0, 1)] * (tcz.internal(train)[1].shape[1] - len(grids))
    with_p = tcz.encode(train, plan=plan, grids=grids, level=LEVEL)
    without = tcz.encode(train, plan={}, grids=grids, level=LEVEL)
    a, b = layout.parse(with_p), layout.parse(without)
    if (a.types, a.ncols, a.nint) != (b.types, b.ncols, b.nint) or a.header - a.plan_bytes != b.header - b.plan_bytes:
        raise AssertionError('templates differ outside the plan')
    return with_p, without


def native(binary: Path, *args) -> dict:
    out = subprocess.run([str(binary), *map(str, args)], check=True, capture_output=True, text=True).stdout
    return json.loads(out) if out.strip() else {}


def exact_python(raw: bytes, cols: list[np.ndarray]) -> bool:
    back = tcz.decode(raw)
    return len(back) == len(cols) and all(
        np.array_equal(np.asarray(a).view(np.int64), np.asarray(b, dtype=a.dtype).view(np.int64))
        for a, b in zip(cols, back))


def isolation(with_l: layout.Layout, without_l: layout.Layout) -> dict:
    same = differ = used = 0
    for bw, bo in zip(with_l.blocks, without_l.blocks, strict=True):
        plain = {r.channel: r.raw for r in bo.records}
        for r in bw.records:
            if r.used:
                used += 1
            elif r.raw == plain[r.channel]:
                same += 1
            else:
                differ += 1
    return dict(records_without_predictor_identical=same, records_without_predictor_different=differ,
                records_using_predictor=used)


def queries(ncols: int) -> dict:
    values = list(range(1, ncols))
    combos = list(itertools.combinations(values, WIDTH))
    groups = combos if len(combos) <= GROUPS else random.Random(SEED).sample(combos, GROUPS)
    return {'single': [[0, c] for c in values], 'group4': [[0, *g] for g in groups], 'all': [list(range(ncols))]}


def summarise(rows: list[dict]) -> dict:
    out = {}
    for m in METRICS:
        a, b = sum(r['without'][m] for r in rows), sum(r['with'][m] for r in rows)
        s = [100 * (1 - r['with'][m] / r['without'][m]) for r in rows]
        out[m] = dict(sum_without=a, sum_with=b, saving_pct=100 * (1 - b / a), queries=len(rows),
                      lost=sum(x < 0 for x in s), lost_share=sum(x < 0 for x in s) / len(s),
                      median_pct=st.median(s), worst_pct=min(s), best_pct=max(s))
    return out


def run_set(name: str, cols: list[np.ndarray], blocks: list[int], out: Path, binary: Path, log) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    rows = len(cols[0])
    if rows != EXPECTED_ROWS[name]:
        raise ValueError(f'{name}: {rows} rows, expected {EXPECTED_ROWS[name]}')
    data = out / 'data.tczd'
    tcz_rs.write_plain(data, cols)
    expected = sha(data.read_bytes())
    t0 = time.perf_counter()
    tw, to = templates([c[:min(TRAIN, rows)] for c in cols])
    log(f'{name}: {rows} rows, {len(cols)} columns, templates in {time.perf_counter() - t0:.1f}s')
    (out / 'template.with.tcz').write_bytes(tw)
    (out / 'template.without.tcz').write_bytes(to)
    res = dict(rows=rows, columns=len(cols), input_sha256=expected, blocks={})
    for block in blocks:
        files, info = {}, {}
        for variant, tpl in (('with', 'template.with.tcz'), ('without', 'template.without.tcz')):
            f = out / f'{variant}.{block}.tcz'
            info[variant] = native(binary, 'encode', data, f, '--plan-from', out / tpl, '--block-rows', block,
                                   '--level', LEVEL)
            dec = out / f'{variant}.{block}.tczd'
            native(binary, 'decode', f, dec)
            raw = f.read_bytes()
            info[variant] |= dict(sha256=sha(raw), exact_rust=sha(dec.read_bytes()) == expected,
                                  exact_python=exact_python(raw, cols))
            dec.unlink()
            files[variant] = layout.parse(raw)
            log(f'{name} {block} {variant}: {len(raw)} B, exact rust/python '
                f'{info[variant]["exact_rust"]}/{info[variant]["exact_python"]}')
        lw, lo = files['with'], files['without']
        qs = queries(len(cols))
        per = {k: [dict(cols=q, **{v: layout.query_bytes(files[v], q) for v in ('with', 'without')}) for q in v_]
               for k, v_ in qs.items()}
        all_q = per['all'][0]
        balance = all(all_q[v]['walk'] == files[v].size for v in ('with', 'without'))
        res['blocks'][block] = dict(
            encode=info, size_without=lo.size, size_with=lw.size, header_without=lo.header, header_with=lw.header,
            plan_bytes_with=lw.plan_bytes, predictors=layout.predictors(lw), isolation=isolation(lw, lo),
            all_fields_walk_equals_file=balance, summary={k: summarise(v) for k, v in per.items()}, queries=per)
        log(f'{name} {block}: {lo.size} -> {lw.size} B, predictors {res["blocks"][block]["predictors"]["active"]}'
            f'/{lw.plan.__len__()} active, balance {balance}')
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', type=Path, required=True, help='folder with gpuz4080.csv, psm.csv, h100_llm.csv')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--bin', type=Path, required=True)
    ap.add_argument('--blocks', default='4096,256')
    ap.add_argument('--sets', default='gpuz,psm,h100')
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    logf = (a.out / 'run.log').open('a')

    def log(msg: str) -> None:
        line = f'{time.strftime("%H:%M:%S")} {msg}'
        print(line, flush=True)
        logf.write(line + '\n')
        logf.flush()

    blocks = [int(b) for b in a.blocks.split(',')]
    bin_sha = sha(a.bin.read_bytes())
    log(f'binary {a.bin} sha256 {bin_sha}')
    result = dict(binary=str(a.bin), binary_sha256=bin_sha, blocks=blocks, seed=SEED, groups=GROUPS,
                  ptr_bytes=layout.PTR_BYTES, sets={})
    for name in a.sets.split(','):
        if name == 'h100':
            cols, info = load_h100(a.data / 'h100_llm.csv')
            log(f'h100 local copy: {json.dumps(info)}')
            if not info['verified']:
                result['sets'][name] = dict(skipped='reduced fingerprint mismatch', source=info)
                continue
        else:
            csv_name, schema_name = {'gpuz': ('gpuz4080.csv', 'gpuz4080.toml'), 'psm': ('psm.csv', 'psm.toml')}[name]
            cols = load_eval(a.data / csv_name, Path(__file__).parent / 'schemas' / schema_name)
            info = dict(csv=csv_name, schema=schema_name)
        result['sets'][name] = run_set(name, cols, blocks, a.out / name, a.bin, log) | dict(source=info)
        (a.out / 'results.json').write_text(json.dumps(result, indent=1))
    (a.out / 'results.json').write_text(json.dumps(result, indent=1))
    log('done')


if __name__ == '__main__':
    main()
