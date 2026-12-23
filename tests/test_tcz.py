import unittest

try:
    import numpy as np

    from src import tcz, tcz_discover as disc
except ImportError as exc:  # TCZ needs requirements.txt; the original benchmark does not
    raise unittest.SkipTest(f'TCZ dependencies missing: {exc}')


def meter(rows: int, seed: int = 0) -> list[np.ndarray]:
    """Synthetic meter in integer units: P, Q in W (step 2), U in mV (step 10), I in mA (step 200)."""
    rng = np.random.default_rng(seed)
    p = 2 * np.clip(np.cumsum(rng.integers(-40, 41, rows)) + 600, 50, 5000)
    q = 2 * rng.integers(0, 60, rows)
    u = 10 * (23_000 + np.cumsum(rng.integers(-3, 4, rows)))
    s = disc.isqrt(p * p + q * q)
    i = 200 * ((s * 1_000_000 // u + 100) // 200) + 200 * (rng.random(rows) < 0.05)
    return [p, q, u, i]


class StreamTests(unittest.TestCase):
    def test_rice_round_trip_with_escapes(self):
        rng = np.random.default_rng(1)
        for values in (np.zeros(5, np.int64), rng.integers(-3, 4, 1000),
                       np.array([0, 2**62, -2**62, 5, -7] * 30, dtype=np.int64),
                       rng.integers(-2**40, 2**40, 130)):
            with self.subTest(n=len(values)):
                self.assertTrue(np.array_equal(tcz.rice_decode(tcz.rice_encode(values), len(values)), values))

    def test_every_backend_round_trips(self):
        values = np.cumsum(np.random.default_rng(2).integers(-50, 50, 3000))
        for backend in (tcz.ZSTD, tcz.RICE, tcz.PCODEC):
            if backend == tcz.PCODEC and tcz.pcodec is None:
                continue
            b, order, payload = tcz.compress_stream(values, 3, (backend,))
            self.assertTrue(np.array_equal(tcz.decompress_stream(b, order, payload, len(values)), values))

    def test_varint_rejects_truncation(self):
        with self.assertRaises(ValueError):
            tcz.Reader(b'\x80').uv()


class PredictorTests(unittest.TestCase):
    def test_discovers_current_from_power_triangle(self):
        data = np.column_stack(meter(4096))
        plan = disc.discover(data, measure=tcz.quick_bytes)
        self.assertIn(3, plan)
        self.assertEqual(set(plan[3].sources), {0, 1, 2})
        order = disc.decode_order(4, plan)
        for target, p in plan.items():
            for s in p.sources:
                self.assertLess(order.index(s), order.index(target))

    def test_evaluate_is_exact_integer_arithmetic(self):
        data = np.array([[230_000, 5_000, 0]], dtype=np.int64)
        p = disc.Predictor(disc.PROD, (0, 1), (1,), 6, 0)  # mV * mA / 1e6 would be W; 2**6 here
        self.assertEqual(int(disc.evaluate(p, data)[0]), disc.round_div(np.int64(230_000 * 5_000), 64))

    def test_no_cycles(self):
        chosen = {0: disc.Predictor(disc.PROD, (1, 2), (1,), 0, 0)}
        self.assertTrue(disc.creates_cycle(chosen, 1, (0,)))
        self.assertFalse(disc.creates_cycle(chosen, 3, (0,)))


class FileTests(unittest.TestCase):
    def test_round_trip_mixed_columns(self):
        rng = np.random.default_rng(3)
        cols = meter(5000) + [np.round(rng.normal(20, 3, 5000), 2), rng.normal(size=5000),
                              np.full(5000, 7, np.int64), np.array([np.nan, -0.0] * 2500)]
        for block_rows in (64, 1000, 4096):
            raw = tcz.encode(cols, block_rows=block_rows)
            out = tcz.decode(raw)
            for a, b in zip(cols, out):
                np.testing.assert_array_equal(np.asarray(a).view(np.int64) if a.dtype.kind == 'f' else a,
                                              b.view(np.int64) if b.dtype.kind == 'f' else b)

    def test_block_with_its_own_grid(self):
        col = np.concatenate((10 * np.arange(3000), 7 * np.arange(3000) + 3)).astype(np.int64)
        np.testing.assert_array_equal(tcz.decode(tcz.encode([col], block_rows=1000))[0], col)

    def test_constant_blocks_cost_no_payload(self):
        rng = np.random.default_rng(3)
        runs = np.repeat(rng.integers(1, 10 ** 6, 16), 256)
        gap = np.full(4096, 3.25)
        gap[512:1536] = np.nan
        cols = [runs, gap, np.full(4096, -5, dtype=np.int64)]
        raw = tcz.encode(cols, block_rows=256)
        for a, b in zip(cols, tcz.decode(raw)):
            np.testing.assert_array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64))
        stats = {}
        tcz.decode(raw, stats)
        self.assertEqual(stats['payload'], 0)

    def test_scaled_floats_with_costly_corrections_fall_back_to_raw_bits(self):
        rng = np.random.default_rng(7)
        noise = rng.normal(size=8192)
        watts = np.round(150 + np.cumsum(rng.normal(0, 0.5, 8192)), 3)
        self.assertEqual(tcz.to_ints(noise).kind, tcz.FLOAT_SCALED)
        for block in (256, 4096):
            raw = tcz.encode([noise, watts, watts / 1000 * 100], block_rows=block, raw_fallback=True)
            r = tcz.Reader(raw[4:])
            r.uv(), r.uv(), r.uv(), r.uv()
            self.assertEqual(r.take(2)[0], tcz.FLOAT_BITS)
            for a, b in zip([noise, watts, watts / 1000 * 100], tcz.decode(raw)):
                np.testing.assert_array_equal(a.view(np.int64), b.view(np.int64))
            self.assertLess(len(raw), len(tcz.encode([noise, watts, watts / 1000 * 100], block_rows=block,
                                                     raw_fallback=False)))

    def test_raw_choice_screen_and_cache_keep_the_bytes(self):
        rng = np.random.default_rng(7)
        noise = rng.normal(size=8192)
        watts = np.round(150 + np.cumsum(rng.normal(0, 0.5, 8192)), 3)
        rare = np.round(150 + np.cumsum(rng.normal(0, 0.5, 8192)), 1)
        rare[::64] /= 3
        cols = [noise, watts, watts / 1000 * 100, rare]
        screened = 0
        for block in (256, 4096):
            greedy = dict(raw_fallback=True, raw_sample=8192, raw_sources='greedy', block_rows=block)
            plain = tcz.encode(cols, **greedy)
            info = {}
            fast = tcz.encode(cols, raw_screen=0.05, raw_cache=1 << 20, info=info, **greedy)
            self.assertEqual(fast, plain)
            self.assertGreater(info['cache_hits'], 0)
            screened += info['raw_screened']
            self.assertLessEqual(info['cache_bytes'], 1 << 20)
            self.assertEqual(tcz.encode(cols, raw_cache=4096, **greedy), plain)
        self.assertGreater(screened, 0)

    def test_joint_raw_choice_is_optimal_on_small_graphs(self):
        from src import tcz_select as select
        rng = np.random.default_rng(471761)
        worse = 0
        for _ in range(300):
            n = int(rng.integers(1, 9))
            weights = {i: int(rng.integers(-100, 51)) for i in range(n)}
            preds = {}
            for t in range(1, n):
                if rng.random() < 0.75:
                    deps = frozenset([t, *rng.choice(t, size=int(rng.integers(1, min(t, 3) + 1)), replace=False).tolist()])
                    preds[t] = (int(rng.integers(1, 121)), deps)
            best = select.brute_closure(weights, preds)
            self.assertEqual(select.closure_value(weights, preds, select.max_closure(weights, preds)), best)
            greedy = select.closure_value(weights, preds, select.greedy_closure(weights, preds))
            self.assertLessEqual(greedy, best)
            worse += greedy < best
        self.assertGreater(worse, 0)

    def test_adaptive_trials_round_trip_and_recheck_after_a_regime_change(self):
        rng = np.random.default_rng(8)
        smooth = np.cumsum(rng.integers(-3, 4, 40 * 256))
        smooth[20 * 256:] = rng.integers(-10 ** 9, 10 ** 9, 20 * 256)
        cols = [smooth, np.round(np.cumsum(rng.normal(0, 0.1, 40 * 256)), 2)]
        full = tcz.encode(cols, block_rows=256)
        info = {}
        fast = tcz.encode(cols, block_rows=256, adaptive={}, info=info)
        for a, b in zip(cols, tcz.decode(fast)):
            np.testing.assert_array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64))
        self.assertLess(len(fast), len(full) * 1.005)
        self.assertLess(info['trials_full'], info['trials_total'] / 3)
        trials = tcz.select.Trials()
        for index in range(40):
            block = smooth[index * 256:(index + 1) * 256]
            sizes = {}
            tcz.encode_channel(block[:, None], 0, {}, [(0, 1)], 3, (tcz.ZSTD, tcz.RICE, tcz.PCODEC), True, False,
                               trials.only(0, index, block), sizes)
            trials.update(0, index, sizes)
        self.assertIn(20, trials.full_at[0])

    def test_prediction_beats_independent_on_meter(self):
        cols = meter(8192)
        with_pred = len(tcz.encode(cols))
        without = len(tcz.encode(cols, discover=False))
        self.assertLess(with_pred, without)

    def test_gram_solver_finds_the_same_linear_plan(self):
        from src import tcz_discover as disc
        for seed in range(3):
            data = tcz.internal(meter(2048, seed))[1]
            slow = disc.discover(data, measure=tcz.quick_bytes, kinds={disc.LINEAR}, gram=False)
            fast = disc.discover(data, measure=tcz.quick_bytes, kinds={disc.LINEAR})
            self.assertTrue(slow)
            self.assertEqual(fast, slow)

    def test_gram_solver_survives_degenerate_channels(self):
        from src import tcz_discover as disc
        rng = np.random.default_rng(5)
        n = 3000
        walk = np.cumsum(rng.integers(-50, 51, n))
        big = 2 ** 61 + walk
        cols = [walk, walk.copy(), 3 * walk + 5, np.full(n, 42), np.where(rng.random(n) < 0.001, 43, 42),
                walk * 10 ** 9 + rng.integers(0, 10, n), big, big + rng.integers(-5, 6, n), -(2 ** 62) + walk]
        data = tcz.internal(cols)[1]
        cross = disc.Cross(data[:2048])
        w, err = cross.solve([0, 1], 2)
        self.assertTrue(np.all(np.isfinite(w)) and err >= -1e-6 * cross.g[2, 2])
        self.assertAlmostEqual(float(w.sum()), 3.0)
        plan = disc.discover(data, measure=tcz.quick_bytes, kinds={disc.LINEAR})
        self.assertIn(1, plan)
        back = tcz.decode(tcz.encode(cols, plan=plan, block_rows=1024))
        for a, b in zip(cols, back):
            self.assertTrue(np.array_equal(a, b))

    def test_tiny_weights_never_use_shift_62(self):
        from src import tcz_discover as disc
        self.assertEqual(disc.quantize(2.0 ** -45, 20)[1], 61)

    def test_corrupt_input_raises_value_error(self):
        raw = tcz.encode(meter(500))
        for bad in (b'XXXX' + raw[4:], raw[:-3], raw[:20]):
            with self.assertRaises(ValueError):
                tcz.decode(bad)

    def test_extreme_integers_round_trip(self):
        i64 = np.iinfo(np.int64)
        rng = np.random.default_rng(4)
        big = rng.integers(i64.min, i64.max, 3000, dtype=np.int64, endpoint=True)
        near = np.array([i64.max - 1, i64.max, i64.min, i64.min + 1] * 750, dtype=np.int64)
        small = np.cumsum(rng.integers(-5, 6, 3000)) + 1000
        cols = [big, near, small, small * 3 + big % 2, np.array([1e16, 0.1, 5e-324] * 1000)]
        for block_rows in (7, 64, 4096):
            out = tcz.decode(tcz.encode(cols, block_rows=block_rows))
            for a, b in zip(cols, out):
                np.testing.assert_array_equal(a.view(np.int64), b.view(np.int64))

    def test_special_floats_keep_decimal_coding(self):
        rng = np.random.default_rng(5)
        col = np.round(230 + np.cumsum(rng.normal(0, 0.1, 8192)), 1)
        gappy = col.copy()
        gappy[1000:1200] = np.nan
        gappy[[5, 6]] = (np.inf, -np.inf)
        gappy[7] = -0.0
        gappy[8] = -np.nan
        out = tcz.decode(tcz.encode([gappy]))[0]
        np.testing.assert_array_equal(gappy.view(np.int64), out.view(np.int64))
        self.assertLess(len(tcz.encode([gappy])), 1.2 * len(tcz.encode([col])))
        odd_nan = gappy.copy()
        odd_nan.view(np.int64)[9] = 0x7FF0000000000001
        np.testing.assert_array_equal(odd_nan.view(np.int64), tcz.decode(tcz.encode([odd_nan]))[0].view(np.int64))

    def test_checksum_detects_flipped_bit_and_stats_add_up(self):
        raw = tcz.encode(meter(3000), block_rows=1000, checksum=True)
        stats = {}
        tcz.decode(raw, stats)
        self.assertEqual(sum(stats.values()), len(raw))
        self.assertEqual(stats['checksum'], 16)
        for at in (len(raw) // 2, len(raw) - 1, 6):
            bad = bytearray(raw)
            bad[at] ^= 1
            with self.assertRaises(ValueError):
                tcz.decode(bytes(bad))

    def test_linear_only_plan_has_no_nonlinear_predictors(self):
        cols = meter(4096)
        plan = disc.discover(np.column_stack(cols), measure=tcz.quick_bytes, kinds={disc.LINEAR})
        self.assertTrue(all(p.kind == disc.LINEAR for p in plan.values()))
        raw = tcz.encode(cols, kinds={disc.LINEAR}, use_grid=False)
        for a, b in zip(cols, tcz.decode(raw)):
            np.testing.assert_array_equal(a, b)

    def test_benchmark_runner_round_trips(self):
        from src import tcz_bench
        res = tcz_bench.run(['p', 'q', 'u', 'i'], meter(3000), 1000)
        self.assertLess(res['tcz'], res['tcz_no_prediction'])

    def test_derived_floats_round_trip_and_beat_raw_bits(self):
        rng = np.random.default_rng(6)
        watts = np.round(150 + np.cumsum(rng.normal(0, 0.5, 20000)), 3)
        percent = watts / 1000 * 100                      # derived channel with float rounding noise
        average = np.cumsum(rng.integers(-40, 41, 20000)) / 24 + 300
        celsius = (np.round(70 + np.cumsum(rng.normal(0, 0.1, 20000)), 1) - 32) * 5 / 9
        noisy = np.round(watts, 3)
        noisy[::997] += 1e-13                             # rare float artefacts in a decimal column
        cols = [watts, percent, average, celsius, noisy, rng.normal(size=20000)]
        raw = tcz.encode(cols)
        for a, b in zip(cols, tcz.decode(raw)):
            np.testing.assert_array_equal(a.view(np.int64), b.view(np.int64))
        for col in cols[1:5]:
            m = tcz.to_ints(col)
            self.assertNotEqual(m.kind, tcz.FLOAT_BITS)
            self.assertLess(len(tcz.encode([col])), len(tcz.encode([col], allow=(tcz.ZSTD,))) * 1.01)
        self.assertLess(len(tcz.encode(cols[:2])), 0.7 * (len(tcz.encode(cols[:1])) + len(tcz.encode(cols[1:2]))))


if __name__ == '__main__':
    unittest.main()
