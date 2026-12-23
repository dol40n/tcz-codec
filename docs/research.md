# Lossless Compression of Multivariate Telemetry: Design, Experiments and Limitations

This report describes the TCZ2 codec, the measurements behind it, and the experiments that did not lead to a change. Results are historical measurements stored in [`results`](results/README.md), each tied to a source snapshot. The [methodology](methodology.md) defines gain and fairness rules. A shorter text is the [summary of findings](summary.md).

In this report *gain* is the size reduction against the best exact alternative; plus means TCZ is smaller. *Change* is the relative change of a file size; minus means the file became smaller.

## 1. Problem

A telemetry table has a time column and from a few to several hundred numeric channels sampled together. Archives of such tables are written once and read rarely, so size matters more than write speed, and values must come back bit for bit because the archive is the reference copy.

General compressors work on bytes and miss numeric structure. Numeric codecs such as Pcodec model one column at a time. The question of this work is whether relations between channels, applied exactly and paid for in full, still save space after good per-column coding.

## 2. Origin and evolution

The starting point was a note on Erdős problem 887. For pairs with a common product `n`, the gap between the factors follows exactly from two shared parameters and one small shift, so a pair can be stored as a small number once the shared part is known. Only the general principle was carried over: do not store what the decoder can compute. No divisor structure is used in the codec, and predictive coding with residuals is a long-established technique.

The first prototype (`src/telemetry_bench.py`) predicted active power from voltage and current, or from sub-meters, on UCI 235. It saved 12,099 of 522,678 bytes, 2.31%, against independent Zstd-3 streams ([data](results/early/prototype-uci.json)). That was small, but it showed that the residual could be cheaper than the value on real data.

Later steps replaced hand-written formulas with a search, moved float columns to exact integers, let every block choose its coder, and added a Rust implementation. Source snapshots, identified by a hash of the codec files, all write the TCZ2 format:

| Snapshot | Change |
|---|---|
| `f8df72a5ff3a` | GPU series and N1 |
| `471761aa4568` | Sign of zero preserved |
| `80c4dbc457fe` | Constant blocks stored without a payload |
| `836a7cfd8b02` | Optional raw-bits fallback |
| `fb32cc50c311` | Faster Rust coder, threads, platform-independent least squares; used in N2 |
| `866dea9e4a34` | Current. Stricter check in the Python decoder; written bytes unchanged |

Results are never pooled across snapshots without saying so.

## 3. Properties of multichannel telemetry

Four properties showed up repeatedly in the data sets:

- **Limited resolution.** Most sensors report a fixed number of decimals or a fixed step. The information in a value is much smaller than 64 bits.
- **Derived values.** Averages, unit conversions and percentages are stored as full-precision doubles. In `elec321` every one of the 334 load columns looks like an integer multiple of a rational constant, printed with 15 digits.
- **Slow change.** First differences are often smaller than values, but not always; second differences rarely win.
- **Redundancy between channels.** This ranges from exact copies to weak correlation. Exact copies are common in exported logs and need no codec: removing the column is enough.

The last point affects evaluation. In the GPU server traces much of the apparent benefit came from power stored twice, in watts and as a percentage. Duplicates were removed for all methods in later comparisons.

## 4. Cross-channel dependencies

Electrical data obeys known formulas, for example apparent power `S = sqrt(P² + Q²)` and current `S / U`. Instrument readings follow them only up to rounding, measurement windows and internal filtering, so the prediction leaves a residual that must be stored.

A predictor helps only if the residual is cheaper than the best per-channel coding of the same values, including differences. This makes cross-channel prediction a second-order effect: per-column coding already removes slow change, and what remains is often independent noise in each channel. In N1 the search found no useful predictor for 2 of 10 sets, and predictors changed the size by less than 0.1% for 2 more.

Validation on meters found change from prediction alone between -2.5% and -18.3%. The wider N1 set had a median of -1.6%. The difference is the choice of data, not a change in the codec.

## 5. Numeric transformation

A double `v` is stored as an integer `k` with `v = k / (d * 10^e)`. Decoding performs one IEEE division. If the quotient does not equal `v`, the difference of bit patterns is stored in a correction channel.

Early versions accepted only exact decimal scales and stored other columns as raw bits. That lost to alternatives on three data-centre sets, by 8% on Frontier, 12% on B200 and 10% on cloud hosts. Allowing a divisor `d` and corrections changed sizes by -8% to -53% on 9 of 11 sets of that series.

The transformation has a weak side. When no scale fits, corrections approach random numbers of many bits. On `kelmarsh` at 4,096 rows corrections took 22,014,783 of 47,738,339 bytes, about 16 bits per value over 214 columns.

## 6. Finding dependencies

The search uses a prefix of 2,048 rows and is described in [Architecture](architecture.md). Three design questions were tested.

**Which kinds of relation?** Linear combinations gave all of the measurable benefit on N1 (section 18). Products and ratios helped on some meters: on the AMPds2 heat pump they reduced the file by a further 7.9%. They remain in the default search because they cost only training time.

**How to fit weights?** Fitting each candidate with `numpy.linalg.lstsq` gave different plans on macOS and Linux for 19 of 54 inputs. A small elimination on centred cross-products gives identical plans on both, 54 of 54 ([plans](results/gram-plans)). File sizes changed by at most +0.38%.

**Greedy or optimal selection?** At most one predictor per channel and no cycles is a maximum branching problem. An exhaustive check on six sets matched the greedy choice on five and saved about 0.07% on the sixth, which did not justify the change.

## 7. Residual coding

For a predicted channel the stream is `(value - snapped prediction) / step`, where the prediction is first rounded to the channel's value grid. The stream may then be differenced once or twice.

The encoder tries the options with and without the predictor and keeps the shorter record. A flag records the choice. A predictor therefore never increases a record beyond the alternative, and its cost is limited to a few plan bytes in the header.

## 8. Base coders

Three coders are tried per record: Zstd on varints, a Rice coder with a parameter per 64 values, and Pcodec. None dominates: Zstd wins where patterns repeat, Pcodec on smooth distributions, Rice on short noisy blocks.

Two tests checked whether the Rice coder itself leaves space unused. Allowing larger parameters saved 0 bytes on the inspected streams ([data](results/audits/rice-width.json)). Raising Zstd from level 3 to 19 reduces files by 1.1% in the median and is the main encoding cost.

## 9. TCZ2 format

The [format description](format.md) is complete enough to write a decoder. The main properties: one self-contained file, plan and grids in the header, independently decodable blocks, one byte of flags per channel and block, optional CRC-32.

In the UCI 235 validation file the service bytes were 39 for the header, 14 for the plan and 1,581 for block framing, out of 734,321. With small blocks and many channels the balance changes: section 15.

## 10. Exact restoration

Exactness rests on four points:

1. Predictions use int64 arithmetic with defined rounding.
2. A bound on actual values rules out overflow before a predictor is used; otherwise the block does without it.
3. The float quotient is a single correctly rounded operation, and the correction works on bit patterns modulo 2^64.
4. Special values are coded explicitly, and unknown NaN payloads force raw bits.

Tests compare bit patterns, not values, on random tables that include extreme integers, denormals, infinities, NaN payloads and negative zero. Every archive in every series was decoded and compared.

## 11. Implementations

The Python code is the reference. The Rust code decodes and encodes with a given template. Round trips in both directions were checked on 600 random tables with extreme values and 13 real sets, and regression tests repeat a smaller version. Byte-identical output is guaranteed only when the template comes from the same data; [Architecture](architecture.md#python-and-rust) lists the reasons for differences.

The difference between implementations can matter. On `elec321` at 4,096 rows the native encoder with a template wrote 27,549,360 bytes and the Python reference 26,427,511 including framing. The native encoder keeps the scales of the template. Without a template it chose types freely and wrote 26,423,461 bytes ([data](results/audits/type-pinning-log.json)). Applying a template to data whose best representation has changed cost 4.1% here.

## 12. Methodology

See [Methodology](methodology.md). Three corrections made during the work deserve mention because they changed conclusions:

- Predictors were first trained on the measured rows. Those early figures, changes of -13% to -42%, are not used.
- For small packets, plain Zstd was the wrong baseline. Against Zstd with a trained dictionary the change was -1% to -17%.
- Alternatives now receive the same integer normalisation, which removes a large part of the apparent advantage over Pcodec on raw doubles.

## 13. Data sets

N1 has ten public sets chosen by a written rule, N2 eight fixed in advance plus one previewed. Earlier series used seven meter inputs, eleven data-centre and GPU inputs, and four GPU traces. [Data sets](datasets.md) lists sources and terms. The collection is weighted towards energy, environment, body sensors and servers. It contains no vehicle, aerospace or medical-device data.

## 14. Comparison with alternatives

**Hypothesis.** TCZ2 is smaller than the best exact per-column alternative on most sets.

**Method.** Section 12; protocol, thresholds and versions of N2 frozen in advance. 1,221 runs.

**Result.** At 4,096 rows TCZ2 was smaller on 7 of 8 new sets, median gain +3.56%, range -8.60% to +18.39%. At 256 rows also 7 of 8, median +5.62%, range -17.56% to +14.50%. By total bytes it was 1.92% and 1.85% larger, because the two largest sets hold most of the bytes.

On N1 the median was +11.68% at 4,096 rows (7 of 9) and -0.23% at 256 (4 of 9).

**Interpretation.** The count of wins is stable at 4,096 rows across both series, while the size of the median is not. The result supports "often somewhat smaller", not a fixed percentage. Code: `experiments/n1`, `experiments/n2`. Data: [N1](results/n1/table.md), [N2](results/n2/main/report.md).

![Gain by data set](images/gain-by-set.svg)

Comparisons with time-series databases and nvCOMP are in [Benchmarks](benchmarks.md#time-series-databases) with their caveats.

## 15. Block size

**Hypothesis.** Learned plans help most on small blocks, because the plan is shared and does not have to be learned again.

**Result.** Not confirmed. In the four GPU traces TCZ2 won 12 of 12 comparisons at 4,096 rows and lost 12 of 12 at 256. In N2, at 64 rows, it lost on 3 of 8 sets.

**Explanation.** Each record has its own flags, length and coder state. Pooling residual streams of similar channels removes part of the loss (section 21), which supports this explanation. Zstd with a dictionary amortises its model across blocks, and that is the alternative that wins there most often.

The dependence is not monotonic. `kelmarsh` and `bitbrains` lose their gain as blocks grow, because large blocks let the alternatives learn enough on their own.

![Gain against block size](images/block-size.svg)

## 16. Training and overhead

Search took 0.3 to 16 seconds per N2 set and grows with the number of channels. It runs once per template. A plan learned on the first 2,048 rows was compared with one learned in the middle of the test data on seven inputs: the old plan was 4.6% better to 2.6% worse. Drift was not a visible problem in these recordings, but they cover months, not years.

The plan occupies tens to hundreds of bytes, for example 14 on UCI 235 and 365 on the 31-channel data-centre set.

## 17. Performance

Native medians at Zstd-19 were 7.1 to 9.1 MB/s for encoding and 359 to 562 MB/s for decoding, one thread. The widest sets are slower: `elec321` encodes at 2.2 to 3.4 MB/s. [Tables](benchmarks.md#native-speed).

Profiling the encoder on `elec321` at 256 rows showed two large costs: choosing the scale of float columns and trying every coder. Two experiments addressed them (`experiments/speed`):

| Change | Encoding time | Size | Decision |
|---|---|---|---|
| Stop the scale search when a cheaper scale is impossible | 14.38 to 11.82 s | Identical bytes | Correct, not merged into the stable encoder yet |
| Restrict the coders tried | -25% | Keeps 99.52% of the gain | Not merged; still 1.87 times the time of direct Pcodec |
| Skip candidates by a lower bound on their score | No measurable benefit on `elec321`, about 4% on `kelmarsh` | Identical bytes | Rejected by the rule set in advance |

![Native speed](images/native-speed.svg)

## 18. Ablations

**Hypothesis.** Cross-channel prediction is a main source of the gain, and nonlinear formulas contribute.

**Method.** N1 inputs, codec `471761aa4568`; no predictors, linear only, full search; Zstd 3 and 19; two block sizes; 432 runs without errors. Code: `experiments/ablation`.

**Result at 4,096 rows.** Linear predictors: median change -1.59%, up to -11.84%, at least 0.5% on 6 of 10 sets. Nonlinear in addition: 0% in the median and at most -0.07% over both block sizes, for 2.8 times the training time.

**Conclusion.** The first half holds for some data only; the second half is refuted on N1. An earlier statement that links between channels save about 9% came from the meter validation and does not generalise. Most of the gain over Pcodec on raw doubles comes from integer normalisation and coder choice.

![Ablation](images/ablation.svg)

## 19. Experiments without the expected improvement

| Hypothesis | Result | Decision |
|---|---|---|
| Joint choice of raw bits by minimum cut beats a greedy choice | Same bytes in 144 of 144 configurations | Greedy kept |
| Trying fewer coders based on earlier blocks saves time at no cost | Files grew by 1.1% to 1.3% in the median, up to 10.8% | Off by default |
| State shared between blocks saves space | At most 0.80% on real sets (0.84% on the random walk) in a diagnostic upper bound at 256 rows | Independent blocks kept |
| Raw-bits fallback should be the default | ETTh1 -3.7% to -4.8%, PSM -2.6% to -3.2%, others unchanged, never larger; encoding +1.8% in the median, +27% worst | Optional mode |
| Fixed channel pools help everywhere | Files grew by up to 58% on some inputs | Pool chosen per block |
| Wider Rice parameters help noisy blocks | 0 bytes saved | Dropped |
| A probe on the first block can choose raw bits per column | Worse by 5.9 million bytes than a template that stores those 210 columns as raw bits, on `elec321` | Rejected |
| Shorter framing explains the loss to Pcodec on `elec321` | 15 bytes per Pcodec stream are removable; not enough to matter at larger blocks | Recorded |
| One parameter set per block could replace correction streams | Upper bound 2,256 bytes without exceptions, 707,113 with one exception per block, on `kelmarsh` | Direction closed |
| Cross-channel prediction suits column queries | Archive -10.5%, bytes read for one channel +65% in total (GPU-Z) | Not recommended for selective reads |

Data: [ablation runs](results/ablation), [audits](results/audits), [column queries](results/column-queries/summary.md).

For `elec321` at 256 rows, two diagnostic layouts in the existing format show what the default selection misses. Storing every float column as raw bits gives 43,570,281 bytes, and a mix chosen after seeing the data 42,964,882, against 51,306,381 for the default. The information is post hoc on one data set and did not change the default.

## 20. Errors found and fixed

| Error | Effect | Fix and evidence |
|---|---|---|
| int64 overflow for values above 2^62 | 7 of 150 random tables decoded wrong | Bounds before arithmetic; 600 random tables clean afterwards |
| Negative value rounded to zero lost its sign | One value of UCI 501 decoded as the wrong zero; 18 failed runs in N1, including alternatives that used the same normalisation | Snapshot `471761aa4568`; `tests/test_round_zero.py`. Older archives need checking against the originals |
| Constant block stored with a payload | Waste, up to 34% of a file at 256 rows | Snapshot `80c4dbc457fe` |
| Shift of 62 overflowed the doubled divisor | Possible wrong prediction in extreme plans | Shift limited to 61 |
| Python decoder accepted a Pcodec stream of the wrong type | Malformed files decoded to wrong numbers | Snapshot `866dea9e4a34`; 16 of 16 malformed cases rejected |
| Test harness applied predictors by position after column types changed | On `kelmarsh` 58 of 82 predictors were applied to channels of another role; sizes valid but worse | Documented. TS1 (section 21) removes the cause |
| Memory measured with inherited RSS after `fork` | Native memory figures on Linux in one harness are not usable | Marked invalid, not quoted |

Pcodec 1.1.0 is not deterministic between processes in rare cases. When two integer multipliers score equally, hash-map order decides. A synthetic input gave 830 or 929 bytes for the same data on Linux x86-64. `experiments/pcodec_nondeterminism` has a minimal reproduction. In N2 it changed one configuration by 99 bytes of 34 million, and the automatic report is therefore still marked preliminary.

## 21. Alternative formats and directions

These are separate experiments. TCZ2 decoders do not read their containers.

**TCZP: pooled residuals.** *Hypothesis:* joining streams of similar channels within a block removes per-stream cost. *Method:* N2 with thresholds fixed in advance. *Result:* smaller than TCZ2 on 8 of 8 sets at every block size, median +5.65% at 64 rows, +2.12% at 256, +0.62% at 1,024 and +0.47% at 4,096. Encoding took 1.28 times as long, decoding 0.93. It missed criterion 4b: on `elec321` at 256 rows it was 13.82% larger than Pcodec, limit 10%. *Decision:* remains experimental. A follow-up container, TZP2, adds a header checksum, a file identifier and block checksums bound to position, for 9 bytes per file and 4 per block. The reason: without checksums, 752 of 1,000 random changes of one to three bytes in TCZP decoded silently to wrong data. None of 3,106 random damage cases passed with block checksums on. Deliberately changed bytes with recomputed checksums can pass.

**TS1: one rule for applying templates.** Python and Rust wrote identical bytes in 96 of 96 configurations, and predictors no longer attach to channels of another role. Against the stable native encoder the median change on N1 was 0%, but `uci791` at 64 rows grew by 5.7%. A second variant, TS1.2, repaired that case, made `opsd` 1.7% larger at 4,096 rows, and took 1.36 times as long. Neither was adopted, because the rule had been adjusted after seeing N1.

**Rational grids.** `elec321` suggested scales of the form `p/q` outside the built-in divisors. With a known scale, synthetic files shrank by 1.4% to 49%. With automatic search they were smaller in 25 of 68 cases and larger in 3. The evidence is synthetic only. [Data](results/rational-grid).

**LV01: dictionaries of column levels.** *Hypothesis:* columns with few distinct values follow a calibration formula that is cheaper to store than the values. *Result:* the formula was refuted as a source of gain; it cost 1.3 million bytes on `elec321`. A plain column-wide dictionary with independent block indices was effective there: 21,941,802 bytes without the formula, against 27,230,165 for Parquet with column dictionaries and 51,306,381 for TCZ2 at 256 rows. The variant without the formula was selected after seeing results; the frozen rule gave 23,241,483. On `kelmarsh` the frozen rule gained only 3.7% over normalised Pcodec, and larger gains needed dictionaries of megabytes. *Decision:* not adopted; the most promising direction for data with few levels.

**Relation to known methods.** Decimal scaling with exceptions resembles ALP and the pseudo-decimal encoding of BtrBlocks. Per-block coder choice is the idea of BtrBlocks and OpenZL. Value grids correspond to Pcodec's integer multiplier mode. Prediction across channels is used by CCSDS 123, MPEG-4 ALS and FLAC stereo coding, and for tables by Virtual, C3 and Corra. No claim of novelty is made for these components, and no complete literature review was carried out.

## 22. Limits of applicability

TCZ2 suits archives of related channels at a fixed resolution, blocks of about a thousand rows or more, one-time writing and full reads. It is unsuited to very small blocks on wide tables, full-precision derived floats, unrelated channels, selective column queries and high write rates. [Limitations](limitations.md) gives numbers.

## 23. Conclusions

1. Exact cross-channel prediction saves space on some real telemetry after good per-column coding. On a broad selection its own contribution is small, 1.6% in the median, and it is concentrated in certain data sets.
2. With all costs counted, TCZ2 was smaller than the best of six alternatives on 14 of 17 comparable sets at 4,096 rows, and on 11 of 17 at 256.
3. It is not smaller in total: over all N2 bytes it was about 2% larger at both main block sizes.
4. Losses have two known sources: per-stream cost at small blocks and corrections of full-precision floats. How much each explains in every case has been measured only for `elec321` and `kelmarsh`.
5. Linear predictors are sufficient on N1. Nonlinear ones pay off on some electricity meters.
6. Bit-exact decoding held in all 528 TCZ runs of N2. Three earlier defects show that such a claim needs tests on extreme values, and an independent comparison with the input.

## 24. Open questions

- Does the 4,096-row result hold on a new series, chosen after all current design decisions?
- Can a rule choose between scale, raw bits and column dictionary without knowledge of the test data?
- How much of the loss on small blocks remains if TCZP and direct float coding are combined?
- Can the native encoder choose types again under a template without losing reproducibility?
- How do ALP, FastLanes, Chimp and C3 compare under the same rules?
- How do plans age over years and across devices of one type?
- What would an index and streaming cost in size?
