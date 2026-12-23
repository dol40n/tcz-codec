# Architecture

## Pipeline

```
columns ── float mapping ── integer channels ── predictor search (first rows)
                                   │                       │
                                   └── blocks ── per channel and block:
                                                 value or residual
                                                 × delta order 0, 1, 2
                                                 × Zstd, Rice, Pcodec
                                                 → shortest record
```

Every stage is reversible on its own. The decoder reads the choices from the file and applies the inverse steps; it does not search.

## Modules

| Module | Role |
|---|---|
| `src/tcz.py` | Encoder, decoder, varints, backends, block layout |
| `src/tcz_float.py` | Mapping of float64 to integers, corrections, exception codes |
| `src/tcz_discover.py` | Predictors, integer evaluation, least squares, plan search |
| `src/tcz_rice.py` | Rice coder with a parameter per 64 values |
| `src/tcz_raw.py`, `src/tcz_select.py` | Optional encoder modes: raw-bits fallback, adaptive trials |
| `src/tcz_rs.py` | Python wrapper for the Rust command-line tool |
| `src/tcz_validate.py`, `src/tcz_bench.py` | Held-out validation and quick comparison on one table |
| `src/telemetry_bench.py`, `src/tsdb_compare.py`, `src/gpu_compare.py` | The first prototype and the comparisons with databases and nvCOMP |
| `rust/` | Native encoder and decoder for the same format |
| `experiments/` | Measurement harnesses and experimental containers |

## Float columns

`choose_scale` tries `M = d * 10^e` for 15 divisors and 16 exponents and picks the scale with the lowest estimated bit cost of `k = round(value * M)` plus the correction. The correction is the difference between the bit patterns of the value and of `k / M`, modulo 2^64. It is zero when the scale is exact, and restores the value exactly when it is not. If Pcodec on the raw doubles is smaller than 0.85 times the estimated scaled size, the raw bits are stored. The factor favours scaled channels because they can still gain from predictors.

NaN, infinities, negative zero and negative NaN are coded in an exception channel. A column with other NaN payloads is stored as raw bits.

## Predictors

There are six kinds: `a*b`, `a/b`, `sqrt(a²+b²)`, `sqrt(a²+b²)/c`, a linear combination, and `a*b*c`. Weights are integers with a binary shift. A square root is an exact integer square root, and division rounds in a defined way. No floating-point operation takes part in decoding a prediction, so results do not depend on the platform.

The search works on the first 2,048 rows:

1. Rank other channels by correlation with the target.
2. Fit nonlinear kinds and linear combinations of up to three of the six closest channels, plus a greedy selection of up to four from all channels.
3. Rank fits by estimated bits, then re-score the best three by real compressed size.
4. Accept candidates in order of bytes saved. Each channel has at most one predictor and the dependency graph stays acyclic.

Linear weights come from one matrix of centred cross-products solved in plain Python arithmetic. An earlier version used `numpy.linalg.lstsq`, which gave different plans on different platforms (35 of 54 plans equal between macOS and Linux, against 54 of 54 now).

## Overflow

All arithmetic is int64. A predictor is used for a block only if a bound computed from the actual values shows that no intermediate can reach 2^62. Sources are limited to 2^40 in magnitude. Values beyond 2^61 skip grids and predictors.

## Python and Rust

Python is the reference. Rust implements decoding, the float mapping, and block encoding with a given template. With a template taken from the same file, both encoders write identical bytes. In general they may differ, because:

- the native encoder takes value grids from the first rows of the data, whereas the N2 harness in Python passes grids learned on the training rows;
- under a template, the native encoder keeps the template's column types while they fit, and the Python reference chooses types again;
- Pcodec 1.1.0 itself may choose different modes in different processes ([limitations](limitations.md)).

Files from either encoder decode to the same values in both decoders.

## Design decisions

| Decision | Reason |
|---|---|
| Choose by actual bytes, per channel and block | A wrong predictor cannot enlarge a record beyond the one it competes with |
| Integer-only prediction | Exactness across platforms |
| Plan stored in the header | The decoder needs only the file |
| Learning on a short prefix | One plan serves a device type; measured cost of an old plan was -4.6% to +2.6% against a plan learned mid-file |
| No state shared between blocks | Blocks decode independently. A diagnostic estimate put the gain from shared state at no more than 0.84% |
| Raw-bits fallback optional | It helps some float data, but the median encode cost was +1.8% and the worst +27% |
| Zstd level 19 by default | Archive use: 1.1% smaller in the median than level 3, for 2.4 to 4.3 times lower native encoding speed |
