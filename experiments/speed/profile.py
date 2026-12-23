"""Encoder profile: analyze the MIX32 diagnostic log and archive."""
import hashlib
import json
import resource
import sys
from pathlib import Path

from src import tcz_rs
from experiments.audits.block_probe import decoded_equal
from experiments.audits.rice_width import parse, records
from experiments.speed.verify import compare, keyed

ZSTD, PCO, RICE, CONST = 1, 2, 3, 0
ROLES = ('time', 'direct', 'K', 'R')
FAMILIES = {'no_zstd': lambda b, o: b == ZSTD, 'no_zstd0': lambda b, o: b == ZSTD and o == 0,
            'no_zstd1': lambda b, o: b == ZSTD and o == 1, 'no_zstd2': lambda b, o: b == ZSTD and o == 2,
            'no_rice': lambda b, o: b == RICE, 'no_pco_int': lambda b, o: b == PCO}
SAVED_ZONES = {'no_zstd': ['zstd19_0', 'zstd19_1', 'zstd19_2', 'varints0', 'varints1', 'varints2'],
               'no_zstd0': ['zstd19_0', 'varints0'], 'no_zstd1': ['zstd19_1', 'varints1'],
               'no_zstd2': ['zstd19_2', 'varints2'], 'no_rice': ['rice0', 'rice1', 'rice2'], 'no_pco_int': ['pco_int']}
PREP_LEAVES = ['prep_masks_vals', 'choose_scale', 'split_full', 'a0_pco', 'build_copies', 'raw_bits_in_to_ints']
P1_MIX32 = 'd55adfde6c2eb5c5279cc26c820dabf6d891d011f10c485c987b6e3f78bc0312'


def uv(n: int) -> int:
    k = 1
    while n >= 1 << (7 * k):
        k += 1
    return k


def cpu() -> float:
    s = resource.getrusage(resource.RUSAGE_SELF)
    return round(s.ru_utime + s.ru_stime, 3)


def load(prefix: str):
    d = json.loads(Path(prefix + '.json').read_text())
    recs = []
    with open(prefix + '.records.tsv') as f:
        next(f)
        for line in f:
            b, ch, role, ln, fl, c = line.rstrip('\n').split('\t')
            cands = [tuple(int(x) for x in t.split(':')) for t in c.split(',')] if c else []
            recs.append((int(b), int(ch), int(role), int(ln), int(fl), cands))
    return d, recs


def first_min(cands):
    best = None
    for i, (b, o, ln) in enumerate(cands):
        if best is None or ln < cands[best][2]:
            best = i
    return best


def check_records(raw: bytes, d: dict, recs: list) -> dict:
    h = parse(raw)
    blocks, _ = records(raw, h, False)
    arch = {}
    for b, (m, rows, items) in enumerate(blocks):
        for ch, fl, g, p in items:
            arch[(b, ch)] = (fl, 1 + len(g) + uv(len(p)) + len(p), len(p))
    bad, winner_bad, prefix_bad = [], [], []
    body = {}
    for b, ch, role, ln, fl, cands in recs:
        a = arch.get((b, ch))
        if a is None or a[0] != fl or a[1] != ln:
            bad.append([b, ch])
        body[b] = body.get(b, 0) + ln
        if cands:
            i = first_min(cands)
            wb, wo, wl = cands[i]
            if (fl >> 4) & 3 != wb or (fl & 15) != wo or a is None or a[2] != wl:
                winner_bad.append([b, ch])
            if ln - uv(wl) - wl < 1:
                prefix_bad.append([b, ch])
    rows = [r for _, r, _ in blocks]
    bodies = [uv(rows[b]) + body[b] for b in sorted(body)]
    total = d['header_len'] + sum(uv(m) + m for m in bodies)
    return dict(records_logged=len(recs), records_in_archive=len(arch), records_differ=bad[:20], n_records_differ=len(bad),
                winner_not_first_min=winner_bad[:20], n_winner_not_first_min=len(winner_bad), prefix_bad=len(prefix_bad),
                bodies_equal_log=bodies == d['bodies'], header_len=d['header_len'], balance_total=total, file_len=len(raw),
                balance_closed=total == len(raw) and bodies == [m for m, _, _ in blocks] and not bad)


def scenarios(d: dict, recs: list, zones: dict) -> dict:
    blocks_body = {b: m for b, m in enumerate(d['bodies'])}
    base_total = d['header_len'] + sum(uv(m) + m for m in d['bodies'])
    contests = {r: sum(1 for x in recs if x[2] == ROLES.index(r) and x[5]) for r in ('K', 'R')}
    out = {}
    for name, drop in FAMILIES.items():
        for target in ('K', 'R', 'both'):
            roles = {'K': {2}, 'R': {3}, 'both': {2, 3}}[target]
            delta_body = {}
            changed_w, changed_bytes, recs_hit = 0, 0, 0
            for b, ch, role, ln, fl, cands in recs:
                if role not in roles or not cands:
                    continue
                i = first_min(cands)
                rest = [(j, c) for j, c in enumerate(cands) if not drop(c[0], c[1])]
                j = min(rest, key=lambda t: (t[1][2], t[0]))[0]
                if j == i:
                    continue
                recs_hit += 1
                old, new = cands[i][2], cands[j][2]
                dl = (uv(new) + new) - (uv(old) + old)
                changed_w += 1
                changed_bytes += dl != 0
                delta_body[b] = delta_body.get(b, 0) + dl
            total = d['header_len'] + sum(uv(m + delta_body.get(b, 0)) + m + delta_body.get(b, 0) for b, m in blocks_body.items())
            calls = {'no_zstd': 3, 'no_rice': 3}.get(name, 1) * sum(contests[r] for r in ('K', 'R') if r in target or target == 'both')
            ns = sum(zones.get(f'{r}.{z}', [0, 0])[0] for r in ('K', 'R') if r in target or target == 'both' for z in SAVED_ZONES[name])
            gain = total - base_total
            out[f'{name}.{target}'] = dict(bytes_gain=gain, winners_changed=changed_w, winners_changed_same_bytes=changed_w - changed_bytes,
                                           calls_removed=calls, zone_seconds_removed=round(ns / 1e9, 4),
                                           bytes_per_zone_second=round(gain / (ns / 1e9), 1) if ns else None)
    return dict(base_total=base_total, contests=contests, scenarios=out)


def wins(recs: list) -> dict:
    out = {}
    for r in ('K', 'R'):
        w = {}
        for b, ch, role, ln, fl, cands in recs:
            if role != ROLES.index(r):
                continue
            key = 'CONST' if not cands else {ZSTD: 'zstd', RICE: 'rice', PCO: 'pco'}[(fl >> 4) & 3] + str(fl & 15 if (fl >> 4) & 3 != PCO else '')
            w[key] = w.get(key, 0) + 1
        out[r] = dict(sorted(w.items()))
    return out


def zone_report(d: dict, summary: dict, calib: dict) -> dict:
    z = d['zones']
    s = lambda k: z.get(k, [0, 0])[0] / 1e9
    prep = {k: round(s(k), 4) for k in PREP_LEAVES + ['OUTER_to_ints', 'probe_b', 'probe_refine', 'pair_checks', 'direct_bits_not_candidate', 'int_copy', 'direct_bits_after_probe']}
    prep['to_ints_remainder'] = round(s('OUTER_to_ints') - sum(s(k) for k in PREP_LEAVES), 4)
    phases = summary['phases']
    wall = lambda p: phases[p]['wall_s']
    leaves = ['const_check', 'grid_and_map', 'delta0', 'delta1', 'delta2', 'varints0', 'varints1', 'varints2', 'zstd19_0', 'zstd19_1',
              'zstd19_2', 'rice0', 'rice1', 'rice2', 'pco_int', 'pco_view', 'view_check', 'pco_time', 'time_check']
    pack = {}
    for r in ROLES:
        row = {k: round(s(f'{r}.{k}'), 4) for k in leaves if f'{r}.{k}' in z}
        row['OUTER_record'] = round(s(f'{r}.OUTER_record'), 4)
        row['remainder_in_record'] = round(row['OUTER_record'] - sum(v for k, v in row.items() if k != 'OUTER_record'), 4)
        row['records'] = z.get(f'{r}.OUTER_record', [0, 0])[1]
        pack[r] = row
    rec_sum = sum(pack[r]['OUTER_record'] for r in ROLES)
    calls = sum(v[1] for k, v in z.items() if not k.startswith('OUTER') and '.OUTER' not in k)
    outer_calls = sum(v[1] for k, v in z.items() if 'OUTER' in k)
    return dict(prep_seconds=prep, prep_phase_wall=wall('prep_mapping_a0'), prep_phase_remainder=round(wall('prep_mapping_a0') - s('OUTER_to_ints') - s('direct_bits_not_candidate') - s('int_copy'), 4),
                probe_phase_wall=wall('probes_b_refine'), probe_phase_remainder=round(wall('probes_b_refine') - s('probe_b') - s('probe_refine') - s('direct_bits_after_probe'), 4),
                pair_phase_wall=wall('pair_checks'), pair_phase_remainder=round(wall('pair_checks') - s('pair_checks'), 4),
                packing=pack, packing_phase_wall=wall('block_packing'), packing_outside_records=round(wall('block_packing') - rec_sum, 4),
                zone_calls_leaf=calls, zone_calls_outer=outer_calls, zone_ns_calibrated=calib.get('zone_ns'),
                timer_overhead_estimate_s=round((calls + outer_calls) * calib.get('zone_ns', 0) / 1e9, 4))


def choose_report(d: dict, dec: list) -> dict:
    by_col = {r[0]: r for r in d['choose_scale']}
    prep = {r[0]: r[1:] for r in d['prep_by_column']}
    group = {}
    for x in dec:
        c = x['column']
        if x['mapped'][0] == 0:
            g = 'int'
        elif not x['candidate']:
            g = 'direct_before_B'
        elif x['refine_xkr'] is not None and not x['pair']:
            g = 'rejected_by_refine'
        elif not x['pair']:
            g = 'rejected_by_B'
        else:
            g = 'kept_KR'
        group[c] = g
    kinds = {0: 'INT', 1: 'FLOAT_DEC', 2: 'FLOAT_BITS', 3: 'FLOAT_DEC_MASK', 4: 'FLOAT_SCALED'}
    out = {}
    for c, g in group.items():
        o = out.setdefault(g, dict(columns=0, prep_seconds=[0.0] * 6, by_kind={}, cs_calls=0, scored=0, early_exit=0,
                                    early_e={}, splits_old=0, scores_old=0, splits_new=0, scores_new=0, terms_old=0, terms_new=0,
                                    choose_seconds_early=0.0, choose_seconds_full=0.0))
        o['columns'] += 1
        o['prep_seconds'] = [a + b / 1e9 for a, b in zip(o['prep_seconds'], prep.get(c, [0] * 6))]
        k = kinds[dec[c]['mapped'][0]]
        o['by_kind'][k] = o['by_kind'].get(k, 0) + 1
        r = by_col.get(c)
        if r is None:
            continue
        _, n, sample, adm, adm1, scored, d1s, early, res = r
        o['cs_calls'] += 1
        o['scored'] += scored
        o['splits_old'] += scored
        o['scores_old'] += scored
        o['terms_old'] += scored * 3 * sample
        t = prep[c][1] / 1e9
        if early is not None:
            assert res == [early, 1]
            o['early_exit'] += 1
            o['early_e'][str(early)] = o['early_e'].get(str(early), 0) + 1
            o['splits_new'] += d1s
            o['terms_new'] += d1s * sample
            o['choose_seconds_early'] += t
        else:
            o['splits_new'] += adm1 + scored
            o['scores_new'] += scored
            o['terms_new'] += adm1 * sample + scored * 3 * sample
            o['choose_seconds_full'] += t
    for o in out.values():
        o['prep_seconds'] = dict(zip(PREP_LEAVES, [round(v, 4) for v in o['prep_seconds']]))
        o['choose_seconds_early'] = round(o['choose_seconds_early'], 4)
        o['choose_seconds_full'] = round(o['choose_seconds_full'], 4)
    early_kinds = {}
    for c, r in by_col.items():
        if r[7] is not None:
            k = kinds[dec[c]['mapped'][0]]
            early_kinds[k] = early_kinds.get(k, 0) + 1
    dec_cols = [x['column'] for x in dec if x['mapped'][0] == 1]
    dec_early = sum(1 for c in dec_cols if by_col.get(c) and by_col[c][7] is not None)
    return dict(groups=out, early_exit_by_final_kind=early_kinds, float_dec_columns=len(dec_cols), float_dec_with_early_exit=dec_early,
                note='terms: a score is cost(K)+cost(R) on the sample after a split (counted 3 passes of the sample), a d=1 check is one split pass; old splits = old scores')


def main(tczd: str, out: Path, prefix: str, log: Path, p1: Path, p1log: Path, calib: Path, result: Path) -> None:
    raw = out.read_bytes()
    d, recs = load(prefix)
    lg = json.loads(log.read_text())
    summary, dec = lg['summary'], lg['decisions']
    res = dict(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw), pairs=summary['pairs'])
    res['framing'] = check_records(raw, d, recs)
    if tczd != '-':
        cols = tcz_rs.read_plain(Path(tczd))
        res['python_decode_equal'] = decoded_equal(raw, cols)
        del cols
        p1raw = p1.read_bytes()
        res['p1'] = dict(p1_sha_ok=hashlib.sha256(p1raw).hexdigest() == P1_MIX32, identical=p1raw == raw, bytes_delta=len(raw) - len(p1raw))
        if not res['p1']['identical']:
            res['p1']['keyed'] = compare(keyed(raw), lambda c: 'P1', {'P1': keyed(p1raw)})
        p1dec = json.loads(p1log.read_text())['decisions']
        res['p1']['decisions_equal'] = [(x['column'], x['pair'], x['probe_xkr'], x['refine_xkr']) for x in dec] == \
                                       [(x['column'], x['pair'], x['probe_xkr'], x['refine_xkr']) for x in p1dec]
        res['p1']['counters_equal'] = {k: summary['counters'].get(k) == v for k, v in json.loads(p1log.read_text())['summary']['counters'].items()}
    res['counters'] = summary['counters']
    res['fallbacks'] = {k: v for k, v in summary['counters'].items() if 'fallback' in k}
    res['encode_process'] = dict(user_s=summary['encode_user_s'], sys_s=summary['encode_sys_s'], wall_s=summary['encode_wall_s'],
                                 peak_rss_kib=summary['peak_rss_kib_after_encode'], phases=summary['phases'])
    cal = json.loads(calib.read_text())
    res['zones'] = zone_report(d, summary, cal)
    res['choose_scale'] = choose_report(d, dec)
    res['memory_bytes'] = d['memory_bytes']
    res['rss_kib'] = d['rss_kib']
    res['wins'] = wins(recs)
    res['candidates_per_contest'] = sorted({len(c) for *_, c in recs if c})
    res['candidate_order'] = sorted({tuple((b, o) for b, o, _ in c) for *_, c in recs if c})
    res['scenarios'] = scenarios(d, recs, d['zones'])
    ok = res['framing']['balance_closed'] and res['framing']['n_winner_not_first_min'] == 0 and not any(res['fallbacks'].values())
    if tczd != '-':
        ok = ok and res['python_decode_equal'] and res['p1']['decisions_equal']
    res['ok'] = bool(ok)
    res['cpu_s'] = cpu()
    result.write_text(json.dumps(res, indent=1))
    print(json.dumps(dict(ok=res['ok'], bytes=res['bytes'], sha256=res['sha256'], p1=res.get('p1', {}).get('identical'), cpu_s=res['cpu_s'])))
    sys.exit(0 if ok else 2)


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], Path(a[1]), a[2], Path(a[3]), Path(a[4]), Path(a[5]), Path(a[6]), Path(a[7]))
