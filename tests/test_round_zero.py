"""Regression for N1: bit corrections must use the stored integer, not float -0."""
import unittest

import numpy as np

from src import tcz, tcz_float as flt, tcz_rs


class RoundedZeroTests(unittest.TestCase):
    def test_correction_matches_the_decoder_at_zero(self):
        tiny = np.nextafter(0., 1.)
        values = np.array([-tiny, tiny, -0.0499, 0.0499, -0.05, 0.05, -1e-18, 1e-18, 0.])
        integers, correction = flt.split(values, 1, 1)
        np.testing.assert_array_equal(integers, np.zeros(len(values), dtype='i8'))
        restored = flt.from_ints(flt.FLOAT_SCALED, 1, 1, flt.HAS_CORR, integers, [correction])
        np.testing.assert_array_equal(restored.view('u8'), values.view('u8'))

    @staticmethod
    def readings():
        # A decimal training window followed by the exact TEMP bits from UCI 501.
        prefix = (np.arange(4096) % 101 - 50) / 10.
        temp = np.array([0xbc7ffffffffffffc], dtype='u8').view('f8')
        return np.concatenate((prefix, temp, [-0., 0., np.nan]))

    def test_python_encoder_preserves_sign_after_decimal_prefix(self):
        values = self.readings()
        self.assertEqual(tcz.to_ints(values).kind, flt.FLOAT_SCALED)
        blob = tcz.encode([values], discover=False)
        np.testing.assert_array_equal(tcz.decode(blob)[0].view('u8'), values.view('u8'))

    @unittest.skipUnless(tcz_rs.BIN.exists(), 'build the Rust release encoder first')
    def test_rust_encoder_preserves_sign_with_prefix_plan(self):
        values = self.readings()
        plan = tcz_rs.learn_plan([values], rows=4096)
        blob, _ = tcz_rs.encode([values], plan)
        for decode in (tcz.decode, tcz_rs.decode):
            with self.subTest(decoder=decode.__module__):
                np.testing.assert_array_equal(decode(blob)[0].view('u8'), values.view('u8'))
