"""Block probe: does the raw-bits probe on the first B=256 rows pay off on Elec321, against C256, against F210
(all 210 scaled+corr columns as raw bits, no extra probe) and against direct Pcodec.

One stock Rust encode (F210, template with C256 types except the 210 set to FLOAT_BITS). Every other variant is a
layout of stock records of C256 and F210: a chosen column takes all its records, its type and its header grid from F210,
the others from C256. Frozen competitors; not a claim that an independent encode with the probe writes the same file.
Usage: python -B -m experiments.audits.block_probe BINARY CARGO_LOCK C256_DIR U_DIR COST_JSON OUT_DIR
"""
import argparse
import collections
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pcodec
from pcodec import standalone as pco

from src import tcz, tcz_rs
from src import tcz_float as flt
from experiments.audits.rice_width import Stop, cpu, need, parse, records, run, sha, stream_of, uvlen

C256_SHA = '203b2303b193046026ec27f36b23e6da589ac6ecaa866918c8214c8e5bc65ccd'
U_SHA = '69957c86163252bfe54c523f552d7c97c99a4d38a08c2147dd108b9c1b92a653'
BIN_SHA = '34b83cdbbd8407349d0cf9049f0499a9387ed89b9115e229ad6c299c474632dc'
TCZD_SHA = '62c426081b1d4552a394322509f29803000bdce3c5cdb13192ef6b611a13aad7'
BLOCK, ROWS, NCOLS, NINT, NBLOCKS, PREFIX, CPU_LIMIT = 256, 65536, 335, 545, 256, 4096, 300
C256_SIZE, N_SCALED = 51306381, 210
RAW_PREFERENCE = 0.85
CFG = pcodec.ChunkConfig()
SPECIAL = np.array(sorted(flt.SPECIAL_BITS.values()), dtype=np.int64)
PCO_FRAME = 4


class Meter:
    def __init__(self):
        self.calls, self.cpu = collections.Counter(), collections.Counter()

    def comp(self, a: np.ndarray, tag: str) -> bytes:
        t = time.process_time()
        b = pco.simple_compress(np.ascontiguousarray(a), CFG)
        self.calls[tag] += 1
        self.cpu[tag] += time.process_time() - t
        return b

    def exact(self, b: bytes, a: np.ndarray, tag: str) -> bool:
        t = time.process_time()
        back = np.asarray(pco.simple_decompress(b))
        self.calls[tag] += 1
        self.cpu[tag] += time.process_time() - t
        return back.dtype == a.dtype and np.array_equal(back.view(np.int64), np.ascontiguousarray(a).view(np.int64))

    def report(self) -> dict:
        return {k: dict(calls=self.calls[k], cpu_s=round(self.cpu[k], 3)) for k in sorted(self.calls)}


def guard(stage: str) -> None:
    need(cpu() <= CPU_LIMIT, f'CPU limit {CPU_LIMIT} s exceeded at {stage}')


def probe(m: Meter, x, k, corr, chunk: int, tag: str) -> dict:
    lens, unstable_len, unstable_bytes, exact = [0, 0, 0], False, False, True
    for j, arr in enumerate((x, k, corr)):
        for s in range(0, len(arr), chunk):
            a = arr[s:s + chunk]
            p1, p2 = m.comp(a, tag), m.comp(a, tag + ' repeat')
            lens[j] += len(p1)
            unstable_len |= len(p1) != len(p2)
            unstable_bytes |= p1 != p2
            exact &= m.exact(p1, a, tag + ' decode check')
    raw = float(lens[0]) < RAW_PREFERENCE * float(lens[1] + lens[2])
    guards = dict(const_x=bool(np.all(x.view(np.int64) == x.view(np.int64)[0])), const_k=bool(np.all(k == k[0])),
                  zero_corr=not corr.any(), unstable_length=unstable_len, inexact_decode=not exact)
    return dict(x=lens[0], k=lens[1], corr=lens[2], raw=raw, guards=guards, bytes_differ_on_repeat=unstable_bytes,
                chosen=raw and not any(guards.values()))


def header_bytes(rows: int, types: list, grids: list) -> bytes:
    out = bytearray(tcz.MAGIC)
    for v in (rows, BLOCK, len(types), 0):
        tcz.put_uv(out, v)
    for kind, exp, div, flags in types:
        out += bytes([kind, exp])
        if kind == tcz.FLOAT_SCALED:
            tcz.put_uv(out, div)
            out.append(flags)
    tcz.write_plan(out, {})
    for base, step in grids:
        tcz.put_sv(out, base)
        tcz.put_uv(out, step)
    return bytes(out)


def raw_records(blocks) -> list:
    out = []
    for _, rows, items in blocks:
        rec = {}
        for c, flags, grid, payload in items:
            b = bytearray([flags]) + grid
            tcz.put_uv(b, len(payload))
            rec[c] = bytes(b + payload)
        out.append((rows, rec))
    return out


class Layout:
    def __init__(self, h, crec, hf, frec, keys):
        self.h, self.crec, self.hf, self.frec, self.keys = h, crec, hf, frec, keys

    def channels(self, sel: set) -> list:
        ch = [('F', c) if c in sel else ('C', c) for c in range(NCOLS)]
        return ch + [('C', j) for j in range(NCOLS, NINT) if self.keys[j][0] not in sel]

    def head(self, sel: set) -> bytes:
        types = [self.hf['types'][c] if c in sel else self.h['types'][c] for c in range(NCOLS)]
        grids = [(self.hf if a == 'F' else self.h)['grids'][j] for a, j in self.channels(sel)]
        return header_bytes(ROWS, types, grids)

    def bodies(self, sel: set) -> list:
        ch, out = self.channels(sel), []
        for b in range(NBLOCKS):
            rows = self.crec[b][0]
            body = bytearray()
            tcz.put_uv(body, rows)
            for a, j in ch:
                body += (self.frec if a == 'F' else self.crec)[b][1][j]
            out.append(bytes(body))
        return out

    def file(self, sel: set) -> bytes:
        out = bytearray(self.head(sel))
        for body in self.bodies(sel):
            tcz.put_uv(out, len(body))
            out += body
        return bytes(out)

    def parts(self, sel: set) -> dict:
        sizes = [len(b) for b in self.bodies(sel)]
        framed = [int(uvlen(n)) + n for n in sizes]
        head = len(self.head(sel))
        return dict(header=head, block0=framed[0], blocks1_255=sum(framed[1:]), blocks0_15=sum(framed[:16]),
                    blocks16_255=sum(framed[16:]), framing=sum(framed) - sum(sizes), total=head + sum(framed))


def decoded_equal(raw: bytes, cols: list) -> bool:
    back = tcz.decode(raw)
    return len(back) == len(cols) and all(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64))
                                          for a, b in zip(back, cols))


def type_bytes(t) -> int:
    return 2 + (int(uvlen(t[2])) + 1 if t[0] == tcz.FLOAT_SCALED else 0)


def grid_bytes(g) -> int:
    b = bytearray()
    tcz.put_sv(b, int(g[0]))
    tcz.put_uv(b, int(g[1]))
    return len(b)


def main(binary: Path, cargo_lock: Path, cdir: Path, udir: Path, cost_json: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    work = out / 'work'
    work.mkdir()
    log, t0, meter = dict(python=sys.version, numpy=np.__version__, pcodec=pcodec.__version__, stage='start'), \
        time.perf_counter(), Meter()
    stage_cpu = {}

    def mark(name, since):
        stage_cpu[name] = round(cpu() - since, 3)
        guard(name)

    try:
        t = cpu()
        need(sha(binary.read_bytes()) == BIN_SHA, 'binary hash differs')
        lock = cargo_lock.read_text()
        need('name = "pco"\nversion = "1.1.0"' in lock and pcodec.__version__ == '1.1.0', 'Pcodec versions differ')
        c256 = (cdir / 'C256.tcz').read_bytes()
        need(sha(c256) == C256_SHA and len(c256) == C256_SIZE, 'C256 hash differs')
        rc = json.loads((cdir / 'RECEIPT.json').read_text())
        need(rc['sha256'] == C256_SHA and rc['binary_sha256'] == BIN_SHA and rc['test_tczd_sha256'] == TCZD_SHA, 'C256 RECEIPT')
        need(sha((udir / 'U.tcz').read_bytes()) == U_SHA, 'U hash differs')
        ru = json.loads((udir / 'RECEIPT.json').read_text())
        need(ru['sha256'] == U_SHA and ru['binary_sha256'] == BIN_SHA and ru['test_tczd_sha256'] == TCZD_SHA, 'U RECEIPT')
        cost = json.loads(cost_json.read_text())
        log.update(cost_json_sha256=sha(cost_json.read_bytes()), stage='decode C256')
        log['decode_c256'] = run(binary, ['decode', cdir / 'C256.tcz', work / 'test.tczd'])
        need(sha((work / 'test.tczd').read_bytes()) == TCZD_SHA, 'decoded TCZD hash differs')
        h = parse(c256)
        need(h['rows'] == ROWS and h['ncols'] == NCOLS and h['nint'] == NINT and h['plan'] == {} and h['options'] == 0
             and h['block_rows'] == BLOCK, 'C256 header differs from expectations')
        need(header_bytes(ROWS, h['types'], h['grids']) == c256[:h['start']], 'header writer does not reproduce C256')
        cblocks, internal = records(c256, h, True)
        need(len(cblocks) == NBLOCKS, 'C256 block count')
        cols = tcz_rs.read_plain(work / 'test.tczd')
        keys = [(c, -1) for c in range(NCOLS)] + [(c, k) for c, (kind, _, _, f) in enumerate(h['types'])
                                                  for k in range(flt.n_extras(kind, f))]
        extra_of = {c: j for j, (c, k) in enumerate(keys) if k >= 0}
        s210 = [c for c, t in enumerate(h['types']) if t[0] == tcz.FLOAT_SCALED and t[3] == flt.HAS_CORR]
        need(len(s210) == N_SCALED and NINT - NCOLS == N_SCALED and set(extra_of) == set(s210), 'expected 210 scaled+corr columns')
        xs, ks, cs = {}, {}, {}
        for c in s210:
            _, e, d, _ = h['types'][c]
            x = np.asarray(cols[c], dtype=np.float64)
            need(not np.isnan(x).any() and not np.isin(x.view(np.int64), SPECIAL).any(), f'special value in column {c}')
            k, corr = internal[:, c].copy(), internal[:, extra_of[c]].copy()
            k2, corr2 = flt.split(x, e, d)
            need(np.array_equal(k, k2) and np.array_equal(corr, corr2), f'K or corr differ from split, column {c}')
            back = flt.from_ints(tcz.FLOAT_SCALED, e, d, flt.HAS_CORR, k, [corr])
            need(np.array_equal(np.asarray(back).view(np.int64), x.view(np.int64)), f'x not restored, column {c}')
            xs[c], ks[c], cs[c] = x, k, corr
        mark('0 inputs, decode, x/K/corr', t)

        t = cpu()
        log['stage'] = 'A0 types'

        def measure(values, is_float):
            return len(meter.comp(values, 'A0 type rule (Python to_ints)'))

        types_ok = 0
        for c in range(NCOLS):
            mp = flt.to_ints(np.asarray(cols[c]), measure)
            types_ok += (mp.kind, mp.exp, mp.div, mp.flags) == tuple(h['types'][c])
            if c in xs:
                need(np.array_equal(mp.ints, ks[c]) and np.array_equal(mp.extras[0], cs[c]), f'to_ints K/corr differ {c}')
        need(types_ok == NCOLS, f'A0 reproduces {types_ok} of {NCOLS} C256 types')
        mark('0 A0 types (choose_scale + Pcodec)', t)

        t = cpu()
        spot = collections.Counter()
        at = 0
        for b in range(16):
            rows, items = cblocks[b][1], cblocks[b][2]
            for c, flags, grid, payload in items:
                backend, order = (flags >> 4) & 3, flags & 15
                if order == tcz.FLOAT_VIEW:
                    mine = meter.comp(internal[at:at + rows, c].view(np.float64), 'library check FLOAT_VIEW')
                elif backend == tcz.PCODEC:
                    s, _, _ = stream_of(internal[at:at + rows, c][None, :], h['grids'][c])
                    mine = meter.comp(s[0], 'library check Pcodec int')
                else:
                    continue
                kind = 'FLOAT_VIEW' if order == tcz.FLOAT_VIEW else 'Pcodec int'
                spot[(kind, 'same bytes' if mine == payload else ('same length' if len(mine) == len(payload) else 'other length'))] += 1
            at += rows
        log['library_check_blocks_0_15'] = {f'{a}: {b}': n for (a, b), n in sorted(spot.items())}
        del internal
        mark('0 library check', t)

        t = cpu()
        log['stage'] = 'probes'
        sel = {}
        for c in s210:
            x, k, corr = xs[c], ks[c], cs[c]
            sel[c] = dict(A0=probe(meter, x[:PREFIX], k[:PREFIX], corr[:PREFIX], PREFIX, 'A0 1x4096'),
                          B=probe(meter, x[:BLOCK], k[:BLOCK], corr[:BLOCK], BLOCK, 'B 1x256'),
                          B16=probe(meter, x[:PREFIX], k[:PREFIX], corr[:PREFIX], BLOCK, 'B16 16x256'))
        need(not any(v['A0']['raw'] for v in sel.values()), 'A0 1x4096 would choose raw bits for a scaled column')
        bset = sorted(c for c in s210 if sel[c]['B']['chosen'])
        b16set = sorted(c for c in s210 if sel[c]['B16']['chosen'])
        rules = dict(
            B='first 256 rows: Pco(x) < 0.85*(Pco(K)+Pco(corr)), Pcodec 1.1.0 default config; keep the C256 type if x or '
              'K is constant on the probe, corr is zero on it, a repeated compression changes a length, or a probe does '
              'not decode bit for bit',
            B16='first 4096 rows in 16 pieces of 256, sums of Pcodec bytes, same threshold and guards on the 4096 prefix',
            A0='first 4096 rows as one piece (stable free rule), must keep all 210 scaled',
            scope='only the 210 FLOAT_SCALED+corr columns of C256; a chosen column becomes (FLOAT_BITS,0,1,0) whole')
        selection = dict(rules=rules, B=bset, B16=b16set,
                         per_column={str(c): sel[c] for c in s210})
        sj = json.dumps(selection, indent=1, default=bool).encode()
        (out / 'selection.json').write_bytes(sj)
        (out / 'selection.json').chmod(0o444)
        refusals = {v: collections.Counter(g for c in s210 if sel[c][v]['raw'] for g, on in sel[c][v]['guards'].items() if on)
                    for v in ('B', 'B16')}
        log.update(selection_sha256=sha(sj), B_columns=len(bset), B16_columns=len(b16set),
                   raw_before_guards={v: sum(sel[c][v]['raw'] for c in s210) for v in ('A0', 'B', 'B16')},
                   refusals={v: dict(r) for v, r in refusals.items()},
                   refused_columns={v: sum(sel[c][v]['raw'] and not sel[c][v]['chosen'] for c in s210) for v in ('B', 'B16')},
                   bytes_differ_on_repeat={v: sum(sel[c][v]['bytes_differ_on_repeat'] for c in s210) for v in ('A0', 'B', 'B16')},
                   B_and_B16=len(set(bset) & set(b16set)), B_only=len(set(bset) - set(b16set)),
                   B16_only=len(set(b16set) - set(bset)))
        mark('1 probes', t)

        t = cpu()
        log['stage'] = 'F210 encode'
        ftypes = [(tcz.FLOAT_BITS, 0, 1, 0) if c in sel else tuple(h['types'][c]) for c in range(NCOLS)]
        template = header_bytes(0, ftypes, [(0, 1)] * NCOLS)
        ht = parse(template)
        need(ht['types'] == ftypes and ht['nint'] == NCOLS and ht['plan'] == {} and ht['rows'] == 0, 'template check')
        (out / 'template.tcz').write_bytes(template)
        (out / 'template.tcz').chmod(0o444)
        log['template'] = dict(bytes=len(template), sha256=sha(template))
        need(cpu() < CPU_LIMIT - 120, 'budget too small for the encode and its checks')
        log['encode_f210'] = run(binary, ['encode', work / 'test.tczd', out / 'F210.tcz', '--plan-from', out / 'template.tcz',
                                          '--block-rows', BLOCK, '--level', 19])
        need('"plan_dropped": 0' in log['encode_f210']['stdout'], 'plan_dropped is not 0')
        f210 = (out / 'F210.tcz').read_bytes()
        mark('2 F210 encode (Rust child)', t)

        t = cpu()
        log['decode_f210_rust'] = run(binary, ['decode', out / 'F210.tcz', work / 'back.tczd'])
        need(sha((work / 'back.tczd').read_bytes()) == TCZD_SHA, 'F210 Rust round trip differs')
        need(decoded_equal(f210, cols), 'F210 Python decode differs')
        hf = parse(f210)
        need(hf['types'] == ftypes and hf['nint'] == NCOLS and hf['plan'] == {} and hf['options'] == 0
             and hf['rows'] == ROWS, 'F210 header differs')
        (out / 'F210.tcz').chmod(0o444)
        log['f210'] = dict(bytes=len(f210), sha256=sha(f210), rust_roundtrip=True, python_roundtrip=True)
        fblocks, _ = records(f210, hf, False)
        crec, frec = raw_records(cblocks), raw_records(fblocks)
        others = [c for c in range(NCOLS) if c not in sel]
        diff = dict(types=sum(hf['types'][c] != h['types'][c] for c in others),
                    grids=sum(hf['grids'][c] != h['grids'][c] for c in others),
                    records=sum(frec[b][1][c] != crec[b][1][c] for b in range(NBLOCKS) for c in others))
        log['others_125'] = dict(columns=len(others), **diff)
        mark('2 F210 checks', t)

        t = cpu()
        log['stage'] = 'layouts'
        lay = Layout(h, crec, hf, frec, keys)
        need(lay.file(set()) == c256, 'empty choice does not reproduce C256 byte for byte')
        need(lay.file(set(s210)) == f210, 'full choice does not reproduce F210 byte for byte')
        bfile = lay.file(set(bset))
        (out / 'B.tcz').write_bytes(bfile)
        log['decode_b_rust'] = run(binary, ['decode', out / 'B.tcz', work / 'back.tczd'])
        need(sha((work / 'back.tczd').read_bytes()) == TCZD_SHA, 'B Rust round trip differs')
        need(decoded_equal(bfile, cols), 'B Python decode differs')
        (out / 'B.tcz').chmod(0o444)
        b16file = lay.file(set(b16set))
        (work / 'B16.tcz').write_bytes(b16file)
        log['decode_b16_rust'] = run(binary, ['decode', work / 'B16.tcz', work / 'back.tczd'])
        need(sha((work / 'back.tczd').read_bytes()) == TCZD_SHA, 'B16 Rust round trip differs')
        (work / 'B16.tcz').unlink()
        receipt = dict(file='B.tcz', bytes=len(bfile), sha256=sha(bfile), layout_of=dict(C256=C256_SHA, F210=sha(f210)),
                       selection_sha256=sha(sj), binary_sha256=BIN_SHA, test_tczd_sha256=TCZD_SHA, rust_roundtrip=True,
                       python_roundtrip=True, b16=dict(bytes=len(b16file), sha256=sha(b16file), rust_roundtrip=True),
                       note='layout of stock records of C256 and F210, not an independent encode')
        (out / 'RECEIPT.json').write_text(json.dumps(receipt, indent=1))
        log['parts'] = {n: lay.parts(s) for n, s in (('C256', set()), ('F210', set(s210)), ('B', set(bset)),
                                                       ('B16', set(b16set)))}
        mark('3 layouts and checks', t)

        t = cpu()
        cols_out, quad = {}, {v: collections.Counter() for v in ('B', 'B16')}
        names = {0: 'CONST', 1: 'Zstd', 2: 'Pcodec', 3: 'Rice'}
        fw, fwb = collections.Counter(), collections.Counter()
        for c in s210:
            j = extra_of[c]
            cr = np.array([len(crec[b][1][c]) + len(crec[b][1][j]) for b in range(NBLOCKS)])
            fr = np.array([len(frec[b][1][c]) for b in range(NBLOCKS)])
            hc = type_bytes(h['types'][c]) + grid_bytes(h['grids'][c]) + grid_bytes(h['grids'][j])
            hfb = type_bytes(hf['types'][c]) + grid_bytes(hf['grids'][c])
            d = int(cr.sum() - fr.sum()) + hc - hfb
            cols_out[c] = dict(c256_records=int(cr.sum()), f210_records=int(fr.sum()), c256_head=hc, f210_head=hfb,
                               c_minus_f=d, c_minus_f_block0=int(cr[0] - fr[0]), c_minus_f_blocks1_255=int(cr[1:].sum() - fr[1:].sum()),
                               c_minus_f_blocks16_255=int(cr[16:].sum() - fr[16:].sum()), B=c in bset, B16=c in b16set)
            for v, s in (('B', bset), ('B16', b16set)):
                key = ('switched' if c in s else 'kept') + (', F210 smaller' if d > 0 else (', F210 larger' if d < 0 else ', equal'))
                quad[v][key + ' columns'] += 1
                quad[v][key + ' bytes'] += d
            for b in range(NBLOCKS):
                fl = frec[b][1][c][0]
                w = 'FLOAT_VIEW' if fl & 15 == tcz.FLOAT_VIEW else names[(fl >> 4) & 3]
                fw[w] += 1
                fwb[w] += len(frec[b][1][c])
        log['pairs'] = dict(
            sum_c_minus_f=sum(v['c_minus_f'] for v in cols_out.values()),
            records=sum(v['c256_records'] - v['f210_records'] for v in cols_out.values()),
            types=sum(type_bytes(h['types'][c]) - type_bytes(hf['types'][c]) for c in s210),
            header_grids=sum(grid_bytes(h['grids'][c]) + grid_bytes(h['grids'][extra_of[c]]) - grid_bytes(hf['grids'][c])
                             for c in s210),
            columns_f210_smaller=sum(v['c_minus_f'] > 0 for v in cols_out.values()),
            columns_f210_larger=sum(v['c_minus_f'] < 0 for v in cols_out.values()),
            bytes_f210_smaller=sum(v['c_minus_f'] for v in cols_out.values() if v['c_minus_f'] > 0),
            bytes_f210_larger=sum(v['c_minus_f'] for v in cols_out.values() if v['c_minus_f'] < 0),
            f210_main_winners=dict(fw), f210_main_winner_bytes=dict(fwb),
            choice_vs_pairs={v: dict(q) for v, q in quad.items()})
        p, pr = log['parts'], log['pairs']
        need(p['C256']['header'] - p['F210']['header'] == pr['types'] + pr['header_grids'], 'header balance')
        for v, s in (('C256', set()), ('B', set(bset)), ('B16', set(b16set))):
            kept = sum(cols_out[c]['c_minus_f'] for c in s210 if c not in s)
            need(p[v]['total'] - p['F210']['total'] == kept + p[v]['framing'] - p['F210']['framing'],
                 f'{v} - F210 balance does not close')
        mark('4 pairs', t)

        t = cpu()
        log['stage'] = 'direct Pcodec'
        same_view, view_n = 0, 0
        for c in s210:
            n = 0
            for b in range(NBLOCKS):
                p1 = meter.comp(xs[c][b * BLOCK:(b + 1) * BLOCK], 'direct Pcodec 210x256 blocks')
                n += len(p1) + PCO_FRAME
                r = frec[b][1][c]
                if r[0] & 15 == tcz.FLOAT_VIEW:
                    view_n += 1
                    same_view += r.endswith(p1) and len(r) - len(p1) <= 4
            cols_out[c]['pco_plus_frame'] = n
            cols_out[c]['pco_cost_json'] = cost['columns_detail'][str(c)]['pco_float'] + PCO_FRAME * NBLOCKS
        mine = sum(v['pco_plus_frame'] for v in cols_out.values())
        old = sum(v['pco_cost_json'] for v in cols_out.values())
        log['direct_pcodec'] = dict(
            local_210=mine, cost_json_210=old, columns_equal_to_cost_json=sum(v['pco_plus_frame'] == v['pco_cost_json']
                                                                             for v in cols_out.values()),
            n2_all_335_cost_json=cost['pco_bytes'], all_335_with_local_210=cost['pco_bytes'] - old + mine,
            f210_float_view_records=view_n, float_view_payload_equal_direct=same_view,
            f210_210_records=sum(v['f210_records'] for v in cols_out.values()),
            c256_210_records=sum(v['c256_records'] for v in cols_out.values()))
        (out / 'columns.json').write_text(json.dumps({str(c): v for c, v in cols_out.items()}, indent=1, default=int))
        mark('5 direct Pcodec', t)
        log.update(stage='done', ok=True)
    except Exception as exc:
        log.update(ok=False, stop=f'{type(exc).__name__}: {exc}'[:400])
    for f in ('test.tczd', 'back.tczd', 'B16.tcz'):
        (work / f).unlink(missing_ok=True)
    log.update(stage_cpu_s=stage_cpu, pcodec_calls=meter.report(), cpu_s=round(cpu(), 2),
               wall_s=round(time.perf_counter() - t0, 2),
               peak_rss_self_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
               peak_rss_children_bytes=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024)
    (out / 'log.json').write_text(json.dumps(log, indent=1, default=int))
    print(json.dumps(dict(ok=log['ok'], stop=log.get('stop'), cpu_s=log['cpu_s'], parts=log.get('parts'))))
    if not log['ok']:
        sys.exit(2)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('binary', 'cargo_lock', 'c256_dir', 'u_dir', 'cost_json', 'out'):
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    main(a.binary, a.cargo_lock, a.c256_dir, a.u_dir, a.cost_json, a.out)
