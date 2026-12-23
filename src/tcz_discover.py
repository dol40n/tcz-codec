"""Find exact integer predictors between telemetry channels (P≈U·I, I≈√(P²+Q²)/U, sums, ratios)."""

import itertools
from dataclasses import dataclass

import numpy as np

PROD, RATIO, HYPOT, HYPOT_RATIO, LINEAR, PROD3 = 1, 2, 3, 4, 5, 6
ARITY = {PROD: 2, RATIO: 2, HYPOT: 2, HYPOT_RATIO: 3, PROD3: 3}
LIMIT = 2 ** 62
SAFE = 2 ** 61   # values beyond this skip grids and predictors, so no step can overflow int64


@dataclass(frozen=True)
class Predictor:
    kind: int
    sources: tuple[int, ...]
    weights: tuple[int, ...]   # one scale for nonlinear kinds, one per source for LINEAR
    shift: int                 # value = round(sum(w * f) / 2**shift); negative shift multiplies
    intercept: int


def isqrt(x: np.ndarray) -> np.ndarray:
    r = np.floor(np.sqrt(x.astype(np.float64))).astype(np.int64)
    for _ in range(3):
        r = np.where(r * r > x, r - 1, r)
        r = np.where((r + 1) * (r + 1) <= x, r + 1, r)
    return r


def round_div(num: np.ndarray, den) -> np.ndarray:
    den = np.asarray(den, dtype=np.int64)
    sign = np.where(den < 0, -1, 1)
    num, den = num * sign, den * sign
    return np.floor_divide(2 * num + den, 2 * den)


def features(kind: int, cols: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Return numerator and denominator; the predictor is weight * num / den."""
    one = np.ones_like(cols[0])
    if kind == PROD:
        return cols[0] * cols[1], one
    if kind == PROD3:
        return cols[0] * cols[1] * cols[2], one
    if kind == RATIO:
        return cols[0], cols[1]
    if kind == HYPOT:
        return isqrt(cols[0] * cols[0] + cols[1] * cols[1]), one
    if kind == HYPOT_RATIO:
        return isqrt(cols[0] * cols[0] + cols[1] * cols[1]), cols[2]
    raise ValueError(f'unknown predictor kind {kind}')


def safe_inputs(kind: int, cols: list[np.ndarray]) -> bool:
    big = [float(np.abs(c).max(initial=0)) for c in cols]
    if kind in (PROD, HYPOT, HYPOT_RATIO) and max(big[:2]) ** 2 * 2 >= LIMIT:
        return False
    if kind == PROD3 and big[0] * big[1] * big[2] * 2 >= LIMIT:
        return False
    return all(b < 2 ** 40 for b in big)


def evaluate(p: Predictor, data: np.ndarray) -> np.ndarray:
    """Bit-exact prediction from already decoded source channels (int64 only)."""
    cols = [data[:, s].astype(np.int64) for s in p.sources]
    up = max(-p.shift, 0)
    down = np.int64(1) << np.int64(max(p.shift, 0))
    if p.kind == LINEAR:
        acc = sum(np.int64(w) * c for w, c in zip(p.weights, cols)) << np.int64(up)
        return round_div(acc, down) + p.intercept
    num, den = features(p.kind, cols)
    zero = den == 0
    num, den = np.where(zero, 0, num), np.where(zero, 1, den)
    return round_div((num * np.int64(p.weights[0])) << np.int64(up), den * down) + p.intercept


def quantize(k: float, bits: int = 22) -> tuple[int, int]:
    if k == 0 or not np.isfinite(k):
        return 0, 0
    shift = int(bits - np.floor(np.log2(abs(k))))
    shift = max(-30, min(shift, 61))   # 2**62 would overflow the doubled divisor in round_div
    return int(round(k * 2.0 ** shift)), shift


def fits(p: Predictor, data: np.ndarray) -> bool:
    cols = [data[:, s].astype(np.int64) for s in p.sources]
    if any(np.abs(c).max(initial=0) >= 2 ** 40 for c in cols):
        return False
    if p.kind != LINEAR and not safe_inputs(p.kind, cols):
        return False
    up, down = max(-p.shift, 0), max(p.shift, 0)
    if p.kind == LINEAR:
        mag = sum(abs(w) * float(np.abs(c).max(initial=0)) for w, c in zip(p.weights, cols))
        return mag * 2.0 ** up * 2 < LIMIT
    num, den = features(p.kind, cols)
    return (float(np.abs(num).max(initial=0)) * abs(p.weights[0]) * 2.0 ** up * 2 < LIMIT
            and float(np.abs(den).max(initial=1)) * 2.0 ** down * 2 < LIMIT)


def grid(col: np.ndarray) -> tuple[int, int]:
    """Offset and step such that every value equals offset + step * k."""
    if len(col) == 0 or col.max() >= SAFE or col.min() <= -SAFE:
        return 0, 1
    first = int(col[0])
    step = int(np.gcd.reduce(np.abs(col - first))) if len(col) > 1 else 0
    step = step or 1
    return first % step, step


def snap_residual(target: np.ndarray, pred: np.ndarray, base: int, step: int) -> np.ndarray:
    snapped = base + step * round_div(pred - base, step)
    return (target - snapped) // step


def cost(values: np.ndarray) -> float:
    """Bits per value proxy: best of raw and first differences, log2 of ZigZag magnitude."""
    best = np.inf
    for d in (values, np.diff(values)):
        if len(d):
            d = d.astype(np.float64)
            z = np.where(d >= 0, 2 * d, -2 * d - 1)
            best = min(best, float(np.mean(np.log2(1 + z))))
    return best


def fit_scaled(kind: int, sources: tuple[int, ...], target: np.ndarray, data: np.ndarray) -> Predictor | None:
    cols = [data[:, s].astype(np.int64) for s in sources]
    if not safe_inputs(kind, cols):
        return None
    num, den = features(kind, cols)
    ok = den != 0
    if ok.sum() < max(8, len(target) // 4):
        return None
    f = num[ok].astype(np.float64) / den[ok]
    t = target[ok].astype(np.float64)
    if not np.all(np.isfinite(f)) or float(f @ f) == 0:
        return None
    k = float(f @ t) / float(f @ f)
    m, shift = quantize(k)
    if m == 0:
        return None
    p = Predictor(kind, sources, (m,), shift, 0)
    if not fits(p, data):
        return None
    c0 = int(np.median(target - evaluate(p, data)))
    return Predictor(kind, sources, (m,), shift, c0)


class Cross:
    """Least squares with an intercept from the cross products of the mean-centred channels, solved small.

    Built to give the same plan on every platform: products and sums are elementwise numpy operations in a
    fixed order (no BLAS), and the small systems are solved in Python floats. Measured against per-candidate
    `lstsq` on raw rows: equal plans on N1, fewer bytes on badly scaled channels (docs/study/goal3/gram)."""
    TINY = 1e-12

    def __init__(self, data: np.ndarray):
        x = np.ascontiguousarray(data.T, dtype=np.float64)
        x -= (x.sum(axis=1) / x.shape[1])[:, None]
        self.g = np.stack([(x * row).sum(axis=1) for row in x]) if len(x) else np.zeros((0, 0))
        d = np.sqrt(np.diag(self.g))
        with np.errstate(all='ignore'):
            self.corr = np.nan_to_num(np.abs(self.g / d[:, None] / d[None, :]))

    def solve(self, sources, t: int) -> tuple[np.ndarray, float]:
        """Weights and residual sum of squares; a source whose pivot vanishes gets weight 0."""
        idx = list(sources)
        k = len(idx)
        a = [[float(self.g[i, j]) for j in idx] + [float(self.g[i, t])] for i in idx]
        scale = max((abs(a[i][i]) for i in range(k)), default=0.0)
        live = []
        for col in range(k):
            pivot = max(range(len(live), k), key=lambda r: abs(a[r][col]), default=None)
            if pivot is None or abs(a[pivot][col]) <= self.TINY * scale:
                continue
            r0 = len(live)
            a[r0], a[pivot] = a[pivot], a[r0]
            for r in range(k):
                if r != r0 and a[r][col] != 0.0:
                    f = a[r][col] / a[r0][col]
                    a[r] = [u - f * v for u, v in zip(a[r], a[r0])]
            live.append(col)
        w = [0.0] * k
        for r, col in enumerate(live):
            w[col] = a[r][k] / a[r][col]
        err = float(self.g[t, t])
        for col, i in enumerate(idx):
            err -= w[col] * float(self.g[i, t])
        return np.array(w), err


def fit_linear(sources: tuple[int, ...], target: np.ndarray, data: np.ndarray, t: int | None = None,
               gram: Cross | None = None) -> Predictor | None:
    if gram is None:
        x = np.column_stack([data[:, s].astype(np.float64) for s in sources] + [np.ones(len(target))])
        w = np.linalg.lstsq(x, target.astype(np.float64), rcond=None)[0][:-1]
    else:
        w = gram.solve(sources, t)[0]
    return linear_predictor(sources, w, target, data)


def linear_predictor(sources: tuple[int, ...], w: np.ndarray, target: np.ndarray, data: np.ndarray) -> Predictor | None:
    if not np.all(np.isfinite(w)) or np.all(w == 0):
        return None
    _, shift = quantize(float(np.max(np.abs(w))), 20)
    p = Predictor(LINEAR, sources, tuple(int(round(v * 2.0 ** shift)) for v in w), shift, 0)
    if not fits(p, data):
        return None
    c0 = int(np.median(target - evaluate(p, data)))
    return Predictor(LINEAR, sources, p.weights, shift, c0)


def forward_linear(t: int, data: np.ndarray, pool: list[int], max_terms: int = 4, gram: Cross | None = None):
    """Greedy forward selection of linear sources by least-squares residual."""
    target = data[:, t].astype(np.float64)
    chosen: list[int] = []
    for _ in range(max_terms):
        best = None
        for s in pool:
            if s in chosen:
                continue
            if gram is not None:
                err = gram.solve(chosen + [s], t)[1]
            else:
                x = np.column_stack([data[:, c].astype(np.float64) for c in chosen + [s]] + [np.ones(len(target))])
                coef, *_ = np.linalg.lstsq(x, target, rcond=None)
                err = float(np.sum((target - x @ coef) ** 2))
            if best is None or err < best[0]:
                best = (err, s)
        if best is None:
            break
        chosen.append(best[1])
        yield fit_linear(tuple(chosen), data[:, t].astype(np.int64), data, t, gram)


def candidates(t: int, data: np.ndarray, others: list[int], everyone: list[int], kinds=None, gram=None):
    target = data[:, t].astype(np.int64)
    if kinds is not None and kinds <= {LINEAR}:
        for r in (1, 2, 3):
            for combo in itertools.combinations(others, r):
                yield fit_linear(combo, target, data, t, gram)
        yield from forward_linear(t, data, everyone, gram=gram)
        return
    for a, b in itertools.combinations(others, 2):
        yield fit_scaled(PROD, (a, b), target, data)
        yield fit_scaled(HYPOT, (a, b), target, data)
        for c in others:
            if c not in (a, b):
                yield fit_scaled(HYPOT_RATIO, (a, b, c), target, data)
                if c > b:
                    yield fit_scaled(PROD3, (a, b, c), target, data)
    for a, b in itertools.permutations(others, 2):
        yield fit_scaled(RATIO, (a, b), target, data)
    for r in (1, 2, 3):
        for combo in itertools.combinations(others, r):
            yield fit_linear(combo, target, data, t, gram)
    yield from forward_linear(t, data, everyone, gram=gram)


def discover(data: np.ndarray, measure=None, sample: int = 2048, max_sources: int = 6,
             shortlist: int = 3, min_gain_bits: float = 0.1, kinds=None, gram: bool = True) -> dict[int, Predictor]:
    """Choose at most one predictor per channel, keeping the dependency graph acyclic.

    Candidates are ranked by a cheap bit estimate; when `measure` (int64 array -> bytes) is given,
    the shortlist is re-scored by real compressed size so conflicts are resolved in bytes.
    `gram`: solve linear least squares from one matrix of centred cross products (the default, same plan on
    every platform); False fits each candidate with `numpy.linalg.lstsq` on raw rows, as before.
    """
    data = np.asarray(data, dtype=np.int64)[:sample]
    n = data.shape[1]
    proposals = []
    with np.errstate(all='ignore'):
        cross = Cross(data) if gram else None
        if cross is not None:
            corr = cross.corr
        else:
            corr = np.nan_to_num(np.abs(np.corrcoef(data.T.astype(np.float64)))) if n > 1 else np.ones((1, 1))
    for t in range(n):
        target = data[:, t]
        if np.all(target == target[0]) or target.max() >= SAFE or target.min() <= -SAFE:
            continue
        base, step = grid(target)
        own = cost((target - base) // step)
        everyone = [int(s) for s in np.argsort(-corr[t], kind='stable' if cross is not None else None) if s != t and not np.all(data[:, s] == data[0, s])]
        scored = []
        for p in candidates(t, data, everyone[:max_sources], everyone, kinds, cross):
            if p is not None and (kinds is None or p.kind in kinds):
                gain = own - cost(snap_residual(target, evaluate(p, data), base, step))
                if gain >= min_gain_bits:
                    scored.append((gain, p))
        scored.sort(key=lambda x: -x[0])
        if measure is None:
            proposals += [(g, t, p) for g, p in scored[:shortlist]]
            continue
        own_bytes = measure((target - base) // step)
        for _, p in scored[:shortlist]:
            saved = own_bytes - measure(snap_residual(target, evaluate(p, data), base, step))
            if saved > 0:
                proposals.append((saved, t, p))
    chosen: dict[int, Predictor] = {}
    for _, t, p in sorted(proposals, key=lambda x: -x[0]):
        if t not in chosen and not creates_cycle(chosen, t, p.sources):
            chosen[t] = p
    return chosen


def creates_cycle(chosen: dict[int, Predictor], target: int, sources: tuple[int, ...]) -> bool:
    stack, seen = list(sources), set()
    while stack:
        s = stack.pop()
        if s == target:
            return True
        if s in seen:
            continue
        seen.add(s)
        if s in chosen:
            stack.extend(chosen[s].sources)
    return False


def decode_order(n: int, chosen: dict[int, Predictor]) -> list[int]:
    order, done = [], set()

    def visit(c):
        if c in done:
            return
        for s in chosen[c].sources if c in chosen else ():
            visit(s)
        done.add(c)
        order.append(c)

    for c in range(n):
        visit(c)
    return order
