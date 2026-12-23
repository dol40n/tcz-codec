# Experiments

Run all commands from the repository root with `requirements-bench.txt` installed. `INPUTS` holds the downloaded files as `<ID>.dat` ([data sets](../docs/datasets.md)). The hypotheses, results and decisions are discussed in the [research report](../docs/research.md).

Nothing here is part of the TCZ2 format. Formats defined in this folder can change and are not read by TCZ2 decoders.

| Folder | Question | Entry point | Recorded data | Outcome |
|---|---|---|---|---|
| `n1` | Is TCZ2 smaller than the best alternative on ten public sets? | `python -m experiments.n1.run` | [`n1`](../docs/results/n1) | Mostly at 4,096 rows, not at 256 |
| `n2` | The same on eight sets fixed in advance, and is TCZP acceptable? | `python -m experiments.n2.run` | [`n2`](../docs/results/n2) | Median gain, larger in total bytes; TCZP misses one criterion |
| `ablation` | What do predictors and the Zstd level contribute? | `python -m experiments.ablation.run` | [`ablation`](../docs/results/ablation), [`native`](../docs/results/native) | Linear predictors help on 6 of 10 sets |
| `tczp` | Does pooling residual streams reduce small-block losses? | `python -m experiments.tczp.pool_check`, `python -m experiments.tczp.check` | [`tczp`](../docs/results/tczp) | Yes; experimental container |
| `ts1`, `ts12` | Can both encoders apply a template by one rule? | `python -m experiments.ts1.run`, `python -m experiments.ts12.run` | [`templates`](../docs/results/templates) | Identical bytes, one regression each; not adopted |
| `rational_grid` | Do scales `p/q` beyond the built-in divisors help? | `python -m experiments.rational_grid.bench26a`, `…bench26b` | [`rational-grid`](../docs/results/rational-grid) | On synthetic data only |
| `column_queries` | What do predictors cost for reads of a few columns? | `python -m experiments.column_queries.run` | [`column-queries`](../docs/results/column-queries) | More bytes read |
| `pcodec_types` | Does the strict Pcodec check reject bad files and accept old ones? | `python -m experiments.pcodec_types.regress` | [`pcodec-types`](../docs/results/pcodec-types) | Yes; part of the current codec |
| `audits` | Where do the bytes go on `elec321` and `kelmarsh`? | One module per question | [`audits`](../docs/results/audits) | Corrections and scale choice |
| `speed` | Can the encoder be faster without larger files? | `rust/` and `python -m experiments.speed.verify` | [`speed`](../docs/results/speed) | Scale search yes, by 18%; not merged |
| `levels` | Do columns with few levels follow a formula, or need a dictionary? | `rust/` and `python -m experiments.levels.lvscan` | [`levels`](../docs/results/levels) | Formula refuted, dictionary promising |
| `pcodec_nondeterminism` | Why did equal input give different sizes? | `cargo run --release`, `pmre.py` | [Research report](../docs/research.md), section 20 | Hash-map order decides ties in Pcodec 1.1.0 |

Shared modules: `data.py` (tables and exact comparison), `codecs.py` (alternatives), `gpu.py` and `virtual.py` (first GPU series), `frontier.py` (one case study), `candidates.py` (download check), `source_id.py` (source hashes).

Modules in `audits`, `speed` and `levels` were written for single measurements. They expect intermediate archives named in their docstrings and document the calculation rather than offer a general tool.

`n2/python_rust.py` and `n2/cost_breakdown.py` produced the comparison of the two encoders in [`n2/python-rust`](../docs/results/n2/python-rust).

`pcodec_nondeterminism/diag-int_mult.patch` adds diagnostic output to `pco` 1.1.0 and quotes a few lines of its source. `pco` is licensed under Apache-2.0 by its authors.
