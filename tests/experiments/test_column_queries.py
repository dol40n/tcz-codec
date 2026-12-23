import unittest

import numpy as np

from src import tcz
from experiments.column_queries import layout, run


def synthetic():
    rng = np.random.default_rng(7)
    n = 3000
    t = np.arange(n, dtype=np.int64) * 1_000_000
    a = np.round(np.cumsum(rng.normal(0, 1, n)) + 100, 2)
    b = np.round(np.cumsum(rng.normal(0, 3, n)) + 50, 2)
    c = np.round(rng.normal(0, 5, n), 1)
    c[::97] = np.nan
    s = np.round(a + b, 2)
    return [t, a, b, c, s]


class ColumnQueries(unittest.TestCase):
    def test_balance_closure_and_isolation(self):
        cols = synthetic()
        tw, _ = run.templates([x[:2048] for x in cols])
        plan = layout.parse(tw).plan
        assert plan, 'synthetic data should produce a predictor'
        lw = layout.parse(tcz.encode(cols, plan=plan, block_rows=1024, level=3))
        lo = layout.parse(tcz.encode(cols, plan={}, block_rows=1024, level=3))
        for lay in (lw, lo):
            everything = layout.query_bytes(lay, list(range(len(cols))))
            assert everything['walk'] == lay.size
            assert everything['ideal_free'] == lay.size - sum(b.len_varint for b in lay.blocks)
        assert len(lw.channels_of(3)) == 2, 'NaN column carries an exception mask'
        for target, p in lw.plan.items():
            q = layout.query_bytes(lw, [0, target])
            if any(r.used for b in lw.blocks for r in b.records if r.channel == target):
                assert set(p.sources) - {0} <= set(q['extra_channels'])
        assert run.isolation(lw, lo)['records_without_predictor_different'] == 0
