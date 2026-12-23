"""Forecast BACKEND-3 sizes from the encoder profile."""
import csv
import hashlib
import json
import sys
from pathlib import Path

ORDER = [(1, 0), (3, 0), (1, 1), (3, 1), (1, 2), (3, 2), (2, 0)]
NAMES = ['Z0', 'Rice0', 'Z1', 'Rice1', 'Z2', 'Rice2', 'P']
MENU = {'K': (2, 3, 6), 'R': (0, 1, 6)}
P2_SHA = {'mix32.diag.records.tsv': 'a3bda0837e5cd86d35cd88d8d723244e53518aeea44e4314dd0e205618979c02', 'mix32.diag.json': '516e9d6ca69670eb84b60e61cd166a9c1b271073dd11930f19f61e347bbb6d7e'}
A_BYTES, D_BYTES = 42852870, 43570281


def uv(n: int) -> int:
    k = 1
    while n >= 128:
        n >>= 7
        k += 1
    return k


def pack(n: int) -> int:
    return n + uv(n)


def first_min(lengths: list, menu) -> int:
    best = None
    for j in menu:
        if best is None or lengths[j] < lengths[best]:
            best = j
    return best


def forecast(p2: Path, expect: Path | None = None) -> dict:
    sums = {line.split()[1].split('/')[-1]: line.split()[0] for line in (p2 / 'RESULTS.sha').read_text().splitlines()}
    for name in P2_SHA:
        got = hashlib.sha256((p2 / name).read_bytes()).hexdigest()
        assert got == sums[name], f'{name} differs from P2 RESULTS.sha'
        assert P2_SHA[name] in (None, got), f'{name} differs from the pinned hash'
    diag = json.loads((p2 / 'mix32.diag.json').read_text())
    body = [uv(256)] * len(diag['bodies'])
    out = dict(contests=dict(K=0, R=0), probes_A=0, probes_B=0, changed=dict(K=0, R=0), extra=dict(K=0, R=0),
               switches=dict(K={}, R={}), winners_A=dict(K={}, R={}), winners_B=dict(K={}, R={}), records=0)
    rows = []
    with (p2 / 'mix32.diag.records.tsv').open() as f:
        for r in csv.DictReader(f, delimiter='\t'):
            b, ch, role, ln, fl = (int(r[k]) for k in ('block', 'ch', 'role', 'len', 'flags'))
            out['records'] += 1
            body[b] += ln
            if not r['cands']:
                continue
            c = [tuple(map(int, v.split(':'))) for v in r['cands'].split(',')]
            assert [(x, y) for x, y, _ in c] == ORDER, 'candidate order'
            lengths = [z for _, _, z in c]
            a = first_min(lengths, range(7))
            assert ORDER[a] == ((fl >> 4) & 3, fl & 15), f'stock winner differs from the record flags at {b}/{ch}'
            assert role in (2, 3), 'contest outside K/R'
            name = 'K' if role == 2 else 'R'
            bb = first_min(lengths, MENU[name])
            grow = pack(lengths[bb]) - pack(lengths[a])
            out['contests'][name] += 1
            out['probes_A'] += 7
            out['probes_B'] += 3
            out['extra'][name] += grow
            out['winners_A'][name][NAMES[a]] = out['winners_A'][name].get(NAMES[a], 0) + 1
            out['winners_B'][name][NAMES[bb]] = out['winners_B'][name].get(NAMES[bb], 0) + 1
            if a != bb:
                out['changed'][name] += 1
                key = f'{NAMES[a]}->{NAMES[bb]}'
                out['switches'][name][key] = out['switches'][name].get(key, 0) + 1
            flb = fl & 0xC0 | ORDER[bb][0] << 4 | ORDER[bb][1]
            rows.append((b, ch, name, fl, ln, flb, ln + grow))
    assert body == diag['bodies'], 'record lengths do not add up to the P2 block bodies'
    assert diag['header_len'] + sum(pack(x) for x in body) == A_BYTES, 'P2 balance'
    extra_body = [0] * len(body)
    for b, _, _, _, la, _, lb in rows:
        extra_body[b] += lb - la
    assert all(uv(x) == uv(x + e) == 3 for x, e in zip(body, extra_body)), 'a block length prefix would change'
    total = out['extra']['K'] + out['extra']['R']
    out.update(bytes_A=A_BYTES, bytes_B=A_BYTES + total, extra_total=total, changed_total=sum(out['changed'].values()),
               gain_A_over_D=D_BYTES - A_BYTES, gain_B_over_D=D_BYTES - A_BYTES - total,
               kept_share=round((D_BYTES - A_BYTES - total) / (D_BYTES - A_BYTES), 6),
               counters_B=dict(full_contests=sum(out['contests'].values()), zstd19_order0=out['contests']['R'],
                               zstd19_order1=out['contests']['K'], zstd19_order2=0, rice_order0=out['contests']['R'],
                               rice_order1=out['contests']['K'], rice_order2=0, pco_contest_calls=sum(out['contests'].values())))
    if expect:
        with expect.open('w') as f:
            f.write('block\tch\trole\tflags_A\tlen_A\tflags_B\tlen_B\n')
            for r in rows:
                f.write('\t'.join(map(str, r)) + '\n')
    return out


if __name__ == '__main__':
    res = forecast(Path(sys.argv[1]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ('bytes_B', 'extra', 'changed', 'probes_A', 'probes_B', 'kept_share')}))
