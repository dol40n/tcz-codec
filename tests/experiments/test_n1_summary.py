import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec('pcodec'), 'N1 dependencies required')
class SummaryTests(unittest.TestCase):
    def test_invalid_candidate_and_non_exact_baseline_never_rank(self):
        from experiments.n1.summarize import rank, KEYS, CONTROLS
        cases = {name:dict(rules={}) for name in KEYS+CONTROLS}
        def row(codec, size, passed):
            return dict(case='ett', mode='reduced', block=4096, codec=codec, bytes=size, exact_repeats=passed)
        rows = [row('tcz',80,3),row('pco',100,3),row('zstd_dict',40,2)]
        selected = [c for c in rank(cases,rows) if c['case']=='ett' and c['block']==4096]
        self.assertTrue(all(c['winner']=='pco' and c['measured_as']=='reduced' for c in selected))
        self.assertAlmostEqual(selected[0]['gain_pct'],20)
        rows[0]['exact_repeats'] = 2
        self.assertTrue(all(c['gain_pct'] is None for c in rank(cases,rows)))

    def test_median_and_peak_are_not_best_observation(self):
        from experiments.n1.summarize import combine
        records = [dict(case='x',mode='original',block=256,codec='tcz',repeat=i,exact=True,
                        bytes=b,peak_rss_bytes=3*i) for i,b in enumerate([103,10,99],1)]
        row, = combine(records)
        self.assertEqual((row['bytes'],row['peak_rss_bytes']),(99,9))
        with self.assertRaises(ValueError):
            combine(records[:2]+[records[0]])
