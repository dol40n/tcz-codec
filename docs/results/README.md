# Recorded results

These files are the output of measurements made in December 2026. Tables in Markdown are generated from the JSON and CSV files by the scripts in [`experiments`](../../experiments/README.md). Paths of the measuring machines were shortened.

PC: Intel i7-12700KF, WSL2 Linux x86-64. Mac: Apple M3, macOS.

| Folder | Content | Codec snapshot | Machine |
|---|---|---|---|
| `early` | Prototype on UCI 235; validation on meters and data-centre sets; databases; nvCOMP | Before snapshots were introduced | Mac, PC |
| `gpu` | Four GPU server traces, one Frontier case, Virtual | `f8df72a5ff3a` | See files |
| `n1` | Ten sets, 858 runs: raw data, tables, failures | `f8df72a5ff3a` | PC |
| `ablation/search-modes` | Predictors and Zstd level | `471761aa4568` | PC |
| `ablation/constant-block` | Constant blocks | `80c4dbc457fe` | PC |
| `ablation/836a-*` | Raw-bits fallback off and on | `836a7cfd8b02` | PC |
| `ablation/9f93-*` | Greedy, minimum cut, adaptive coder trials | `9f936d241c13` | PC |
| `ablation/3a50-default` | TCZ2, base for the next row | `3a502e99411e` | PC |
| `ablation/a50f-pooled` | TCZP on the same inputs | `a50f2e533866` | PC |
| `ablation/fb32-*` | Default, Zstd gate, `lstsq` solver | `fb32cc50c311` | PC |
| `ablation/scoreboard-fb32.md` | `fb32` sizes against N1 alternatives | `fb32cc50c311` | PC |
| `gram-plans` | Plans of both solvers on two platforms | Candidate for `fb32cc50c311` | Mac, PC |
| `native` | Rust encoder: one thread, gate, four threads | `fb32cc50c311` | PC |
| `n2` | Nine sets, 1,221 and 132 runs, native cost, protocol | `fb32cc50c311` | PC |
| `tczp` | Cross-checks, damage tests, cost, GPU traces | `fb32cc50c311` line | PC |
| `templates` | TS1 and TS1.2 | `fb32cc50c311` line | PC |
| `rational-grid` | Synthetic data | `fb32cc50c311` line | PC |
| `column-queries` | GPU-Z and PSM | `fb32cc50c311` | See file |
| `pcodec-types` | Regression across versions | `866dea9e4a34` | PC |
| `audits` | Byte accounting on `elec321` and `kelmarsh` | `fb32cc50c311` | PC |
| `speed`, `levels` | Encoder profiles, LV01 | Experimental binaries | PC |

`fb32cc50c311` and the current `866dea9e4a34` write identical files.

## Notes on individual files

- `n2/main/report.md` is marked PRELIMINARY because two configurations differed by 99 bytes between repeats and Virtual failed on four inputs. `n2/post.md` treats both cases explicitly.
- `n2/native`: equality with the Python files is informational; the two encoders take value grids from different rows.
- `native`: the fields for resident memory were inherited through `fork` and are not valid.
- `levels/stats2.json`: the `query_bytes_*` fields are wrong; use `lvscan.json`.
- `early/nvcomp-compare.json`: the predictor plan was learned on the measured rows.
- `n1`: failures of `tcz`, `pco_grid` and `zstd_dict` on `uci501` come from the lost sign of zero, fixed in `471761aa4568`.
- Compared percentages in Markdown files state their sign convention in the heading or first paragraph.

## Statements without raw output here

The research report mentions a few checks whose raw output was not kept in machine-readable form: the 7 of 150 failing random tables before the overflow fix, the 600 clean tables after it, the estimates for exhaustive predictor selection and shared state between blocks, the sizes before the scaled float mapping, and the malformed Pcodec cases beyond the unit tests. Treat them as notes of the author. The unit tests cover the corresponding behaviour of the current code.
