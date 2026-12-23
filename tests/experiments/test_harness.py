import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np

from src import tcz
from experiments.data import Table, check, verified
from experiments.frontier import inspect


class Integrity(unittest.TestCase):
    def test_table_rejects_reordered_rows_and_bad_shape(self):
        for ts in [[3, 2], [1, 1], [1]]:
            with self.assertRaises(ValueError):
                Table(['ts', 'x'], [np.array(ts), np.ones(2)])

    def test_checks_cover_shape_time_order_type_and_special_bits(self):
        src = [np.arange(4), np.array([np.nan, -0., np.inf, -np.inf])]
        changed = src[1].copy()
        changed.view('u8')[0] ^= 1
        for got in [src[:1], src[::-1], [src[0]+1, src[1]], [src[0], src[1][:-1]],
                    [src[0], src[1].view('i8')], [src[0], src[1]+0.], [src[0], changed]]:
            with self.assertRaises(ValueError):
                check(src, got)

    def test_invalid_archive_stops_before_parse(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / '47812750').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                verified(Path(d), '47812750')

    def test_pooled_container_round_trips_and_is_not_tcz2(self):
        from experiments.tczp import pool
        rng = np.random.default_rng(0)
        cols = [np.cumsum(rng.integers(-3, 4, 1500)) for _ in range(5)]
        cols += [rng.normal(size=1500), np.full(1500, np.nan), np.zeros(1500, np.int64)]
        for block in (128, 1000):
            info = {}
            blob = pool.encode(cols, block_rows=block, info=info)
            self.assertGreater(info['pooled_blocks'], 0)
            self.assertLess(len(blob), info['tcz2_bytes'])
            check(cols, pool.decode(blob))
        with self.assertRaises(ValueError):
            tcz.decode(blob)
        with self.assertRaises(ValueError):
            pool.decode(blob[:-1])

    def test_frontier_stream_accounting_includes_exception_masks(self):
        cols = [np.arange(10), np.array([0., -0., np.nan, np.inf, 0.5]*2)]
        data = tcz.encode(cols, block_rows=4, discover=False)
        meta = inspect(data)
        self.assertEqual(meta['blocks'], [4, 4, 2])
        self.assertEqual(len(meta['stream_bytes']), 2)
        self.assertEqual(sum(meta['stream_bytes']) + meta['framing_bytes'], len(data))


@unittest.skipUnless(importlib.util.find_spec('pcodec'), 'study requires pcodec')
class GPUStudy(unittest.TestCase):
    def setUp(self):
        from experiments import gpu as study_gpu
        self.s = study_gpu
        rng = np.random.default_rng(74)
        n = self.s.TRAIN+273
        power = rng.uniform(50., 500., n).round(3)
        pct = power / 700 * 100
        pct[-1] = np.nextafter(pct[-1], np.inf)
        temp = np.full(n, np.nan)
        temp[-2], temp[-3] = -0., 30.
        self.table = Table(['timestamp_us', 'gpu0_power_W', 'gpu0_Power_TDP', 'cpu_temp_C'],
                           [np.arange(n, dtype='i8') + 2**53, power, pct, temp])

    def test_restore_changing_constants_ulp_and_short_last_block(self):
        training = self.table.subset(slice(self.s.TRAIN))
        test = self.table.subset(slice(self.s.TRAIN, None))
        rules = self.s.rules_for(training, 700)
        self.assertEqual(set(rules), {'gpu0_Power_TDP', 'cpu_temp_C'})
        blob, sizes = self.s.archive('pco', 'restored', test, rules, 256, None)
        self.assertEqual(len(blob), sum(sizes[k] for k in ['schema_framing_bytes', 'payload_bytes', 'correction_bytes']))
        self.assertGreater(sizes['correction_bytes'], 0)
        check(test.cols, self.s.unpack(blob).cols)
        for damaged in [blob[:-1], blob+b'x']:
            with self.assertRaises(ValueError):
                self.s.unpack(damaged)

    def test_each_method_reconstructs_same_test(self):
        for method in self.s.codecs.CODECS:
            if method in ('parquet', 'openzl') and not importlib.util.find_spec('pyarrow' if method == 'parquet' else 'openzl'):
                continue
            with self.subTest(method=method):
                report = self.s.measure(self.table, 700, 256, 'restored', method)
                self.assertTrue(report['exact'], report)
                self.assertEqual(report['rows'], 273)
                self.assertEqual(report['table_sha256'], self.table.subset(slice(self.s.TRAIN, None)).fingerprint())

    def test_reduced_not_counted_as_full(self):
        a, b = [self.s.measure(self.table, 700, block, 'reduced', 'pco') for block in self.s.BLOCKS]
        self.assertEqual(a['table_sha256'], b['table_sha256'])
        self.assertEqual(a['channels'], 1)
        self.assertNotEqual(a['table_sha256'], self.table.subset(slice(self.s.TRAIN, None)).fingerprint())


class Reports(unittest.TestCase):
    def test_matrix_matches_saved_summary(self):
        import json
        from experiments.data import ROOT
        from experiments.gpu_report import render
        folder = ROOT / 'docs/results/gpu'
        data = json.loads((folder/'gpu.json').read_text())
        self.assertEqual(render(data)+'\n', (folder/'table.md').read_text())
        data['H100_llm']['measurements'][0]['rows'] -= 1
        with self.assertRaisesRegex(ValueError, 'different test input'):
            render(data)

    def test_candidates_fail_closed_and_do_not_modify_manifest(self):
        from experiments.candidates import KEYS, verify
        manifest = {k: {'url': 'example', 'sha256': None} for k in KEYS}
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, 'missing'):
                verify(Path(d), manifest)
            for key in KEYS:
                (Path(d)/f'{key}.dat').write_bytes(b'data')
            pinned = verify(Path(d), manifest)
            self.assertIsNone(manifest['ett']['sha256'])
            (Path(d)/'ett.dat').write_bytes(b'edit')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                verify(Path(d), pinned)
