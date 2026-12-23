"""TS1.2: experimental column representations for template-based TCZ2 encoding."""
import time

import numpy as np

from src import tcz
from src import tcz_discover as disc
from src import tcz_float as flt
from experiments.ts1 import encode as ts1

VARIANTS = ('ts1.1', 'Am', 'A', 'B', 'AB', 'B0')
ORDER = ('template', 'free', 'raw')


class Column:
    def __init__(self, col: np.ndarray, pin: tuple, block: int):
        self.col, self.pin, self.block = col, pin, block
        bits = col.view(np.int64)
        self.code = np.zeros(len(col), dtype=np.int64)
        for k, b in flt.SPECIAL_BITS.items():
            self.code[bits == b] = k
        self.payload_nan = bool(np.any(np.isnan(col) & (self.code == 0)))
        self.vals = col[self.code == 0]
        big = float(np.max(np.abs(self.vals))) if len(self.vals) else 0.0
        kind, exp, div, _ = pin
        picks = {}
        if kind in (flt.FLOAT_DEC, flt.FLOAT_DEC_MASK, flt.FLOAT_SCALED) and big * flt.scale(exp, div) < ts1.LIMIT:
            picks['template'] = (exp, div)
        elif kind == flt.FLOAT_BITS:
            picks['template'] = None
        free = flt.choose_scale(self.vals) if len(self.vals) else None
        if free is not None and free not in picks.values():
            picks['free'] = free
        if None not in picks.values():
            picks['raw'] = None
        self.picks = {} if self.payload_nan else picks
        self.usable = 'template' in self.picks
        self._split = {}

    def split(self, pick):
        if pick not in self._split:
            self._split[pick] = flt.split(self.vals, *pick)
        return self._split[pick]

    def mapped(self, name: str) -> flt.Mapped:
        pick = self.picks[name]
        if pick is None:
            return flt.Mapped(flt.FLOAT_BITS, ints=self.col.view(np.int64).copy())
        return ts1.build(len(self.col), self.code, *pick, *self.split(pick))

    def measure(self, name: str) -> int:
        h = slice(0, min(len(self.vals), flt.SAMPLE))
        pick = self.picks[name]
        if pick is None:
            return ts1.blocks_measure(self.vals[h], self.block, True)
        k, corr = self.split(pick)
        return ts1.blocks_measure(k[h], self.block) + ts1.blocks_measure(corr[h], self.block)


def plan_columns(plan: dict, types: list) -> tuple[set, dict]:
    role = ts1.roles(types)
    involved, affects = set(), {}
    for t, p in plan.items():
        cols = {role[ch][0] for ch in (t, *p.sources) if ch < len(role)}
        involved |= cols
        for c in cols:
            affects.setdefault(c, set()).add(role[t][0] if t < len(role) else c)
    return involved, affects


def head(m: flt.Mapped, n: int) -> flt.Mapped:
    return flt.Mapped(m.kind, m.exp, m.div, m.flags, m.ints[:n], [x[:n] for x in m.extras])


def type_bytes(types: list) -> int:
    out = bytearray()
    for kind, exp, div, flags in types:
        out += bytes((kind, exp))
        if kind == flt.FLOAT_SCALED:
            tcz.put_uv(out, div)
            out.append(flags)
    return len(out)


def real_cost(maps: list, columns: set, plan_in: dict, types_in: list, block: int, level: int, allow: tuple,
              learn_rows: int, use_grid: bool) -> int:
    n = min(len(maps[0].ints), max(flt.SAMPLE, block, learn_rows))
    probe = [head(m, n) for m in maps]
    types = [ts1.type_of(m) for m in maps]
    plan, _ = ts1.remap(plan_in, types_in, types)
    data = flt.stack(probe)
    learn = data[:max(block, learn_rows)]
    grids = [disc.grid(learn[:, c]) if use_grid else (0, 1) for c in range(data.shape[1])]
    raw_float = {i for i, m in enumerate(maps) if m.kind == flt.FLOAT_BITS} if tcz.PCODEC in allow else set()
    chans = [i for i, (col, _) in enumerate(ts1.roles(types)) if col in columns]
    out = bytearray()
    tcz.write_plan(out, plan)
    total = len(out) + type_bytes(types)
    for start in range(0, n, block):
        part = data[start:start + block]
        total += sum(len(tcz.encode_channel(part, c, plan, grids, level, allow, use_grid, c in raw_float))
                     for c in chans)
    return total


def choose(columns: list, template: tuple, block: int, variant: str, level: int = 19,
           allow: tuple = (tcz.ZSTD, tcz.RICE, tcz.PCODEC), learn_rows: int = 2048, use_grid: bool = True,
           info: dict | None = None) -> list:
    plan_in, types_in = template
    if variant not in VARIANTS:
        raise ValueError(f'unknown variant {variant}')
    pins = types_in if types_in is not None and len(types_in) == len(columns) else [None] * len(columns)
    involved, affects = plan_columns(plan_in, types_in) if pins[0] is not None else (set(), {})
    cands, maps, chosen = {}, [], {}
    for i, (col, pin) in enumerate(zip(columns, pins)):
        col = np.asarray(col)
        if pin is None or np.issubdtype(col.dtype, np.integer):
            maps.append(ts1.to_ints(col, pin, block))
            continue
        cand = Column(col.astype(np.float64), pin, block)
        if not cand.usable:
            maps.append(ts1.to_ints(col, pin, block))
            continue
        cands[i] = cand
        outside = i not in involved
        if variant in ('A', 'Am', 'AB') and outside:
            chosen[i] = None
            maps.append(None)
        elif variant in ('B', 'AB', 'B0') and not outside:
            chosen[i] = 'template'
            maps.append(cand.mapped('template'))
        else:
            maps.append(ts1.to_ints(col, pin, block))
    costs = {}
    for i in [c for c, v in chosen.items() if v is None]:
        rest = [m if m is not None else cands[j].mapped('template') for j, m in enumerate(maps)]
        sizes = {}
        for name in cands[i].picks:
            if variant == 'Am':
                sizes[name] = cands[i].measure(name)
            else:
                trial = rest[:i] + [cands[i].mapped(name)] + rest[i + 1:]
                sizes[name] = real_cost(trial, {i}, plan_in, types_in, block, level, allow, learn_rows, use_grid)
        chosen[i] = min(sizes, key=lambda k: (sizes[k], ORDER.index(k)))
        maps[i] = cands[i].mapped(chosen[i])
        costs[i] = sizes
    if variant in ('B', 'AB'):
        for i in sorted(c for c in cands if c in involved):
            group = {i} | affects.get(i, set())
            sizes = {}
            for name in cands[i].picks:
                trial = maps[:i] + [cands[i].mapped(name)] + maps[i + 1:]
                sizes[name] = real_cost(trial, group, plan_in, types_in, block, level, allow, learn_rows, use_grid)
            chosen[i] = min(sizes, key=lambda k: (sizes[k], ORDER.index(k)))
            maps[i] = cands[i].mapped(chosen[i])
            costs[i] = sizes
    if info is not None:
        info.update(chosen={str(k): v for k, v in sorted(chosen.items())}, costs={str(k): v for k, v in costs.items()},
                    plan_columns=sorted(involved))
    return maps


def encode(columns: list, template: tuple, block_rows: int = 4096, variant: str = 'AB', level: int = 19,
           allow: tuple = (tcz.ZSTD, tcz.RICE, tcz.PCODEC), learn_rows: int = 2048, use_grid: bool = True,
           info: dict | None = None) -> bytes:
    if block_rows < 1:
        raise ValueError('block_rows must be positive')
    info = {} if info is None else info
    t0 = time.perf_counter()
    maps = choose(columns, template, block_rows, variant, level, allow, learn_rows, use_grid, info)
    info['choose_s'] = time.perf_counter() - t0
    plan_in, types_in = template
    types = [ts1.type_of(m) for m in maps]
    rows = len(maps[0].ints) if maps else 0
    data = flt.stack(maps)
    plan, dropped = ts1.remap(plan_in, types_in, types) if types_in is not None and len(types_in) == len(maps) \
        else ({}, sorted(plan_in))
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
    info.update(plan_given=len(plan_in), plan_dropped=len(dropped), dropped_targets=dropped, plan_used=len(plan),
                types=types)
    return bytes(out)
