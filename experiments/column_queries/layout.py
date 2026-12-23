"""TCZ2 file layout and byte counts for column queries."""
from dataclasses import dataclass, field

from src import tcz
from src import tcz_discover as disc
from src import tcz_float as flt

PTR_BYTES = 4


@dataclass
class Record:
    channel: int
    head: int
    payload: int
    used: bool
    raw: bytes


@dataclass
class Block:
    len_varint: int
    rows_varint: int
    records: list[Record]

    @property
    def size(self) -> int:
        return self.len_varint + self.rows_varint + sum(r.head + r.payload for r in self.records)


@dataclass
class Layout:
    size: int
    header: int
    plan_bytes: int
    ncols: int
    nint: int
    types: list
    plan: dict
    order: list[int]
    blocks: list[Block] = field(default_factory=list)

    def channels_of(self, col: int) -> list[int]:
        start = self.ncols + sum(flt.n_extras(k, f) for k, _, _, f in self.types[:col])
        k, _, _, f = self.types[col]
        return [col, *range(start, start + flt.n_extras(k, f))]


def uv_len(n: int) -> int:
    out = bytearray()
    tcz.put_uv(out, n)
    return len(out)


def parse(raw: bytes) -> Layout:
    if raw[:4] != tcz.MAGIC:
        raise ValueError('not a TCZ2 file')
    r = tcz.Reader(raw[4:])
    _rows, _block_rows, ncols, options = r.uv(), r.uv(), r.uv(), r.uv()
    if options:
        raise ValueError('the query layout expects files without CRC')
    types = []
    for _ in range(ncols):
        kind, exp = r.take(2)
        div, flags = (r.uv(), r.take(1)[0]) if kind == flt.FLOAT_SCALED else (1, 0)
        types.append((kind, exp, div, flags))
    nint = ncols + sum(flt.n_extras(k, f) for k, _, _, f in types)
    at = r.pos
    plan = tcz.read_plan(r, nint)
    plan_bytes = r.pos - at
    for _ in range(nint):
        r.sv(), r.uv()
    order = disc.decode_order(nint, plan)
    lay = Layout(len(raw), 4 + r.pos, plan_bytes, ncols, nint, types, plan, order)
    while r.pos < len(r.raw):
        start = r.pos
        length = r.uv()
        len_varint = r.pos - start
        end = r.pos + length
        rows_at = r.pos
        r.uv()
        block = Block(len_varint, r.pos - rows_at, [])
        for c in order:
            rec_at = r.pos
            flags = r.take(1)[0]
            if not (flags >> 6) & 1:
                r.sv()
                r.uv()
            n = r.uv()
            head = r.pos - rec_at
            r.take(n)
            used = bool(flags >> 7)
            if used and c not in plan:
                raise ValueError('record uses a predictor the file does not define')
            block.records.append(Record(c, head, n, used, bytes(r.raw[rec_at:r.pos])))
        if r.pos != end:
            raise ValueError('block length does not match its records')
        lay.blocks.append(block)
    total = lay.header + sum(b.size for b in lay.blocks)
    if total != len(raw):
        raise ValueError(f'byte balance: {total} != {len(raw)}')
    return lay


def needed(lay: Layout, block: Block, cols: list[int]) -> set[int]:
    used = {rec.channel for rec in block.records if rec.used}
    todo = [ch for c in cols for ch in lay.channels_of(c)]
    need = set()
    while todo:
        ch = todo.pop()
        if ch in need:
            continue
        need.add(ch)
        if ch in used:
            todo.extend(lay.plan[ch].sources)
    return need


def query_bytes(lay: Layout, cols: list[int]) -> dict:
    walk = ideal = records = 0
    deps = set()
    asked = {ch for c in cols for ch in lay.channels_of(c)}
    for b in lay.blocks:
        need = needed(lay, b, cols)
        deps |= need - asked
        last = max(i for i, rec in enumerate(b.records) if rec.channel in need)
        walk += b.len_varint + b.rows_varint + sum(
            rec.head + (rec.payload if rec.channel in need else 0) for rec in b.records[:last + 1])
        ideal += b.rows_varint + sum(rec.head + rec.payload for rec in b.records if rec.channel in need)
        records += len(need)
    return dict(full=lay.size, walk=lay.header + walk, ideal_free=lay.header + ideal,
                ideal_ptr4=lay.header + ideal + PTR_BYTES * records, records=records, extra_channels=sorted(deps))


def predictors(lay: Layout) -> dict:
    blocks = {t: sum(rec.used for b in lay.blocks for rec in b.records if rec.channel == t) for t in lay.plan}
    return dict(written=len(lay.plan), active=sum(n > 0 for n in blocks.values()),
                unused=sorted(t for t, n in blocks.items() if n == 0),
                edges={t: dict(sources=list(lay.plan[t].sources), kind=lay.plan[t].kind, blocks_used=blocks[t])
                       for t in sorted(lay.plan)})
