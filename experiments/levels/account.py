"""Coverage and compression limits from measured block sizes."""
import gzip
import json
import sys
from itertools import combinations

INF = float('inf')
FAMILIES = ['f_pack', 'f_pco', 'fstar', 'dict', 'r2', 'r4', 'r8']
DICTS = ['dict', 'r2', 'r4', 'r8']
RIVALS = {
    'elec321': dict(D=43570281, B=42856317, pco=43657723, pco_grid=55063638, tczp=49686662, zstd=58388997),
    'kelmarsh': dict(D=59200858, B=59207908, pco=59265699, pco_grid=57613842, tczp=52351046, zstd=58603821),
}
GATE_RIVAL = {'elec321': 'B', 'kelmarsh': 'pco_grid'}
KELMARSH_BOUNDS = dict(blocks=(23688, 33400), bytes=(29772313, 42979676))


def uv(x):
    n = 1
    while x >= 0x80:
        x >>= 7
        n += 1
    return n


def listing(path):
    with gzip.open(path, 'rt') as f:
        head = f.readline().split()
        f.readline()
        recs = {}
        for line in f:
            b, ch, flags, rec, plen, _ = line.split('\t')
            recs[int(b), int(ch)] = (int(flags), int(rec))
    get = lambda key: int(head[head.index(key) + 1])
    return get('header'), get('file'), recs


def load(outdir):
    cols = {c['ch']: c for c in json.load(open(f'{outdir}/columns.json'))['columns_json']}
    blocks = {}
    with open(f'{outdir}/blocks.tsv') as f:
        names = f.readline().split()
        for line in f:
            r = dict(zip(names, map(int, line.split('\t'))))
            blocks.setdefault(r['ch'], []).append(r)
    return cols, blocks


def b_pairs(brecs, ncols, nblocks):
    nch = 1 + max(ch for _, ch in brecs)
    pairs = sorted(c for c in range(1, ncols) if all(brecs[b, c][0] & 15 != 8 for b in range(nblocks)))
    assert len(pairs) == nch - ncols, (len(pairs), nch, ncols)
    return {c: [brecs[b, c][1] + brecs[b, ncols + j][1] for b in range(nblocks)] for j, c in enumerate(pairs)}


def options(blk, fams, bcost):
    out = {}
    for f in fams:
        if f == 'B':
            v = bcost[blk['block']]
        elif f == 'f':
            v = min(blk['f_pack'], blk['f_pco']) if blk['f_pack'] >= 0 else -1
        else:
            v = blk[f]
        out[f] = v if v >= 0 else INF
    return out


def desc_cost(col, f):
    if f in ('f', 'f_pack', 'f_pco'):
        return 16 if col['F'] else INF
    if f == 'fstar':
        return 16 if col['Fstar'] else INF
    if f in DICTS:
        return col['dict_desc'][DICTS.index(f)]
    return 0


def column_choice(col, blks, fams, bcost, per_block):
    clean = [b for b in blks if b['class'] == 2]
    opts = [options(b, fams, bcost) for b in clean]
    best = (sum(b['d'] for b in clean), (), {b['block']: b['d'] for b in clean})
    if per_block:
        others = [f for f in fams if f not in DICTS]
        dicts = [()] + [(v,) for v in fams if v in DICTS]
        subsets = [s + v for k in range(len(others) + 1) for s in combinations(others, k) for v in dicts if s or v]
    else:
        subsets = [(f,) for f in fams]
    for s in subsets:
        desc = sum(desc_cost(col, f) for f in s)
        if desc == INF:
            continue
        chosen = {}
        for b, o in zip(clean, opts):
            v = min([o[f] for f in s] + ([b['d']] if per_block else []))
            if v == INF:
                break
            chosen[b['block']] = v
        else:
            total = sum(chosen.values()) + desc + 1 + uv(desc)
            if total < best[0]:
                best = (total, s, chosen)
    return best


def scheme(cols, blocks, fams, bmap, per_block, dhead, bhead, dbody, group_of):
    total_delta, used, groups, wins, replaced = 0, 0, {}, {}, 0
    block_delta = {}
    bfile = False
    for ch, col in cols.items():
        bcost = bmap.get(ch)
        f2 = [f for f in fams if f != 'B' or bcost]
        cost, s, chosen = column_choice(col, blocks[ch], f2, bcost, per_block)
        clean = {b['block']: b['d'] for b in blocks[ch] if b['class'] == 2}
        delta = cost - sum(clean.values())
        if s:
            used += 1
            bfile |= 'B' in s
            for k, v in chosen.items():
                block_delta[k] = block_delta.get(k, 0) + v - clean[k]
                replaced += v != clean[k]
            for f in s:
                wins[f] = wins.get(f, 0) + 1
        g = group_of.get(ch, 'other')
        groups[g] = groups.get(g, 0) - delta
        total_delta += delta
    prefix = sum(uv(dbody[k] + v) - uv(dbody[k]) for k, v in block_delta.items())
    extra = (32 if used else 0) + (bhead - dhead if bfile else 0)
    return dict(delta=total_delta + prefix + extra, columns_changed=used, records_replaced=replaced,
                families_used=wins, prefix_delta=prefix, saving_by_group=groups)


def main(window, outdir, dpath, bpath, gpath, result):
    cols, blocks = load(outdir)
    dhead, dfile, drecs = listing(dpath)
    bhead, bfile, brecs = listing(bpath)
    nblocks = 1 + max(b for b, _ in drecs)
    ncols = 1 + max(ch for _, ch in drecs)
    dbody = {b: sum(drecs[b, ch][1] for ch in range(ncols)) + uv(blocks[1][b]['rows']) for b in range(nblocks)}
    assert dhead + sum(uv(v) + v for v in dbody.values()) == dfile, 'D listing balance'
    bmap = b_pairs(brecs, ncols, nblocks)
    group_of = {int(k): g for g, cs in json.load(open(gpath)).get(window, {}).items() for k in cs}
    cov = {}
    for ch, bl in blocks.items():
        g = group_of.get(ch, 'other')
        for b in bl:
            k = (g, ['prefix', 'special', 'clean'][b['class']])
            c = cov.setdefault('%s/%s' % k, [0, 0])
            c[0] += 1
            c[1] += b['d']
    kinds = [sum(c['kinds'][i] for c in cols.values()) for i in range(6)]
    schemes = {
        'F_pack': ['f_pack'], 'F_pco': ['f_pco'], 'F': ['f'], 'Fstar': ['fstar'],
        'S': ['dict'], 'R2': ['r2'], 'R4': ['r4'], 'R8': ['r8'], 'H_noF': DICTS, 'H': ['f'] + DICTS,
        'Hstar': ['f', 'fstar'] + DICTS, 'Hstar_B': ['f', 'fstar', 'B'] + DICTS, 'B_only': ['B'],
    }
    out = dict(window=window, d_file=dfile, d_header=dhead, b_file=bfile, b_header=bhead, special_kinds=dict(
        zip(['nan_canonical', 'nan_other_payload', 'pos_inf', 'neg_inf', 'neg_zero', 'subnormal'], kinds)),
        coverage=cov, columns_with_F=sum(bool(c['F']) for c in cols.values()),
        columns_with_Fstar=sum(bool(c['Fstar']) for c in cols.values()), float_columns=len(cols), per_block={}, per_column={})
    rivals = RIVALS.get(window, dict(D=dfile, B=bfile))
    for name, fams in schemes.items():
        for per_block in (True, False):
            r = scheme(cols, blocks, fams, bmap, per_block, dhead, bhead, dbody, group_of)
            if r['delta'] > 0:
                r = dict(delta=0, columns_changed=0, records_replaced=0, families_used={}, prefix_delta=0,
                         saving_by_group={}, kept_direct_because_delta=r['delta'])
            r['file'] = dfile + r['delta']
            r['vs_rivals_pct'] = {k: round(100 * (v - r['file']) / v, 3) for k, v in rivals.items()}
            out['per_block' if per_block else 'per_column'][name] = r
    if window == 'kelmarsh':
        b, y = cov.get('b3g209/clean', [0, 0])
        out['kelmarsh_b3g_check'] = dict(clean_blocks=b, clean_bytes=y, bounds=KELMARSH_BOUNDS,
                                          inside=KELMARSH_BOUNDS['blocks'][0] <= b <= KELMARSH_BOUNDS['blocks'][1]
                                          and KELMARSH_BOUNDS['bytes'][0] <= y <= KELMARSH_BOUNDS['bytes'][1])
    rival = GATE_RIVAL.get(window, 'B')
    ceiling = out['per_block']['Hstar_B']['file']
    out['gate'] = dict(rival=rival, rival_bytes=rivals[rival], ceiling_file=ceiling,
                       ceiling_saving_pct=round(100 * (rivals[rival] - ceiling) / rivals[rival], 3),
                       pass_10pct=ceiling <= 0.9 * rivals[rival])
    json.dump(out, open(result, 'w'), indent=1)
    print(json.dumps(out['gate']))


if __name__ == '__main__':
    main(*sys.argv[1:7])
