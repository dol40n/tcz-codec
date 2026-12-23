# Methodology

## What is measured

Size means the complete archive: header, plan, grids, block lengths, corrections, exception channels, dictionaries and the framing that carries column names. Gain is

```
gain = 100 * (1 - bytes(TCZ) / bytes(best exact alternative))
```

A plus means TCZ is smaller. The best alternative is chosen separately for each data set and block size, which favours the alternatives. Percentages in older parts of the study use the opposite sign (change in size, minus means smaller) and are labelled as such.

A result counts only if the decoded table equals the input bit for bit, including NaN positions and negative zero.

## Training and test rows

Early measurements learned predictors on the rows that were then measured, and overstated the benefit. Since 14 December 2026:

- predictors, value grids, table reduction rules and Zstd dictionaries come from the first 2,048 rows (6,000 for `uci447`, whose files are measurement cycles);
- sizes are measured on the following rows, at most 65,536 in N1 and N2;
- the data is not sorted, filled or thinned.

The choices that TCZ makes for each block, and the scale of each float column, are encoder decisions made on the data being compressed. Their cost is in the file.

## Fair alternatives

Pcodec and Zstandard receive the same integer normalisation as TCZ (`pco_grid`, `zstd`, `zstd_dict`), so the comparison isolates more than decimal conversion. Pcodec also runs on the original float64 values (`pco`), and OpenZL and Parquet on the original types.

Exact duplicates and constants are removed for all methods in the main comparison (`reduced`). In the GPU traces, power was stored both in watts and as a percentage of the rated power; without this step TCZ would receive credit for a trivial copy. N1 also reports the unreduced table (`original`) and the reduced one plus the cost of the reduction rules (`restored`).

## Block sizes

Each block must be readable on its own. That is a real requirement for archives with partial reads and costs every method some compression. N1 uses 256 and 4,096 rows; N2 adds 64 and 1,024.

## Selection of data sets

N1 fixed its ten sets by a written selection rule before measurement. N2 fixed eight more, plus thresholds, metrics and software versions, before its first run ([protocol](results/n2/PROTOCOL.md)). One additional set, `elder799`, had been measured once before the freeze and is therefore reported outside the main sample. Losing sets stay in the tables. White noise and a random walk serve as controls and are in no median.

The sets are public files of convenience, not a random sample of telemetry. A median over eight sets is a description of these sets. No confidence intervals for a wider population are claimed.

## Repeats and errors

Each configuration runs three times in separate processes in shuffled order. Sizes must agree between repeats; time is the median. A run that fails or restores different bits stays in the raw data and disqualifies the configuration. This happened to TCZ itself in N1 ([research report](research.md), section 20).

## Speed

- Native speed: one thread on an idle Intel i7-12700KF under WSL2 Linux, CPU seconds, five encodings and five decodings interleaved between the compared programs. MB/s is 8 bytes per value.
- The Python series ran several processes in parallel. Their times compare methods roughly and are not product speeds. Pcodec, Zstd and OpenZL are native libraries called from Python, while the TCZ reference is mostly Python, so that comparison is unfair to TCZ and is not used as a speed ranking.
- Speeds from different machines are not compared.

## Kinds of evidence

| Label | Meaning |
|---|---|
| Historical measurement | Recorded in `docs/results` by the snapshot named there |
| Repeated | Run again with the code in this repository; see [reproducibility](reproducibility.md) |
| Post hoc | Looked at after the data was known; suggests a direction, confirms nothing |
| Hypothesis | Explanation that has not been tested |

After N1 and N2 were seen, further experiments on their data are exploratory. A claim about new data needs a new series.
