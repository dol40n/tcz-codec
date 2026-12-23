"""Correction streams: a safe upper bound on what a mode could save that replaces only the correction records of Python
TCZ2 (Kelmarsh N2 reduced, B=4096) by one parameter set per column block, with at most one explicit exception,
keeping K, masks, the other records and the file header unchanged. No backend is run.

K and corrections are rebuilt with tcz_float.split at the FROZEN (kind, e, d, flags) of cost_kelmarsh_4096.json,
with the mask and forward-fill rules of tcz_float.to_ints, and checked bit-exact through from_ints. A block is cut
only on a proof that no parameters can work (sound refusal); otherwise its record counts at a ceiling.
Usage: python -m experiments.audits.correction_bound INPUTS COST_JSON OUT_DIR
"""
import argparse
import hashlib
import json
import math
import resource
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from src import tcz_float as flt
from experiments.data import Table
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n2.inputs import train_count, validate_inputs
from experiments.n2.run import describe, prepare

CASE, BLOCK = 'kelmarsh', 4096
COST_SHA = 'b666f5152c855ee472985111744c8bb39b73b5377b75e2a8e57735150aeb0261'
INPUT_SHA = 'a87a57332296319fbf0a12f7cd84dafcfff665b4e49418f0393b7551ad56e2e8'
REDUCED_SHA = '613430a99ddd08fadd36bbe30b349515d3a2bf9bd7fc02b69eb183681779dc0f'
TARGET, CORR_TOTAL, BLOCK_LENGTHS = 3782875, 22014783 + 8780, 51
CEIL = {4096: 45643, 1360: 15173}
ZERO_RECORD = 2
SIGN = np.int64(0x7FFFFFFFFFFFFFFF)


def cpu() -> float:
    s = resource.getrusage(resource.RUSAGE_SELF)
    return s.ru_utime + s.ru_stime


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def gcd_spread(a) -> int:
    a = [int(x) for x in a]
    g = 0
    for x in a[1:]:
        g = math.gcd(g, abs(x - a[0]))
    return g


def feasible(a: list, b: list) -> bool:
    if len(a) <= 1:
        return True
    g = gcd_spread(a)
    if g == 0:
        return True
    r = [x - y for x, y in zip(a, b)]
    lo, w = min(r), max(r) - min(r)
    if w < g:
        return True
    if w > g:
        return False
    ends = {(x // g) % 2 for x, ri in zip(a, r) if ri in (lo, lo + g)}
    return len(ends) == 1


def feasible1(a: list, b: list) -> bool:
    return feasible(a, b) or any(feasible(a[:i] + a[i + 1:], b[:i] + b[i + 1:]) for i in range(len(a)))


def bad(a: np.ndarray, r: np.ndarray) -> bool:
    if len(a) < 2:
        return False
    g = int(np.gcd.reduce(np.abs(a - a[0])))
    if g == 0:
        return False
    return int(r.max()) - int(r.min()) > g


def collisions(a: np.ndarray, b: np.ndarray) -> int:
    if len(a) < 2:
        return 0
    pairs, counts = np.unique(np.stack([b, a], axis=1), axis=0, return_counts=True)
    starts = np.flatnonzero(np.r_[True, pairs[1:, 0] != pairs[:-1, 0]])
    return int(len(a) - np.maximum.reduceat(counts, starts).sum())


def refusals(a: np.ndarray, b: np.ndarray) -> dict:
    r = a - b
    n = len(a)
    j = collisions(a, b)
    half = n // 2
    return dict(j=j,
                cut0_j=j >= 1, cut0_witness=bad(a, r),
                cut1_j=j >= 2,
                cut1_parity=bad(a[0::2], r[0::2]) and bad(a[1::2], r[1::2]),
                cut1_halves=bad(a[:half], r[:half]) and bad(a[half:], r[half:]))


def cut0(f: dict) -> bool:
    return f['cut0_j'] or f['cut0_witness']


def cut1(f: dict) -> bool:
    return f['cut1_j'] or f['cut1_parity'] or f['cut1_halves']


def self_test() -> dict:
    out = {}
    t = time.perf_counter()
    vals = range(8)
    n = bad_cut = 0
    for a0 in vals:
        for b0 in vals:
            for a1 in vals:
                for b1 in vals:
                    for a2 in vals:
                        for b2 in vals:
                            a, b = [a0, a1, a2], [b0, b1, b2]
                            f = refusals(np.array(a, np.int64), np.array(b, np.int64))
                            n += 1
                            if cut0(f) and feasible(a, b):
                                bad_cut += 1
                            if cut1(f) and feasible1(a, b):
                                bad_cut += 1
    out['triples_0to7'] = dict(sets=n, unsound=bad_cut)
    for size, top in ((4, 4), (5, 3)):
        n = bad_cut = cuts = 0
        rng = range(top)
        grid = np.array(np.meshgrid(*[rng] * (2 * size), indexing='ij')).reshape(2 * size, -1).T
        for row in grid:
            a, b = [int(x) for x in row[:size]], [int(x) for x in row[size:]]
            f = refusals(np.array(a, np.int64), np.array(b, np.int64))
            n += 1
            if cut1(f):
                cuts += 1
                if feasible1(a, b):
                    bad_cut += 1
            if cut0(f) and feasible(a, b):
                bad_cut += 1
        out[f'size{size}_0to{top - 1}'] = dict(sets=n, cut1=cuts, unsound=bad_cut)
    m = flt.scale(15, 1)
    chains = {}
    for js, want in (((3, 13, 27), (2, 2)), ((0, 4, 12), (4, 2)), ((0, 3, 9), (3, 2))):
        x = np.array([1 + j * 2.0 ** -52 for j in js])
        k = np.round(x * m).astype(np.int64)
        y = k / m
        a, b = x.view(np.int64) & SIGN, y.view(np.int64) & SIGN
        r = [int(v) for v in a - b]
        g, w = gcd_spread(a), max(r) - min(r)
        f = refusals(a, b)
        chains[str(js)] = dict(K_minus_M=[int(v) - 10 ** 15 for v in k], r=r, G=g, W=w, ok=(g, w) == want and
                               feasible(list(map(int, a)), list(map(int, b))) and not cut0(f) and not cut1(f))
    out['chains'] = chains
    out['seconds'] = time.perf_counter() - t
    out['passed'] = all(v['unsound'] == 0 for k, v in out.items() if isinstance(v, dict) and 'unsound' in v) and \
        all(c['ok'] for c in chains.values())
    return out


def rebuild(col: np.ndarray, kind: tuple) -> tuple:
    k_, e, d, flags = kind
    bits = col.view(np.int64)
    code = np.zeros(len(col), dtype=np.int64)
    for c, v in flt.SPECIAL_BITS.items():
        code[bits == v] = c
    if np.any(np.isnan(col) & (code == 0)):
        raise SystemExit('NaN payload outside the special codes: the column would be raw bits')
    normal = code == 0
    k, corr = flt.split(col[normal], e, d)
    has_mask, has_corr = not normal.all(), bool(corr.any())
    if (k_, has_mask * flt.HAS_MASK | has_corr * flt.HAS_CORR) != (flt.FLOAT_SCALED, flags):
        raise SystemExit(f'frozen flags {flags} do not match the data')
    full_k = np.zeros(len(col), dtype=np.int64)
    full_k[normal] = k
    if has_mask:
        idx = np.maximum.accumulate(np.where(normal, np.arange(len(col)), -1))
        full_k = np.where(idx >= 0, full_k[np.maximum(idx, 0)], k[0] if len(k) else 0)
    full_corr = np.zeros(len(col), dtype=np.int64)
    full_corr[normal] = corr
    extras = ([code] if has_mask else []) + [full_corr]
    back = flt.from_ints(k_, e, d, flags, full_k, extras)
    if not np.array_equal(back.view(np.int64), bits):
        raise SystemExit('from_ints does not restore the column bit for bit')
    return full_k, code, full_corr, normal


def code_hashes(root: Path) -> dict:
    files = ['src/tcz_float.py', 'src/tcz_discover.py', 'src/tcz.py', 'src/tcz_rice.py', 'experiments/data.py',
             'experiments/gpu.py', 'experiments/n1/experiment.py', 'experiments/n2/inputs.py',
             'experiments/n2/run.py', 'experiments/audits/correction_bound.py']
    return {f: sha((root/f).read_bytes()) for f in files}


def main(inputs: Path, cost: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    t0, w0 = cpu(), time.perf_counter()
    timing = {}
    log = dict(case=CASE, block=BLOCK, python=sys.version, numpy=np.__version__,
               code=code_hashes(Path(__file__).resolve().parents[2]))
    raw_cost = cost.read_bytes()
    if sha(raw_cost) != COST_SHA:
        raise SystemExit('cost_kelmarsh_4096.json hash differs')
    tests = self_test()
    log['self_test'] = tests
    timing['self_test_cpu_s'] = cpu() - t0
    if not tests['passed']:
        (out/'log.json').write_text(json.dumps(log, indent=1))
        raise SystemExit('refusal code is unsound on small sets')

    t = cpu()
    validate_inputs(inputs)
    with tempfile.TemporaryDirectory() as tmp:
        info = prepare(inputs, CASE, Path(tmp))
        with np.load(Path(tmp)/f'{CASE}.npz', allow_pickle=False) as d:
            table = Table(d['names'].tolist(), [d['time'], *d['values']])
    if info['input_sha256'] != INPUT_SHA or info['reduced']['sha256'] != REDUCED_SHA:
        raise SystemExit('input or reduced hash differs from the N2 lock')
    ntrain = train_count(CASE)
    test = project(table.subset(slice(ntrain, None)), rules_for(table.subset(slice(ntrain))))
    if describe(test)['sha256'] != REDUCED_SHA:
        raise SystemExit('reduced test hash differs')
    cd = json.loads(raw_cost)['columns_detail']
    rows = len(test.cols[0])
    if len(test.cols) != 263 or rows != 50512 or len(cd) != 263:
        raise SystemExit('unexpected shape')
    timing['prepare_cpu_s'] = cpu() - t
    log.update(input_sha256=INPUT_SHA, reduced_sha256=REDUCED_SHA, cost_sha256=COST_SHA, columns=len(test.cols),
               rows=rows, names_sha256=sha(json.dumps(test.names).encode()))

    t = cpu()
    starts = list(range(0, rows, BLOCK))
    blocks, columns = [], []
    for c in range(len(test.cols)):
        kind = tuple(cd[str(c)]['kind'])
        if not (kind[0] == flt.FLOAT_SCALED and kind[3] & flt.HAS_CORR):
            continue
        col = np.ascontiguousarray(test.cols[c], dtype=np.float64)
        k, code, corr, normal = rebuild(col, kind)
        m = flt.scale(kind[1], kind[2])
        masked = bool(kind[3] & flt.HAS_MASK)
        s0 = s1 = 0
        for bi, s in enumerate(starts):
            sl = slice(s, s + BLOCK)
            x, kk, nm, cr = col[sl], k[sl], normal[sl], corr[sl]
            n = len(x)
            zero_corr = not cr.any()
            valid = nm & (kk != 0) & (np.sign(x) == np.sign(kk))
            a = x[valid].view(np.int64) & SIGN
            b = (kk[valid] / m).view(np.int64) & SIGN
            f = refusals(a, b)
            ceil = ZERO_RECORD if zero_corr else CEIL[n]
            rec = dict(column=c, block=bi, rows=n, masked=int((~nm).sum()), k_zero=int((nm & (kk == 0)).sum()),
                       sign_mismatch=int((nm & (kk != 0) & (np.sign(x) != np.sign(kk))).sum()), tested=len(a),
                       zero_corr=zero_corr, ceiling=ceil, **f, cut0=cut0(f), cut1=cut1(f))
            if len(a) >= 2:
                r = a - b
                rec.update(G=str(int(np.gcd.reduce(np.abs(a - a[0])))), W=str(int(r.max()) - int(r.min())))
            blocks.append(rec)
            s0 += 0 if rec['cut0'] else ceil
            s1 += 0 if rec['cut1'] else ceil
        old = cd[str(c)]['tcz_payload'] + cd[str(c)]['tcz_meta']
        cj = old - (52 if masked else 26)
        columns.append(dict(column=c, kind=list(kind), mask=masked, old_bytes=old, C=cj, S0=s0, S1=s1))
    timing['rebuild_and_tests_cpu_s'] = cpu() - t
    if len(columns) != 214 or sum(c['mask'] for c in columns) != 209 or len(blocks) != 2782:
        raise SystemExit('expected 214 corrected columns, 209 with masks, 2782 records')

    res = {}
    for mode, key in (('0', 'S0'), ('le1', 'S1')):
        cut = 'cut0' if mode == '0' else 'cut1'
        kept = [b for b in blocks if not b[cut]]
        total = sum(min(c['C'], c[key]) for c in columns)
        tests_ = ('cut0_j', 'cut0_witness') if mode == '0' else ('cut1_j', 'cut1_parity', 'cut1_halves')
        first = {}
        for b in blocks:
            hit = next((x for x in tests_ if b[x]), None)
            if hit:
                first[hit] = first.get(hit, 0) + 1
        res[mode] = dict(
            records=len(blocks), cut=len(blocks) - len(kept), kept=len(kept),
            kept_full=sum(b['rows'] == BLOCK for b in kept), kept_short=sum(b['rows'] != BLOCK for b in kept),
            kept_zero_corr=sum(b['zero_corr'] for b in kept),
            cut_by_test_alone={x: sum(b[x] for b in blocks) for x in tests_},
            cut_first_test_in_order=first,
            sum_S=sum(c[key] for c in columns), sum_min_C_S=total,
            U=BLOCK_LENGTHS + min(CORR_TOTAL, total), target=TARGET)
        res[mode]['U_below_target'] = res[mode]['U'] < TARGET
    summary = dict(
        columns=len(columns), masked_columns=sum(c['mask'] for c in columns), records=len(blocks),
        full_blocks=sum(b['rows'] == BLOCK for b in blocks), short_blocks=sum(b['rows'] != BLOCK for b in blocks),
        records_with_masked_rows=sum(b['masked'] > 0 for b in blocks),
        zero_corr_records=sum(b['zero_corr'] for b in blocks),
        records_with_k_zero=sum(b['k_zero'] > 0 for b in blocks),
        records_with_sign_mismatch=sum(b['sign_mismatch'] > 0 for b in blocks),
        records_tested_lt2=sum(b['tested'] < 2 for b in blocks), sum_C=sum(c['C'] for c in columns),
        modes=res)
    timing['total_cpu_s'] = cpu() - t0
    timing['total_wall_s'] = time.perf_counter() - w0
    log.update(summary=summary, timing=timing)
    (out/'blocks.json').write_text(json.dumps(blocks))
    (out/'columns.json').write_text(json.dumps(columns))
    (out/'log.json').write_text(json.dumps(log, indent=1))
    print(json.dumps(dict(summary=summary, timing=timing, self_test=tests['passed']), indent=1))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('inputs', type=Path)
    ap.add_argument('cost', type=Path)
    ap.add_argument('out', type=Path)
    a = ap.parse_args()
    main(a.inputs, a.cost, a.out)
