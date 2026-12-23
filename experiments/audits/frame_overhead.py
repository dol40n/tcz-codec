"""Framing overhead of standalone Pcodec payloads: read-only diagnostics of the unchanged ALL-DIRECT.tcz and MIX38.tcz (Elec321, B=256).

Every PCODEC payload is parsed field by field as a pco 1.1.0 standalone file, its body is decoded with the stock wrapped
API and compared bit for bit with the standalone decode, and the standalone bytes are rebuilt from the parsed fields
and the body. Sizes of wrapped and directory layouts are arithmetic on these exact lengths: no new archive, no new
format, no recompression. Usage: python -B -m experiments.audits.frame_overhead MIX38_OUT_DIR OUT_DIR
"""
import argparse
import json
import resource
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pcodec
from pcodec import standalone as st
from pcodec import wrapped

from src import tcz
from src import tcz_float as flt
from experiments.audits.rice_width import cpu, need, parse, records, sha

SHA = {'ALL-DIRECT.tcz': '8261395eec6cf32dfc70223f138dc591ecc30fca730fa731ac784c3ff2624d4a',
       'MIX38.tcz': '52e210ecb525ccee8621a748ab30da90c32bbba2f4bef4711742a1e21ddb23a8',
       'RECEIPT-ALL-DIRECT.json': 'e0aedaa8b8bedf3c1176eb3aaf9159799b8d1f0f378e501bc3d2431852fa378f',
       'RECEIPT-MIX38.json': '26283e22d30355c8b458f76fc5dd776e798ac3b36a5b314ac63e5634dd17b2fb',
       'keep38.json': '1a9e0a60e163a6d95c25ed555a33abb7ea52ccceee972b51a2e012d3a2b3de4b',
       'keep38_gains.json': '776d686d08b121715084f9a02ca790b995c56d5c663389520a8b8cf687acb704',
       'log.json': '72f4e578c63d962191b7f972f727287770e13ce446b0c9bbe40b3d4fa9ad44d4'}
ROWS, BLOCK, NCOLS, NKEEP, CPU_LIMIT = 65536, 256, 335, 38, 120
HEADS = {'ALL-DIRECT': 1353, 'MIX38': 1511}
MAGIC, STANDALONE_VERSION, VARINT_POWER_BITS = b'pco!', 3, 6
DTYPE = {'f64': 6, 'i64': 4}
VIEW_FLAGS = 1 << 6 | tcz.PCODEC << 4 | tcz.FLOAT_VIEW
INT_FLAGS = 1 << 6 | tcz.PCODEC << 4
DIRECT_ROLES = ('time', 'view297', 'view38')


def uv(n: int) -> int:
    return 1 if n < 1 << 7 else 2 if n < 1 << 14 else 3 if n < 1 << 21 else 4 if n < 1 << 28 else 5


def varint(n: int) -> bytes:
    power = 1 if n == 0 else n.bit_length()
    word, bits = (power - 1) | (n << VARINT_POWER_BITS), VARINT_POWER_BITS + power
    return word.to_bytes((bits + 7) // 8, 'little')


def read_varint(p: bytes, at: int) -> tuple[int, int]:
    first = p[at] & 63
    power = first + 1
    nbytes = (VARINT_POWER_BITS + power + 7) // 8
    word = int.from_bytes(p[at:at + nbytes], 'little')
    n = (word >> VARINT_POWER_BITS) & ((1 << power) - 1)
    need(word >> (VARINT_POWER_BITS + power) == 0, 'non-zero padding after n_hint')
    return n, at + nbytes


def audit_payload(p: bytes, dtype: str, rows: int, seen: dict) -> int:
    need(len(p) > 15 and p[:4] == MAGIC, 'magic')
    need(p[4] == STANDALONE_VERSION, f'standalone version {p[4]}')
    uniform = p[5]
    need(uniform in (0, DTYPE[dtype]), f'uniform type {uniform}')
    seen['uniform'][uniform] += 1
    n_hint, at = read_varint(p, 6)
    need(n_hint == rows, f'n_hint {n_hint} != rows {rows}')
    fd, k = wrapped.FileDecompressor.new(p[at:])
    version = bytes(p[at:at + k])
    need(k == 2, f'wrapped version takes {k} bytes')
    seen['version'][version.hex()] += 1
    at += k
    need(p[at] == DTYPE[dtype], f'chunk dtype byte {p[at]} for {dtype}')
    n = int.from_bytes(p[at + 1:at + 4], 'little') + 1
    need(n == rows, f'chunk n {n} != rows {rows}')
    body0 = at + 4
    cd, m = fd.chunk_decompressor(p[body0:], dtype)
    dst = np.empty(rows, dtype=np.float64 if dtype == 'f64' else np.int64)
    progress, r = cd.read_page_into(p[body0 + m:], rows, dst)
    need(progress.n_processed == rows and progress.finished, 'page not finished with exactly n values')
    end = body0 + m + r
    need(end == len(p) - 1 and p[end] == 0, 'not exactly one chunk and one terminator byte')
    ref = np.asarray(st.simple_decompress(p))
    need(ref.dtype == dst.dtype and ref.shape == (rows,) and np.array_equal(ref.view(np.int64), dst.view(np.int64)),
         'wrapped decode differs from standalone decode')
    rebuilt = MAGIC + bytes([STANDALONE_VERSION, uniform]) + varint(n_hint) + version + bytes([DTYPE[dtype]]) + \
        (n - 1).to_bytes(3, 'little') + p[body0:end] + b'\x00'
    need(rebuilt == p, 'rebuilt standalone bytes differ')
    seen['removed'][len(p) - (end - body0)] += 1
    seen['meta_page'] += 1
    return end - body0


def role_of(c: int, ncols: int, keep: set, file: str) -> str:
    if c >= ncols:
        return 'R'
    if c == 0:
        return 'time'
    if c in keep:
        return 'K' if file == 'MIX38' else 'view38'
    return 'view297'


def scan(name: str, raw: bytes, keep: list, receipt: dict) -> dict:
    h = parse(raw)
    need(h['rows'] == ROWS and h['block_rows'] == BLOCK and h['ncols'] == NCOLS and h['plan'] == {} and
         h['options'] == 0 and h['start'] == HEADS[name] == receipt['header_bytes'], f'{name} header')
    keepset, nk = set(keep), (len(keep) if name == 'MIX38' else 0)
    need(h['nint'] == NCOLS + nk, f'{name} channels')
    for c, (kind, exp, div, fl) in enumerate(h['types']):
        if c in keepset and name == 'MIX38':
            need(kind == tcz.FLOAT_SCALED and fl == flt.HAS_CORR, f'{name} KEEP column {c} type')
        else:
            need((kind, exp, div, fl) == ((tcz.INT if c == 0 else tcz.FLOAT_BITS), 0, 1, 0) and
                 h['grids'][c] == (0, 1), f'{name} direct column {c} type or grid')
    need(all(s >= 1 for _, s in h['grids']), f'{name} grid step')
    extra = {NCOLS + i: c for i, c in enumerate(keep)} if name == 'MIX38' else {}
    blocks, _ = records(raw, h, False)
    need(len(blocks) == ROWS // BLOCK, f'{name} block count')
    need(h['start'] + sum(uv(m) + m for m, _, _ in blocks) == len(raw) == receipt['bytes'], f'{name} file balance')
    need(sum(uv(m) for m, _, _ in blocks) == receipt['block_framing'] and sum(m for m, _, _ in blocks) ==
         receipt['block_bodies'], f'{name} receipt balance')
    seen = dict(uniform=Counter(), version=Counter(), removed=Counter(), meta_page=0)
    recs, flags_by_ch, full = [], {}, True
    for b, (m, rows, items) in enumerate(blocks):
        full &= rows == BLOCK
        need(m == uv(rows) + sum(1 + len(g) + uv(len(p)) + len(p) for _, _, g, p in items), f'{name} block {b} balance')
        need([c for c, _, _, _ in items] == list(range(h['nint'])), f'{name} block {b} channel order')
        for c, fl, g, p in items:
            role = role_of(c, NCOLS, keepset, name)
            col = extra.get(c, c)
            flags_by_ch.setdefault(c, set()).add(fl)
            backend, order, default = (fl >> 4) & 3, fl & 15, (fl >> 6) & 1
            if role in DIRECT_ROLES:
                need(fl == (INT_FLAGS if role == 'time' else VIEW_FLAGS) and not g, f'{name} direct flags {c}/{b}')
            w = None
            if backend == tcz.PCODEC:
                dtype = 'f64' if order == tcz.FLOAT_VIEW else 'i64'
                w = audit_payload(p, dtype, rows, seen)
            recs.append(dict(b=b, c=c, col=col, role=role, backend=backend, order=order, default=default,
                             grid=len(g), p=len(p), w=w))
    return dict(h=h, blocks=blocks, recs=recs, seen=seen, flags_by_ch=flags_by_ch, full=full)


def sizes(name: str, s: dict, wrap_roles: tuple, directory: bool) -> dict:
    h, total_head = s['h'], s['h']['start']
    ndirect_cols = sum(1 for c in range(NCOLS) if s['h']['types'][c][0] != tcz.FLOAT_SCALED)
    if directory:
        total_head -= 3 * ndirect_cols
    body = Counter()
    for r in s['recs']:
        p = r['w'] if (r['w'] is not None and r['role'] in wrap_roles) else r['p']
        if directory and r['role'] in DIRECT_ROLES:
            body[r['b']] += 2 + p
        else:
            body[r['b']] += 1 + r['grid'] + uv(p) + p
    for b, (_, rows, _) in enumerate(s['blocks']):
        body[b] += 0 if directory else uv(rows)
    framing = sum(uv(v) for v in body.values())
    total = total_head + framing + sum(body.values()) + (2 if wrap_roles else 0)
    return dict(total=total, header=total_head, block_framing=framing, bodies=sum(body.values()),
                min_body=min(body.values()), max_body=max(body.values()))


def directory_limits(s: dict, use_w: bool) -> dict:
    out = dict(max_len=0, max_first7_of_group8=0, max_any7=0, max_tail=0, tail_records=0, groups8=0)
    per_block = [[] for _ in s['blocks']]
    for r in s['recs']:
        if r['role'] in DIRECT_ROLES:
            per_block[r['b']].append(r['w'] if use_w else r['p'])
    for ls in per_block:
        out['max_len'] = max(out['max_len'], max(ls))
        full8 = len(ls) // 8 * 8
        out['groups8'] = full8 // 8
        out['max_first7_of_group8'] = max([out['max_first7_of_group8']] + [sum(ls[i:i + 7]) for i in range(0, full8, 8)])
        out['max_any7'] = max([out['max_any7']] + [sum(ls[i:i + 7]) for i in range(len(ls) - 6)])
        out['tail_records'] = len(ls) - full8
        out['max_tail'] = max(out['max_tail'], sum(ls[full8:]))
    out['fits_14bit_offsets'] = out['max_first7_of_group8'] < 1 << 14
    out['fits_u16_tail'] = out['max_tail'] < 1 << 16
    return out


def account(name: str, s: dict) -> dict:
    recs = s['recs']
    by_role = {}
    for role in sorted({r['role'] for r in recs}):
        rs = [r for r in recs if r['role'] == role]
        pc = [r for r in rs if r['w'] is not None]
        by_role[role] = dict(
            records=len(rs), backends=dict(Counter(['CONST', 'ZSTD', 'PCODEC', 'RICE'][r['backend']] for r in rs)),
            pcodec=len(pc), removed_fields=sum(r['p'] - r['w'] for r in pc),
            payload=sum(r['p'] for r in pc), wrapped=sum(r['w'] for r in pc),
            uvlen_change=sum(uv(r['w']) - uv(r['p']) for r in pc),
            hist=dict(lt128=sum(r['p'] < 128 for r in pc), p128_142=sum(128 <= r['p'] <= 142 for r in pc),
                      ge143=sum(r['p'] >= 143 for r in pc)),
            default_grid=sum(r['default'] for r in rs), local_grid_bytes=sum(r['grid'] for r in rs))
    chans = s['flags_by_ch']
    const_flag = sum(len(v) == 1 for v in chans.values())
    const_cols = sum(len(chans[c]) == 1 for c in range(NCOLS))
    direct = [r for r in recs if r['role'] in DIRECT_ROLES]
    pc_all = ('time', 'view297', 'view38', 'K', 'R')
    out = dict(
        by_role=by_role, seen={k: (dict(v) if isinstance(v, Counter) else v) for k, v in s['seen'].items()},
        channels=len(chans), channels_constant_flag=const_flag, main_columns_constant_flag=const_cols,
        records=len(recs), default_grid_records=sum(r['default'] for r in recs), all_blocks_full=s['full'],
        direct_records=len(direct), direct_derivable_from_profile=bool(direct) and all(
            len(chans[c]) == 1 for c in range(NCOLS) if s['h']['types'][c][0] != tcz.FLOAT_SCALED),
        old=sizes(name, s, (), False),
        w1_direct=sizes(name, s, DIRECT_ROLES, False), w1_all=sizes(name, s, pc_all, False),
        model_a=sizes(name, s, (), True), model_b=sizes(name, s, DIRECT_ROLES, True), model_c=sizes(name, s, pc_all, True),
        directory_payload=directory_limits(s, False), directory_wrapped=directory_limits(s, True))
    need(out['old']['total'] == s['h']['start'] + sum(uv(m) + m for m, _, _ in s['blocks']), f'{name} old size model')
    return out


def controls(ad: dict, s: dict) -> dict:
    direct = [r for r in s['recs'] if r['role'] in DIRECT_ROLES]
    n, sp, sw = len(direct), sum(r['p'] for r in direct), sum(r['w'] for r in direct)
    same_access = ad['model_a']['header'] + ad['model_a']['block_framing']
    return dict(n=n, payload=sp, wrapped=sw, u32=sp + 4 * n, u16=sp + 2 * n, u32_w1=sw + 4 * n + 2, u16_w1=sw + 2 * n + 2,
                same_access_bytes=same_access, u16_same_access=sp + 2 * n + same_access,
                u16_w1_same_access=sw + 2 * n + 2 + same_access)


def main(src: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    log, t0 = dict(python=sys.version, numpy=np.__version__, pcodec=pcodec.__version__), time.perf_counter()
    try:
        need(pcodec.__version__ == '1.1.0', 'Pcodec version differs')
        for f, hsh in SHA.items():
            need(sha((src / f).read_bytes()) == hsh, f'{f} hash differs')
        keep = json.loads((src / 'keep38.json').read_text())['columns']
        need(len(keep) == NKEEP, 'KEEP38 size')
        res = {}
        for name in ('ALL-DIRECT', 'MIX38'):
            receipt = json.loads((src / f'RECEIPT-{name}.json').read_text())
            raw = (src / f'{name}.tcz').read_bytes()
            need(receipt['sha256'] == SHA[f'{name}.tcz'] and receipt['bytes'] == len(raw), f'{name} receipt')
            t = cpu()
            s = scan(name, raw, keep, receipt)
            res[name] = account(name, s)
            res[name]['cpu_s'] = round(cpu() - t, 2)
            if name == 'ALL-DIRECT':
                res['controls'] = controls(res[name], s)
                ad_recs = {(r['b'], r['c']): r for r in s['recs']}
            else:
                common = [r for r in s['recs'] if r['role'] in DIRECT_ROLES]
                need(all(ad_recs[(r['b'], r['c'])]['p'] == r['p'] and ad_recs[(r['b'], r['c'])]['w'] == r['w']
                         for r in common), 'common records differ between files')
                res['common_records_checked'] = len(common)
            del s, raw
            need(cpu() <= CPU_LIMIT, f'CPU limit {CPU_LIMIT} s exceeded')
        a, m = res['ALL-DIRECT'], res['MIX38']
        res['mix_minus_all_direct'] = {k: m[k]['total'] - a[k]['total']
                                       for k in ('old', 'w1_direct', 'w1_all', 'model_a', 'model_b', 'model_c')}
        c = res['controls']
        res['mix_minus_controls'] = {k: {v: m[k]['total'] - c[v] for v in ('u16', 'u32', 'u16_w1', 'u32_w1',
                                                                             'u16_same_access', 'u16_w1_same_access')}
                                     for k in ('old', 'w1_direct', 'w1_all', 'model_a', 'model_b', 'model_c')}
        log['result'] = res
        log['ok'] = True
    except Exception as exc:
        log.update(ok=False, stop=f'{type(exc).__name__}: {exc}'[:400])
    log.update(cpu_s=round(cpu(), 2), wall_s=round(time.perf_counter() - t0, 2),
               peak_rss_self_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)
    (out / 'log.json').write_text(json.dumps(log, indent=1, default=int))
    print(json.dumps(dict(ok=log['ok'], stop=log.get('stop'), cpu_s=log['cpu_s'])))
    if not log['ok']:
        sys.exit(2)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src', type=Path)
    ap.add_argument('out', type=Path)
    a = ap.parse_args()
    main(a.src, a.out)
