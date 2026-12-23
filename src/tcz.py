"""TCZ: lossless multichannel telemetry codec with cross-channel prediction.

Layout (all integers are LEB128 varints, signed ones ZigZag-encoded):
  file   = b'TCZ2' rows block_rows ncols options {dtype exponent}*ncols plan grids [crc32] {len block [crc32]}*
  plan   = n {target kind nsrc src* nw w* shift intercept}*n
  grids  = {base step}*channels                       -- default value grid per internal channel
  block  = rows {flags [base step] len payload}*channels -- in the plan's decode order
  flags  = uses_plan_predictor<<7 | default_grid<<6 | backend<<4 | delta_order
Each column header is `kind exponent`, followed by `divisor flags` for FLOAT_SCALED (see tcz_float).
Internal channels are the user columns followed by each column's extra channels in column order
(exception mask, then ulp correction). delta_order bit 3 marks a raw-bits float channel stored with
Pcodec's float mode. options bit 0 adds CRC-32 after the header and after every block (4 bytes, LE).
"""

import struct
import zlib

import numpy as np
import zstandard

from . import tcz_discover as disc
from . import tcz_float as flt
from . import tcz_raw as raw
from . import tcz_select as select
from .tcz_rice import RICE_CHUNK, RICE_ESC, rice_decode, rice_encode  # noqa: F401
from .tcz_float import FLOAT_BITS, FLOAT_DEC, FLOAT_DEC_MASK, FLOAT_SCALED, INT, stack  # noqa: F401

try:
    import pcodec
    from pcodec import standalone as _pco
except ImportError:  # pcodec is optional; files that use it need it to decode
    pcodec = None

MAGIC = b'TCZ2'
CONST, ZSTD, PCODEC, RICE = 0, 1, 2, 3
GATED = 9   # in `allow`: Zstd above level 3 runs only on the delta order Zstd-3 packs best; not stored
CRC = 1
FLOAT_VIEW = 8


# ---------------- varints ----------------
def put_uv(out: bytearray, n: int) -> None:
    if n < 0:
        raise ValueError('negative unsigned varint')
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)


def put_sv(out: bytearray, n: int) -> None:
    put_uv(out, 2 * n if n >= 0 else -2 * n - 1)


class Reader:
    def __init__(self, raw: bytes):
        self.raw, self.pos = memoryview(raw), 0

    def uv(self) -> int:
        n = shift = 0
        while True:
            if self.pos >= len(self.raw):
                raise ValueError('truncated varint')
            b = self.raw[self.pos]
            self.pos += 1
            n |= (b & 127) << shift
            if not b & 128:
                return n
            shift += 7
            if shift > 70:
                raise ValueError('varint too long')

    def sv(self) -> int:
        n = self.uv()
        return (n >> 1) ^ -(n & 1)

    def take(self, size: int) -> bytes:
        if self.pos + size > len(self.raw):
            raise ValueError('truncated payload')
        chunk = bytes(self.raw[self.pos:self.pos + size])
        self.pos += size
        return chunk


def zigzag(a: np.ndarray) -> np.ndarray:
    a = a.astype(np.int64)
    return ((a << np.int64(1)) ^ (a >> np.int64(63))).view(np.uint64)


def unzigzag(z: np.ndarray) -> np.ndarray:
    z = z.astype(np.uint64)
    return ((z >> np.uint64(1)).view(np.int64)) ^ -((z & np.uint64(1)).view(np.int64))


def varints(values: np.ndarray) -> bytes:
    z = zigzag(np.asarray(values))
    count = np.ones(len(z), dtype=np.int64)
    for k in range(1, 10):
        count += z >= np.uint64(1) << np.uint64(7 * k)
    width = int(count.max(initial=1))
    groups = ((z[:, None] >> (np.uint64(7) * np.arange(width, dtype=np.uint64))) & np.uint64(127)).astype(np.uint8)
    lane = np.arange(width)
    groups |= ((lane < count[:, None] - 1) * 128).astype(np.uint8)
    return groups[lane < count[:, None]].tobytes()


def unvarints(raw: bytes, count: int) -> np.ndarray:
    r = Reader(raw)
    out = np.fromiter((r.uv() for _ in range(count)), dtype=np.uint64, count=count)
    if r.pos != len(raw):
        raise ValueError('trailing bytes in varint stream')
    return unzigzag(out)


def delta(values: np.ndarray, order: int) -> np.ndarray:
    for _ in range(order):
        values = np.concatenate((values[:1], np.diff(values)))
    return values


def undelta(values: np.ndarray, order: int) -> np.ndarray:
    for _ in range(order):
        values = np.cumsum(values, dtype=np.int64)
    return values


# ---------------- backends ----------------
def compress_stream(values: np.ndarray, level: int, allow: tuple[int, ...],
                    only: set | None = None, tried: dict | None = None) -> tuple[int, int, bytes] | None:
    """Return (backend, delta order, payload) with the fewest bytes; with `only`, among those pairs (None if none)."""
    if not values.any():
        return CONST, 0, b''
    options = []
    pick = None
    if GATED in allow and ZSTD in allow and level > 3:
        orders = [o for o in (0, 1, 2) if only is None or (ZSTD, o) in only]
        fast = zstandard.ZstdCompressor(level=3, write_checksum=False, write_content_size=True)
        pick = min(orders, key=lambda o: (len(fast.compress(varints(delta(values, o)))), o)) if orders else -1
    for order in (0, 1, 2):
        if only is not None and (ZSTD, order) not in only and (RICE, order) not in only:
            continue
        d = delta(values, order)
        if ZSTD in allow and (only is None or (ZSTD, order) in only) and pick in (None, order):
            options.append((ZSTD, order, zstandard.ZstdCompressor(
                level=level, write_checksum=False, write_content_size=True).compress(varints(d))))
        if RICE in allow and (only is None or (RICE, order) in only):
            options.append((RICE, order, rice_encode(d)))
    if PCODEC in allow and pcodec is not None and (only is None or (PCODEC, 0) in only):
        options.append((PCODEC, 0, _pco.simple_compress(np.ascontiguousarray(values, dtype=np.int64),
                                                        pcodec.ChunkConfig())))
    if tried is not None:
        tried.update({(b, o): len(x) for b, o, x in options})
    if not options and only is None:
        raise ValueError('no usable backend')
    return min(options, key=lambda x: len(x[2])) if options else None


def pco_values(payload: bytes, dtype, count: int) -> np.ndarray:
    """A Pcodec stream must hold exactly `count` values of `dtype`: int64 streams, float64 float views."""
    if pcodec is None:
        raise ValueError('this file needs the pcodec package to decode')
    d = _pco.simple_decompress(payload)
    if d is None:
        d = np.zeros(0, dtype=dtype)
    if not isinstance(d, np.ndarray) or d.dtype != np.dtype(dtype) or d.ndim != 1:
        raise ValueError('wrong pcodec number type')
    if len(d) != count:
        raise ValueError('wrong pcodec length')
    return d


def decompress_stream(backend: int, order: int, payload: bytes, count: int) -> np.ndarray:
    if backend == CONST:
        return np.zeros(count, dtype=np.int64)
    if backend == ZSTD:
        d = unvarints(zstandard.ZstdDecompressor().decompress(payload), count)
    elif backend == RICE:
        d = rice_decode(payload, count)
    elif backend == PCODEC:
        d = pco_values(payload, np.int64, count)
    else:
        raise ValueError(f'unknown backend {backend}')
    return undelta(d, order)


def quick_bytes(values: np.ndarray) -> int:
    return min(len(zstandard.compress(varints(delta(values, o)), 3)) for o in (0, 1))


# ---------------- blocks ----------------
def encode_block(data: np.ndarray, plan: dict, grids: list, level: int, allow: tuple[int, ...],
                 use_grid: bool = True, raw_float: set = frozenset(), trials=None, index: int = 0,
                 chunks=None) -> bytes:
    data = np.asarray(data, dtype=np.int64)
    rows, ncols = data.shape
    out = bytearray()
    put_uv(out, rows)
    for c in disc.decode_order(ncols, plan):
        if trials is None:
            out += (chunks.encode if chunks else encode_channel)(data, c, plan, grids, level, allow, use_grid,
                                                                  c in raw_float)
            continue
        sizes = {}
        out += encode_channel(data, c, plan, grids, level, allow, use_grid, c in raw_float,
                              trials.only(c, index, data[:, c]), sizes)
        trials.update(c, index, sizes)
    return bytes(out)


def encode_channel(data: np.ndarray, c: int, plan: dict, grids: list, level: int, allow: tuple[int, ...],
                   use_grid: bool, raw_float: bool, only: set | None = None, sizes: dict | None = None) -> bytes:
    """The shortest record of channel `c` in one block. `only` limits the tries to keys (used, backend,
    order) and ('view',), falling back to all; `sizes` receives the size of each option tried."""
    col = data[:, c]
    base, step = disc.grid(col) if use_grid else (0, 1)
    if use_grid and len(col) and abs(int(col[0])) < disc.SAFE and (col == col[0]).all():
        base, step = grids[c] if grids[c][0] == col[0] else (int(col[0]), 1)
    default = (base, step) == grids[c]
    options = [(0, (col - base) // step)]
    p = plan.get(c)
    if p is not None and disc.fits(p, data) and np.abs(col).max() < disc.SAFE:
        pred = disc.evaluate(p, data)
        if np.abs(pred).max() < disc.SAFE:
            options.append((1, disc.snap_residual(col, pred, base, step)))
    best = None
    for used, stream in options:
        pick = None if only is None else {(b, o) for u, b, o in (k for k in only if len(k) == 3) if u == used}
        if pick is not None and not pick:
            continue
        tried = {}
        found = compress_stream(stream, level, allow, pick, tried)
        if found is None:
            continue
        backend, order, payload = found
        chunk = bytearray()
        chunk.append(used << 7 | default << 6 | backend << 4 | order)
        if not default:
            put_sv(chunk, base)
            put_uv(chunk, step)
        put_uv(chunk, len(payload))
        chunk += payload
        if sizes is not None:
            head = len(chunk) - len(payload)
            sizes.update({(used, b, o): head + n for (b, o), n in (tried or {(backend, order): len(payload)}).items()})
        if best is None or len(chunk) < len(best):
            best = chunk
    view = raw.float_view(col) if raw_float and (only is None or ('view',) in only) else None
    if view is not None:
        chunk = bytearray([(grids[c] == (0, 1)) << 6 | PCODEC << 4 | FLOAT_VIEW])
        if grids[c] != (0, 1):
            put_sv(chunk, 0)
            put_uv(chunk, 1)
        put_uv(chunk, len(view))
        chunk += view
        if sizes is not None:
            sizes[('view',)] = len(chunk)
        if best is None or len(chunk) < len(best):
            best = chunk
    if best is None:
        if sizes is not None:
            sizes.clear()
        return encode_channel(data, c, plan, grids, level, allow, use_grid, raw_float, None, sizes)
    if sizes is not None and only is None:
        sizes['_full'] = True
    return bytes(best)


def decode_block(raw: bytes, ncols: int, plan: dict, grids: list, stats: dict | None = None) -> np.ndarray:
    r = Reader(raw)
    rows = r.uv()
    data = np.zeros((rows, ncols), dtype=np.int64)
    for c in disc.decode_order(ncols, plan):
        flags = r.take(1)[0]
        used, default, backend, order = flags >> 7, (flags >> 6) & 1, (flags >> 4) & 3, flags & 15
        base, step = grids[c] if default else (r.sv(), r.uv())
        if step < 1:
            raise ValueError('invalid step')
        payload = r.take(r.uv())
        if stats is not None:
            stats['payload'] = stats.get('payload', 0) + len(payload)
        if order == FLOAT_VIEW:
            if backend != PCODEC or used or (base, step) != (0, 1) or pcodec is None:
                raise ValueError('invalid float channel')
            stream = pco_values(payload, np.float64, rows).view(np.int64)
        elif order > 2:
            raise ValueError('invalid delta order')
        else:
            stream = decompress_stream(backend, order, payload, rows)
        if not used:
            data[:, c] = base + step * stream
        elif c in plan:
            snapped = base + step * disc.round_div(disc.evaluate(plan[c], data) - base, step)
            data[:, c] = snapped + step * stream
        else:
            raise ValueError('block uses a predictor the file does not define')
    if r.pos != len(raw):
        raise ValueError('trailing bytes in block')
    return data


def write_plan(out: bytearray, plan: dict) -> None:
    put_uv(out, len(plan))
    for target, p in sorted(plan.items()):
        put_uv(out, target)
        out.append(p.kind)
        for seq, put in ((p.sources, put_uv), (p.weights, put_sv)):
            put_uv(out, len(seq))
            for v in seq:
                put(out, v)
        put_sv(out, p.shift)
        put_sv(out, p.intercept)


def read_plan(r: Reader, ncols: int) -> dict:
    plan = {}
    for _ in range(r.uv()):
        target, kind = r.uv(), r.take(1)[0]
        sources = tuple(r.uv() for _ in range(r.uv()))
        weights = tuple(r.sv() for _ in range(r.uv()))
        valid = (target < ncols and target not in plan and all(s < ncols for s in sources)
                 and (len(sources) == disc.ARITY.get(kind, -1) and len(weights) == 1
                      or kind == disc.LINEAR and 0 < len(weights) == len(sources)))
        if not valid or disc.creates_cycle(plan, target, sources):
            raise ValueError('invalid predictor plan')
        plan[target] = disc.Predictor(kind, sources, weights, r.sv(), r.sv())
    return plan


# ---------------- floats ----------------
def float_measure(values: np.ndarray, is_float: bool) -> int:
    if pcodec is not None:
        return len(_pco.simple_compress(np.ascontiguousarray(values), pcodec.ChunkConfig()))
    raw = values.tobytes() if is_float else varints(delta(values, 1))
    return len(zstandard.compress(raw, 3))


def to_ints(col: np.ndarray) -> flt.Mapped:
    return flt.to_ints(col, float_measure)


def internal(columns: list[np.ndarray]) -> tuple[list, np.ndarray]:
    """Column mappings and the internal int64 channel matrix (user columns, then extra channels)."""
    maps = [to_ints(c) for c in columns]
    rows = len(maps[0].ints) if maps else 0
    if any(len(m.ints) != rows or any(len(x) != rows for x in m.extras) for m in maps):
        raise ValueError('columns differ in length')
    return maps, stack(maps)


def encode(columns: list[np.ndarray], block_rows: int = 4096, level: int = 19,
           allow: tuple[int, ...] = (ZSTD, RICE, PCODEC), plan: dict | None = None,
           discover: bool = True, kinds=None, use_grid: bool = True,
           grids: list | None = None, checksum: bool = False, learn_rows: int = 2048,
           raw_fallback: bool = False, raw_sample: int | None = 16384, raw_sources: str = 'greedy',
           raw_screen: float | None = 0.05, raw_cache: int | None = 64 << 20,
           adaptive: dict | None = None, info: dict | None = None) -> bytes:
    """`plan` and `grids` given by the caller are used as-is (e.g. learned on other data).

    Optional modes, off by default, readable by every TCZ2 decoder: `raw_fallback` (`tcz_raw.fallback_columns`;
    the other raw_* defaults are the measured mode), `adaptive` (`tcz_select.Trials`). `info` gets their counts."""
    if block_rows < 1:
        raise ValueError('block_rows must be positive')
    maps, data = internal(columns)
    rows = len(data)
    raw_float = {i for i, m in enumerate(maps) if m.kind == FLOAT_BITS}
    learn = data[:max(block_rows, learn_rows)]
    if plan is None and discover and rows:
        plan = disc.discover(learn, measure=quick_bytes, sample=learn_rows, kinds=kinds)
    plan = plan or {}
    if grids is None:
        grids = [disc.grid(learn[:, c]) if use_grid and rows else (0, 1) for c in range(data.shape[1])]
    if len(grids) != data.shape[1]:
        raise ValueError('one grid per internal channel is required')
    chunks = raw.Chunks(raw_cache) if raw_cache and raw_fallback else None
    if raw_fallback and rows:
        data, plan, grids, flips = raw.choose(columns, maps, data, plan, grids, level, allow, use_grid, block_rows,
                                              raw_sample or len(learn), len(learn), raw_sources, info, raw_screen,
                                              chunks)
        raw_float |= flips
    out = bytearray(MAGIC)
    for v in (rows, block_rows, len(maps), CRC if checksum else 0):
        put_uv(out, v)
    for m in maps:
        out += bytes((m.kind, m.exp))
        if m.kind == FLOAT_SCALED:
            put_uv(out, m.div)
            out.append(m.flags)
    write_plan(out, plan)
    for base, step in grids:
        put_sv(out, base)
        put_uv(out, step)
    if checksum:
        out += struct.pack('<I', zlib.crc32(out))
    trials = None if adaptive is None else select.Trials(**adaptive)
    for start in range(0, rows, block_rows):
        block = encode_block(data[start:start + block_rows], plan, grids, level, allow, use_grid,
                             raw_float if PCODEC in allow else set(), trials, start // block_rows, chunks)
        put_uv(out, len(block))
        out += block
        if checksum:
            out += struct.pack('<I', zlib.crc32(block))
    if trials is not None and info is not None:
        info.update(trials_full=trials.full, trials_total=trials.total)
    if chunks is not None and info is not None:
        info.update(cache_hits=chunks.hits, cache_bytes=chunks.size)
    return bytes(out)


def decode(raw: bytes, stats: dict | None = None) -> list[np.ndarray]:
    """Decode a TCZ2 file; `stats`, if given, receives byte counts by part of the format."""
    if raw[:4] != MAGIC:
        raise ValueError('not a TCZ2 file')
    r = Reader(raw[4:])
    rows, block_rows, ncols, options = r.uv(), r.uv(), r.uv(), r.uv()
    if block_rows < 1 or ncols > 1 << 16 or options & ~CRC:
        raise ValueError('invalid header')
    types = []
    for _ in range(ncols):
        kind, exp = r.take(2)
        div, flags = (r.uv(), r.take(1)[0]) if kind == FLOAT_SCALED else (1, 0)
        types.append((kind, exp, div, flags))
    nint = ncols + sum(flt.n_extras(k, f) for k, _, _, f in types)
    plan_at = r.pos
    plan = read_plan(r, nint)
    plan_bytes = r.pos - plan_at
    grids = [(r.sv(), r.uv()) for _ in range(nint)]
    if any(step < 1 for _, step in grids):
        raise ValueError('invalid grid')
    crc = 4 if options & CRC else 0
    if crc and struct.unpack('<I', r.take(4))[0] != zlib.crc32(raw[:4 + r.pos - 4]):
        raise ValueError('header checksum mismatch')
    if stats is not None:
        stats.update(header=4 + r.pos - plan_bytes - crc, plan=plan_bytes, checksum=crc, payload=0,
                     block_framing=0)
    parts = []
    while r.pos < len(r.raw):
        at = r.pos
        block = r.take(r.uv())
        if crc and struct.unpack('<I', r.take(4))[0] != zlib.crc32(block):
            raise ValueError('block checksum mismatch')
        parts.append(decode_block(block, nint, plan, grids, stats))
        if stats is not None:
            stats['checksum'] += crc
            stats['block_framing'] += r.pos - at - crc
    data = np.concatenate(parts) if parts else np.zeros((0, nint), np.int64)
    if len(data) != rows:
        raise ValueError('row count mismatch')
    if stats is not None:
        stats['block_framing'] -= stats['payload']
    extra = iter(range(ncols, nint))
    return [flt.from_ints(k, e, d, f, data[:, i], [data[:, next(extra)] for _ in range(flt.n_extras(k, f))])
            for i, (k, e, d, f) in enumerate(types)]
