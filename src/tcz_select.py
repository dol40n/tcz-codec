"""Encoder-only choices that every TCZ2 decoder already reads.

Joint raw/scale choice with predictors: column vertex i weighs raw_i - scaled_i ("keep the scale"),
predictor vertex p weighs its byte benefit and needs every column it touches to keep its scale.
Adaptive trials: per channel, skip backends that lost the last full search, re-checked on schedule.
"""
from collections import deque

import numpy as np


def closure_value(weights: dict, preds: dict, kept: set) -> int:
    return sum(weights[i] for i in kept) + sum(b for b, deps in preds.values() if deps <= kept)


def max_closure(weights: dict, preds: dict) -> set:
    """Columns that keep their scale in a maximum weight closure, via s-t minimum cut (Picard)."""
    inf = sum(abs(w) for w in weights.values()) + sum(b for b, _ in preds.values()) + 1
    cap: dict = {}

    def edge(a, b, c):
        cap.setdefault(a, {}).setdefault(b, 0)
        cap[a][b] += c
        cap.setdefault(b, {}).setdefault(a, 0)

    for i, w in weights.items():
        if w > 0:
            edge('s', ('v', i), w)
        elif w < 0:
            edge(('v', i), 't', -w)
        else:
            cap.setdefault(('v', i), {})
    for t, (b, deps) in preds.items():
        edge('s', ('p', t), b)
        for i in deps:
            edge(('p', t), ('v', i), inf)
    cap.setdefault('s', {})
    cap.setdefault('t', {})
    while True:
        back, queue = {'s': None}, deque(['s'])
        while queue and 't' not in back:
            a = queue.popleft()
            for b, c in cap[a].items():
                if c > 0 and b not in back:
                    back[b] = a
                    queue.append(b)
        if 't' not in back:
            return {i for i in weights if ('v', i) in back}
        path, b = [], 't'
        while back[b] is not None:
            path.append((back[b], b))
            b = back[b]
        flow = min(cap[a][b] for a, b in path)
        for a, b in path:
            cap[a][b] -= flow
            cap[b][a] += flow


def greedy_closure(weights: dict, preds: dict) -> set:
    """Start with every scale kept; switch one column to raw at a time while the total improves."""
    kept = set(weights)
    value = closure_value(weights, preds, kept)
    while kept:
        best, drop = max((closure_value(weights, preds, kept - {i}), i) for i in sorted(kept))
        if best <= value:
            break
        kept.discard(drop)
        value = best
    return kept


def brute_closure(weights: dict, preds: dict) -> int:
    items = sorted(weights)
    return max(closure_value(weights, preds, {items[j] for j in range(len(items)) if mask >> j & 1})
               for mask in range(1 << len(items)))


class Trials:
    """Which options to try for a channel in a block, from earlier blocks only (no look-ahead).

    Full search on the first `warm` blocks, every `period`-th block, and when the mean bit length of
    the channel's first differences jumps by more than `z` standard deviations; otherwise only the
    `keep` smallest options of that channel's last full search.
    """

    def __init__(self, warm: int = 3, period: int = 8, keep: int = 2, z: float = 3.0):
        self.warm, self.period, self.keep, self.z = warm, period, keep, z
        self.best: dict = {}
        self.stats: dict = {}
        self.full = self.total = 0
        self.full_at: dict = {}

    @staticmethod
    def statistic(col: np.ndarray) -> float:
        d = np.diff(col.astype(np.float64))
        return float(np.mean(np.log2(1 + np.abs(d)))) if len(d) else 0.0

    def only(self, c: int, index: int, col: np.ndarray) -> set | None:
        s = self.statistic(col)
        n, mean, m2 = self.stats.get(c, (0, 0.0, 0.0))
        jump = n >= 2 and abs(s - mean) > self.z * max((m2 / (n - 1)) ** 0.5, 0.25)
        n += 1
        delta = s - mean
        mean += delta / n
        self.stats[c] = (n, mean, m2 + delta * (s - mean))
        if index < self.warm or index % self.period == 0 or jump or c not in self.best:
            return None
        return self.best[c]

    def update(self, c: int, index: int, sizes: dict) -> None:
        self.total += 1
        if sizes.pop('_full', False):
            self.full += 1
            self.full_at.setdefault(c, []).append(index)
            self.best[c] = set(sorted(sizes, key=lambda k: (sizes[k], str(k)))[:self.keep])
