# Benchmarks

All numbers are historical measurements recorded in [`results`](results/README.md), unless a line says "repeated". The [methodology](methodology.md) defines the terms. Snapshot `fb32cc50c311` writes the same bytes as the current `866dea9e4a34` (56 of 56 compared archives).

## N2: eight sets fixed in advance

Codec `fb32cc50c311`, Python reference, Zstd-19. Gain of TCZ2 over the best of six exact alternatives:

| Set | 64 rows | 256 | 1,024 | 4,096 |
|---|---:|---:|---:|---:|
| bitbrains | +23.52 | +14.50 | +6.49 | +4.59 |
| elec321 | -25.27 | -17.56 | +1.66 | +2.53 |
| gas322 | +6.24 | +7.12 | +5.60 | +13.23 |
| gpuz | -14.53 | +1.84 | +12.41 | +18.39 |
| kelmarsh | +2.85 | +7.18 | -2.86 | -8.60 |
| mhealth | +3.02 | +3.85 | +2.11 | +1.20 |
| opportunity | -1.49 | +9.03 | +13.04 | +11.96 |
| pamap2 | +4.98 | +4.11 | +1.76 | +1.94 |
| Median | +2.94 | +5.62 | +3.85 | +3.56 |
| By total bytes | -9.68 | -1.85 | +0.55 | -1.92 |
| Smaller / larger | 5 / 3 | 7 / 1 | 7 / 1 | 7 / 1 |

![Gain against block size for the eight sets of N2](images/block-size.svg)

`elec321` at 1,024 rows uses the largest of three slightly different sizes ([limitations](limitations.md)). All 396 TCZ runs in the main series and 132 in the additional one restored every bit. The library Virtual failed on 4 of 11 inputs and was not ranked.

Sources: [report](results/n2/main/report.md), [independent post-analysis](results/n2/post.md), [raw data](results/n2/main/raw.jsonl).

## N1: ten sets

Sizes of TCZ2 with codec `fb32cc50c311` against the alternatives recorded in N1:

| Set | 256 rows | 4,096 rows | Best alternative at 4,096 |
|---|---:|---:|---|
| ett | -2.27 | -12.02 | OpenZL |
| opsd | -2.05 | +18.47 | Zstd with dictionary |
| psm | -1.80 | -1.96 | Pcodec |
| smd | +16.78 | +16.74 | Pcodec, normalised |
| uci360 | +24.27 | +14.10 | Pcodec, normalised |
| uci374 | -0.23 | +9.09 | Pcodec, normalised |
| uci447 | +10.28 | +11.68 | Pcodec, normalised |
| uci551 | +11.84 | +4.00 | Pcodec, normalised |
| uci791 | -3.42 | +17.98 | Zstd with dictionary |
| Median of nine | -0.23 | +11.68 | |
| uci501 (not in the median) | +36.16 | +23.41 | Pcodec |
| walk (control) | -8.90 | +0.12 | Pcodec, normalised |
| white (control) | -0.25 | -2.31 | Pcodec |

`uci501` is outside the median because the normalised alternatives inherited a sign error from the codec of that time and did not restore the data. That leaves fewer competitors and makes the gain look larger.

At 256 rows TCZ2 is smaller on 4 of 9 sets. The gain at 4,096 rows does not carry over to small blocks.

The original N1 run used codec `f8df72a5ff3a`: 858 runs, 819 correct, 39 failed (18 through the sign error, 21 in Virtual). Its median was +11.68% at 4,096 rows and -0.23% at 256. See the [table](results/n1/table.md) and [failures](results/n1/failures.jsonl).

Repeated on 23 December 2026 on macOS arm64 with this repository: see [reproducibility](reproducibility.md).

![Gain by data set](images/gain-by-set.svg)

## Contribution of components

Codec `471761aa4568`, N1 inputs, 432 runs, blocks of 4,096 rows. Change of the TCZ2 file size; minus means the component helps.

| Component | Median | Range | Sets with at least 0.5% |
|---|---:|---|---:|
| Linear predictors | -1.59% | -11.84% to 0.00% | 6 of 10 |
| Nonlinear predictors in addition | 0.00% | -0.01% to 0.00% | 0 of 10 |
| Zstd-3 instead of Zstd-19 | +1.13% | +0.09% to +7.11% | |

![Contribution of predictors and Zstd level by data set](images/ablation.svg)

On these inputs the nonlinear search multiplied training time by 2.8 and saved nothing. It mattered on some meters of the earlier validation, for example 7.9% on a heat pump. [Full table](results/ablation/search-modes/table.md).

## Native speed

Intel i7-12700KF, WSL2 Linux, one thread, CPU time. Medians over the eight N2 sets, Zstd-19:

| Rows per block | Encode TCZ2, MB/s | Decode TCZ2, MB/s | Encode TCZP | Decode TCZP |
|---:|---:|---:|---:|---:|
| 64 | 7.1 | 359 | 5.5 | 418 |
| 256 | 8.3 | 422 | 6.3 | 475 |
| 1,024 | 9.1 | 521 | 6.9 | 569 |
| 4,096 | 8.7 | 562 | 6.4 | 650 |

![Native encoding and decoding speed](images/native-speed.svg)

Encoder settings on the N1 sets (medians, size against level 19):

| Setting | 256 rows | 4,096 rows |
|---|---|---|
| Level 19 | 7.0 MB/s | 7.2 MB/s |
| Level 19 with `--zstd-gate` | 11.2 MB/s, +0.05% | 15.3 MB/s, +0.03% |
| Level 3 | 17.0 MB/s, +0.61% | 30.9 MB/s, +1.14% |

![Size against speed for three encoder settings](images/trade-off.svg)

The gate skips Zstd-19 when a cheap probe suggests that it cannot win. Its worst size increase was 0.70%. Four threads encoded 2.63 times faster in the median by wall time (range 1.11 to 3.61). Sources: [N2 native](results/n2/native/report.md), [gate](results/native/zstd-gate/compare.md), [threads](results/native/four-threads/compare.md).

## Early validation on meters

An older TCZ2 codec, 14 December 2026, blocks of 4,096 rows, up to 262,144 test rows. Change in size, minus means TCZ is smaller:

| Set | Against Pcodec on float64 | Against the best normalised Pcodec or Zstd | Cross-channel predictors alone |
|---|---:|---:|---:|
| UCI 235, household | -26.9% | -9.5% | -5.9% |
| Laboratory, three phases | -24.3% | -17.0% | -10.1% |
| AMPds2, whole house | -21.9% | -9.8% | -8.9% |
| AMPds2, heat pump | -35.4% | -14.6% | -12.2% |
| Steel plant | -12.7% | -3.5% | -2.5% |
| Córdoba data centre | -24.5% | -20.4% | -18.3% |

These are electricity meters, where relations between channels are strongest. The wider N1 selection gave a median of 1.6% for linear predictors. Do not extrapolate from this table. [Source](results/early/validation.json).

## GPU server traces

Four traces of 8-GPU servers, codec `f8df72a5ff3a`. Median gain over the best alternative:

| Input | 256 rows | 4,096 rows |
|---|---:|---:|
| Original table | -43.80% | +6.13% |
| Duplicates and constants removed | -29.00% | +10.91% |
| Reduced, rules included | -25.58% | +9.66% |

TCZ2 won all comparisons at 4,096 rows and lost all at 256. The four traces share one publisher and are not independent evidence. [Table](results/gpu/table.md).

## Time-series databases

Total size on disk in MB after loading the same table, 14 and 15 December 2026:

| Set | TCZ2 | VictoriaMetrics | Prometheus | ClickHouse default | ClickHouse tuned | InfluxDB 2 | InfluxDB 3 Core |
|---|---:|---:|---:|---:|---:|---:|---:|
| UCI 235 | 1.44 | 1.70 | 12.3 | 9.12 | 3.27 | 11.5 | 268 |
| AMPds2 house | 2.51 | 2.94 | 15.4 | 19.0 | 5.50 | 14.2 | 352 |
| Frontier facility | 1.45 | 2.98 (lossy) | 7.61 | 4.53 | 3.52 | 5.77 | 496 |
| H100 server | 0.37 | 1.06 (lossy) | 2.95 | 2.23 | 1.15 | 3.59 | 2.57 |

This is not a comparison of equals. TCZ2 writes one file without an index, queries or concurrent writes. The databases store metadata that weighs heavily on tables this small, and InfluxDB 3 had written tens of thousands of small Parquet files that were not compacted. "ClickHouse tuned" chose a codec per column on float64 values with ZSTD(3). Prometheus ran on a different machine for the first two rows. VictoriaMetrics keeps about 12 significant digits, so two cells are not lossless. [Source](results/early/tsdb-compare.json).

## nvCOMP

nvCOMP 6.1.0 on an RTX 4060 Ti, called through its Python API with default options, on columns already normalised by TCZ. Smallest nvCOMP result against TCZ2, MB: UCI 235 2.86 and 1.44; AMPds2 4.98 and 2.51; Frontier 3.07 and 1.45; H100 0.66 and 0.37. These smallest nvCOMP configurations compressed at 0.13 to 1.02 GB/s and larger ones faster; TCZ2 compressed at 0.003 to 0.011 GB/s on one CPU core. The predictor plan was learned in-sample, and chunk sizes were not matched. The table shows two ends of a trade-off, not a ranking. [Source](results/early/nvcomp-compare.json).
