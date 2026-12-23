# Limitations

## Where TCZ2 is larger than the alternatives

| Case | Measured | Series |
|---|---|---|
| `elec321`, 370 loads, small blocks | -25.3% at 64 rows, -17.6% at 256 (against Pcodec) | N2 |
| `kelmarsh`, wind turbine, large blocks | -2.9% at 1,024 rows, -8.6% at 4,096 (against OpenZL) | N2 |
| `gpuz`, 64 rows | -14.5% (against Zstd with a dictionary) | N2 |
| `ETTh1`, 4,096 rows | -12.0% (against OpenZL) | N1 |
| Four 8-GPU server traces, 256 rows | -25% to -36% (against Zstd with a dictionary), duplicates removed | GPU |
| White noise, 4,096 rows | -2.3% (against Pcodec) | N1, N2 |
| Random walk, 64 rows | -38.2% (against Zstd) | N2 |

Two mechanisms recur. Every channel has its own stream in every block, so small blocks pay for many short streams. And floats without a short scale need a correction of many bits per value: on `kelmarsh` corrections took 22.0 of 47.7 million bytes.

A column-wide dictionary is a further alternative that the main series did not cover. On `elec321`, Parquet with one dictionary per column took 27.2 MB, against 51.3 MB for TCZ2 with independent 256-row blocks. The layouts give different access guarantees, but for columns with few distinct values a dictionary is the better tool ([research report](research.md), section 21).

## Speed and memory

- Encoding is slow: 7 to 9 MB/s per thread in the median at level 19, and 2 to 4 MB/s on the widest tables.
- Predictor search takes 0.3 to 16 seconds per data set in the N2 measurement and exists only in Python.
- Encoder and decoder hold the whole table in memory. There is no streaming interface.

## Reading part of a file

The format has no block index and no column offsets. A block can be decoded without other blocks, but finding it means walking the block lengths, and finding a column means walking record headers. A predicted column needs its source columns. In an experiment on GPU-Z logs, predictors saved 10.5% of the archive and queries for a single channel read 1.65 times more record bytes in total.

## Data types

- Columns must be integers that fit int64, or float64. `float32` input is converted and returned as `float64`; other integer types return as `int64`.
- There are no strings, column names, units, or null type. NaN payloads are preserved.
- At most 65,536 columns.

## Integrity

- Checksums are off by default. Without them damaged payload bytes may decode silently into wrong numbers.
- CRC-32 detects accidental damage, not manipulation.
- Block checksums do not include the block position. TCZ2 does not detect two swapped blocks with the same number of rows.
- The decoders check their input, but have not been fuzzed. Do not expose them to untrusted files.

## Files from early snapshots

Snapshots before `471761aa4568` could restore a tiny negative number, rounded to zero by the scale, with the wrong sign. It was found on one value of UCI 501 (`-2.7755575615628914e-17`). The damage happened at encoding, so no newer decoder repairs it. Archives written by those snapshots must be compared with the originals or written again.

Decoders before `866dea9e4a34` accepted a Pcodec stream of the wrong number type in a malformed file. Correct files are unaffected.

## Determinism

The same input may give files of slightly different size when the Pcodec backend is used. Pcodec 1.1.0 breaks ties between candidate multipliers by hash-map order, which varies between processes. In N2 this changed `elec321` at 1,024 rows by 99 bytes of 34 million. Decoded values are not affected. Do not use archive hashes to compare data.

## Evidence

- Sizes come from 19 real data sets in N1 and N2 plus earlier smaller series, chosen for availability.
- Some of them are short or come from a single device.
- ALP, the original Gorilla and Chimp coders, FastLanes and C3 were not measured.
- The comparison with time-series databases sets a file format against systems that also index, query and accept writes. It does not show that TCZ can replace them.
- No external party has reproduced the results.
