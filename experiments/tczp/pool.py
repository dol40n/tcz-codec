"""Experimental TCZP container (not TCZ2): in each block, the residual streams of channels with a
similar scale are compressed as one pooled stream when that is smaller. A TCZ2 decoder rejects the file.

Layout: b'TCZP', uv(len(h)), h = the TCZ2 header (no checksum), uv(G), uv class per internal channel,
then per block uv(len) and: uv(rows), flags and grid of every channel in decode order, one byte (0: no
pools), if not 0 a tag (SEPARATE or the pooled backend) per class with two or more members, then
uv(len) + payload of each channel not in a pooled class, then uv(len) + payload of each pooled class.
Members of a class are its channels in decode order whose record is Zstd, Rice or Pcodec; a pool is the
concatenation of their delta streams.

`decode` rebuilds a TCZ2 file (pooled members re-encoded with Zstd-1 at their delta order) and decodes it
with `tcz.decode`, so its speed says nothing about a native decoder."""
import numpy as np
import zstandard

from src import tcz
from src import tcz_discover as disc
from src.tcz import CONST, FLOAT_VIEW, PCODEC, RICE, ZSTD, Reader, put_uv

MAGIC = b'TCZP'
SEPARATE = 255


def uv(n: int) -> bytes:
    out = bytearray()
    put_uv(out, n)
    return bytes(out)


def header(raw: bytes) -> tuple[int, int, dict]:
    """End of the TCZ2 header, number of internal channels and the plan."""
    if raw[:4] != tcz.MAGIC:
        raise ValueError('not a TCZ2 file')
    r = Reader(raw[4:])
    _, _, ncols, options = r.uv(), r.uv(), r.uv(), r.uv()
    if options:
        raise ValueError('checksummed TCZ2 files are not supported here')
    nint = ncols
    for _ in range(ncols):
        kind, _ = r.take(2)
        flags = (r.uv(), r.take(1)[0])[1] if kind == tcz.FLOAT_SCALED else 0
        nint += tcz.flt.n_extras(kind, flags)
    plan = tcz.read_plan(r, nint)
    for _ in range(nint):
        r.sv(), r.uv()
    return 4 + r.pos, nint, plan


def channel_keys(raw: bytes) -> list[tuple[int, int]]:
    """(column, -1) for each main channel, then (column, k) for the k-th extra channel of a column."""
    r = Reader(raw[4:])
    _, _, ncols, _ = r.uv(), r.uv(), r.uv(), r.uv()
    extras = []
    for _ in range(ncols):
        kind, _ = r.take(2)
        flags = (r.uv(), r.take(1)[0])[1] if kind == tcz.FLOAT_SCALED else 0
        extras.append(tcz.flt.n_extras(kind, flags))
    return [(c, -1) for c in range(ncols)] + [(c, k) for c, n in enumerate(extras) for k in range(n)]


def blocks(raw: bytes, start: int) -> list[bytes]:
    r, out = Reader(raw[start:]), []
    while r.pos < len(r.raw):
        out.append(r.take(r.uv()))
    return out


def records(block: bytes, nint: int, plan: dict) -> tuple[int, list]:
    """Rows and (channel, flags, grid bytes, payload) in decode order."""
    r = Reader(block)
    rows, out = r.uv(), []
    for c in disc.decode_order(nint, plan):
        flags = r.take(1)[0]
        at = r.pos
        if not (flags >> 6) & 1:
            r.sv(), r.uv()
        grid = r.raw[at:r.pos]
        out.append((c, flags, grid, r.take(r.uv())))
    return rows, out


def poolable(flags: int) -> bool:
    return (flags & 15) != FLOAT_VIEW and (flags >> 4) & 3 != CONST


def stream(flags: int, payload: bytes, rows: int) -> np.ndarray:
    """The delta stream a record holds."""
    backend, order = (flags >> 4) & 3, flags & 15
    return tcz.delta(tcz.decompress_stream(backend, order, payload, rows), order)


def pack(values: np.ndarray, level: int) -> tuple[int, bytes]:
    values = np.ascontiguousarray(values, dtype=np.int64)
    options = [(ZSTD, zstandard.ZstdCompressor(level=level, write_checksum=False, write_content_size=True)
                .compress(tcz.varints(values))), (RICE, tcz.rice_encode(values))]
    if tcz.pcodec is not None:
        options.append((PCODEC, tcz._pco.simple_compress(values, tcz.pcodec.ChunkConfig())))
    return min(options, key=lambda x: len(x[1]))


def unpack(tag: int, payload: bytes, count: int) -> np.ndarray:
    if tag not in (ZSTD, RICE, PCODEC):
        raise ValueError('invalid pool tag')
    return tcz.decompress_stream(tag, 0, payload, count)


def classes(parsed: list, nint: int, learn_rows: int) -> list[int]:
    """Class = half the rounded mean log2(1 + median |delta stream|) over the blocks in the first rows."""
    seen, rows = {}, 0
    for n, recs in parsed:
        if rows >= learn_rows:
            break
        rows += n
        for c, flags, _, payload in recs:
            if poolable(flags):
                seen.setdefault(c, []).append(np.log2(1 + np.median(np.abs(stream(flags, payload, n)))))
    return [int(round(np.mean(seen[c]))) // 2 + 1 if c in seen else 0 for c in range(nint)]


def train_classes(source: bytes, learn_rows: int = 2048) -> dict:
    """Class of each internal channel, keyed by `channel_keys`, from a TCZ2 file of training rows."""
    start, nint, plan = header(source)
    found = classes([records(b, nint, plan) for b in blocks(source, start)], nint, learn_rows)
    return dict(zip(channel_keys(source), found))


def encode(columns: list[np.ndarray], block_rows: int = 4096, level: int = 19, learn_rows: int = 2048,
           info: dict | None = None, class_map: dict | None = None, **options) -> bytes:
    raw = tcz.encode(columns, block_rows, level, checksum=False, learn_rows=learn_rows, **options)
    return repack(raw, level, learn_rows, info, class_map)


def repack(raw: bytes, level: int = 19, learn_rows: int = 2048, info: dict | None = None,
           class_map: dict | None = None) -> bytes:
    """TCZP from a TCZ2 file without checksums. Classes come from the first `learn_rows` rows of the file
    itself, or from `class_map` (`train_classes` of other rows; channels it lacks get class 0); the class
    of every channel is stored in the file either way."""
    start, nint, plan = header(raw)
    parsed = [records(b, nint, plan) for b in blocks(raw, start)]
    if class_map is None:
        cls = classes(parsed, nint, learn_rows)
    else:
        cls = [class_map.get(k, 0) for k in channel_keys(raw)]
        if info is not None:
            info.update(class_source='train')
    groups = max(cls, default=0) + 1
    out = bytearray(MAGIC) + uv(start) + raw[:start] + uv(groups) + b''.join(uv(g) for g in cls)
    pooled_blocks = 0
    for rows, recs in parsed:
        members = {}
        for c, flags, _, payload in recs:
            if poolable(flags):
                members.setdefault(cls[c], []).append((flags, payload))
        tags, pools = [SEPARATE] * groups, []
        for g in range(groups):
            group = members.get(g, [])
            if len(group) < 2:
                continue
            tag, payload = pack(np.concatenate([stream(f, p, rows) for f, p in group]), level)
            if len(payload) + len(uv(len(payload))) < sum(len(p) + len(uv(len(p))) for _, p in group):
                tags[g] = tag
                pools.append(uv(len(payload)) + payload)
        body = bytearray(uv(rows))
        for c, flags, grid, payload in recs:
            body += bytes([flags]) + grid
        body.append(bool(pools))
        if pools:
            body += bytes(tags[g] for g in range(groups) if len(members.get(g, [])) >= 2)
        for c, flags, grid, payload in recs:
            if not (poolable(flags) and tags[cls[c]] != SEPARATE):
                body += uv(len(payload)) + payload
        body += b''.join(pools)
        pooled_blocks += bool(pools)
        out += uv(len(body)) + body
    if info is not None:
        info.update(tcz2_bytes=len(raw), blocks=len(parsed), pooled_blocks=pooled_blocks, classes=groups)
    return bytes(out)


def to_tcz2(raw: bytes) -> bytes:
    if raw[:4] != MAGIC:
        raise ValueError('not a TCZP file')
    r = Reader(raw[4:])
    head = r.take(r.uv())
    start, nint, plan = header(head)
    if start != len(head):
        raise ValueError('invalid TCZ2 header')
    groups = r.uv()
    cls = [r.uv() for _ in range(nint)]
    if any(g >= groups for g in cls):
        raise ValueError('invalid class map')
    fast = zstandard.ZstdCompressor(level=1, write_checksum=False, write_content_size=True)
    out = bytearray(head)
    while r.pos < len(r.raw):
        b = Reader(r.take(r.uv()))
        rows = b.uv()
        recs = []
        for c in disc.decode_order(nint, plan):
            flags = b.take(1)[0]
            at = b.pos
            if not (flags >> 6) & 1:
                b.sv(), b.uv()
            recs.append([c, flags, b.raw[at:b.pos], None])
        sizes = [0] * groups
        for c, flags, _, _ in recs:
            sizes[cls[c]] += poolable(flags)
        tags = [SEPARATE] * groups
        if b.take(1)[0]:
            for g in range(groups):
                if sizes[g] >= 2:
                    tags[g] = b.take(1)[0]
        for x in recs:
            if not (poolable(x[1]) and tags[cls[x[0]]] != SEPARATE):
                x[3] = b.take(b.uv())
        for g in range(groups):
            if tags[g] == SEPARATE:
                continue
            group = [x for x in recs if x[3] is None and cls[x[0]] == g]
            if len(group) < 2:
                raise ValueError('a pooled class needs two members')
            values = unpack(tags[g], b.take(b.uv()), rows * len(group))
            for i, x in enumerate(group):
                x[1] = x[1] & 0xCF | ZSTD << 4
                x[3] = fast.compress(tcz.varints(values[i * rows:(i + 1) * rows]))
        if b.pos != len(b.raw):
            raise ValueError('trailing bytes in block')
        block = bytearray(uv(rows))
        for _, flags, grid, payload in recs:
            block += bytes([flags]) + grid + uv(len(payload)) + payload
        out += uv(len(block)) + block
    return bytes(out)


def decode(raw: bytes) -> list[np.ndarray]:
    return tcz.decode(to_tcz2(raw))
