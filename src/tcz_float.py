"""Exact mapping of float64 columns to int64 channels for TCZ.

A float column becomes integers k with value = k / M, M = d * 10**e (one IEEE division on decode),
plus optional extra channels:
  mask -- 0 value, 1 NaN, 2 +inf, 3 -inf, 4 -0.0, 5 negative NaN
  corr -- bits(value) - bits(k / M) as int64 (mod 2**64); zero wherever k / M is already exact,
          small (a few ulp) for averages, unit conversions and derived percentages.
Columns that fit no scale well, or hold NaNs with other payloads, are kept as raw bits.
"""

from dataclasses import dataclass, field

import numpy as np

from . import tcz_discover as disc

INT, FLOAT_DEC, FLOAT_BITS, FLOAT_DEC_MASK, FLOAT_SCALED = 0, 1, 2, 3, 4
HAS_MASK, HAS_CORR = 1, 2
SPECIAL_BITS = {1: 0x7FF8000000000000, 2: 0x7FF0000000000000, 3: -0x0010000000000000,
                4: -0x8000000000000000, 5: -0x0008000000000000}
DIVISORS = (1, 2, 3, 4, 6, 7, 8, 9, 12, 16, 24, 32, 36, 60, 64)
SAMPLE = 4096
RAW_PREFERENCE = 0.85   # scaled channels can still gain from predictors, so raw bits must win clearly


@dataclass
class Mapped:
    kind: int
    exp: int = 0
    div: int = 1
    flags: int = 0
    ints: np.ndarray = None
    extras: list = field(default_factory=list)


def stack(maps: list) -> np.ndarray:
    """Internal channel matrix: main channels of all columns, then their extra channels."""
    chans = [m.ints for m in maps] + [x for m in maps for x in m.extras]
    return np.column_stack(chans) if chans else np.zeros((0, 0), np.int64)


def n_extras(kind: int, flags: int) -> int:
    if kind == FLOAT_DEC_MASK:
        return 1
    if kind == FLOAT_SCALED:
        return bin(flags & 3).count('1')
    return 0


def scale(e: int, d: int) -> float:
    return d * 10.0 ** e


def split(vals: np.ndarray, e: int, d: int) -> tuple[np.ndarray, np.ndarray]:
    m = scale(e, d)
    # Decode divides a stored integer: a rounded -0.0 must become +0.0 before the bit correction.
    k = np.round(vals * m).astype(np.int64)
    corr = vals.view(np.int64) - (k / m).view(np.int64)
    return k, corr


def choose_scale(vals: np.ndarray) -> tuple[int, int] | None:
    """Scale with the fewest estimated bits for k plus correction; None if values are too large."""
    if not len(vals):
        return 0, 1
    big = float(np.max(np.abs(vals)))
    step = max(1, len(vals) // SAMPLE)
    sample = vals[::step][:SAMPLE]
    best = None
    with np.errstate(over='ignore', invalid='ignore'):
        for e in range(16):
            for d in DIVISORS:
                if big * scale(e, d) >= 2 ** 52:
                    continue
                k, corr = split(sample, e, d)
                score = disc.cost(k) + disc.cost(corr)
                if best is None or score < best[0] - 1e-9:
                    best = (score, e, d)
                if not corr.any() and d == 1:
                    return e, 1
    return None if best is None else best[1:]


def to_ints(col: np.ndarray, measure=None) -> Mapped:
    """`measure(ints, float_view)` -> bytes decides between a scale and raw bits when given."""
    col = np.asarray(col)
    if np.issubdtype(col.dtype, np.integer):
        if col.dtype == np.uint64 and len(col) and col.max() >= 2 ** 63:
            raise ValueError('uint64 values above int64 are not supported')
        return Mapped(INT, ints=col.astype(np.int64))
    col = col.astype(np.float64)
    bits = col.view(np.int64)
    raw = Mapped(FLOAT_BITS, ints=bits.copy())
    code = np.zeros(len(col), dtype=np.int64)
    for k, b in SPECIAL_BITS.items():
        code[bits == b] = k
    if np.any(np.isnan(col) & (code == 0)):
        return raw
    normal = code == 0
    vals = col[normal]
    chosen = choose_scale(vals)
    if chosen is None:
        return raw
    e, d = chosen
    k, corr = split(vals, e, d)
    if measure is not None and len(vals) and corr.any():
        head = slice(0, SAMPLE)
        scaled_bytes = measure(k[head], False) + measure(corr[head], False)
        if measure(vals[head], True) < RAW_PREFERENCE * scaled_bytes:
            return raw
    has_mask, has_corr = not normal.all(), bool(corr.any())
    full_k = np.zeros(len(col), dtype=np.int64)
    full_k[normal] = k
    if has_mask:
        idx = np.maximum.accumulate(np.where(normal, np.arange(len(col)), -1))
        full_k = np.where(idx >= 0, full_k[np.maximum(idx, 0)], k[0] if len(k) else 0)
    extras = [code] if has_mask else []
    if has_corr:
        full_corr = np.zeros(len(col), dtype=np.int64)
        full_corr[normal] = corr
        extras.append(full_corr)
    if d == 1 and not has_corr:
        return Mapped(FLOAT_DEC_MASK if has_mask else FLOAT_DEC, e, ints=full_k, extras=extras)
    return Mapped(FLOAT_SCALED, e, d, has_mask * HAS_MASK | has_corr * HAS_CORR, full_k, extras)


def from_ints(kind: int, exp: int, div: int, flags: int, values: np.ndarray, extras: list) -> np.ndarray:
    if kind == INT:
        return values
    if kind == FLOAT_BITS:
        return values.view(np.float64)
    if kind not in (FLOAT_DEC, FLOAT_DEC_MASK, FLOAT_SCALED) or div < 1 or exp > 15:
        raise ValueError('unknown column type')
    out = values.astype(np.float64) / scale(exp, div)
    bits = out.view(np.int64)
    it = iter(extras)
    code = next(it) if kind == FLOAT_DEC_MASK or flags & HAS_MASK else None
    if kind == FLOAT_SCALED and flags & HAS_CORR:
        bits += next(it)
    if code is not None:
        if np.any((code < 0) | (code > max(SPECIAL_BITS))):
            raise ValueError('invalid exception code')
        for k, b in SPECIAL_BITS.items():
            bits[code == k] = b
    return out
