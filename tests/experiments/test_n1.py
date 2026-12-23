import importlib.util
import unittest

import numpy as np

from experiments.data import Table, check
from experiments.n1.inputs import build, minutes, number, timestamp


class InputTests(unittest.TestCase):
    def test_timestamps_are_exact_and_not_sorted(self):
        self.assertEqual(timestamp('1970-01-01T00:00:00.000001Z'), 1)
        self.assertEqual(minutes('12.0'), 12)
        with self.assertRaises(ValueError):
            minutes('12.1')
        for stamps in ([1, 1], [2, 1]):
            with self.assertRaisesRegex(ValueError, 'non-increasing'):
                build(['x'], [[1], [2]], 1, stamps)

    def test_missing_and_sentinel_are_distinct(self):
        self.assertTrue(np.isnan(number('NA')) and np.isnan(number('')))
        self.assertEqual(number('-200'), -200)
        self.assertTrue(np.signbit(number('-0')))
        with self.assertRaises(ValueError):
            number('not a value')


@unittest.skipUnless(importlib.util.find_spec('pcodec'), 'N1 dependencies required')
class StudyTests(unittest.TestCase):
    def setUp(self):
        from experiments.n1 import experiment
        self.e = experiment
        t = np.arange(2560, dtype='i8')
        power = t.astype('f8')+0.25
        other = power.copy()
        other[-1] = np.nextafter(other[-1], np.inf)
        status = np.full(len(t), np.nan)
        status[-1], status[-2] = -0., 5.
        self.table = Table(['idx','a','b','status'],[t,power,other,status])

    def test_training_only_and_exact_drift_recovery(self):
        rules = self.e.rules_for(self.table.subset(slice(2048)))
        self.assertEqual(rules['b'], 'a')
        self.assertIsInstance(rules['status'], int)
        self.assertFalse(self.e.rules_for(self.table))
        test = self.table.subset(slice(2048, None))
        data, sizes = self.e.archive(test,'restored','pco',257,rules,None)
        self.assertGreater(sizes['correction_bytes'], 0)
        check(test.cols, self.e.unpack(data).cols)
        for broken in (data[:-1], data+b'X'):
            with self.assertRaises(ValueError):
                self.e.unpack(broken)

    def test_all_core_backends(self):
        for method in self.e.codecs.CODECS:
            for mode in ('original','reduced','restored'):
                with self.subTest(method=method,mode=mode):
                    r = self.e.measure(self.table,2048,mode,method,256)
                    self.assertTrue(r['exact'], r)
                    self.assertEqual(r['channels'], 1 if mode == 'reduced' else 3)
                    self.assertEqual(r['bytes'], sum(r[k] for k in ('schema_framing_bytes','payload_bytes','correction_bytes')))

    def test_three_repetitions_and_no_extra_votes(self):
        from experiments.n1.run import jobs
        runs = list(jobs({'a':dict(modes=['reduced']), 'b':dict(error='bad time')}))
        self.assertEqual(len(runs), 3*(6*2+1))
        self.assertEqual(set(r['repeat'] for r in runs), {1,2,3})
        self.assertEqual({r['case'] for r in runs}, {'a'})
