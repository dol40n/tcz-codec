# Plan search mode x Zstd level

Codec `9f936d241c13`, harness `107cb6babc12`, run `6823e1285020`. Machine: x86_64, Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43; 6 parallel processes, 3 repeats per configuration. Inputs, train/test split and duplicate removal as in N1 (`reduced`).
Real sets: 10, complete in every configuration: 10; controls `*` are not in the medians. Failed runs: 0.

Modes: **no predictor**: empty plan, only normalisation, grid and backend choice; **linear**: LINEAR predictors only; **full search**: as in N1. Backends Zstd/Rice/Pcodec, chosen per channel and block as in N1; only the Zstd level changes. Size is the whole TCZ2 file (time column included), without the N1 outer framing. Every file was decoded and compared bit for bit.

## Size, block 4096

Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.

| Set | Full, Z19, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 |
|---|---:|---:|---:|---:|---:|---:|
| ett | 178 182 | +2.45% | +0.00% | +2.45% | +0.00% | +2.45% |
| uci374 | 498 145 | +3.57% | +0.00% | +3.57% | +0.00% | +3.57% |
| opsd | 127 230 | +4.67% | −0.02% | +4.69% | +0.00% | +4.69% |
| uci551 | 529 014 | +3.97% | +2.77% | +1.20% | +0.00% | +1.20% |
| uci447 | 222 412 | +3.63% | +3.55% | +0.25% | +0.00% | +0.25% |
| uci791 | 248 811 | +17.08% | +8.72% | +7.45% | +0.00% | +7.45% |
| smd | 862 387 | +13.59% | +13.70% | +0.34% | +0.01% | +0.33% |
| psm | 5 251 968 | +0.05% | −0.00% | +0.05% | +0.00% | +0.05% |
| uci360 | 80 047 | +11.00% | +10.93% | +0.09% | +0.00% | +0.09% |
| uci501 | 230 622 | +10.40% | +1.05% | +9.36% | +0.00% | +9.36% |
| white* | 5 620 608 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 245 412 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Median and range over the real sets:

| Configuration | Median against full, Z19 | Range |
|---|---:|---|
| no predictor, Z3 | +4.32% | +0.05% … +17.08% |
| no predictor, Z19 | +1.91% | −0.02% … +13.70% |
| linear, Z3 | +1.82% | +0.05% … +9.36% |
| linear, Z19 | +0.00% | +0.00% … +0.01% |
| full search, Z3 | +1.82% | +0.05% … +9.36% |

Contribution of each step at equal Zstd level (minus: the step shrinks the file):

| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |
|---|---:|---:|---|---:|
| linear links against no predictor | 3 | −1.81% | −11.67% … +0.02% | 6 of 10 |
| linear links against no predictor | 19 | −1.87% | −12.04% … +0.02% | 6 of 10 |
| nonlinear search against linear | 3 | +0.00% | −0.01% … +0.00% | 0 of 10 |
| nonlinear search against linear | 19 | +0.00% | −0.01% … +0.00% | 0 of 10 |
| Zstd-3 against Zstd-19, no predictor | — | +1.81% | −0.10% … +9.26% | — |
| Zstd-3 against Zstd-19, linear | — | +1.82% | +0.05% … +9.36% | — |
| Zstd-3 against Zstd-19, full search | — | +1.82% | +0.05% … +9.36% | — |

## Time and memory, block 4096

Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process (interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so the memory of the encoder itself is not isolated by this measurement.

| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |
|---|---:|---:|---:|---:|---:|
| no predictor, Z3 | 0.09 | 0.68 | 0.054 | 1.76 | 132 |
| no predictor, Z19 | 0.10 | 1.12 | 0.078 | 2.30 | 132 |
| linear, Z3 | 0.30 | 0.73 | 0.062 | 2.64 | 132 |
| linear, Z19 | 0.31 | 1.13 | 0.090 | 3.37 | 132 |
| full search, Z3 | 0.87 | 0.73 | 0.062 | 3.82 | 132 |
| full search, Z19 | 0.87 | 1.14 | 0.084 | 4.20 | 132 |

## Size, block 256

Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.

| Set | Full, Z19, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 |
|---|---:|---:|---:|---:|---:|---:|
| ett | 320 496 | +0.31% | +0.00% | +0.31% | +0.00% | +0.31% |
| uci374 | 743 291 | +4.49% | +0.00% | +4.49% | +0.00% | +4.49% |
| opsd | 242 339 | +2.95% | +0.38% | +2.51% | +0.00% | +2.51% |
| uci551 | 574 860 | +3.00% | +2.96% | +0.05% | +0.02% | +0.04% |
| uci447 | 253 090 | +5.31% | +5.39% | −0.08% | +0.00% | −0.08% |
| uci791 | 380 253 | +18.59% | +9.36% | +8.58% | +0.00% | +8.58% |
| smd | 1 031 882 | +12.11% | +10.98% | +1.32% | +0.12% | +1.19% |
| psm | 5 649 240 | +0.03% | −0.00% | +0.03% | +0.00% | +0.03% |
| uci360 | 86 249 | +10.22% | +10.01% | +0.23% | +0.00% | +0.23% |
| uci501 | 269 579 | +2.42% | +0.91% | +1.51% | +0.00% | +1.51% |
| white* | 5 716 145 | −0.00% | +0.00% | −0.00% | +0.00% | −0.00% |
| walk* | 334 804 | −0.10% | +0.00% | −0.10% | +0.00% | −0.10% |

Median and range over the real sets:

| Configuration | Median against full, Z19 | Range |
|---|---:|---|
| no predictor, Z3 | +3.75% | +0.03% … +18.59% |
| no predictor, Z19 | +1.93% | −0.00% … +10.98% |
| linear, Z3 | +0.82% | −0.08% … +8.58% |
| linear, Z19 | +0.00% | +0.00% … +0.12% |
| full search, Z3 | +0.75% | −0.08% … +8.58% |

Contribution of each step at equal Zstd level (minus: the step shrinks the file):

| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |
|---|---:|---:|---|---:|
| linear links against no predictor | 3 | −1.87% | −9.62% … +0.00% | 6 of 10 |
| linear links against no predictor | 19 | −1.88% | −9.79% … +0.00% | 6 of 10 |
| nonlinear search against linear | 3 | +0.00% | −0.13% … +0.00% | 0 of 10 |
| nonlinear search against linear | 19 | +0.00% | −0.12% … +0.00% | 0 of 10 |
| Zstd-3 against Zstd-19, no predictor | — | +0.66% | −0.08% … +8.44% | — |
| Zstd-3 against Zstd-19, linear | — | +0.75% | −0.08% … +8.58% | — |
| Zstd-3 against Zstd-19, full search | — | +0.75% | −0.08% … +8.58% | — |

## Time and memory, block 256

Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process (interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so the memory of the encoder itself is not isolated by this measurement.

| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |
|---|---:|---:|---:|---:|---:|
| no predictor, Z3 | 0.09 | 0.80 | 0.278 | 2.26 | 132 |
| no predictor, Z19 | 0.10 | 0.86 | 0.314 | 2.40 | 132 |
| linear, Z3 | 0.31 | 1.03 | 0.289 | 3.48 | 132 |
| linear, Z19 | 0.31 | 1.05 | 0.313 | 3.53 | 132 |
| full search, Z3 | 0.87 | 1.00 | 0.289 | 4.90 | 132 |
| full search, Z19 | 0.88 | 1.01 | 0.318 | 5.05 | 132 |

## Plans under full search

| Set | Channels | Predictors in the plan | Plan bytes |
|---|---:|---|---:|
| ett | 7 | none (linear mode: 0) | 1 |
| uci374 | 27 | none (linear mode: 0) | 1 |
| opsd | 18 | linear 1 (linear mode: 1) | 27 |
| uci551 | 11 | linear 3, ratio 1 (linear mode: 4) | 76 |
| uci447 | 5 | linear 1 (linear mode: 1) | 22 |
| uci791 | 11 | linear 2 (linear mode: 2) | 37 |
| smd | 30 | hypot_ratio 2, linear 7 (linear mode: 7) | 164 |
| psm | 25 | linear 4 (linear mode: 4) | 78 |
| uci360 | 13 | linear 6 (linear mode: 6) | 121 |
| uci501 | 11 | linear 2 (linear mode: 2) | 31 |
| white* | 12 | none (linear mode: 0) | 1 |
| walk* | 12 | none (linear mode: 0) | 1 |

## Check against N1

The TCZ file size for full search, Zstd-19 equals `payload_bytes` of TCZ in N1 in 0 cases of 24: differences ett/256: 320496 against 318211, ett/4096: 178182 against 175396, opsd/256: 242339 against 362020, opsd/4096: 127230 against 134257, psm/256: 5649240 against 5645810, psm/4096: 5251968 against 5248655, smd/256: 1031882 against 1015661, smd/4096: 862387 against 845882, uci360/256: 86249 against 85694, uci360/4096: 80047 against 80079, uci374/256: 743291 against 714124, uci374/4096: 498145 against 489755, uci447/256: 253090 against 247930, uci447/4096: 222412 against 218998, uci501/256: 269579 against 263050, uci501/4096: 230622 against 225947, uci551/256: 574860 against 571091, uci551/4096: 529014 against 528434, uci791/256: 380253 against 379345, uci791/4096: 248811 against 246922, walk/256: 334804 against 334735, walk/4096: 245412 against 245385, white/256: 5716145 against 5715823, white/4096: 5620608 against 5620585. Sizes are compared, not contents: N1 stores the hash of the archive with its own framing. N1 ran on codec f8df72a5ff3a, before the negative-zero fix, which is why uci501 has no N1 reference.

## Reproduce

Environment and inputs are described in docs/reproducibility.md (`inputs` is the folder with the pinned `*.dat` files). Sizes are deterministic and must match to the byte; times depend on the machine and its load.

```bash
python -B -m experiments.ablation.run "$INPUTS" "$OUT" --workers 6 --baseline 9f936d241c13fb5542a756800c7c62c94479366a320ef6c497767f0ebc0c5370
python -B -m experiments.ablation.report "$OUT"
```
