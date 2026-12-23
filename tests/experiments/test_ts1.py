import subprocess
import tempfile
import unittest
from pathlib import Path

from src import tcz, tcz_rs, tcz_validate
from experiments.ts1 import encode as ts1
from experiments.ts1 import run

ROOT = Path(__file__).resolve().parents[2]
TS1 = ROOT / 'experiments' / 'ts1' / 'rust' / 'target' / 'release' / 'ts1'
TCZ = ROOT / 'rust' / 'target' / 'release' / 'tcz'


class TemplateSemantics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {name: (train, test) for name, train, test in run.controls(6000, 2000)}

    def test_without_template_equals_stable(self):
        for name, (_, test) in self.cases.items():
            self.assertEqual(ts1.encode(test, block_rows=1024), tcz.encode(test, plan={}, block_rows=1024), name)

    def test_own_template_keeps_every_predictor(self):
        train = self.cases['channel order'][0]
        plan, grids = tcz_validate.learn(train, None)
        raw = tcz.encode(train, plan=plan)
        info = {}
        out = ts1.encode(train, ts1.template_of(raw), info=info)
        self.assertEqual((info['plan_given'], info['plan_dropped']), (len(plan), 0))
        self.assertEqual(ts1.template_of(out)[0], plan)

    def test_scale_change_under_a_predictor(self):
        train, test = self.cases['scale change under a predictor']
        plan, grids = tcz_validate.learn(train, None)
        tmpl = ts1.template_of(tcz.encode(train, plan=plan))
        self.assertEqual(run.misapplied(*tmpl, ts1.template_of(tcz.encode(test, plan=plan, grids=grids))[1]), 1)
        info = {}
        raw = ts1.encode(test, tmpl, info=info)
        self.assertEqual(info['plan_dropped'] + info['plan_used'], len(plan))
        self.assertTrue(run.same(tcz.decode(raw), test))

    @unittest.skipUnless(TS1.exists() and TCZ.exists(), 'native binaries not built')
    def test_native_equals_python(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            for name, (train, test) in self.cases.items():
                plan, _ = tcz_validate.learn(train, None)
                raw = tcz.encode(train, plan=plan)
                (tmp / 'plan.tcz').write_bytes(raw)
                tcz_rs.write_plain(tmp / 'test.tczd', test)
                subprocess.run([str(TS1), 'encode', str(tmp / 'test.tczd'), str(tmp / 'a.tcz'), '--plan-from',
                                str(tmp / 'plan.tcz'), '--block-rows', '1024'], check=True, capture_output=True)
                self.assertEqual((tmp / 'a.tcz').read_bytes(), ts1.encode(test, ts1.template_of(raw), 1024), name)
                subprocess.run([str(TS1), 'encode', str(tmp / 'test.tczd'), str(tmp / 'b.tcz'), '--block-rows', '1024'],
                               check=True, capture_output=True)
                subprocess.run([str(TCZ), 'encode', str(tmp / 'test.tczd'), str(tmp / 'c.tcz'), '--block-rows', '1024'],
                               check=True, capture_output=True)
                self.assertEqual((tmp / 'b.tcz').read_bytes(), (tmp / 'c.tcz').read_bytes(), name)


if __name__ == '__main__':
    unittest.main()
