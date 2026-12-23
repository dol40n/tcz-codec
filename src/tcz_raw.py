"""Encoder-side choice between a scaled float column with corrections and its raw float bits."""
import hashlib
import time

import numpy as np

from . import tcz_discover as disc
from . import tcz_select as select

try:
    import pcodec
    from pcodec import standalone as _pco
except ImportError:
    pcodec = None


def float_view(col: np.ndarray) -> bytes | None:
    """Pcodec float-mode payload for a raw-bits channel, if it decodes back bit for bit."""
    if pcodec is None:
        return None
    payload = _pco.simple_compress(np.ascontiguousarray(col.view(np.float64)), pcodec.ChunkConfig())
    back = np.asarray(_pco.simple_decompress(payload), dtype=np.float64).view(np.int64)
    return payload if np.array_equal(back, col) else None


def choose(columns, maps, data, plan, grids, level, allow, use_grid, block_rows, sample, learn_rows, sources, info,
           screen, chunks):
    """`fallback_columns`, then `apply` if any column switches: (data, plan, grids, switched columns)."""
    flips = fallback_columns(columns, maps, data, plan, grids, level, allow, use_grid, block_rows, sample, sources,
                             info, screen, chunks)
    if flips:
        data, plan, grids = apply(columns, maps, plan, grids, flips, learn_rows, use_grid)
    return data, plan, grids, flips


class Chunks:
    """Channel records priced during the choice, reused by the file writer when every input matches.

    The key holds all that `tcz.encode_channel` reads: the channel's values, its predictor with the
    values of its sources, its grid, the level, the backends, the grid switch and the raw-float flag.
    Records stop being added once they hold `limit` bytes.
    """

    def __init__(self, limit: int = 64 << 20):
        self.limit, self.size, self.hits, self.store = limit, 0, 0, {}

    @staticmethod
    def key(data, c, plan, grids, level, allow, use_grid, raw_float) -> tuple:
        h = hashlib.blake2b(np.ascontiguousarray(data[:, c]).tobytes(), digest_size=32)
        p = plan.get(c)
        if p is not None:
            for s in p.sources:
                h.update(np.ascontiguousarray(data[:, s]).tobytes())
        head = None if p is None else (p.kind, p.weights, p.shift, p.intercept, len(p.sources))
        return len(data), h.digest(), head, tuple(grids[c]), level, tuple(allow), use_grid, bool(raw_float)

    def encode(self, data, c, plan, grids, level, allow, use_grid, raw_float) -> bytes:
        from . import tcz
        k = self.key(data, c, plan, grids, level, allow, use_grid, raw_float)
        chunk = self.store.get(k)
        if chunk is not None:
            self.hits += 1
            return chunk
        chunk = tcz.encode_channel(data, c, plan, grids, level, allow, use_grid, raw_float)
        if self.size + len(chunk) <= self.limit:
            self.store[k] = chunk
            self.size += len(chunk)
        return chunk


def fallback_columns(columns, maps, data, plan, grids, level, allow, use_grid, block_rows, sample,
                     sources: str = 'keep', info: dict | None = None, screen: float | None = None,
                     chunks: Chunks | None = None) -> set:
    """Scaled float columns with corrections to store as raw float bits, priced on the first `sample` rows.

    Both forms are priced with the block encoder itself. `sources`: 'keep' never switches a column
    that feeds a predictor (the scaled form is priced with the plan); 'greedy' and 'mincut' weigh
    each column against the predictors that need its scale, switching one column at a time or
    choosing jointly by minimum cut.
    `screen`: price fully only columns whose raw bits cost less than (1 + screen) times the scaled
    channels when both are priced with Pcodec alone; the others keep their scale.
    `chunks`: keep the priced records for the file writer.
    """
    from . import tcz
    n = len(maps)
    owner = list(range(n)) + [i for i, m in enumerate(maps) for _ in m.extras]
    cand = [i for i, m in enumerate(maps) if m.kind == tcz.FLOAT_SCALED and m.flags & tcz.flt.HAS_CORR]
    if not cand:
        return set()
    clock = time.process_time()
    parts = [data[a:a + block_rows] for a in range(0, min(sample, len(data)), block_rows)]

    run = tcz.encode_channel if chunks is None else chunks.encode

    def price(ch: int, pl: dict, alw=allow) -> int:
        return sum(len((run if alw == allow else tcz.encode_channel)(part, ch, pl, grids, level, alw, use_grid, False))
                   for part in parts)

    def raw_price(i: int, alw=allow) -> int:
        bits = np.asarray(columns[i], dtype=np.float64)[:sample].view(np.int64)[:, None]
        bits_grid = [disc.grid(bits[:, 0]) if use_grid else (0, 1)]
        return sum(len((run if alw == allow else tcz.encode_channel)(bits[a:a + block_rows], 0, {}, bits_grid, level,
                                                                     alw, use_grid, tcz.PCODEC in alw))
                   for a in range(0, len(bits), block_rows))

    own = {i: [ch for ch in range(len(owner)) if owner[ch] == i] for i in cand}
    screened = 0
    if screen is not None and tcz.PCODEC in allow and tcz.pcodec is not None:
        quick = (tcz.PCODEC,)
        keep = [i for i in cand if raw_price(i, quick) >= (1 + screen) * sum(price(ch, {}, quick) for ch in own[i])]
        screened = len(keep)
        cand = [i for i in cand if i not in keep]
        if info is not None:
            info.update(raw_screened=screened, raw_screen_s=time.process_time() - clock)
        if not cand:
            if info is not None:
                info.update(raw_candidates=screened, raw_flips=0, raw_price_s=time.process_time() - clock)
            return set()
    raw = {i: raw_price(i) for i in cand}
    if sources == 'keep':
        feeds = {owner[x] for p in plan.values() for x in p.sources}
        flips = {i for i in cand if i not in feeds and raw[i] < sum(price(ch, plan) for ch in own[i])}
        if info is not None:
            info.update(raw_candidates=len(cand) + screened, raw_flips=len(flips),
                        raw_price_s=time.process_time() - clock)
        return flips
    weights = {i: raw[i] - sum(price(ch, {}) for ch in own[i]) for i in cand}
    preds = {}
    for t, p in plan.items():
        deps = frozenset(owner[x] for x in (t, *p.sources)) & set(cand)
        if deps:
            entry = bytearray()
            tcz.write_plan(entry, {t: p})
            benefit = price(t, {}) - price(t, {t: p}) - (len(entry) - 1)
            if benefit > 0:
                preds[t] = (benefit, deps)
    priced = time.process_time()
    kept = select.max_closure(weights, preds) if sources == 'mincut' else select.greedy_closure(weights, preds)
    if info is not None:
        info.update(raw_candidates=len(cand) + screened, raw_flips=len(cand) - len(kept), raw_preds=len(preds),
                    raw_price_s=priced - clock, raw_select_s=time.process_time() - priced,
                    raw_value=select.closure_value(weights, preds, kept))
        if len(cand) <= 14:
            info['raw_optimum'] = select.brute_closure(weights, preds)
    return set(cand) - kept


def apply(columns, maps, plan, grids, flips, learn_rows, use_grid):
    """Store `flips` as raw bits: rebuild the channels, renumber the plan, drop predictors that used them."""
    from . import tcz
    old = [(i, None) for i in range(len(maps))] + [(i, j) for i, m in enumerate(maps) for j in range(len(m.extras))]
    for i in flips:
        maps[i] = tcz.flt.Mapped(tcz.FLOAT_BITS, ints=np.asarray(columns[i], dtype=np.float64).view(np.int64).copy())
    data = tcz.stack(maps)
    new = [(i, None) for i in range(len(maps))] + [(i, j) for i, m in enumerate(maps) for j in range(len(m.extras))]
    where = {key: n for n, key in enumerate(new)}
    renumber = {o: where[key] for o, key in enumerate(old) if key in where and key[0] not in flips}
    bits_grid = {i: disc.grid(data[:learn_rows, i]) if use_grid else (0, 1) for i in flips}
    grids = [bits_grid[i] if i in flips else grids[old.index((i, j))] for i, j in new]
    plan = {renumber[t]: disc.Predictor(p.kind, tuple(renumber[s] for s in p.sources), p.weights, p.shift, p.intercept)
            for t, p in plan.items() if t in renumber and all(s in renumber for s in p.sources)}
    return data, plan, grids
