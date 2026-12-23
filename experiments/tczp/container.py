"""TCZP2: the experimental pooled container (TCZP, `pool.py`) with integrity checks. Python reference;
the native port is `rust/src/v2.rs`, and both must write the same bytes and accept and reject the same files.

Layout (all fixed-width integers little-endian):
    b'TZP2', options byte (bit 0: block checksums; other bits must be 0),
    uv(len h), h = TCZ2 header without checksum, uv(G), uv class per internal channel,
    u32 FileID = CRC32 of all block bodies in order, u32 HeaderCRC = CRC32 of every byte above;
    then exactly ceil(rows / block_rows) blocks, each uv(len) + body [+ u32 BlockCRC if bit 0], where
    BlockCRC = CRC32(u32 HeaderCRC || u64 index || u64 len || body) and the body is a TCZP block body.
    Block i must hold min(block_rows, rows - i * block_rows) rows; nothing may follow the last block.

The header checksum is always present, so a damaged options byte cannot switch block checks off unnoticed.
Binding each block checksum to the header checksum, its position and its length detects blocks that are moved,
dropped or repeated. Files with the same schema can have equal headers; FileID makes the header checksums of
files with different contents differ, so a block taken from such a file is detected too. A reader never needs
FileID to be right: it only enters the checksums. Without block checksums (research profile) only the header,
the block count and each block's row count are checked; equal-sized blocks can then be swapped unnoticed.

Old TCZP files are read by `decode` with the same strict rules (`parse_v1`); this module does not change
`pool.py`, which is part of the frozen N2 harness.
"""
import struct
import zlib

import numpy as np

from src import tcz, tcz_float as flt
from src import tcz_discover as disc
from experiments.tczp import pool

MAGIC = b'TZP2'
V1 = pool.MAGIC
BLOCK_CRC = 1
MAX_CLASSES = 64
MAX_COLS = 1 << 16
TAGS = (pool.SEPARATE, tcz.ZSTD, tcz.RICE, tcz.PCODEC)
I64_MAX = (1 << 63) - 1


def u32(b: bytes) -> int:
    return struct.unpack('<I', b)[0]


def block_crc(header_crc: int, index: int, body: bytes) -> int:
    c = zlib.crc32(struct.pack('<IQQ', header_crc, index, len(body)))
    return zlib.crc32(body, c)


def parse_tcz2_head(h: bytes) -> dict:
    """A TCZ2 header without checksum that fills `h` exactly, checked as strictly as the native reader."""
    if h[:4] != tcz.MAGIC:
        raise ValueError('invalid TCZ2 header')
    r = tcz.Reader(h[4:])
    rows, block_rows, ncols, options = r.uv(), r.uv(), r.uv(), r.uv()
    if block_rows < 1 or ncols > MAX_COLS or options != 0:
        raise ValueError('invalid header')
    types = []
    for _ in range(ncols):
        kind, exp = r.take(2)
        div, flags = (r.uv(), r.take(1)[0]) if kind == flt.FLOAT_SCALED else (1, 0)
        ok = (kind in (flt.INT, flt.FLOAT_BITS) or kind in (flt.FLOAT_DEC, flt.FLOAT_DEC_MASK) and exp <= 15
              or kind == flt.FLOAT_SCALED and exp <= 15 and 1 <= div < 1 << 53)
        if not ok:
            raise ValueError('unknown column type')
        types.append((kind, exp, div, flags))
    nint = ncols + sum(flt.n_extras(k, f) for k, _, _, f in types)
    plan = tcz.read_plan(r, nint)
    if any(not -62 <= p.shift <= 62 for p in plan.values()):
        raise ValueError('invalid predictor shift')
    grids = []
    for _ in range(nint):
        base, step = r.sv(), r.uv()
        if not 1 <= step <= I64_MAX:
            raise ValueError('invalid grid')
        grids.append((base, step))
    if r.pos != len(r.raw):
        raise ValueError('invalid TCZ2 header')
    return dict(rows=rows, block_rows=block_rows, types=types, nint=nint, plan=plan, grids=grids,
                order=disc.decode_order(nint, plan))


def classes_part(r: tcz.Reader, nint: int) -> tuple[int, list[int]]:
    groups = r.uv()
    if not 1 <= groups <= MAX_CLASSES:
        raise ValueError('invalid class count')
    cls = [r.uv() for _ in range(nint)]
    if any(g >= groups for g in cls):
        raise ValueError('invalid class map')
    return groups, cls


def parse_header(raw: bytes) -> dict:
    """Signature, options, TCZ2 header and class table of a TCZP2 file, with the header checksum checked.
    `end` is where the first block starts; the bytes before it are all a block decoder needs."""
    if raw[:4] != MAGIC:
        raise ValueError('not a TCZP2 file')
    if len(raw) < 5 or raw[4] & ~BLOCK_CRC:
        raise ValueError('invalid options')
    r = tcz.Reader(raw)
    r.pos = 5
    h = r.take(r.uv())
    head = parse_tcz2_head(h)
    groups, cls = classes_part(r, head['nint'])
    file_id = u32(r.take(4))
    at = r.pos
    stored = u32(r.take(4))
    if stored != zlib.crc32(raw[:at]):
        raise ValueError('header checksum mismatch')
    return dict(head, tcz2_head=h, groups=groups, cls=cls, file_id=file_id, header_crc=stored, block_crc=bool(raw[4] & BLOCK_CRC),
                end=r.pos)


def expected_rows(head: dict, index: int) -> int:
    return min(head['block_rows'], head['rows'] - index * head['block_rows'])


def parse(raw: bytes) -> tuple[dict, list[bytes]]:
    """Header and block bodies of a TCZP2 file, every check applied."""
    head = parse_header(raw)
    r = tcz.Reader(raw)
    r.pos = head['end']
    nblocks = -(-head['rows'] // head['block_rows'])
    bodies = []
    for i in range(nblocks):
        if r.pos >= len(raw):
            raise ValueError('missing blocks')
        body = r.take(r.uv())
        if head['block_crc'] and u32(r.take(4)) != block_crc(head['header_crc'], i, body):
            raise ValueError('block checksum mismatch')
        if tcz.Reader(body).uv() != expected_rows(head, i):
            raise ValueError('row count mismatch')
        bodies.append(body)
    if r.pos != len(raw):
        raise ValueError('trailing bytes after the last block')
    return head, bodies


def parse_v1(raw: bytes) -> tuple[dict, list[bytes]]:
    """Header and block bodies of an old TCZP file, with the checks of the native reader."""
    if raw[:4] != V1:
        raise ValueError('not a TCZP file')
    r = tcz.Reader(raw)
    r.pos = 4
    h = r.take(r.uv())
    head = parse_tcz2_head(h)
    groups, cls = classes_part(r, head['nint'])
    head.update(tcz2_head=h, groups=groups, cls=cls)
    bodies, start = [], 0
    while r.pos < len(raw):
        body = r.take(r.uv())
        n = tcz.Reader(body).uv()
        if not 1 <= n <= head['block_rows'] or n > head['rows'] - start:
            raise ValueError('row count mismatch')
        bodies.append(body)
        start += n
    if start != head['rows']:
        raise ValueError('row count mismatch')
    return head, bodies


def wrap(v1: bytes, checksums: bool = True) -> bytes:
    """TCZP2 bytes for a TCZP file; the blocks are copied unchanged."""
    head, bodies = parse_v1(v1)
    out = bytearray(MAGIC) + bytes([BLOCK_CRC if checksums else 0])
    out += pool.uv(len(head['tcz2_head'])) + head['tcz2_head'] + pool.uv(head['groups'])
    out += b''.join(pool.uv(g) for g in head['cls'])
    file_id = 0
    for body in bodies:
        file_id = zlib.crc32(body, file_id)
    out += struct.pack('<I', file_id)
    hcrc = zlib.crc32(out)
    out += struct.pack('<I', hcrc)
    for i, body in enumerate(bodies):
        out += pool.uv(len(body)) + body
        if checksums:
            out += struct.pack('<I', block_crc(hcrc, i, body))
    return bytes(out)


def encode(columns: list, block_rows: int = 4096, level: int = 19, learn_rows: int = 2048, checksums: bool = True,
           info: dict | None = None, **options) -> bytes:
    return wrap(pool.encode(columns, block_rows, level, learn_rows, info, **options), checksums)


def pco_type(payload: bytes, dtype) -> None:
    """The stable Python TCZ2 decoder casts any Pcodec chunk to the type it expects; the native one rejects a
    chunk of another number type, and so must the reference."""
    if tcz.pcodec is not None and np.asarray(tcz._pco.simple_decompress(payload)).dtype != dtype:
        raise ValueError('pcodec chunk of another number type')


def checked(read):
    """Errors of the backends (Zstd, Pcodec) on damaged payloads raised as ValueError, like every other check."""
    def run(*args):
        try:
            return read(*args)
        except (RuntimeError, pool.zstandard.ZstdError) as exc:
            raise ValueError(f'damaged payload: {exc}') from exc
    run.__doc__ = read.__doc__
    return run


def tcz2_block(head: dict, body: bytes) -> bytes:
    """The TCZ2 block equal to one TCZP block body, every service field checked as the native reader does."""
    b = tcz.Reader(body)
    rows = b.uv()
    recs, sizes = [], [0] * head['groups']
    for c in head['order']:
        flags = b.take(1)[0]
        at = b.pos
        grid = head['grids'][c]
        if not (flags >> 6) & 1:
            grid = (b.sv(), b.uv())
            if not 1 <= grid[1] <= I64_MAX:
                raise ValueError('invalid grid')
        if flags & 15 == tcz.FLOAT_VIEW and ((flags >> 4) & 3 != tcz.PCODEC or flags >> 7 or grid != (0, 1)):
            raise ValueError('invalid float channel')
        recs.append([c, flags, b.raw[at:b.pos], None])
        sizes[head['cls'][c]] += pool.poolable(flags)
    tags = [pool.SEPARATE] * head['groups']
    flag = b.take(1)[0]
    if flag not in (0, 1):
        raise ValueError('invalid pool flag')
    if flag:
        for g in range(head['groups']):
            if sizes[g] >= 2:
                tags[g] = b.take(1)[0]
                if tags[g] not in TAGS:
                    raise ValueError('invalid pool tag')
    for x in recs:
        if not (pool.poolable(x[1]) and tags[head['cls'][x[0]]] != pool.SEPARATE):
            x[3] = b.take(b.uv())
            if (x[1] >> 4) & 3 == tcz.PCODEC:
                pco_type(x[3], np.float64 if x[1] & 15 == tcz.FLOAT_VIEW else np.int64)
    fast = None
    for g in range(head['groups']):
        if tags[g] == pool.SEPARATE:
            continue
        group = [x for x in recs if x[3] is None and head['cls'][x[0]] == g]
        payload = b.take(b.uv())
        if tags[g] == tcz.PCODEC:
            pco_type(payload, np.int64)
        values = pool.unpack(tags[g], payload, rows * len(group))
        fast = fast or pool.zstandard.ZstdCompressor(level=1, write_checksum=False, write_content_size=True)
        for i, x in enumerate(group):
            if x[1] & 15 > 2:
                raise ValueError('invalid delta order')
            x[1] = x[1] & 0xCF | tcz.ZSTD << 4
            x[3] = fast.compress(tcz.varints(values[i * rows:(i + 1) * rows]))
    if b.pos != len(b.raw):
        raise ValueError('trailing bytes in block')
    out = bytearray(pool.uv(rows))
    for _, flags, grid, payload in recs:
        out += bytes([flags]) + grid + pool.uv(len(payload)) + payload
    return bytes(out)


def to_tcz2(head: dict, bodies: list[bytes], rows: int | None = None) -> bytes:
    """A TCZ2 file holding `bodies`; `rows` replaces the row count (a single block decoded on its own)."""
    h = head['tcz2_head']
    if rows is not None:
        r = tcz.Reader(h[4:])
        r.uv()
        h = h[:4] + pool.uv(rows) + h[4 + r.pos:]
    out = bytearray(h)
    for body in bodies:
        block = tcz2_block(head, body)
        out += pool.uv(len(block)) + block
    return bytes(out)


@checked
def decode(raw: bytes) -> list[np.ndarray]:
    """Columns of a TCZP2 file, or of an old TCZP file."""
    head, bodies = parse_v1(raw) if raw[:4] == V1 else parse(raw)
    return tcz.decode(to_tcz2(head, bodies))


def locate(raw: bytes) -> tuple[bytes, list[bytes]]:
    """Header bytes and the bytes of each block (length, body and checksum), for decoding blocks one by one."""
    head = parse_header(raw)
    r = tcz.Reader(raw)
    r.pos = head['end']
    out = []
    while r.pos < len(raw):
        at = r.pos
        r.take(r.uv())
        if head['block_crc']:
            r.take(4)
        out.append(raw[at:r.pos])
    return raw[:head['end']], out


@checked
def decode_block(header: bytes, index: int, block: bytes) -> list[np.ndarray]:
    """One block, from the header bytes, the block's position and its bytes only (as `locate` cuts them)."""
    head = parse_header(header)
    if head['end'] != len(header):
        raise ValueError('trailing bytes after the header')
    if not 0 <= index < -(-head['rows'] // head['block_rows']):
        raise ValueError('block index out of range')
    r = tcz.Reader(block)
    body = r.take(r.uv())
    if head['block_crc'] and u32(r.take(4)) != block_crc(head['header_crc'], index, body):
        raise ValueError('block checksum mismatch')
    if r.pos != len(block):
        raise ValueError('trailing bytes after the block')
    n = expected_rows(head, index)
    if tcz.Reader(body).uv() != n:
        raise ValueError('row count mismatch')
    return tcz.decode(to_tcz2(head, [body], n))
