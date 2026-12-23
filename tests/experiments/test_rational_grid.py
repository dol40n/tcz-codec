import unittest

import numpy as np

from src import tcz
from experiments.rational_grid import bench26b as b
from experiments.rational_grid.bench26a import encode_maps, same


class RationalSearch(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(3)
        self.a = rng.integers(1, 4000, 4096)

    def test_both_paths_find_the_denominator(self):
        x = np.array([float(f'{v:.15g}') for v in self.a * 500 / 703])
        self.assertEqual(b.path_a(x)[0], 703)
        self.assertIn(703, b.path_b(x))

    def test_ratio_denominators_are_not_the_scale(self):
        x = self.a * 500 / 703
        ratio = x[1:] / x[0]
        self.assertNotIn(703, b.merge(b.denominators(np.unique(ratio)), len(ratio)))

    def test_noise_gives_no_scale_and_is_never_forced(self):
        x = np.random.default_rng(4).integers(0, 2 ** 53, 8192) / 2 ** 53 * 1000
        pick = b.choose(x[:4096], x[4096:], 256)
        self.assertEqual(pick['candidates'], [])
        self.assertIsNone(pick['scale'])

    def test_chosen_scale_decodes_exactly(self):
        x = self.a * 7 / 3
        pick = b.choose(x[:2048], x[2048:], 256)
        raw = encode_maps([b.apply(x, dict(pick, type=[4, 0, 3]))], 256)
        self.assertTrue(same(tcz.decode(raw), [x]))


if __name__ == '__main__':
    unittest.main()
