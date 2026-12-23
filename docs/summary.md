# Summary of findings

TCZ2 is a lossless codec for tables of related numeric channels. This page gives the main results of the [research report](research.md) without the details.

## Question

Do exact arithmetic relations between channels reduce the size of telemetry archives after good per-column compression, if the decoder must restore every bit and every service byte is counted?

## Approach

Float columns become integers through an exact scale plus corrections. A search on the first 2,048 rows finds predictors such as sums, products and root sums of squares. Each block stores, for every channel, the shortest of several encodings of the value or of the prediction residual. All prediction is integer arithmetic.

The comparison uses the best of six exact alternatives per data set. They get the same integer normalisation where applicable. Predictors never see the measured rows. The data sets and thresholds of the second series, N2, were fixed before its first run.

## What was confirmed

**TCZ2 is often smaller at 4,096 rows per block.** On 7 of 8 new sets in N2, median 3.6%. On 7 of 9 comparable sets in N1, median 11.7%. The spread is wide: from 12% larger to 18% smaller.

**Decoding is exact.** All 528 TCZ runs of N2 restored the input bit for bit. Python and Rust read each other's files.

**Linear relations are enough on N1.** They reduced files by 1.6% in the median and up to 11.8%. Nonlinear search added nothing there, although it helped by 7.9% on a heat pump meter in an earlier series.

**Decoding is fast, encoding is not.** Native medians are 359 to 562 MB/s against 7 to 9 MB/s per thread.

## What was not confirmed

**The advantage does not hold for small blocks in general.** At 256 rows TCZ2 was smaller on 7 of 8 sets in N2 but only on 4 of 9 in N1, and on none of four GPU server traces. Each channel pays for its own stream in each block.

**The advantage does not hold in total bytes.** Summed over N2, TCZ2 is 1.9% larger at both 256 and 4,096 rows, because it loses on the two largest sets.

**Cross-channel prediction is not the main source of the gain.** In N1 the median gain was 11.7%, while predictors accounted for 1.6%. The rest comes from choosing the grid, the differences and the coder by actual size in every block.

![Gain by data set](images/gain-by-set.svg)

## Where it loses, and why

- Full-precision derived floats, such as averages, have no short scale. On `kelmarsh` corrections took 46% of the file, and OpenZL was smaller by 8.6% at 4,096 rows.
- Wide tables with small blocks: `elec321` was 17.6% larger than Pcodec at 256 rows.
- Columns with few distinct values: a column-wide dictionary, as in Parquet, took about half the space of TCZ2 with 256-row blocks on `elec321`.
- Random data: there is nothing to predict, and TCZ2 is up to 2.3% larger than Pcodec at 4,096 rows.

## What was tried and not adopted

- Pooling residual streams (TCZP) was smaller than TCZ2 on all eight N2 sets, by 0.5% to 5.6% in the median depending on the block size. It missed one of the criteria set in advance and stays experimental.
- Optimal instead of greedy selection, adaptive skipping of coders and state across blocks brought nothing or cost size.
- A calibration formula for columns with few levels was refuted. The plain dictionary it was tested against worked much better on one data set.
- Predictors make column queries more expensive: 10.5% smaller archive, 65% more bytes read for single-channel queries.

## Errors that matter to users

Three defects affected correctness and are fixed: integer overflow for extreme values, a lost sign of negative zero, and acceptance of malformed Pcodec streams. Files written before snapshot `471761aa4568` should be compared with their originals ([limitations](limitations.md)).

## Practical reading

TCZ2 is worth testing if channels of one device are related, values have a fixed resolution, blocks have a thousand rows or more, and archives are written once and read in full. Measure it on your own data with a held-out part. Do not plan with a percentage from this page.

## Not settled

Whether the result repeats on a new series, how plans age over years, and how TCZ2 compares with ALP, FastLanes, Chimp and C3, which were not measured.
