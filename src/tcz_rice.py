"""Rice coding of TCZ2 streams: 6-bit parameter per 64 values, then all unary bits, then all remainders."""
import numpy as np

RICE_CHUNK, RICE_ESC = 64, 24


def rice_encode(values: np.ndarray) -> bytes:
    from .tcz import put_uv, zigzag
    z = zigzag(values)
    n = len(z)
    ks = []
    for i in range(0, n, RICE_CHUNK):
        c = z[i:i + RICE_CHUNK]
        k0 = int(np.log2(max(float(c.mean()), 1.0)))

        def bits(k):
            q = c >> np.uint64(k)
            esc = q >= RICE_ESC
            return int(np.where(esc, RICE_ESC, q).sum()) + len(c) * (k + 1) + int(esc.sum()) * (64 - k)

        ks.append(min(range(max(k0 - 2, 0), min(k0 + 3, 63)), key=bits))
    k = np.repeat(np.array(ks, dtype=np.uint64), RICE_CHUNK)[:n]
    q = z >> k
    esc = q >= RICE_ESC
    qc = np.where(esc, RICE_ESC, q).astype(np.int64)
    width = np.where(esc, 64, k.astype(np.int64))
    unary = np.ones(int(qc.sum()) + n, dtype=np.uint8)
    unary[np.cumsum(qc + 1) - 1] = 0
    rem_val = np.where(esc, z, z & ((np.uint64(1) << k) - np.uint64(1)))
    starts = np.concatenate(([0], np.cumsum(width)[:-1]))
    rem = np.zeros(int(width.sum()), dtype=np.uint8)
    for j in range(64):
        sel = width > j
        if not sel.any():
            break
        rem[starts[sel] + width[sel] - 1 - j] = ((rem_val[sel] >> np.uint64(j)) & np.uint64(1)).astype(np.uint8)
    head = np.unpackbits(np.array(ks, dtype=np.uint8)[:, None], axis=1)[:, 2:].ravel()
    out = bytearray()
    put_uv(out, len(unary))
    return bytes(out) + np.packbits(np.concatenate((head, unary, rem))).tobytes()


def rice_decode(raw: bytes, count: int) -> np.ndarray:
    from .tcz import Reader, unzigzag
    r = Reader(raw)
    n_unary = r.uv()
    bits = np.unpackbits(np.frombuffer(raw[r.pos:], dtype=np.uint8))
    chunks = -(-count // RICE_CHUNK)
    head = bits[:6 * chunks].reshape(chunks, 6)
    ks = (head * (1 << np.arange(5, -1, -1))).sum(axis=1).astype(np.uint64)
    unary = bits[6 * chunks:6 * chunks + n_unary]
    zeros = np.flatnonzero(unary == 0)
    if len(zeros) != count:
        raise ValueError('corrupt Rice stream')
    q = np.diff(np.concatenate(([-1], zeros))) - 1
    k = np.repeat(ks, RICE_CHUNK)[:count]
    esc = q >= RICE_ESC
    width = np.where(esc, 64, k.astype(np.int64))
    rem_bits = bits[6 * chunks + n_unary:]
    if width.sum() > len(rem_bits):
        raise ValueError('truncated Rice remainder')
    starts = np.concatenate(([0], np.cumsum(width)[:-1]))
    rem = np.zeros(count, dtype=np.uint64)
    for j in range(64):
        sel = width > j
        if not sel.any():
            break
        rem[sel] |= rem_bits[starts[sel] + width[sel] - 1 - j].astype(np.uint64) << np.uint64(j)
    z = np.where(esc, rem, (q.astype(np.uint64) << k) | rem)
    return unzigzag(z)
