import tempfile
import unittest
from pathlib import Path

import numpy as np

from src import tcz
from experiments.pcodec_types import cases

TCZ = Path(__file__).resolve().parents[2] / 'rust' / 'target' / 'release' / 'tcz'


class PcodecTypes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = cases.table()
        cls.files = list(cases.files(cls.cols))

    def test_every_swap_is_rejected_by_both_decoders(self):
        good = {crc: raw for target, _, crc, raw in self.files if target is None}
        swaps = [f for f in self.files if f[0] is not None]
        self.assertEqual(len(swaps), 2 * sum(len(s) for s in cases.SWAPS.values()))
        with tempfile.TemporaryDirectory() as t:
            for target, name, crc, raw in swaps:
                with self.subTest(target=target, swap=name, checksum=crc):
                    self.assertNotEqual(raw, good[crc])
                    self.assertEqual(cases.python_reads(tcz.decode, raw, self.cols), 'error')
                    if TCZ.exists():
                        self.assertEqual(cases.rust_reads(TCZ, raw, self.cols, Path(t)), 'error')

    def test_correct_files_still_read(self):
        with tempfile.TemporaryDirectory() as t:
            for target, _, crc, raw in self.files:
                if target is None:
                    self.assertEqual(cases.python_reads(tcz.decode, raw, self.cols), 'exact')
                    if TCZ.exists():
                        self.assertEqual(cases.rust_reads(TCZ, raw, self.cols, Path(t)), 'exact')

    def test_count_and_shape(self):
        payload = tcz._pco.simple_compress(np.arange(10, dtype=np.int64), tcz.pcodec.ChunkConfig())
        self.assertEqual(len(tcz.pco_values(payload, np.int64, 10)), 10)
        for count in (9, 11):
            with self.assertRaises(ValueError):
                tcz.pco_values(payload, np.int64, count)
        with self.assertRaises(ValueError):
            tcz.pco_values(payload, np.float64, 10)


if __name__ == '__main__':
    unittest.main()
