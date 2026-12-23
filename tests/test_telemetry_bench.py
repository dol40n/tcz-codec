import io
import unittest

from src import telemetry_bench as bench


class TransformTests(unittest.TestCase):
    def test_all_transforms_are_exact(self):
        for values in ((42,), (0, 0, 0), (128, -256, 0, 3, 3, 2**31 - 1, -2**31)):
            for mode in bench.MODES:
                with self.subTest(values=values, mode=mode):
                    self.assertEqual(bench.invert(bench.transform(values, mode), mode, len(values)), values)

    def test_truncated_varint_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'truncated'):
            bench.unpack_varints(b'\x80')

    def test_decimal_parsing_and_skipping_missing_rows(self):
        header = ';'.join(bench.HEADER)
        data = io.StringIO(header + '\n1;00:00;1.250;-0.007;220.1;4;1;2.000;3\n'
                           '1;00:01;?;0;200;0;0;0;0\n')
        self.assertEqual(list(bench.iter_numeric_rows(data)), [(1250, -7, 220100, 4000, 1, 2, 3)])
        with self.assertRaises(ValueError):
            bench.milli('0.0001')

    def test_prediction_units(self):
        cols = ((1210,), (0,), (230_000,), (5000,), (1,), (2,), (3,))
        self.assertEqual(bench.prediction(cols, 'voltage_times_current'), (1150,))
        self.assertEqual(bench.prediction(cols, 'sum_submeters'), (360,))


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zstd = bench.Zstd()

    def test_fixture_with_cross_channel_structure(self):
        currents = tuple((1103 * i) % 50_000 for i in range(4096))
        rows = tuple(((230_000 * i + 500_000) // 1_000_000, 0, 230_000, i, 0, 0, 0)
                     for i in currents)
        sizes, mode = bench.measure(rows, self.zstd)
        self.assertEqual(mode, 'voltage_times_current')
        self.assertGreater(sizes['bytes_saved'], 0)
        self.assertEqual(sizes['best_with_predictor'] + sizes['bytes_saved'], sizes['best_independent'])

    def test_ties_prefer_independent(self):
        sizes, mode = bench.measure(((0,) * 7,) * 32, self.zstd)
        self.assertEqual(mode, 'independent')
        self.assertEqual(sizes['bytes_saved'], 0)

    def test_unknown_archive_is_rejected_before_opening(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            bench.benchmark(b'not the sample', self.zstd, 1, 1)


if __name__ == '__main__':
    unittest.main()
