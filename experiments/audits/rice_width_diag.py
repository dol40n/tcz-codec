"""Why the shorter Rice widths save nothing: how often the extra k even shortens a Rice candidate of C256,
and by how much the best Rice record still misses the actual winner. Reuses the sha-checked C256; no encode.
Usage: python -B -m experiments.audits.rice_width_diag C256_DIR OUT_DIR
"""
import argparse
import collections
import json
import sys
from pathlib import Path

import numpy as np

from src import tcz
from experiments.audits.rice_width import (BLOCK, NAMES, cost, cpu, deltas, gridbytes, guard, mean_k, need, parse, records, rice_lengths,
                      rust_k0, sha, stream_of, uvlen, zz)


def applied(z: np.ndarray, order: int) -> tuple[int, int, int]:
    k0, _ = rust_k0(z)
    lo = np.maximum(k0 - 2, 0)
    hi = np.minimum(k0 + 3, 63)
    best = np.full(k0.shape, np.iinfo(np.int64).max)
    for j in range(5):
        k = lo + j
        bits, _ = cost(z, np.minimum(k, 62))
        best = np.where((k < hi) & (bits < best), bits, best)
    ke = mean_k(z, order, True)
    bits, _ = cost(z, ke)
    below = (lo > 0) & (ke < lo)
    return int((lo > 0).sum()), int(below.sum()), int((below & (bits <= best)).sum())


def main(cdir: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    receipt = json.loads((cdir / 'RECEIPT.json').read_text())
    raw = (cdir / 'C256.tcz').read_bytes()
    need(sha(raw) == receipt['sha256'], 'C256 hash differs from its receipt')
    h = parse(raw)
    blocks, internal = records(raw, h, True)
    nb = len(blocks)
    size = {}
    for b, (_, _, items) in enumerate(blocks):
        for c, flags, grid, payload in items:
            size[(b, c)] = (flags, 1 + len(grid) + int(uvlen(len(payload))) + len(payload))
    groups = collections.Counter()
    streams = collections.Counter()
    margin_old, margin_new, improved_by_from = [], [], collections.Counter()
    for c in range(h['nint']):
        x = internal[:, c].reshape(nb, BLOCK)
        s, base, step = stream_of(x, h['grids'][c])
        default = (base == h['grids'][c][0]) & (step == h['grids'][c][1])
        glen = np.array([0 if default[b] else gridbytes(base[b], step[b]) for b in range(nb)])
        old_rec, new_rec = [], []
        for order in range(3):
            z = zz(deltas(s, order)).reshape(nb, BLOCK // 64, 64)
            res = rice_lengths(z, order)
            a, b_, ok = applied(z, order)
            groups['lo_gt_0'] += a
            groups['lite_k_below_window'] += b_
            groups['lite_k_not_worse_in_group'] += ok
            nonconst = np.array([(size[(b, c)][0] >> 4) & 3 != tcz.CONST for b in range(nb)])
            streams['evaluated'] += int(nonconst.sum())
            shorter = nonconst & (res['L'] < res['old'])
            streams['L_shorter_than_old'] += int(shorter.sum())
            streams['old_minus_L_bytes'] += int((res['old'] - res['L'])[nonconst].sum())
            old_rec.append(1 + glen + uvlen(res['old']) + res['old'])
            new_rec.append(1 + glen + uvlen(res['L']) + res['L'])
        best_old, best_new = np.min(old_rec, axis=0), np.min(new_rec, axis=0)
        for b in range(nb):
            flags, sz = size[(b, c)]
            if (flags >> 4) & 3 == tcz.CONST:
                continue
            if best_new[b] < best_old[b]:
                label = 'FLOAT_VIEW' if flags & 15 == tcz.FLOAT_VIEW else NAMES[(flags >> 4) & 3]
                improved_by_from[label] += 1
                margin_old.append(int(best_old[b] - sz))
                margin_new.append(int(best_new[b] - sz))
        guard(f'channel {c}')
    mn = np.array(margin_new) if margin_new else np.zeros(0)
    log = dict(c256_sha256=receipt['sha256'], groups=dict(groups), streams=dict(streams),
               records_where_lite_shortens_best_rice=dict(improved_by_from),
               miss_to_winner_after_lite=dict(count=len(mn), min=int(mn.min()) if len(mn) else None,
                                              quantiles=np.percentile(mn, [0, 10, 50, 90]).tolist() if len(mn) else [],
                                              within_8B=int((mn <= 8).sum()), within_64B=int((mn <= 64).sum())),
               rice_shortening_bytes_on_those_records=int(np.sum(np.array(margin_old) - mn)) if len(mn) else 0,
               cpu_s=round(cpu(), 2))
    (out / 'diag.json').write_text(json.dumps(log, indent=1, default=int))
    print(json.dumps(log, default=int))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cdir', type=Path)
    p.add_argument('out', type=Path)
    a = p.parse_args()
    try:
        main(a.cdir, a.out)
    except Exception as exc:
        print(json.dumps(dict(ok=False, stop=f'{type(exc).__name__}: {exc}'[:400])))
        sys.exit(2)
