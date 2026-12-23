import unittest
from datetime import datetime

import numpy as np

from experiments.data import Table, check
from experiments.n2.experiment import decode_plain, encode_plain
from experiments.n2.inputs import indexed, micros, relative_us


class InputTests(unittest.TestCase):
    def test_times(self):
        self.assertEqual(micros(datetime.fromisoformat('1970-01-01 01:00:00.000001+01:00')), 1)
        self.assertEqual(micros(datetime(1970, 1, 1, 0, 0, 1)), 1_000_000)
        self.assertEqual(relative_us('8.38'), 8_380_000)
        with self.assertRaises(ValueError):
            relative_us('0.0000001')

    def test_repeated_time_becomes_a_channel(self):
        notes = {}
        table = indexed(['x'], [[1.0], [2.0], [3.0]], 1, [0, 0, 1], 'time_s', notes)
        self.assertEqual(table.names, ['sample_index', 'time_s', 'x'])
        self.assertEqual(notes['time_kept_as_channel'], 'time_s')
        self.assertEqual(indexed(['x'], [[1.0], [2.0]], 1, [0, 1], 'time_s', {}).names, ['timestamp_us', 'x'])


class PlainZstdTests(unittest.TestCase):
    def test_round_trip_with_special_values(self):
        rng = np.random.default_rng(5)
        n = 1000
        x = np.round(rng.normal(size=n).cumsum(), 2)
        x[[3, 50]] = np.nan
        x[7] = -0.0
        x[9] = np.inf
        cols = [np.arange(n, dtype='i8'), x, rng.integers(-5, 5, n).astype('f8'), rng.normal(size=n)]
        for block in (64, 256, 4096):
            back = decode_plain(['t', 'a', 'b', 'c'], n, block, encode_plain(cols, block))
            check(cols, back.cols)


if __name__ == '__main__':
    unittest.main()


class CompletenessTests(unittest.TestCase):
    def setUp(self):
        self.lock = dict(tcz={'tcz2': {}}, rivals=['pco'], blocks=[256], repeat=3, virtual_codec=False,
                         cases={'a': dict(names=['t', 'x'], rules={}, test=dict(rows=10))})
        self.planned = {('a', 'tcz2', 256): self.lock['cases']['a'], ('a', 'pco', 256): self.lock['cases']['a']}

    def record(self, codec, rep, **kw):
        timing = dict(cpu_s=1.0, wall_s=1.0)
        return dict(case='a', codec=codec, block=256, repeat=rep, exact=True, bytes=100, archive_sha256='s', rows=10,
                    channels=1, train=timing, encode=timing, read=timing, peak_rss_bytes=1) | kw

    def check(self, records):
        from collections import defaultdict
        from experiments.n2.report import check
        runs = defaultdict(list)
        for r in records:
            runs[(r['case'], r['codec'], r['block'])].append(r)
        return check(self.lock, self.planned, runs)

    def test_complete(self):
        cells, problems = self.check([self.record(c, r) for c in ('tcz2', 'pco') for r in (1, 2, 3)])
        self.assertEqual(len(cells), 2)
        self.assertFalse(problems)

    def test_each_defect_is_reported_by_kind(self):
        records = [self.record('tcz2', 1), self.record('tcz2', 1), self.record('tcz2', 2, archive_sha256='other'),
                   self.record('pco', 1, exact=False, failed_at='verify', error='x'), self.record('pco', 2)]
        cells, problems = self.check(records)
        self.assertEqual(cells, {})
        for kind in ('duplicate record', 'missing', 'exactness error', 'method without any complete result',
                     'set without any complete result'):
            self.assertIn(kind, problems)


class TrainClassTests(unittest.TestCase):
    def test_training_classes_round_trip(self):
        from src import tcz
        from experiments.tczp import pool
        rng = np.random.default_rng(7)
        cols = [np.arange(3000, dtype=np.int64)] + [np.cumsum(rng.integers(-s, s + 1, 3000)).astype(np.float64) / 100
                                                     for s in (1, 1, 50, 50, 3000)]
        train, test = [c[:1000] for c in cols], [c[1000:] for c in cols]
        cmap = pool.train_classes(tcz.encode(train, block_rows=256, checksum=False))
        blob = pool.encode(test, block_rows=256, class_map=cmap, info=(info := {}))
        self.assertEqual(info['class_source'], 'train')
        for a, b in zip(test, pool.decode(blob)):
            self.assertTrue(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64)))
