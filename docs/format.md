# TCZ2 file format

This page describes the bytes written by `src/tcz.py` and `rust/`. `TCZ2` is the format name and signature. It is not the version of the implementation: many source snapshots have written the same format.

## Integers

- `uv`: unsigned LEB128, seven bits per byte, low bits first.
- `sv`: ZigZag-mapped signed integer written as `uv`.
- Fixed-width fields are little-endian.

## File

```
file    = "TCZ2" rows:uv block_rows:uv ncols:uv options:uv
          column * ncols
          plan
          grid * channels
          [crc32]
          block *

column  = kind:u8 exponent:u8 [divisor:uv flags:u8   if kind = 4]
plan    = count:uv { target:uv kind:u8 nsrc:uv source:uv* nw:uv weight:sv* shift:sv intercept:sv } * count
grid    = base:sv step:uv
block   = length:uv body [crc32]
```

`options` bit 0 enables checksums. The header CRC-32 covers everything before it, including the signature; each block CRC-32 covers the block body. Other option bits are invalid.

## Columns and channels

| Kind | Name | Meaning |
|---:|---|---|
| 0 | INT | int64 values |
| 1 | FLOAT_DEC | `k / 10^exponent` |
| 2 | FLOAT_BITS | float64 bit pattern as int64 |
| 3 | FLOAT_DEC_MASK | As kind 1, with an exception channel |
| 4 | FLOAT_SCALED | `k / (divisor * 10^exponent)`; `flags` bit 0: exception channel, bit 1: correction channel |

The internal channels are all user columns in order, followed by the extra channels of each column (exceptions, then correction). Plan and grid indices refer to internal channels.

Exception codes: 0 ordinary value, 1 NaN (`7ff8000000000000`), 2 positive infinity, 3 negative infinity, 4 negative zero, 5 negative NaN (`fff8000000000000`).

The correction is added to the bit pattern of the quotient modulo 2^64. The quotient is one IEEE 754 double division of `k`, converted to double, by the double product `divisor * 10^exponent`.

## Predictors

| Kind | Name | Expression |
|---:|---|---|
| 1 | PROD | `a * b` |
| 2 | RATIO | `a / b` |
| 3 | HYPOT | `isqrt(a² + b²)` |
| 4 | HYPOT_RATIO | `isqrt(a² + b²) / c` |
| 5 | LINEAR | `sum(w_i * a_i)` |
| 6 | PROD3 | `a * b * c` |

Kinds 1 to 4 and 6 have one weight; LINEAR has one per source. The result is `round(weight * numerator / (denominator * 2^shift)) + intercept`. A negative shift multiplies by `2^-shift`. Rounding is `floor((2n + d) / 2d)` for a positive divisor `d`. A zero denominator gives a numerator of 0 and a denominator of 1.

The plan has at most one predictor per target and no cycles.

## Blocks

```
body    = rows:uv record * channels
record  = flags:u8 [base:sv step:uv   if bit 6 is clear] length:uv payload

flags   = bit 7     predictor used
          bit 6     grid from the header
          bits 5-4  backend
          bits 3-0  delta order 0, 1, 2; or 8 for a raw-float view
```

Records follow the decoding order: a depth-first walk over channels 0, 1, 2 … that visits the sources of a channel before the channel itself.

| Backend | Payload |
|---:|---|
| 0 CONST | None; every stream value is 0 |
| 1 ZSTD | Zstandard frame of `sv` values |
| 2 PCODEC | Standalone Pcodec stream of int64, or float64 for order 8 |
| 3 RICE | See below |

To restore a channel, decode the stream and undo the deltas (order 1 or 2: cumulative sum once or twice, with the first value stored as is). Then:

- without a predictor, `value = base + step * stream`;
- with a predictor `p`, `value = base + step * (round((p - base) / step) + stream)`.

Order 8 is allowed only with PCODEC, no predictor and grid `(0, 1)`. The payload holds float64 values whose bit patterns are the channel.

Rice payload: `uv` with the number of unary bits; then a bit stream, most significant bit first, with a 6-bit parameter `k` for each group of 64 values, all unary quotients (ones ended by a zero), and all remainders. A quotient of 24 means the remainder field holds the full 64-bit ZigZag value.

## Validation in the decoder

Decoders reject an unknown signature, option or column kind, a zero step, an invalid or cyclic plan, a wrong value count, a Pcodec stream of the wrong number type, trailing bytes, and checksum mismatches. Without checksums, damaged payload bytes can decode to wrong values without an error.

## Versions

| Term | Example | Meaning |
|---|---|---|
| Format version | `TCZ2` | Layout on this page |
| Source snapshot | `866dea9e4a34` | First digits of a SHA-256 over the codec sources, printed by `python -m experiments.source_id` |
| Experimental containers | `TCZP`, `TZP2`, `LV01` | Separate formats under `experiments/`; TCZ2 decoders do not read them |

TCZ2 has no version field. An incompatible change needs a new signature.
