"""Rice width: whole-file bytes that one extra Rice k per chunk would save on Elec321 at B=256,
against the ACTUAL competitors of one stock Rust encode (C256), with L-strict ties (keep the old winner on equal size).

U.tcz is decoded by the pinned binary into the development TCZD, re-encoded once at B=256, and every record of C256
is re-derived: local grid as encode_block, the int stream (also for FLOAT_VIEW winners), three Delta orders, old k as
backend.rs::rice_encode, one extra k as lite.rs. Only arithmetic, no Zstd or Pcodec is rerun. Counterfactual size with
frozen competitors, not a new archive.
Usage: python -B -m experiments.audits.rice_width BINARY U_DIR OUT_DIR
"""
import argparse
import collections
import hashlib
import json
import math
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs
from experiments.tczp import pool

U_SHA = '69957c86163252bfe54c523f552d7c97c99a4d38a08c2147dd108b9c1b92a653'
BIN_SHA = '34b83cdbbd8407349d0cf9049f0499a9387ed89b9115e229ad6c299c474632dc'
TCZD_SHA = '62c426081b1d4552a394322509f29803000bdce3c5cdb13192ef6b611a13aad7'
BLOCK, ROWS, NCOLS, NINT, CPU_LIMIT = 256, 65536, 335, 545, 300
SAFE = 1 << 61
NAMES = {0: 'CONST', 1: 'Zstd', 2: 'Pcodec', 3: 'Rice'}
M32 = np.uint64(0xFFFFFFFF)


class Stop(Exception):
    pass


def need(ok, what):
    if not ok:
        raise Stop(what)


def cpu() -> float:
    s, c = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    return s.ru_utime + s.ru_stime + c.ru_utime + c.ru_stime


def guard(stage):
    need(cpu() <= CPU_LIMIT, f'CPU limit {CPU_LIMIT} s exceeded at {stage}')


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def uvlen(n) -> np.ndarray:
    n = np.asarray(n, dtype=np.uint64)
    out = np.ones(n.shape, dtype=np.int64)
    for j in range(1, 10):
        out += (n >> np.uint64(7 * j)) > 0
    return out


def gridbytes(base: int, step: int) -> int:
    b = bytearray()
    tcz.put_sv(b, int(base))
    tcz.put_uv(b, int(step))
    return len(b)


def ilog2(m: np.ndarray) -> np.ndarray:
    k = np.floor(np.log2(m.astype(np.float64))).astype(np.int64).clip(0, 63)
    over = (np.uint64(1) << k.astype(np.uint64)) > m
    k -= over
    room = k < 63
    under = room & ((np.uint64(1) << np.minimum(k + 1, 63).astype(np.uint64)) <= m)
    return k + under


def rust_k0(z: np.ndarray) -> tuple[np.ndarray, int]:
    s = np.cumsum(z.astype(np.float64), axis=-1)[..., -1]
    mean = np.maximum(s / z.shape[-1], 1.0)
    k0 = np.floor(np.log2(mean)).astype(np.int64)
    near = np.abs(mean / np.exp2(np.round(np.log2(mean))) - 1) < 1e-9
    for idx in zip(*np.nonzero(near)):
        k0[idx] = math.floor(math.log2(float(mean[idx])))
    return k0, int(near.sum())


def cost(z: np.ndarray, k: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    q = z >> k[..., None].astype(np.uint64)
    qm = np.minimum(q, np.uint64(24)).astype(np.int64)
    esc = (q >= np.uint64(24)).sum(axis=-1)
    un = (qm + 1).sum(axis=-1)
    return un + (z.shape[-1] - esc) * k + esc * 64, un


def mean_k(z: np.ndarray, first_skip: int, drop_peak: bool) -> np.ndarray:
    zi = z.copy()
    if first_skip:
        zi[..., 0, :first_skip] = 0
    peak = zi.max(axis=-1) if drop_peak else np.zeros(zi.shape[:-1], dtype=np.uint64)
    a, b = (zi >> np.uint64(32)).sum(axis=-1), (zi & M32).sum(axis=-1)
    sh, sl = a + (b >> np.uint64(32)), b & M32
    count = np.full(zi.shape[:-1], z.shape[-1], dtype=np.int64)
    count[..., 0] -= first_skip
    den = (count - int(drop_peak)).astype(np.uint64)
    m = np.zeros(zi.shape[:-1], dtype=np.uint64)
    fits = sh < np.uint64(1 << 32)
    total = (np.where(fits, sh, 0) << np.uint64(32)) | sl
    m[fits] = (total[fits] - peak[fits]) // den[fits]
    for idx in zip(*np.nonzero(~fits)):
        exact = (int(sh[idx]) << 32) + int(sl[idx]) - int(peak[idx])
        m[idx] = min(exact // int(den[idx]), (1 << 64) - 1)
    return np.minimum(ilog2(np.maximum(m, np.uint64(1))), 62)


def rice_lengths(z: np.ndarray, order: int) -> dict:
    groups = z.shape[1]
    k0, near = rust_k0(z)
    lo, hi = np.maximum(k0 - 2, 0), np.minimum(k0 + 3, 63)
    best_bits = np.full(k0.shape, np.iinfo(np.int64).max)
    best_k, best_un = np.zeros_like(k0), np.zeros_like(k0)
    for j in range(5):
        k = lo + j
        ok = k < hi
        bits, un = cost(z, np.minimum(k, 62))
        take = ok & (bits < best_bits)
        best_bits, best_k, best_un = np.where(take, bits, best_bits), np.where(take, k, best_k), np.where(take, un, best_un)

    def length(bits, un):
        return uvlen(un.sum(axis=1)) + (6 * groups + bits.sum(axis=1) + 7) // 8

    out = dict(old=length(best_bits, best_un), ks=best_k, oldu=best_un.sum(axis=1), near=near)
    for name, skip, peak in (('L', order, True), ('S', order, False), ('P', 0, True)):
        ke = mean_k(z, skip, peak)
        bits, un = cost(z, ke)
        use = (lo > 0) & (ke < lo) & (bits <= best_bits)
        new = length(np.where(use, bits, best_bits), np.where(use, un, best_un))
        out[name] = np.minimum(out['old'], new)
    return out


def stream_of(x: np.ndarray, header_grid: tuple[int, int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    nb = x.shape[0]
    safe = np.all((x < SAFE) & (x > -SAFE), axis=1)
    first = x[:, 0]
    diff = np.where(safe[:, None], x - first[:, None], 0)
    g = np.gcd.reduce(np.abs(diff), axis=1)
    step = np.where(safe & (g > 0), g, 1)
    base = np.where(safe, np.mod(first, step), 0)
    const = (first > -SAFE) & (first < SAFE) & np.all(x == first[:, None], axis=1)
    gb, gs = header_grid
    base = np.where(const, np.where(first == gb, gb, first), base)
    step = np.where(const, np.where(first == gb, gs, 1), step)
    with np.errstate(over='ignore'):
        wrapped = x - base[:, None]
    s = np.where(step[:, None] == 1, wrapped, np.floor_divide(wrapped, np.maximum(step, 1)[:, None]))
    return s, base, step


def deltas(s: np.ndarray, order: int) -> np.ndarray:
    v = s.copy()
    with np.errstate(over='ignore'):
        for _ in range(order):
            v[:, 1:] = v[:, 1:] - v[:, :-1].copy()
    return v


def zz(d: np.ndarray) -> np.ndarray:
    with np.errstate(over='ignore'):
        return ((d << 1) ^ (d >> 63)).view(np.uint64)


def parse(raw: bytes) -> dict:
    r = tcz.Reader(raw[4:])
    rows, block_rows, ncols, options = r.uv(), r.uv(), r.uv(), r.uv()
    types = []
    for _ in range(ncols):
        kind, exp = r.take(2)
        div, flags = (r.uv(), r.take(1)[0]) if kind == tcz.FLOAT_SCALED else (1, 0)
        types.append((kind, exp, div, flags))
    nint = ncols + sum(tcz.flt.n_extras(k, f) for k, _, _, f in types)
    plan = tcz.read_plan(r, nint)
    grids = [(r.sv(), r.uv()) for _ in range(nint)]
    return dict(rows=rows, block_rows=block_rows, ncols=ncols, options=options, types=types, nint=nint, plan=plan,
                grids=grids, start=4 + r.pos)


def records(raw: bytes, h: dict, keep_internal: bool):
    r, out = tcz.Reader(raw[h['start']:]), []
    internal = np.zeros((h['rows'], h['nint']), dtype=np.int64) if keep_internal else None
    at = 0
    while r.pos < len(r.raw):
        body = r.take(r.uv())
        rows, items = pool.records(body, h['nint'], h['plan'])
        if keep_internal:
            internal[at:at + rows] = tcz.decode_block(body, h['nint'], h['plan'], h['grids'])
        out.append((len(body), rows, items))
        at += rows
    need(at == h['rows'], 'row count mismatch')
    return out, internal


def check_rice(blocks, internal, h, label) -> dict:
    n, at = 0, 0
    for _, rows, items in blocks:
        for c, flags, grid, payload in items:
            if (flags >> 4) & 3 != tcz.RICE:
                continue
            order = flags & 15
            s, base, step = stream_of(internal[at:at + rows, c][None, :], h['grids'][c])
            z = zz(deltas(s, order)).reshape(1, rows // 64, 64)
            res = rice_lengths(z, order)
            rd = tcz.Reader(payload)
            nun = rd.uv()
            bits = np.unpackbits(np.frombuffer(payload[rd.pos:], dtype=np.uint8))[:6 * (rows // 64)].reshape(-1, 6)
            ks = (bits * (1 << np.arange(5, -1, -1))).sum(axis=1)
            need(int(res['old'][0]) == len(payload) and int(res['oldu'][0]) == nun and np.array_equal(ks, res['ks'][0]),
                 f'{label}: Rice self-check failed at channel {c}')
            n += 1
        at += rows
    return dict(rice_records_checked=n)


def run(binary: Path, args: list) -> dict:
    t = cpu()
    p = subprocess.run([str(binary), *map(str, args)], check=True, capture_output=True, text=True)
    return dict(stdout=p.stdout.strip()[:400], cpu_s=round(cpu() - t, 3))


def analyse(raw: bytes, h: dict, blocks, internal, log: dict) -> None:
    keys = pool.channel_keys(raw)
    nb = len(blocks)
    rec_at = {}
    for b, (_, rows, items) in enumerate(blocks):
        for i, (c, flags, grid, payload) in enumerate(items):
            rec_at[(b, c)] = (flags, len(grid), len(payload), 1 + len(grid) + int(uvlen(len(payload))) + len(payload))
    gain = {v: np.zeros((nb, h['nint']), dtype=np.int64) for v in 'LSP'}
    trans, ties, near_total = collections.Counter(), collections.Counter(), 0
    detail = []
    for c in range(h['nint']):
        x = internal[:, c].reshape(nb, BLOCK)
        s, base, step = stream_of(x, h['grids'][c])
        default = (base == h['grids'][c][0]) & (step == h['grids'][c][1])
        glen = np.array([0 if default[b] else gridbytes(base[b], step[b]) for b in range(nb)])
        lens = {}
        for order in range(3):
            res = rice_lengths(zz(deltas(s, order)).reshape(nb, BLOCK // 64, 64), order)
            near_total += res['near']
            lens[order] = res
        rec_len = {v: [1 + glen + uvlen(lens[o][v]) + lens[o][v] for o in range(3)] for v in 'LSP'}
        for b in range(nb):
            flags, rgrid, plen, size = rec_at[(b, c)]
            backend, ordr = (flags >> 4) & 3, flags & 15
            view = ordr == tcz.FLOAT_VIEW
            if not view:
                need(bool(default[b]) == bool((flags >> 6) & 1), f'default grid flag differs at block {b} channel {c}')
                need(rgrid == glen[b], f'grid bytes differ at block {b} channel {c}')
            if backend == tcz.CONST:
                need(not view and np.all(s[b] == 0), f'CONST record with nonzero stream at block {b} channel {c}')
                continue
            w_idx = 7 if view else (6 if backend == tcz.PCODEC else 2 * ordr + (backend == tcz.RICE))
            label = 'FLOAT_VIEW' if view else NAMES[backend]
            for v in 'LSP':
                r = [int(rec_len[v][o][b]) for o in range(3)]
                best = min(r)
                if best < size:
                    gain[v][b, c] = size - best
                    if v == 'L':
                        o = r.index(best)
                        trans[(label, o)] += 1
                        detail.append((size - best, c, b, label, o))
                elif v == 'L' and any(r[o] == size and 2 * o + 1 < w_idx for o in range(3)):
                    ties[label] += 1
        guard(f'channel {c}')
    body = np.array([m for m, _, _ in blocks], dtype=np.int64)
    res = {}
    for v in 'LSP':
        g = gain[v].sum(axis=1)
        saving = g + uvlen(body) - uvlen(body - g)
        res[v] = dict(record_gain=int(g.sum()), block_length_gain=int((uvlen(body) - uvlen(body - g)).sum()),
                      total=int(saving.sum()), pct=100 * int(saving.sum()) / len(raw), records_changed=int((gain[v] > 0).sum()))
    by_col = collections.Counter()
    for gval, c, b, _, _ in detail:
        by_col[keys[c][0]] += gval
    gains = np.array([d[0] for d in detail]) if detail else np.zeros(0, dtype=np.int64)
    by_kind = collections.Counter()
    for gval, c, *_ in detail:
        by_kind['main' if keys[c][1] < 0 else 'extra'] += gval
    log.update(
        file_bytes=len(raw), variants=res, near_power_of_two_groups=near_total,
        transitions={f'{k[0]}->Rice{k[1]}': dict(records=n, bytes=sum(d[0] for d in detail if (d[3], d[4]) == k))
                     for k, n in sorted(trans.items())},
        equal_size_switches_under_old_priority=dict(ties),
        small_gains=dict(records_1_2B=int(((gains >= 1) & (gains <= 2)).sum()),
                         bytes_1_2B=int(gains[(gains >= 1) & (gains <= 2)].sum())),
        gain_quantiles=np.percentile(gains, [0, 25, 50, 75, 90, 99, 100]).tolist() if len(gains) else [],
        columns_with_gain=len(by_col), top_columns=by_col.most_common(15),
        gain_by_channel_kind=dict(by_kind),
        top_records=[dict(bytes=int(d[0]), channel=int(d[1]), column=keys[d[1]][0], block=int(d[2]), from_=d[3],
                          to_order=int(d[4])) for d in sorted(detail, reverse=True)[:15]])


def main(binary: Path, udir: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    work = out / 'work'
    work.mkdir()
    log, t0 = dict(python=sys.version, numpy=np.__version__, block=BLOCK, stage='start'), time.perf_counter()
    try:
        need(sha(binary.read_bytes()) == BIN_SHA, 'binary hash differs')
        u = (udir / 'U.tcz').read_bytes()
        need(sha(u) == U_SHA, 'U.tcz hash differs')
        receipt = json.loads((udir / 'RECEIPT.json').read_text())
        need(receipt['sha256'] == U_SHA and receipt['binary_sha256'] == BIN_SHA and receipt['test_tczd_sha256'] == TCZD_SHA,
             'RECEIPT differs')
        log['stage'] = 'decode U'
        log['decode_u'] = run(binary, ['decode', udir / 'U.tcz', work / 'test.tczd'])
        need(sha((work / 'test.tczd').read_bytes()) == TCZD_SHA, 'decoded TCZD hash differs from log.json')
        hu = parse(u)
        need(hu['plan'] == {} and hu['options'] == 0 and hu['rows'] == ROWS, 'U is not the expected zero-plan file')
        guard('decode U')

        log['stage'] = 'encode C256'
        log['encode'] = run(binary, ['encode', work / 'test.tczd', out / 'C256.tcz', '--block-rows', BLOCK, '--level', 19])
        c256 = (out / 'C256.tcz').read_bytes()
        log['decode_c256'] = run(binary, ['decode', out / 'C256.tcz', work / 'back.tczd'])
        need(sha((work / 'back.tczd').read_bytes()) == TCZD_SHA, 'C256 Rust round trip differs')
        (work / 'back.tczd').unlink()
        h = parse(c256)
        need(h['rows'] == ROWS and h['ncols'] == NCOLS and h['nint'] == NINT and h['plan'] == {} and h['options'] == 0
             and h['block_rows'] == BLOCK, 'C256 header differs from expectations')
        need(h['types'] == hu['types'], 'column types of C256 differ from U: stop before analysis')
        receipt = dict(file='C256.tcz', bytes=len(c256), sha256=sha(c256), binary_sha256=BIN_SHA, source='U.tcz ' + U_SHA,
                       test_tczd_sha256=TCZD_SHA, command='tcz encode test.tczd C256.tcz --block-rows 256 --level 19',
                       rust_roundtrip=True)
        (out / 'RECEIPT.json').write_text(json.dumps(receipt, indent=1))
        (out / 'C256.tcz').chmod(0o444)
        log.update(c256=receipt, header_bytes=h['start'], grids_differ_from_u=sum(a != b for a, b in zip(h['grids'], hu['grids'])))
        guard('encode')

        log['stage'] = 'parse C256'
        t = cpu()
        blocks, internal = records(c256, h, True)
        balance = h['start'] + sum(int(uvlen(m)) + m for m, _, _ in blocks)
        need(balance == len(c256), 'byte balance of C256 does not close')
        for m, rows, items in blocks:
            need(m == int(uvlen(rows)) + sum(1 + len(g) + int(uvlen(len(p))) + len(p) for _, _, g, p in items), 'block balance')
        cols = tcz_rs.read_plain(work / 'test.tczd')
        extra = iter(range(h['ncols'], h['nint']))
        for i, (k, e, d, f) in enumerate(h['types']):
            back = tcz.flt.from_ints(k, e, d, f, internal[:, i], [internal[:, next(extra)] for _ in range(tcz.flt.n_extras(k, f))])
            need(np.array_equal(np.asarray(back).view('u8'), np.asarray(cols[i]).view('u8')), f'Python internal decode differs, column {i}')
        del cols
        (work / 'test.tczd').unlink()
        counts = collections.Counter(('FLOAT_VIEW' if f & 15 == 8 else NAMES[(f >> 4) & 3]) for _, _, items in blocks for _, f, _, _ in items)
        log.update(parse_cpu_s=round(cpu() - t, 2), blocks=len(blocks), records=sum(len(i) for *_, i in blocks),
                   winners=dict(counts), small_records_le_39=sum(1 + len(g) + int(uvlen(len(p))) + len(p) <= 39
                                                                 for _, _, items in blocks for _, f, g, p in items if (f >> 4) & 3))
        log['selfcheck_c256'] = check_rice(blocks, internal, h, 'C256')
        guard('parse')

        log['stage'] = 'U self-check'
        ublocks, uint = records(u, hu, True)
        log['selfcheck_u'] = check_rice(ublocks, uint, hu, 'U')
        need(log['selfcheck_u']['rice_records_checked'] == 101, 'U should hold 101 Rice records')
        del uint, ublocks
        guard('U self-check')

        log['stage'] = 'analyse'
        t = cpu()
        analyse(c256, h, blocks, internal, log)
        log.update(analyse_cpu_s=round(cpu() - t, 2), stage='done', ok=True)
    except Exception as exc:
        log.update(ok=False, stop=f'{type(exc).__name__}: {exc}'[:400])
    for f in ('test.tczd', 'back.tczd'):
        (work / f).unlink(missing_ok=True)
    log.update(cpu_s=round(cpu(), 2), wall_s=round(time.perf_counter() - t0, 2),
               peak_rss_self_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
               peak_rss_children_bytes=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024)
    (out / 'log.json').write_text(json.dumps(log, indent=1, default=int))
    print(json.dumps(dict(ok=log['ok'], stop=log.get('stop'), cpu_s=log['cpu_s'], L=log.get('variants', {}).get('L'))))
    if not log['ok']:
        sys.exit(2)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('binary', type=Path)
    p.add_argument('udir', type=Path)
    p.add_argument('out', type=Path)
    a = p.parse_args()
    main(a.binary, a.udir, a.out)
