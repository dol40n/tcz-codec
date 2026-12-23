"""Fast encoder modes: verify encoded files against reference data."""
import json
import resource
import sys
from pathlib import Path

import numpy as np
from pcodec import standalone as st

from src import tcz, tcz_rs
from experiments.audits.block_probe import decoded_equal
from experiments.audits.rice_width import parse, records, sha

SHA = {'tczd': '62c426081b1d4552a394322509f29803000bdce3c5cdb13192ef6b611a13aad7',
       'ALL-DIRECT.tcz': '8261395eec6cf32dfc70223f138dc591ecc30fca730fa731ac784c3ff2624d4a',
       'MIX38.tcz': '52e210ecb525ccee8621a748ab30da90c32bbba2f4bef4711742a1e21ddb23a8',
       'RECEIPT-ALL-DIRECT.json': 'e0aedaa8b8bedf3c1176eb3aaf9159799b8d1f0f378e501bc3d2431852fa378f',
       'RECEIPT-MIX38.json': '26283e22d30355c8b458f76fc5dd776e798ac3b36a5b314ac63e5634dd17b2fb',
       'keep38.json': '1a9e0a60e163a6d95c25ed555a33abb7ea52ccceee972b51a2e012d3a2b3de4b',
       'selection.json': '50b4d3a3fb46d1a7dcf8ef6b29ab8fa113e6a92089e64b08cd22203638db2d7b'}
MARGINAL_REMOVED = [11, 74, 150, 231, 263, 295]
ORIENT = {'d': 43570281, 'mix38': 42964882, 'mix32': 42852870}
MODES = ('d', 'mix38', 'mix32')


def cpu() -> float:
    s = resource.getrusage(resource.RUSAGE_SELF)
    return round(s.ru_utime + s.ru_stime, 3)


def uv(n: int) -> int:
    return 1 if n < 1 << 7 else 2 if n < 1 << 14 else 3 if n < 1 << 21 else 4 if n < 1 << 28 else 5


def keyed(raw: bytes) -> dict:
    h = parse(raw)
    owner, at = {}, h['ncols']
    for c, (k, _, _, f) in enumerate(h['types']):
        for j in range(tcz.flt.n_extras(k, f)):
            owner[at] = (c, f'extra{j}')
            at += 1
    key = lambda ch: (ch, 'main') if ch < h['ncols'] else owner[ch]
    blocks, _ = records(raw, h, False)
    rec, total = {}, h['start']
    for b, (m, rows, items) in enumerate(blocks):
        body = uv(rows) + sum(1 + len(g) + uv(len(p)) + len(p) for _, _, g, p in items)
        assert body == m, f'block {b} body length'
        assert [ch for ch, _, _, _ in items] == list(range(h['nint'])), f'block {b} channel order'
        total += uv(m) + m
        for ch, fl, g, p in items:
            rec[(b,) + key(ch)] = (fl, bytes(g), bytes(p))
    assert total == len(raw), 'file balance'
    grids = {key(ch): tuple(g) for ch, g in enumerate(h['grids'])}
    return dict(h=h, rec=rec, grids=grids, rows=[r for _, r, _ in blocks], bodies=[m for m, _, _ in blocks])


def same_values(a: tuple, b: tuple) -> bool:
    if a[0] != b[0] or a[1] != b[1] or (a[0] >> 4) & 3 != tcz.PCODEC:
        return False
    return np.array_equal(np.asarray(st.simple_decompress(a[2])).view(np.int64),
                          np.asarray(st.simple_decompress(b[2])).view(np.int64))


def compare(new: dict, src_of, refs: dict) -> dict:
    hn, out = new['h'], dict(records=0, equal=0, pco_same_values=[], other=[], types_differ=[], grids_differ=[],
                              missing_in_new=0)
    for c, t in enumerate(hn['types']):
        if tuple(t) != tuple(refs[src_of(c)]['h']['types'][c]):
            out['types_differ'].append(c)
    for (c, role), g in new['grids'].items():
        if refs[src_of(c)]['grids'].get((c, role)) != g:
            out['grids_differ'].append([c, role])
    for k, r in new['rec'].items():
        out['records'] += 1
        ref = refs[src_of(k[1])]['rec'].get(k)
        if ref == r:
            out['equal'] += 1
        elif ref is not None and same_values(r, ref):
            out['pco_same_values'].append([k[0], k[1], k[2], len(r[2]), len(ref[2])])
        else:
            out['other'].append([k[0], k[1], k[2], None if ref is None else len(ref[2]), len(r[2])])
    for name in set(src_of(c) for c in range(hn['ncols'])):
        cols = {c for c in range(hn['ncols']) if src_of(c) == name}
        out['missing_in_new'] += sum(1 for k in refs[name]['rec'] if k[1] in cols and k not in new['rec'])
    out['header_fields_equal'] = {f: hn[f] == refs[src_of(0)]['h'][f] for f in ('rows', 'block_rows', 'ncols', 'options', 'plan')}
    out['ok'] = (not out['types_differ'] and not out['grids_differ'] and not out['other'] and not out['missing_in_new']
                 and all(out['header_fields_equal'].values()))
    out['pco_same_values_count'] = len(out['pco_same_values'])
    for f in ('pco_same_values', 'other'):
        out[f] = out[f][:50]
    return out


def synth(tczd: Path, files: list) -> None:
    cols = tcz_rs.read_plain(tczd)
    res = {Path(f).name: decoded_equal(Path(f).read_bytes(), cols) for f in files}
    print(json.dumps(dict(python_decode_equal=res, cpu_s=cpu())))
    sys.exit(0 if all(res.values()) else 2)


def main(tczd: Path, outdir: Path, refdir: Path, selection: Path, result: Path) -> None:
    res = dict(hashes={})
    for name, path in (('tczd', tczd), ('selection.json', selection), *[(n, refdir / n) for n in SHA if n.endswith(('.tcz', 'RECEIPT-ALL-DIRECT.json', 'RECEIPT-MIX38.json', 'keep38.json'))]):
        res['hashes'][name] = sha(path.read_bytes()) == SHA[name]
    assert all(res['hashes'].values()), res['hashes']
    cols = tcz_rs.read_plain(tczd)
    raw = {m: (outdir / f'{m}.tcz').read_bytes() for m in MODES}
    res['python_decode_equal'] = {m: decoded_equal(raw[m], cols) for m in MODES}
    res['cpu_after_python_decode'] = cpu()
    res['bytes'] = {m: len(raw[m]) for m in MODES}
    res['sha256'] = {m: sha(raw[m]) for m in MODES}
    res['minus_orientation'] = {m: len(raw[m]) - ORIENT[m] for m in MODES}
    refs = {n: keyed((refdir / f'{n}.tcz').read_bytes()) for n in ('ALL-DIRECT', 'MIX38')}
    new = {m: keyed(raw[m]) for m in MODES}
    res['d_vs_all_direct'] = dict(identical=raw['d'] == (refdir / 'ALL-DIRECT.tcz').read_bytes(),
                                  keyed=compare(new['d'], lambda c: 'ALL-DIRECT', refs))
    res['mix38_vs_mix38'] = dict(identical=raw['mix38'] == (refdir / 'MIX38.tcz').read_bytes(),
                                 keyed=compare(new['mix38'], lambda c: 'MIX38', refs))
    pair32 = {c for c, t in enumerate(new['mix32']['h']['types']) if t[0] == tcz.FLOAT_SCALED}
    res['mix32_by_key'] = compare(new['mix32'], lambda c: 'MIX38' if c in pair32 else 'ALL-DIRECT', refs)
    res['cpu_after_compare'] = cpu()

    keep38 = json.loads((refdir / 'keep38.json').read_text())['columns']
    per = json.loads(selection.read_text())['per_column']
    logs = {m: json.loads((outdir / f'{m}.log.json').read_text()) for m in MODES}
    pairs = {m: sorted(d['column'] for d in logs[m]['decisions'] if d['pair']) for m in MODES}
    cand = {m: sorted(d['column'] for d in logs[m]['decisions'] if d['candidate']) for m in MODES}
    res['decisions'] = dict(
        pairs={m: len(pairs[m]) for m in MODES},
        mix38_equals_keep38=pairs['mix38'] == sorted(keep38),
        mix32_equals_keep38_minus_marginal=pairs['mix32'] == sorted(set(keep38) - set(MARGINAL_REMOVED)),
        mix32_dropped=sorted(set(pairs['mix38']) - set(pairs['mix32'])),
        candidates_equal_blockprobe_210={m: cand[m] == sorted(map(int, per)) for m in ('mix38', 'mix32')},
        header_pairs={m: sorted(c for c, t in enumerate(new[m]['h']['types']) if t[0] == tcz.FLOAT_SCALED) == pairs[m]
                      for m in MODES})
    probe = dict(b_equal=0, b_differ=[], refine_equal=0, refine_differ=[], zero_r_refined=0)
    for m in ('mix38', 'mix32'):
        for d in logs[m]['decisions']:
            if not d['candidate']:
                continue
            v = per[str(d['column'])]
            exp_b = [v['B']['x'], v['B']['k'], v['B']['corr']]
            if d['probe_xkr'] == exp_b:
                probe['b_equal'] += 1
            else:
                probe['b_differ'].append([m, d['column'], d['probe_xkr'], exp_b])
            if d['refine_xkr'] is not None:
                probe['zero_r_refined'] += 1
                exp_r = [v['B16']['x'], v['B16']['k'], v['B16']['corr']]
                if d['refine_xkr'] == exp_r:
                    probe['refine_equal'] += 1
                else:
                    probe['refine_differ'].append([m, d['column'], d['refine_xkr'], exp_r])
    res['probes_vs_blockprobe'] = probe
    res['exact'] = all(res['python_decode_equal'].values())
    res['explained'] = (res['d_vs_all_direct']['keyed']['ok'] and res['mix38_vs_mix38']['keyed']['ok']
                        and res['mix32_by_key']['ok'])
    res['cpu_s'] = cpu()
    result.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ('exact', 'explained', 'bytes', 'minus_orientation', 'decisions', 'cpu_s')}))
    sys.exit(0 if res['exact'] else 2)


if __name__ == '__main__':
    if sys.argv[1] == 'synth':
        synth(Path(sys.argv[2]), sys.argv[3:])
    else:
        main(*map(Path, sys.argv[2:7]))
