"""Python twin of `pmre synth:SEED:1`: the same 1024 synthetic int64 values, compressed by the pcodec package
with its default ChunkConfig; prints the input hash, then size, output hash and chunk mode per repeat.
Usage: python pmre.py SEED [REPEATS]"""
import hashlib
import math
import sys

import numpy as np
import pcodec
from pcodec import ChunkConfig, standalone

W = [1, 3, 11, 66, 136, 117, 98, 65, 78, 71, 70, 48, 41, 44, 38, 24, 33, 25, 21, 16, 5, 6, 5, 1, 0, 1]
M = (1 << 64) - 1


def synthetic(seed: int) -> np.ndarray:
    x, total, out = max(seed, 1), sum(W), []
    for _ in range(1024):
        x ^= (x << 13) & M
        x ^= x >> 7
        x ^= (x << 17) & M
        r, k = x % total, 0
        while r >= W[k]:
            r -= W[k]
            k += 1
        out.append(math.floor((7 + k) * 1e16 / 199.0 + 0.5))  # Rust f64::round: halves away from zero
    return np.array(out, dtype=np.int64)


v = synthetic(int(sys.argv[1]))
print('input sha256', hashlib.sha256(v.astype('<i8').tobytes()).hexdigest()[:12], 'pcodec', pcodec.__version__ if hasattr(pcodec, '__version__') else '?')
for _ in range(int(sys.argv[2]) if len(sys.argv) > 2 else 1):
    out = standalone.simple_compress(v, ChunkConfig())
    assert (standalone.simple_decompress(out) == v).all()
    print(len(out), hashlib.sha256(out).hexdigest()[:12])
