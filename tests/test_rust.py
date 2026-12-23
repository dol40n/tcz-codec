import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src import tcz
from src.tcz_rs import BIN, read_plain, write_plain

def same(a: list[np.ndarray], b: list[np.ndarray]) -> bool:
    return len(a) == len(b) and all(
        x.dtype.kind == y.dtype.kind and np.array_equal(np.asarray(x).view(np.int64), np.asarray(y).view(np.int64))
        for x, y in zip(a, b))


def tables(seed: int):
    rng = np.random.default_rng(seed)
    n = 5000
    u = np.round(230 + np.cumsum(rng.normal(0, 0.05, n)), 1)
    i = np.round(np.abs(5 + np.cumsum(rng.normal(0, 0.02, n))), 3)
    p = np.round(u * i, 2)
    q = np.round(p * 0.3 + rng.normal(0, 0.01, n), 2)
    s = np.round(np.sqrt(p * p + q * q), 2)
    gaps = u.copy()
    gaps[rng.random(n) < 0.02] = np.nan
    gaps[7], gaps[8], gaps[9] = np.inf, -np.inf, -0.0
    derived = p / 1000 * 100
    counter = np.cumsum(rng.integers(0, 50, n)).astype(np.int64)
    extreme = rng.integers(-2 ** 63, 2 ** 63 - 1, n, dtype=np.int64)
    noise = rng.normal(size=n)
    yield [u, i, p, q, s]
    yield [gaps, derived, counter]
    yield [extreme, noise, np.zeros(n), np.full(n, 7, dtype=np.int64)]
    yield [u[:1], counter[:1]]


@unittest.skipUnless(BIN.exists(), 'build rust/ with cargo build --release first')
class RustCompat(unittest.TestCase):
    def run_bin(self, *args) -> str:
        return subprocess.run([str(BIN), *map(str, args)], check=True, capture_output=True, text=True).stdout

    def test_rust_decodes_python_files_bit_for_bit(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for seed in range(3):
                for k, cols in enumerate(tables(seed)):
                    for kw in ({}, {'checksum': True, 'block_rows': 256}, {'allow': (tcz.ZSTD, tcz.RICE)}):
                        (d / 'a.tcz').write_bytes(tcz.encode(cols, **kw))
                        for threads in (1, 3):
                            self.run_bin('decode', d / 'a.tcz', d / 'a.tczd', '--threads', threads)
                            self.assertTrue(same(cols, read_plain(d / 'a.tczd')), (seed, k, kw, threads))

    def test_python_decodes_rust_files_bit_for_bit(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for seed in range(2):
                for k, cols in enumerate(tables(seed)):
                    write_plain(d / 'in.tczd', cols)
                    (d / 'plan.tcz').write_bytes(tcz.encode(cols))
                    self.run_bin('encode', d / 'in.tczd', d / 'out.tcz', '--plan-from', d / 'plan.tcz', '--checksum')
                    raw = (d / 'out.tcz').read_bytes()
                    self.assertTrue(same(cols, tcz.decode(raw)), (seed, k))
                    py = len(tcz.encode(cols, checksum=True))
                    self.assertLess(len(raw), py * 1.02 + 64, (seed, k))

    def test_plan_learned_on_first_rows_keeps_scales_and_formulas(self):
        rng = np.random.default_rng(9)
        n = 20000
        a = np.round(100 + np.cumsum(rng.normal(0, 0.2, n)), 1)
        b = np.round(50 + np.cumsum(rng.normal(0, 0.2, n)), 1)
        a[:4096] = np.round(a[:4096])                       # first rows look like a coarser scale
        total = a + b                                       # derived channel with float noise
        cols = [a, b, total]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_plain(d / 'in.tczd', cols)
            (d / 'plan.tcz').write_bytes(tcz.encode([c[:4096] for c in cols]))
            info = json.loads(self.run_bin('encode', d / 'in.tczd', d / 'out.tcz', '--plan-from', d / 'plan.tcz'))
            raw = (d / 'out.tcz').read_bytes()
            self.assertTrue(same(cols, tcz.decode(raw)))
            self.assertGreater(info['plan_dropped'], 0)             # column a changed scale: relearn the plan
            self.assertLess(len(raw), len(tcz.encode(cols, discover=False)) * 1.02)
            stable = [c[4096:] for c in cols]
            write_plain(d / 'in.tczd', stable)
            (d / 'plan.tcz').write_bytes(tcz.encode([c[:4096] for c in stable]))
            info = json.loads(self.run_bin('encode', d / 'in.tczd', d / 'out.tcz', '--plan-from', d / 'plan.tcz'))
            raw = (d / 'out.tcz').read_bytes()
            self.assertTrue(same(stable, tcz.decode(raw)))
            self.assertEqual(info['plan_dropped'], 0)
            self.assertLess(len(raw), len(tcz.encode(stable)) * 1.05)

    def test_rust_matches_python_bytes_on_constant_blocks(self):
        rng = np.random.default_rng(4)
        n = 3000
        runs = np.repeat(rng.integers(-10 ** 6, 10 ** 6, n // 100), 100)
        gap = np.round(50 + np.cumsum(rng.normal(0, 0.1, n)), 2)
        gap[700:1900] = np.nan
        cols = [runs, gap, np.full(n, 12.5), runs * 3 + 1]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for block in (100, 256):
                py = tcz.encode(cols, block_rows=block)
                write_plain(d / 'in.tczd', cols)
                (d / 'plan.tcz').write_bytes(py)
                self.run_bin('encode', d / 'in.tczd', d / 'out.tcz', '--plan-from', d / 'plan.tcz',
                             '--block-rows', block)
                self.assertEqual((d / 'out.tcz').read_bytes(), py, block)

    def test_rust_matches_python_bytes_after_raw_fallback(self):
        rng = np.random.default_rng(5)
        n = 6000
        watts = np.round(150 + np.cumsum(rng.normal(0, 0.5, n)), 3)
        noise = rng.normal(size=n)
        noise[100:300] = np.nan
        cols = [watts, noise, watts / 1000 * 100, rng.normal(size=n) * 1e-3]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for block in (256, 4096):
                py = tcz.encode(cols, block_rows=block, raw_fallback=True)
                write_plain(d / 'in.tczd', cols)
                (d / 'plan.tcz').write_bytes(py)
                self.run_bin('encode', d / 'in.tczd', d / 'out.tcz', '--plan-from', d / 'plan.tcz',
                             '--block-rows', block)
                self.assertEqual((d / 'out.tcz').read_bytes(), py, block)

    def test_rust_matches_python_bytes_with_zstd_gate(self):
        allow = (tcz.ZSTD, tcz.RICE, tcz.PCODEC, tcz.GATED)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for seed in (0, 1):
                cols = next(tables(seed))
                write_plain(d / 'in.tczd', cols)
                for block, level in ((128, 19), (4096, 19), (128, 3)):
                    py = tcz.encode(cols, block_rows=block, level=level, allow=allow)
                    (d / 'plan.tcz').write_bytes(py)
                    self.run_bin('encode', d / 'in.tczd', d / 'out.tcz', '--plan-from', d / 'plan.tcz',
                                 '--block-rows', block, '--level', level, '--zstd-gate')
                    self.assertEqual((d / 'out.tcz').read_bytes(), py, (seed, block, level))
                    if level == 3:
                        self.assertEqual(py, tcz.encode(cols, block_rows=block, level=level))

    def test_threaded_encode_writes_the_same_file(self):
        cols = next(tables(3))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_plain(d / 'in.tczd', cols)
            (d / 'plan.tcz').write_bytes(tcz.encode(cols, block_rows=128))
            files = set()
            for threads in (1, 2, 3, 16):
                self.run_bin('encode', d / 'in.tczd', d / 'out.tcz', '--plan-from', d / 'plan.tcz',
                             '--block-rows', 128, '--threads', threads, '--checksum')
                files.add((d / 'out.tcz').read_bytes())
            self.assertEqual(len(files), 1)

    def test_corrupt_files_fail_cleanly(self):
        cols = next(tables(0))
        raw = bytearray(tcz.encode(cols, checksum=True))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for at in (5, len(raw) // 2, len(raw) - 3):
                bad = bytearray(raw)
                bad[at] ^= 0x10
                (d / 'bad.tcz').write_bytes(bytes(bad))
                r = subprocess.run([str(BIN), 'decode', d / 'bad.tcz', d / 'x.tczd'], capture_output=True, text=True)
                self.assertEqual(r.returncode, 1, at)
            (d / 'cut.tcz').write_bytes(bytes(raw[:len(raw) // 3]))
            r = subprocess.run([str(BIN), 'decode', d / 'cut.tcz', d / 'x.tczd'], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)


if __name__ == '__main__':
    unittest.main()
