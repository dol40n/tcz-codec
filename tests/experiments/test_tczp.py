import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np

from experiments.tczp import pool
from experiments.tczp.pool_check import same, specials_table
from experiments.tczp import check
from experiments.tczp import container as c2

TCZP = Path(__file__).resolve().parents[2] / 'experiments' / 'tczp' / 'rust' / 'target' / 'release' / 'tczp'


class TCZP2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = specials_table(3000)
        cls.v1 = pool.encode(cls.cols, block_rows=256, level=3)

    def test_round_trip_and_old_files(self):
        self.assertTrue(same(c2.decode(self.v1), self.cols))
        for checksums in (True, False):
            raw = c2.wrap(self.v1, checksums)
            self.assertEqual(raw[:5], b'TZP2' + bytes([checksums]))
            self.assertTrue(same(c2.decode(raw), self.cols))
            self.assertEqual(len(raw) - len(self.v1), 9 + 4 * checksums * len(c2.parse(raw)[1]))

    def test_every_block_alone(self):
        header, blocks = c2.locate(c2.wrap(self.v1))
        parts = [c2.decode_block(header, i, b) for i, b in enumerate(blocks)]
        self.assertTrue(same([np.concatenate([p[j] for p in parts]) for j in range(len(self.cols))], self.cols))
        with self.assertRaises(ValueError):
            c2.decode_block(header, 1, blocks[0])

    def test_trial_395(self):
        with tempfile.TemporaryDirectory() as t:
            r = check.regression_395(self.cols, TCZP if TCZP.exists() else Path('/bin/false'), Path(t))
        self.assertEqual(r['changed_bytes'], [8817, 11707, 14925])
        self.assertEqual(r['frozen_pool_decode'], 'different')
        self.assertEqual(r['python_tczp'], 'error')
        self.assertEqual(r['tczp2_with_recomputed_checksums']['python'], 'error')
        if TCZP.exists():
            self.assertEqual(r['rust_tczp'], 'error')
            self.assertEqual(r['tczp2_with_recomputed_checksums']['rust'], 'error')

    def test_moved_dropped_and_foreign_blocks(self):
        good = c2.wrap(self.v1)
        header, blocks = c2.locate(good)
        other = list(self.cols)
        other[0] = other[0][::-1].copy()
        foreign = c2.locate(c2.wrap(pool.encode(other, block_rows=256, level=3)))
        self.assertEqual(foreign[0][:-8], header[:-8])
        for bad in (header + blocks[1] + blocks[0] + b''.join(blocks[2:]), header + b''.join(blocks[1:]),
                    header + foreign[1][0] + b''.join(blocks[1:]), good + blocks[-1], good + b'\0'):
            with self.assertRaises(ValueError):
                c2.decode(bad)

    def test_service_fields(self):
        good = c2.wrap(self.v1)
        header, _ = c2.locate(good)
        head, bodies = c2.parse(good)
        for value in (2, 255):
            body = bytearray(bodies[0])
            body[check.body_fields(head, bodies[0])['pool_flag']] = value
            with self.assertRaises(ValueError):
                c2.decode(check.rebuild(header, [bytes(body)] + bodies[1:], True))
        bad = bytearray(header)
        bad[4] = 2
        with self.assertRaises(ValueError):
            c2.decode(check.rebuild(bytes(bad), bodies, True))
        bad = bytearray(good)
        bad[len(header) - 1] ^= 1
        with self.assertRaises(ValueError):
            c2.decode(bytes(bad))

    def test_block_checksum_formula(self):
        raw = c2.wrap(self.v1)
        head, bodies = c2.parse(raw)
        header, blocks = c2.locate(raw)
        self.assertEqual(head['header_crc'], zlib.crc32(header[:-4]))
        for i, (body, b) in enumerate(zip(bodies, blocks)):
            want = zlib.crc32(struct.pack('<IQQ', head['header_crc'], i, len(body)) + body)
            self.assertEqual(struct.unpack('<I', b[-4:])[0], want)

    @unittest.skipUnless(TCZP.exists(), 'native tczp not built')
    def test_native_both_ways(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            (tmp / 'v1.tczp').write_bytes(self.v1)
            for flag in ([], ['--no-crc']):
                subprocess.run([str(TCZP), 'wrap', str(tmp / 'v1.tczp'), str(tmp / 'f.tczp2'), *flag], check=True)
                self.assertEqual((tmp / 'f.tczp2').read_bytes(), c2.wrap(self.v1, not flag))


if __name__ == '__main__':
    unittest.main()
