"""TS1: experimental template-based TCZ2 encoder."""
import numpy as np

from src import tcz
from src import tcz_discover as disc
from src import tcz_float as flt
from experiments.tczp import pool
from experiments.tczp.container import parse_tcz2_head

RAW_PREFERENCE = flt.RAW_PREFERENCE
TEMPLATE_PREFERENCE = RAW_PREFERENCE
LIMIT = 2 ** 52


def measure(values: np.ndarray, is_float: bool = False) -> int:
    return tcz.float_measure(np.ascontiguousarray(values), is_float)


def blocks_measure(values: np.ndarray, block: int, is_float: bool = False) -> int:
    return sum(measure(values[i:i + block], is_float) for i in range(0, len(values), max(block, 1)))


def build(n: int, code: np.ndarray, e: int, d: int, k: np.ndarray, corr: np.ndarray) -> flt.Mapped:
    normal = code == 0
    has_mask, has_corr = not normal.all(), bool(corr.any())
    full_k = np.zeros(n, dtype=np.int64)
    full_k[normal] = k
    if has_mask:
        idx = np.maximum.accumulate(np.where(normal, np.arange(n), -1))
        full_k = np.where(idx >= 0, full_k[np.maximum(idx, 0)], k[0] if len(k) else 0)
    extras = [code] if has_mask else []
    if has_corr:
        full_corr = np.zeros(n, dtype=np.int64)
        full_corr[normal] = corr
        extras.append(full_corr)
    if d == 1 and not has_corr:
        return flt.Mapped(flt.FLOAT_DEC_MASK if has_mask else flt.FLOAT_DEC, e, ints=full_k, extras=extras)
    return flt.Mapped(flt.FLOAT_SCALED, e, d, has_mask * flt.HAS_MASK | has_corr * flt.HAS_CORR, full_k, extras)


def to_ints(col: np.ndarray, pin: tuple | None = None, block: int = 4096) -> flt.Mapped:
    col = np.asarray(col)
    if np.issubdtype(col.dtype, np.integer) or pin is None:
        return tcz.to_ints(col)
    col = col.astype(np.float64)
    bits = col.view(np.int64)
    raw = flt.Mapped(flt.FLOAT_BITS, ints=bits.copy())
    code = np.zeros(len(col), dtype=np.int64)
    for k, b in flt.SPECIAL_BITS.items():
        code[bits == b] = k
    if np.any(np.isnan(col) & (code == 0)):
        return raw
    vals = col[code == 0]
    big = float(np.max(np.abs(vals))) if len(vals) else 0.0
    kind, exp, div, _ = pin
    if kind in (flt.FLOAT_DEC, flt.FLOAT_DEC_MASK, flt.FLOAT_SCALED) and big * flt.scale(exp, div) < LIMIT:
        pick = (exp, div)
    elif kind == flt.FLOAT_BITS:
        pick = None
    else:
        return tcz.to_ints(col)
    h = slice(0, min(len(vals), flt.SAMPLE))
    size = lambda k, corr: blocks_measure(k[h], block) + blocks_measure(corr[h], block)
    cur = None if pick is None else flt.split(vals, *pick)
    if cur is not None and not cur[1].any():
        return build(len(col), code, *pick, *cur)
    if len(vals):
        raw_bytes = blocks_measure(vals[h], block, True)
        free = flt.choose_scale(vals)
        if free is not None and free != pick:
            k2, corr2 = flt.split(vals, *free)
            held = raw_bytes if cur is None else size(*cur)
            if size(k2, corr2) < TEMPLATE_PREFERENCE * held:
                pick, cur = free, (k2, corr2)
        if cur is not None and cur[1].any() and raw_bytes < RAW_PREFERENCE * size(*cur):
            pick = cur = None
    return raw if pick is None else build(len(col), code, *pick, *cur)


def type_of(m: flt.Mapped) -> tuple:
    return m.kind, m.exp, m.div, m.flags


def roles(types: list) -> list[tuple[int, int]]:
    r = [(i, 0) for i in range(len(types))]
    for i, (kind, _, _, flags) in enumerate(types):
        if kind == flt.FLOAT_DEC_MASK or kind == flt.FLOAT_SCALED and flags & flt.HAS_MASK:
            r.append((i, 1))
        if kind == flt.FLOAT_SCALED and flags & flt.HAS_CORR:
            r.append((i, 2))
    return r


def remap(plan: dict, source: list, target: list) -> tuple[dict, list]:
    src, dst = roles(source), roles(target)
    where = {r: i for i, r in enumerate(dst)}
    family = lambda t: (t[0] == flt.INT, t[0] == flt.FLOAT_BITS)

    def index(ch: int):
        if ch >= len(src):
            return None
        col, role = src[ch]
        a, b = source[col], target[col]
        if (a[1], a[2]) != (b[1], b[2]) and role != 1 or family(a) != family(b):
            return None
        return where.get((col, role))

    out, dropped = {}, []
    for t, p in sorted(plan.items()):
        nt, ns = index(t), [index(s) for s in p.sources]
        if nt is None or None in ns:
            dropped.append(t)
            continue
        out[nt] = disc.Predictor(p.kind, tuple(ns), p.weights, p.shift, p.intercept)
    return out, dropped


def template_of(raw: bytes) -> tuple[dict, list]:
    end = pool.header(raw)[0]
    head = parse_tcz2_head(raw[:end])
    return head['plan'], head['types']


def encode(columns: list, template: tuple | None = None, block_rows: int = 4096, level: int = 19,
           allow: tuple = (tcz.ZSTD, tcz.RICE, tcz.PCODEC), learn_rows: int = 2048, use_grid: bool = True,
           info: dict | None = None) -> bytes:
    if block_rows < 1:
        raise ValueError('block_rows must be positive')
    plan_in, types_in = template or ({}, None)
    pins = types_in if types_in is not None and len(types_in) == len(columns) else [None] * len(columns)
    maps = [to_ints(c, pin, block_rows) for c, pin in zip(columns, pins)]
    rows = len(maps[0].ints) if maps else 0
    if any(len(m.ints) != rows or any(len(x) != rows for x in m.extras) for m in maps):
        raise ValueError('columns differ in length')
    data = flt.stack(maps)
    types = [type_of(m) for m in maps]
    if types_in is not None and len(types_in) == len(columns):
        plan, dropped = remap(plan_in, types_in, types)
    else:
        plan, dropped = {}, sorted(plan_in)
    learn = data[:max(block_rows, learn_rows)]
    grids = [disc.grid(learn[:, c]) if use_grid and rows else (0, 1) for c in range(data.shape[1])]
    raw_float = {i for i, m in enumerate(maps) if m.kind == flt.FLOAT_BITS} if tcz.PCODEC in allow else set()
    out = bytearray(tcz.MAGIC)
    for v in (rows, block_rows, len(maps), 0):
        tcz.put_uv(out, v)
    for m in maps:
        out += bytes((m.kind, m.exp))
        if m.kind == flt.FLOAT_SCALED:
            tcz.put_uv(out, m.div)
            out.append(m.flags)
    tcz.write_plan(out, plan)
    for base, step in grids:
        tcz.put_sv(out, base)
        tcz.put_uv(out, step)
    for start in range(0, rows, block_rows):
        block = tcz.encode_block(data[start:start + block_rows], plan, grids, level, allow, use_grid, raw_float)
        tcz.put_uv(out, len(block))
        out += block
    if info is not None:
        info.update(plan_given=len(plan_in), plan_dropped=len(dropped), dropped_targets=dropped,
                    plan_used=len(plan), types=types)
    return bytes(out)
