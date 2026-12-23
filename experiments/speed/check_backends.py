"""Reduced backend set: validate benchmark outputs."""
import json
import sys
from pathlib import Path

LADDER = dict(hits=188, misses=146, checks_hit=772376, checks_miss_max=599826, scores_stock=61716, scores_ladder=27350)
MENU_COUNTERS = ('full_contests', 'zstd19_order0', 'zstd19_order1', 'zstd19_order2', 'rice_order0', 'rice_order1',
                 'rice_order2', 'pco_contest_calls')
NAMES = {(1, 0): 'Z0', (3, 0): 'Rice0', (1, 1): 'Z1', (3, 1): 'Rice1', (1, 2): 'Z2', (3, 2): 'Rice2', (2, 0): 'P', (0, 0): 'CONST'}


def fail(msg: str) -> None:
    print(json.dumps(dict(ok=False, why=msg)))
    sys.exit(2)


def strict(text: str):
    def bad(c):
        raise ValueError(f'non-standard constant {c}')
    return json.loads(text, parse_constant=bad)


def jsonfiles(files: list) -> None:
    bad = []
    for f in files:
        try:
            strict(Path(f).read_text())
        except ValueError as e:
            bad.append(f'{f}: {e}')
    if bad:
        fail(f'not JSON: {bad}')
    print(json.dumps(dict(ok=True, files=len(files))))


def decisions(run: Path, mode: str, p1: Path, forecast: Path) -> None:
    a = strict(run.read_text())
    ref = strict((p1 / ('d.log.json' if mode == 'D' else 'mix32.log.json')).read_text())
    s, rs = a['summary'], ref['summary']
    if a['decisions'] != ref['decisions']:
        fail(f'{mode}: decisions differ from P1')
    if s['backend3'] != (mode == 'B'):
        fail(f'{mode}: backend3 flag {s["backend3"]}')
    want = dict(rs['counters'])
    if mode == 'B':
        want.update(strict(forecast.read_text())['counters_B'])
    if s['counters'] != want:
        fail(f'{mode}: counters differ: {[(k, s["counters"].get(k), want[k]) for k in want if s["counters"].get(k) != want[k]]}')
    lad = s['ladder']
    if mode == 'D':
        ok = lad['ladder_calls'] == 0 and lad['scores'] == 0
    else:
        ok = lad['exact_ladder'] and (lad['ladder_hits'], lad['ladder_misses'], lad['ladder_checks_hit'], lad['scores']) == \
            (LADDER['hits'], LADDER['misses'], LADDER['checks_hit'], LADDER['scores_ladder']) and lad['ladder_checks_miss'] <= LADDER['checks_miss_max']
    if not ok:
        fail(f'{mode}: ladder counters {lad}')
    print(json.dumps(dict(ok=True, mode=mode, pairs=s['pairs'], bytes=s['bytes'])))


def listing(path: Path) -> tuple:
    lines = path.read_text().splitlines()
    head = lines[0].split()
    meta = {head[i]: head[i + 1] for i in range(1, len(head), 2)}
    assert lines[1].split('\t') == ['block', 'ch', 'flags', 'rec_len', 'payload_len', 'crc32'], 'listing columns'
    rec = {}
    for line in lines[2:]:
        b, ch, fl, ln, pl, crc = line.split('\t')
        rec[int(b), int(ch)] = (int(fl), int(ln), int(pl), crc)
    return meta, rec


def name(fl: int) -> str:
    return 'VIEW' if fl & 15 == 8 else NAMES.get(((fl >> 4) & 3, fl & 15), str(fl))


def compare_b(ma, ra, mb, rb, contest: dict) -> dict:
    if ma['header'] != mb['header'] or ma['header_crc32'] != mb['header_crc32'] or ma['prefixes'] != mb['prefixes']:
        fail('B header or block prefixes differ from A')
    if set(ra) != set(rb):
        fail('B and A have different record keys')
    out = dict(records=len(ra), equal=0, contest=dict(K=0, R=0), changed=dict(K=0, R=0), extra=dict(K=0, R=0),
               switches=dict(K={}, R={}), winners_B=dict(K={}, R={}), mismatches=[])
    for k, (fa, la, pa, ca) in ra.items():
        fb, lb, pb, cb = rb[k]
        if k not in contest:
            if (fa, la, pa, ca) != (fb, lb, pb, cb):
                out['mismatches'].append(['not a contest', *k, fa, la, fb, lb])
            else:
                out['equal'] += 1
            continue
        role, want = contest[k]
        out['contest'][role] += 1
        out['winners_B'][role][name(fb)] = out['winners_B'][role].get(name(fb), 0) + 1
        if want is not None and (fb, lb) != want:
            out['mismatches'].append(['contest differs from forecast', *k, fb, lb, *want])
        if fb == fa:
            if (la, pa, ca) != (lb, pb, cb):
                out['mismatches'].append(['same winner, other bytes', *k, fa, la, lb])
            else:
                out['equal'] += 1
        else:
            out['changed'][role] += 1
            sw = f'{name(fa)}->{name(fb)}'
            out['switches'][role][sw] = out['switches'][role].get(sw, 0) + 1
        out['extra'][role] += lb - la
    total = out['extra']['K'] + out['extra']['R']
    if int(mb['file']) - int(ma['file']) != total:
        fail(f'byte balance: file difference {int(mb["file"]) - int(ma["file"])} != record difference {total}')
    out.update(bytes_A=int(ma['file']), bytes_B=int(mb['file']), extra_total=total, changed_total=sum(out['changed'].values()),
               mismatch_count=len(out['mismatches']))
    out['mismatches'] = out['mismatches'][:50]
    return out


def balance(a: Path, b: Path, d: Path, p2: Path, expect: Path, out: Path) -> None:
    ma, ra = listing(a)
    mb, rb = listing(b)
    md, rd = listing(d)
    p2rec, contest = {}, {}
    with p2.open() as f:
        next(f)
        for line in f:
            blk, ch, role, ln, fl, cands = line.rstrip('\n').split('\t')
            p2rec[int(blk), int(ch)] = (int(fl), int(ln))
    with expect.open() as f:
        next(f)
        for line in f:
            blk, ch, role, fa, la, fb, lb = line.split('\t')
            contest[int(blk), int(ch)] = (role, (int(fb), int(lb)))
            if p2rec[int(blk), int(ch)] != (int(fa), int(la)):
                fail('EXPECT.tsv does not match P2 records')
    a_vs_p2 = sum(1 for k, v in ra.items() if p2rec.get(k) == (v[0], v[1]))
    if a_vs_p2 != len(p2rec) or len(ra) != len(p2rec):
        fail(f'A records equal to P2: {a_vs_p2} of {len(p2rec)} (A has {len(ra)})')
    res = dict(A_records_equal_P2=a_vs_p2, B_vs_A=compare_b(ma, ra, mb, rb, contest),
               D=dict(bytes=int(md['file']), header=int(md['header']), records=len(rd),
                      kinds={n: sum(1 for v in rd.values() if name(v[0]) == n) for n in sorted({name(v[0]) for v in rd.values()})}))
    bb = res['B_vs_A']
    D, A, B = res['D']['bytes'], bb['bytes_A'], bb['bytes_B']
    res['kept_share'] = round((D - B) / (D - A), 6) if D > A else None
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(dict(ok=bb['mismatch_count'] == 0, B=B, extra=bb['extra'], changed=bb['changed'], kept_share=res['kept_share'])))
    if bb['mismatch_count']:
        sys.exit(2)


def generic(a: Path, b: Path, alog: Path, blog: Path, out: Path) -> None:
    ma, ra = listing(a)
    mb, rb = listing(b)
    la, lb = strict(alog.read_text()), strict(blog.read_text())
    if la['decisions'] != lb['decisions'] or la['summary']['backend3'] or not lb['summary']['backend3']:
        fail('decisions or backend3 flags differ between A and B')
    dec = lb['decisions']
    ncols, pairs = len(dec), {d['column'] for d in dec if d['pair']}
    contest = {k: ('R' if k[1] >= ncols else 'K', None) for k, v in ra.items()
               if (k[1] >= ncols or k[1] in pairs) and name(v[0]) != 'CONST'}
    res = compare_b(ma, ra, mb, rb, contest)
    k, r = res['contest']['K'], res['contest']['R']
    ca, cb = la['summary']['counters'], lb['summary']['counters']
    want = dict(ca)
    for fam in ('zstd19_order', 'rice_order'):
        want[fam + '0'] = ca[fam + '0'] - k
        want[fam + '1'] = ca[fam + '1'] - r
        want[fam + '2'] = ca[fam + '2'] - k - r
    res.update(ncols=ncols, pairs=len(pairs), counters_ok=cb == want,
               counters_diff=[[n, ca[n], cb[n], want[n]] for n in want if cb[n] != ca[n] or cb[n] != want[n]])
    out.write_text(json.dumps(res, indent=1))
    ok = res['mismatch_count'] == 0 and res['counters_ok']
    print(json.dumps(dict(ok=ok, A=res['bytes_A'], B=res['bytes_B'], pairs=len(pairs), extra=res['extra'], changed=res['changed'])))
    if not ok:
        sys.exit(2)


def proc(path: Path) -> dict:
    t = {}
    for line in path.read_text().splitlines():
        k, _, v = line.strip().partition(': ')
        t[k] = v
    w = t['Elapsed (wall clock) time (h:mm:ss or m:ss)'].split(':')
    return dict(cpu_s=float(t['User time (seconds)']) + float(t['System time (seconds)']),
                wall_s=float(w[-1]) + 60 * float(w[-2]), peak_rss_kib=int(t['Maximum resident set size (kbytes)']))


def budget(used: str, limit: str, times: list) -> None:
    need = 6 * sum(proc(Path(t))['cpu_s'] for t in times) * 1.10 + 15
    print(json.dumps(dict(used_s=float(used), six_rounds_estimate_s=round(need, 1), limit_s=float(limit))))
    sys.exit(0 if float(used) + need <= float(limit) else 2)


if __name__ == '__main__':
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == 'json':
        jsonfiles(a)
    elif cmd == 'decisions':
        decisions(Path(a[0]), a[1], Path(a[2]), Path(a[3]))
    elif cmd == 'balance':
        balance(*map(Path, a[:6]))
    elif cmd == 'generic':
        generic(*map(Path, a[:5]))
    elif cmd == 'budget':
        budget(a[0], a[1], a[2:])
    else:
        fail(f'unknown command {cmd}')
