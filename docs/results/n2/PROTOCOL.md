# N2 protocol

This protocol was frozen on 15 December 2026, before the first run of the main series. It is an English translation of the original; numbers, thresholds and rules are unchanged. `lock.json` holds the hash of the original text, the hashes of the codec and harness, the inputs, library versions, all parameters and the planned number of runs. A run could only be resumed with the same `lock.json`. The rule was that sources, parameters and this file do not change after the start.

## What is compared

| Variant | Source | Parameters |
|---|---|---|
| `tcz2` | TCZ2, source snapshot `fb32cc50c311` | Full plan search on 2,048 training rows, Gram solver, Zstd-19, no checksum |
| `tcz2_gate` | Same codec | As `tcz2`, with `allow=[1,3,2,9]` (the Zstd gate) |
| `tczp` | Experimental TCZP container (`experiments/tczp/pool.py`; the Rust port writes the same bytes) | On top of `tcz2`; channel classes estimated on the start of the test file, pooling chosen in every block |
| `pco` | Pcodec | One stream per column and block, default settings |
| `pco_grid` | Pcodec after the same exact integer normalisation as TCZ | TCZ plan without predictors |
| `zstd` | Zstd-19 | The same integer streams (grid, first difference, varint), one frame per block, no dictionary |
| `zstd_dict` | Zstd-19 with a 16 KiB dictionary trained on the training rows | The dictionary counts towards the size |
| `openzl` | OpenZL, generic `Compress` graph, latest format version | A block is a set of numeric inputs |
| `parquet` | Parquet with Zstd-19 | Row group equals block, no statistics |
| `virtual` | Virtual in its standard layout | Whole table only, reported apart |

Versions are pinned in `requirements-bench.txt` and `requirements-virtual.txt`. All methods see the same table, with exact duplicates and constants removed by rules learned on the training rows.

Blocks: 256 and 4,096 rows (main), 64 and 1,024 (additional). Every variant, set and block runs three times in separate processes, in an order shuffled with a fixed seed. Time is the median of three runs, memory the largest RSS.

Main series: 11 inputs (9 real, 2 controls), 9 variants, 4 blocks, 3 repeats = 1,188 runs, plus 33 runs of Virtual: 1,221 in total. The additional series `train_classes` has one variant, `tczp_train`, and 132 runs. It has its own lock file and is not merged with the main series.

## What is learned and what is chosen in TCZP

| Item | Learned on | Stored in |
|---|---|---|
| Table reduction rules (duplicates, constants) | Training rows only | Archive schema (part of the framing) |
| Predictor plan and value grids | Training rows only | TCZ2 header inside the file |
| Backend and delta order | Chosen in every block, as in TCZ2 | Channel flags byte |
| Channel classes for pools (`tczp`) | Start of the test file: whole blocks until at least 2,048 rows | Class table in the TCZP header |
| Channel classes (`tczp_train`) | Training rows only | Same class table |
| Pool or separate streams, pool backend | Chosen in every block; a pool is used only if smaller, lengths included | One byte per block, one tag per class of two or more, pool length |

The decoder needs nothing but the file. All of the above is counted in the size. TCZ2, TCZP and the competitors are compared with the same schema framing.

Class estimation and pool choice are part of the encoding time of `tczp`. For `tczp_train`, encoding the training rows is a separate stage and counts as training time. Reading TCZP in the Python reference rebuilds a TCZ2 file and is slow, so reading cost is judged on the native measurement only.

## Inputs

The first 2,048 rows after the chosen start are training, the next 65,536 (or what is left) are test. Nothing is sorted, filled or thinned. NaN is stored as canonical NaN and the sign of zero is kept. Time is int64: microseconds since the epoch, relative microseconds, or the row number. If the source time is not strictly increasing it is kept as an ordinary channel and rows are numbered. Class and activity labels are excluded.

| ID | Source and licence | Slice and channels |
|---|---|---|
| `gas322` | UCI 322, gas sensor array under dynamic mixtures; CC BY 4.0 | `ethylene_CO.txt` from the start. Time repeats because of rounding, so it is the channel `time_s`. 2 concentrations and 16 sensors |
| `elec321` | UCI 321, electricity load of 370 clients, 15 min; CC BY 4.0 | `LD2011_2014.txt` from 2013-01-01 00:15 (earlier many clients are not connected). Decimal comma. All 370 channels |
| `elder799` | UCI 799, home monitoring: gas, temperature, humidity; CC BY 4.0 | `database_gas.csv` from the start. 9 channels |
| `mhealth` | UCI 319, body-worn sensors, 50 Hz; CC BY 4.0 | `mHealth_subject1.log` from the start, 23 channels |
| `pamap2` | UCI 231, three IMUs at 100 Hz and heart rate; CC BY 4.0 | `Protocol/subject101.dat` from the start, 52 channels |
| `opportunity` | UCI 226, body and object sensors, 30 Hz; CC BY 4.0 | `dataset/S1-ADL1.dat`, whole file (51,116 rows, 49,068 test), 242 channels |
| `kelmarsh` | Kelmarsh wind farm SCADA, Zenodo 16807551, 10 min; CC BY 4.0 | Turbine 1, year 2022, whole file: 52,560 rows, 50,512 test, 302 channels |
| `gpuz` | Zenodo 23474994, GPU-Z logs; CC BY 4.0 | `raw_logs/4080/4080slog.txt` from the start, 27 numeric channels; "-" becomes NaN |
| `bitbrains` | GWA-T-12 Bitbrains fastStorage, VM metrics, 5 min; archive terms ask for attribution | `fastStorage/2013-8/1.csv`, whole file: 8,634 rows, 6,586 test, 10 channels. Taken from an Internet Archive copy because the original site was not reachable |

The controls are the same as in N1 (`white`, `walk`).

Excluded before any measurement:

- Used before: UCI 235, 374, 360, 447, 501, 551, 791, 851; ETTh1; OPSD; SMD; PSM; AMPds2; Zenodo 17107426; Córdoba data centre; Frontier (figshare 24391240); AAU (Zenodo 22797095, 19398358); HEATWISE (23237930); Marconi (10050368); cloud hosts (10069402); GPU traces (figshare 31654879).
- Non-commercial licences: MIT Supercloud, Exathlon.
- Not available or restricted: LLM-PowerTrace, Alibaba v2018, ML.ENERGY, Frontier job telemetry.
- Weak or unclear: SKAB, Intel Berkeley Lab, comma2k19, WISDM.
- NASA IMS bearings: reserve, not part of N2.

Every input is checked against the SHA-256 in `candidates.json`.

## Samples

- Main sample: the eight sets never measured before the freeze. All acceptance criteria use it.
- Additional sample: all nine real sets. `elder799` was measured once before the freeze (see Deviations), so it is outside the main sample but is still reported.
- Synthetic controls: a separate table, in no median.

## Metrics

Per set and block: total bytes with headers, plan, class tables, dictionaries and framing; bits per value; CPU and wall time of training, encoding and decoding; largest RSS; bit-for-bit equality including time, NaN masks and negative zero.

Gain is `100 * (1 - bytes A / bytes B)`; plus means A is smaller. For each sample and block the report gives the median over sets, the gain by total bytes, wins and losses, the worst case with its set, and the competitors excluded for incomplete results.

## Completeness and errors

The report checks `raw.jsonl` against `lock.json`: every planned configuration present with exactly three distinct repeats, nothing outside the plan, and equal size and SHA-256 between repeats for deterministic codecs. Virtual samples at random, so its size may vary. While any check fails the report is marked PRELIMINARY and lists the violations. A configuration takes part in a comparison only if it is complete. Nothing is dropped silently.

## Acceptance criteria for TCZP

All on the main sample, with thresholds set before the first N2 measurement.

1. No exactness errors in any variant or series.
2. Median gain over the best exact competitor at 256 rows above zero.
3. At 4,096 rows, median gain over the best competitor above zero, and median against TCZ2 not below -0.25%.
4. No material regressions: (a) on no set and block is TCZP larger than TCZ2 by more than 1.0%; (b) on no set at 256 or 4,096 rows is TCZP larger than the best exact competitor by more than 10%.
5. Acceptable native cost relative to TCZ2 over the main sample and all blocks: encoding CPU median at most 1.5x, worst at most 3.0x; decoding CPU median at most 1.25x, worst at most 1.5x; peak memory worst at most 1.5x.
6. Blocks stay independently readable.

The thresholds were calibrated on N1 data only. There TCZP was at most 0.01% larger than TCZ2, and its worst case against the best competitor was -10.4% (ett, 4,096 rows). A small advantage is not a reason to replace TCZ2: TCZP stays a separate experimental format.

## Speed measurement

Python series run 8 processes at a time. Their times show relative cost of the reference code, not product speed. The native measurement (`experiments/n2/native.py`) runs on an idle machine: one thread, Zstd-19, the two encoders interleaved, five encodings and five decodings. It takes an exclusive lock and refuses to start next to other benchmark or build processes. Measurements at a load average above 1.5 are flagged, and criterion 5 is then not evaluated.

## Rules

- No parameter is tuned on N2 results. If tuning becomes necessary, N2 becomes exploratory data and the final check needs a new series.
- The series is incomplete if any set fails. Replacing a losing set is not allowed.

## Deviations

- On 15 December 2026, before the freeze, the harness was tried once on `elder799` at block 256 with `zstd`, `zstd_dict`, `pco_grid`, `tcz2` and `tczp`, and the sizes were visible. No parameter, rule or data set was changed afterwards, and those numbers are not in the results.
- The measured outcome also deviated from the plan in one respect: Pcodec was not deterministic between processes for `elec321` at 1,024 rows (see [research report](../../research.md), section 20). The automatic report therefore stays PRELIMINARY; `post.md` compares using the largest size seen.
