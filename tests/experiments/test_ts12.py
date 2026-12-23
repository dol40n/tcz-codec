import unittest

from src import tcz, tcz_validate
from experiments.tczp.pool_check import same
from experiments.ts1 import encode as ts1
from experiments.ts1 import run as ts1run
from experiments.ts12 import encode as t2
from experiments.ts12 import run


def template(train):
    plan, grids = tcz_validate.learn(train, None)
    nt = tcz.internal(train)[1].shape[1]
    return ts1.template_of(tcz.encode(train, plan=plan, grids=grids + [(0, 1)] * (nt - len(grids))))


class TS12(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = dict((n, (a, b)) for n, a, b in ts1run.controls() + run.extra_controls())
        cls.cases = {k: cases[k] for k in ('raw bits to scaled', 'one source, one target, raw cheaper alone',
                                           'channel order')}

    def encode(self, name, variant, block=1024):
        train, test = self.cases[name]
        info = {}
        raw = t2.encode(test, template(train), block, variant, info=info)
        self.assertTrue(same(tcz.decode(raw), test))
        return raw, info

    def test_ts11_variant_is_ts11(self):
        for name, (train, test) in self.cases.items():
            self.assertEqual(self.encode(name, 'ts1.1')[0], ts1.encode(test, template(train), block_rows=1024))

    def test_a_drops_the_template_preference(self):
        raw, info = self.encode('raw bits to scaled', 'A')
        self.assertEqual(info['chosen'], {'4': 'free'})
        self.assertLess(len(raw), len(self.encode('raw bits to scaled', 'ts1.1')[0]))

    def test_b_keeps_a_source_when_the_targets_pay_for_it(self):
        old, old_info = self.encode('one source, one target, raw cheaper alone', 'ts1.1')
        raw, info = self.encode('one source, one target, raw cheaper alone', 'B')
        self.assertEqual((old_info['plan_used'], info['plan_used']), (0, 1))
        self.assertEqual(info['chosen']['1'], 'template')
        self.assertLess(len(raw), len(old))

    def test_no_incompatible_predictor_survives(self):
        for name, (train, test) in self.cases.items():
            tmpl = template(train)
            for v in t2.VARIANTS:
                info = {}
                raw = t2.encode(test, tmpl, 256, v, info=info)
                kept, dropped = ts1.remap(tmpl[0], tmpl[1], info['types'])
                self.assertEqual(ts1.template_of(raw)[0], kept)
                self.assertEqual(info['plan_used'] + info['plan_dropped'], len(tmpl[0]))


if __name__ == '__main__':
    unittest.main()
