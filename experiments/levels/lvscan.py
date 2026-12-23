"""Measure per-column storage and query sizes in LV01 files."""
import json
import sys

M = (1 << 64) - 1


def uv(b, at):
    x = s = 0
    while True:
        c = b[at]
        at += 1
        x |= (c & 0x7F) << s
        if c < 0x80:
            return x, at
        s += 7


def scan(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'LV01'
    n = int.from_bytes(b[4:8], 'little')
    rows = int.from_bytes(b[8:16], 'little')
    at, cols = 20, []
    for _ in range(n):
        kind, mode = b[at], b[at + 1]
        at += 2
        lenb, dl = 0, 0
        if mode:
            s = at
            dl, at = uv(b, at)
            lenb = at - s
            at += dl
        cols.append((kind, mode, lenb, dl))
    blocks, per_col = [], [0] * n
    while at < len(b):
        s = at
        ln, at = uv(b, at)
        pre, start, end = at - s, at, at + ln
        _, p = uv(b, at)
        rowsb, recs = p - start, []
        while p < end:
            q = p
            l2, p = uv(b, q + 1)
            frame = p - q
            p += l2
            recs.append((frame, p - q))
        assert p == end and len(recs) == n
        for c, (_, r) in enumerate(recs):
            per_col[c] += r
        blocks.append((pre, rowsb, recs))
        at = end
    return b, n, rows, cols, blocks, per_col


def picks(ncols, nb):
    x, out = 1, []

    def below(k):
        nonlocal x
        x ^= (x << 13) & M
        x ^= x >> 7
        x ^= (x << 17) & M
        return x % k

    for _ in range(2000):
        c = 1 + below(ncols - 1)
        out.append((c, below(nb)))
    return out


def main(outp, paths):
    res = {}
    for path in paths:
        b, n, rows, cols, blocks, per_col = scan(path)
        nb = len(blocks)
        assert 20 + sum(per_col) + sum(2 + c[2] + c[3] for c in cols) + sum(x[0] + x[1] for x in blocks) == len(b), 'balance'
        q = []
        for c, k in picks(n, nb):
            need = 20 + sum(2 + cols[i][2] for i in range(c + 1)) + cols[c][3]
            need += sum(blocks[j][0] for j in range(k + 1)) + blocks[k][1]
            need += sum(f for f, _ in blocks[k][2][:c]) + blocks[k][2][c][1]
            q.append(need)
        q.sort()
        res[path.rsplit('/', 1)[-1]] = dict(
            bytes=len(b), columns=n, rows=rows, blocks=nb, mode=[c[1] for c in cols], desc=[c[3] for c in cols],
            column_bytes=[per_col[i] + 2 + cols[i][2] + cols[i][3] for i in range(n)],
            query_bytes_p50=q[len(q) // 2], query_bytes_p95=q[round(0.95 * (len(q) - 1))], query_bytes_mean=round(sum(q) / len(q), 1))
    json.dump(res, open(outp, 'w'))
    print(json.dumps({k: [v['bytes'], v['query_bytes_p50'], v['query_bytes_p95']] for k, v in res.items()}))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
