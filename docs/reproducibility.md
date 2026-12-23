# Reproducibility

## Environment

Codec and basic tests:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

Experiments use pinned versions (Python 3.13 or 3.14):

```bash
pip install -r requirements-bench.txt
cargo build --release --locked --manifest-path rust/Cargo.toml
for c in tczp ts1 speed levels; do cargo build --release --locked --manifest-path experiments/$c/rust/Cargo.toml; done
```

`requirements-virtual.txt` is a separate environment for the Virtual library. N1 and N2 need its Python interpreter as `--vp`.

## Tests

```bash
python -m unittest tests.test_tcz tests.test_rust tests.test_round_zero tests.test_telemetry_bench
python -m unittest discover -s tests/experiments -t . -p "test_*.py"
```

Tests that need a Rust binary are skipped if it is not built.

## Check the sizes in about a minute

Download the files listed in `docs/results/n1/candidates.json` into a folder as `<ID>.dat`. The small ones are enough:

```bash
mkdir -p inputs
curl -L -o inputs/uci360.dat https://archive.ics.uci.edu/static/public/360/air+quality.zip
curl -L -o inputs/uci551.dat "https://archive.ics.uci.edu/static/public/551/gas+turbine+co+and+nox+emission+data+set.zip"
python -m experiments.ablation.check_sizes inputs --only uci360 uci551 white walk
```

The command verifies the SHA-256 of the inputs, encodes the test rows, decodes them, compares every bit and prints the size next to the recorded one. `--study n2` does the same for the inputs of N2.

Repeated on 23 December 2026 on macOS arm64 with Python 3.13 and the pinned packages: all twelve N1 inputs, and `gpuz`, `elder799` and `mhealth` from N2, at 256 and 4,096 rows. All 30 sizes equal the ones recorded on Linux x86-64 with snapshot `fb32cc50c311`.

## Rebuild tables and charts from raw data

No downloads are needed:

```bash
python -m experiments.n1.summarize docs/results/n1 out/n1
python -m experiments.ablation.report docs/results/ablation/search-modes
python -m experiments.n2.report docs/results/n2/main
python -m experiments.n2.post docs/results/n2/main docs/results/n2/train-classes
pip install matplotlib==3.11.2 && python -m scripts.plots
```

`ablation.report` and `n2.report` write into the folder they read.

## Full series

| Series | Command | Volume |
|---|---|---|
| N1 | `python -B -m experiments.n1.run INPUTS OUT --vp PYTHON_VIRTUAL` | 858 runs, about 450 MB of downloads |
| Ablation | `python -B -m experiments.ablation.run INPUTS OUT --workers 6` | 432 runs |
| N2 | `python -B -m experiments.n2.run INPUTS2 OUT --vp PYTHON_VIRTUAL --workers 8` | 1,221 runs, about 2.3 GB of downloads; 1.6 GB of memory per process |
| N2, native speed | `python -B -m experiments.n2.native INPUTS2 OUT --tcz BIN --tczp BIN` | Idle machine required |

These were not repeated in full for this repository. [Experiments](../experiments/README.md) lists the remaining studies.

## What to expect

- Sizes of TCZ2 are deterministic with the pinned versions, except for rare ties in Pcodec 1.1.0 ([limitations](limitations.md#determinism)). Another version of Pcodec or Zstandard may change bytes without affecting decoding.
- The `white` control differed by a few bytes between platforms in some earlier runs.
- Times depend on the machine.

## Source snapshots

`python -m experiments.source_id` prints the identifier of the codec sources, `866dea9e4a34…`. It covers the Python and Rust codec files and `requirements.txt`, so any edit there, including a comment, changes it. The harnesses record it in `lock.json`. For the same reason the codec files are kept exactly as measured: a docstring in `src/tcz_discover.py` still names an earlier location of the solver comparison, which is now `docs/results/gram-plans`.

Lock files in `docs/results` were written by the original measurement tree. Their codec identifiers are comparable, while their harness identifiers refer to scripts at other paths and in an earlier wording. The logic was kept; the hashes were not recomputed.
