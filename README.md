# TCZ

TCZ is a lossless codec for multichannel numeric telemetry: tables of integer and float64 columns recorded together, such as electricity meters, server metrics or industrial sensors. It finds arithmetic relations between columns, stores what they fail to predict, and restores every value bit for bit.

[Русская версия](README.ru.md)

## The problem

Channels of one device are rarely independent. Power follows from voltage, current and power factor; a total is close to the sum of its parts. Most codecs for numeric columns compress each column on its own and store such information more than once. Floating-point columns add a second problem: a sensor that reports two decimals produces float64 values whose bits look noisy.

TCZ asks how much can be saved by using both facts, with an exact decoder and every service byte counted. The answer depends on the data and on the block size, and this repository records the losses as well as the gains.

## How it works

1. Each float64 column is mapped to integers through an exact scale (`value = k / M`). Values that do not fit get a correction, and NaN, infinities and negative zero go to an exception channel. If no scale pays off, the raw bits are kept.
2. A search over the first 2,048 rows proposes predictors: products, ratios, square roots of sums of squares, and linear combinations of up to four channels. All predictions use integer arithmetic, so the decoder repeats them exactly.
3. Data is cut into blocks. For every channel and block the encoder tries the values with and without the predictor, several delta orders, and Zstandard, Pcodec and Rice coding. It keeps the shortest record.

An independent per-column codec performs only a version of step 3. TCZ adds the shared integer normalisation and the cross-channel predictors. In the ablation, linear predictors reduced files by 1.6% in the median and by up to 11.8%, and had an effect of at least 0.5% on 6 of 10 data sets. Much of the remaining difference comes from normalisation and per-block selection.

## Quick start

Python 3.10 or later is required. Rust 1.87 or later is needed only for the native tools.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m examples.roundtrip
```

```python
import numpy as np
from src import tcz

voltage = np.array([230.1, 230.2, 230.1, np.nan])
current = np.array([5.01, 5.02, 5.00, 5.03])
time = np.array([0, 60, 120, 180], dtype=np.int64)

blob = tcz.encode([time, voltage, current], block_rows=4096, checksum=True)
columns = tcz.decode(blob)      # same dtypes, same bits
```

Compare TCZ with Pcodec and Zstandard on your own numeric CSV file:

```bash
python -m src.tcz_bench --csv data.csv --block-rows 256 4096
```

This tool learns predictors on rows that it also measures and uses simple baselines, so treat it as a first look. [Methodology](docs/methodology.md) describes the stricter comparison.

### Native encoder and decoder

```bash
cargo build --release --locked --manifest-path rust/Cargo.toml
python -m examples.roundtrip --rust
```

```python
from src import tcz_rs

template = tcz_rs.learn_plan(columns)                    # Python: predictor search, once per device type
blob, info = tcz_rs.encode(columns, template)            # Rust encoder
columns = tcz_rs.decode(blob, threads=4)                 # Rust decoder
```

Both implementations read each other's files. The predictor search exists only in Python; the Rust encoder takes a learned template. If `info["plan_dropped"]` is above zero, the data no longer matches the template. The file is still exact, but the template should be learned again.

## Results

Series N2: eight public data sets not measured before the protocol was frozen. Predictors were learned on the first 2,048 rows and sizes measured on up to 65,536 later rows. Each cell compares TCZ2 with the smallest of six exact alternatives for that data set: Pcodec, Pcodec with TCZ's integer normalisation, Zstd-19, Zstd-19 with a trained dictionary, OpenZL, and Parquet with Zstd-19. A plus means that TCZ2 is smaller. Channels are counted after exact duplicates and constants were removed for every method.

| Data set | Channels | Best alternative, 4,096 rows | Size, B | TCZ2, B | 4,096 rows | 256 rows |
|---|---:|---|---:|---:|---:|---:|
| gpuz (GPU sensors) | 22 | Zstd | 241,292 | 196,930 | +18.4% | +1.8% |
| gas322 (gas sensors) | 17 | Zstd | 1,857,719 | 1,611,899 | +13.2% | +7.1% |
| opportunity (body sensors) | 219 | Pcodec, normalised | 7,980,939 | 7,026,037 | +12.0% | +9.0% |
| bitbrains (VM metrics) | 7 | Pcodec, normalised | 22,071 | 21,059 | +4.6% | +14.5% |
| elec321 (electricity load) | 334 | Pcodec, normalised | 27,113,647 | 26,427,511 | +2.5% | **-17.6%** |
| pamap2 (inertial sensors) | 40 | Pcodec, normalised | 5,342,935 | 5,239,326 | +1.9% | +4.1% |
| mhealth (body sensors) | 23 | Pcodec, normalised | 2,631,526 | 2,599,968 | +1.2% | +3.9% |
| kelmarsh (wind turbine) | 262 | OpenZL | 43,964,555 | 47,747,430 | **-8.6%** | +7.2% |
| Median of sets | | | | | +3.6% | +5.6% |
| By total bytes | | | | | -1.9% | -1.9% |

The median and the total disagree because the two largest sets are the ones TCZ2 loses. Neither number describes the result alone.

![Size of TCZ2 against the best alternative, by data set and block size](docs/images/gain-by-set.svg)

Conditions: codec snapshot `fb32cc50c311`, which writes the same bytes as the current code, on Linux x86-64 in December 2026. The native encoder reached 8.7 MB/s and the decoder 562 MB/s per thread (medians at 4,096 rows on an Intel i7-12700KF, Zstd-19). In the Python test harness Pcodec encoded at about 100 MB/s, so TCZ pays for size with encoding time. Details are in [Benchmarks](docs/benchmarks.md).

## When not to use it

- Small blocks on wide tables. At 64 rows TCZ2 lost to the best alternative on 3 of 8 sets, by up to 25%.
- Float columns with no short decimal or rational scale, such as computed averages at full precision. The corrections cost more than specialised float codecs (`kelmarsh`, `elec321`, `ETTh1`).
- Channels that are unrelated or already noise. On white noise TCZ2 is 2.3% larger than Pcodec.
- Fast ingestion. Encoding at level 19 runs at megabytes per second, not hundreds.
- Queries that read a few columns. Reading a predicted channel also requires its sources, and the format has no index.

See [Limitations](docs/limitations.md) for the full list, including correctness notes on files written by early versions.

## Status

TCZ is a research codec. The TCZ2 format is the same in all snapshots measured since series N1, and both implementations are tested against each other, but it has had no external review, fuzzing campaign or production use. Keep checksums on and verify archives against the originals before deleting them. Other containers under `experiments/` are not part of the format.

## Verify

```bash
cargo build --release --locked --manifest-path rust/Cargo.toml
python -m unittest discover -s tests -t . -p "test_*.py"
python -m experiments.source_id                          # hash of the codec sources
```

The experiment tests also need `requirements-bench.txt`. [Reproducibility](docs/reproducibility.md) explains how to repeat the measurements, starting with a size check that takes a minute.

## Documentation

- [Summary of findings](docs/summary.md): 5 to 10 minutes
- [Research report](docs/research.md): design, experiments, negative results
- [Architecture](docs/architecture.md) and [file format](docs/format.md)
- [Methodology](docs/methodology.md), [benchmarks](docs/benchmarks.md), [data sets](docs/datasets.md)
- [Limitations](docs/limitations.md) and [reproducibility](docs/reproducibility.md)
- [Experiments](experiments/README.md) and [raw results](docs/results/README.md)

## Licence

Copyright (C) 2026 Kenges Nurbek (dol40n)

TCZ is available under two licences:

- **[GNU Affero General Public License v3.0](LICENSE)** (`AGPL-3.0-only`). You may use, study, change and share the code, including commercially, if you follow its terms. In short, if you distribute a program that includes TCZ, or let users interact with a modified version over a network, you must offer them the corresponding source code under the AGPL.
- **A paid commercial licence** for products and services that cannot meet those terms. Open an issue with the title "Commercial licence" to start; do not post confidential details there.

The text of the AGPL decides, not this summary. Files that you compress with TCZ are not affected by its licence.

Collaboration on research, new data sets and integrations is welcome: see [Contributing](CONTRIBUTING.md). Data sets are not included and keep their own terms. Dependencies keep their own licences.
