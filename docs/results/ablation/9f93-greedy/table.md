# Plan search mode x Zstd level

Codec `9f936d241c13`, harness `107cb6babc12`, run `0b3a088b17a4`. Machine: x86_64, Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43; 6 parallel processes, 3 repeats per configuration. Inputs, train/test split and duplicate removal as in N1 (`reduced`).
Real sets: 10, complete in every configuration: 10; controls `*` are not in the medians. Failed runs: 0.

Modes: **no predictor**: empty plan, only normalisation, grid and backend choice; **linear**: LINEAR predictors only; **full search**: as in N1. Backends Zstd/Rice/Pcodec, chosen per channel and block as in N1; only the Zstd level changes. Size is the whole TCZ2 file (time column included), without the N1 outer framing. Every file was decoded and compared bit for bit.

## Size, block 4096

Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.

| Set | Full, Z19, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 |
|---|---:|---:|---:|---:|---:|---:|
| ett | 167 308 | +4.05% | +0.00% | +4.05% | +0.00% | +4.05% |
| uci374 | 489 755 | +3.41% | +0.00% | +3.41% | +0.00% | +3.41% |
| opsd | 127 225 | +4.64% | −0.02% | +4.66% | +0.00% | +4.66% |
| uci551 | 528 434 | +2.85% | +2.71% | +0.15% | +0.00% | +0.15% |
| uci447 | 218 998 | +3.77% | +3.57% | +0.33% | +0.00% | +0.33% |
| uci791 | 246 890 | +17.04% | +8.90% | +7.11% | +0.00% | +7.11% |
| smd | 845 882 | +14.57% | +13.44% | +1.10% | +0.01% | +1.09% |
| psm | 5 081 758 | +0.12% | +0.00% | +0.12% | +0.00% | +0.12% |
| uci360 | 80 047 | +11.00% | +10.93% | +0.09% | +0.00% | +0.09% |
| uci501 | 225 947 | +1.71% | +0.54% | +1.17% | +0.00% | +1.17% |
| white* | 5 493 590 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 245 385 | +0.01% | +0.00% | +0.01% | +0.00% | +0.01% |

Median and range over the real sets:

| Configuration | Median against full, Z19 | Range |
|---|---:|---|
| no predictor, Z3 | +3.91% | +0.12% … +17.04% |
| no predictor, Z19 | +1.62% | −0.02% … +13.44% |
| linear, Z3 | +1.13% | +0.09% … +7.11% |
| linear, Z19 | +0.00% | +0.00% … +0.01% |
| full search, Z3 | +1.13% | +0.09% … +7.11% |

Contribution of each step at equal Zstd level (minus: the step shrinks the file):

| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |
|---|---:|---:|---|---:|
| linear links against no predictor | 3 | −1.58% | −11.76% … +0.02% | 6 of 10 |
| linear links against no predictor | 19 | −1.59% | −11.84% … +0.02% | 6 of 10 |
| nonlinear search against linear | 3 | +0.00% | −0.01% … +0.00% | 0 of 10 |
| nonlinear search against linear | 19 | +0.00% | −0.01% … +0.00% | 0 of 10 |
| Zstd-3 against Zstd-19, no predictor | — | +1.08% | +0.07% … +7.48% | — |
| Zstd-3 against Zstd-19, linear | — | +1.13% | +0.09% … +7.11% | — |
| Zstd-3 against Zstd-19, full search | — | +1.13% | +0.09% … +7.11% | — |

## Time and memory, block 4096

Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process (interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so the memory of the encoder itself is not isolated by this measurement.

| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |
|---|---:|---:|---:|---:|---:|
| no predictor, Z3 | 0.09 | 1.13 | 0.054 | 3.14 | 132 |
| no predictor, Z19 | 0.10 | 1.60 | 0.081 | 4.23 | 132 |
| linear, Z3 | 0.30 | 1.41 | 0.057 | 4.73 | 132 |
| linear, Z19 | 0.30 | 1.89 | 0.084 | 5.91 | 132 |
| full search, Z3 | 0.89 | 1.38 | 0.058 | 6.02 | 132 |
| full search, Z19 | 0.86 | 1.84 | 0.078 | 8.02 | 132 |

## Size, block 256

Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.

| Set | Full, Z19, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 |
|---|---:|---:|---:|---:|---:|---:|
| ett | 303 034 | +0.32% | +0.00% | +0.32% | +0.00% | +0.32% |
| uci374 | 714 107 | +4.34% | +0.00% | +4.34% | +0.00% | +4.34% |
| opsd | 239 331 | +3.13% | +0.42% | +2.65% | +0.00% | +2.65% |
| uci551 | 571 091 | +2.98% | +2.95% | +0.05% | +0.02% | +0.03% |
| uci447 | 247 930 | +5.52% | +5.50% | +0.02% | +0.00% | +0.02% |
| uci791 | 375 690 | +16.61% | +9.15% | +7.25% | +0.00% | +7.25% |
| smd | 1 015 607 | +12.38% | +11.32% | +1.19% | +0.06% | +1.12% |
| psm | 5 499 118 | +0.04% | −0.00% | +0.04% | +0.00% | +0.04% |
| uci360 | 85 230 | +10.38% | +10.27% | +0.13% | +0.00% | +0.13% |
| uci501 | 263 050 | +1.83% | +0.94% | +0.89% | +0.00% | +0.89% |
| white* | 5 695 537 | −0.00% | +0.00% | −0.00% | +0.00% | −0.00% |
| walk* | 334 735 | −0.08% | +0.00% | −0.08% | +0.00% | −0.08% |

Median and range over the real sets:

| Configuration | Median against full, Z19 | Range |
|---|---:|---|
| no predictor, Z3 | +3.74% | +0.04% … +16.61% |
| no predictor, Z19 | +1.94% | −0.00% … +11.32% |
| linear, Z3 | +0.60% | +0.02% … +7.25% |
| linear, Z19 | +0.00% | +0.00% … +0.06% |
| full search, Z3 | +0.60% | +0.02% … +7.25% |

Contribution of each step at equal Zstd level (minus: the step shrinks the file):

| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |
|---|---:|---:|---|---:|
| linear links against no predictor | 3 | −1.88% | −9.95% … +0.00% | 6 of 10 |
| linear links against no predictor | 19 | −1.89% | −10.11% … +0.00% | 6 of 10 |
| nonlinear search against linear | 3 | +0.00% | −0.07% … +0.00% | 0 of 10 |
| nonlinear search against linear | 19 | +0.00% | −0.06% … +0.00% | 0 of 10 |
| Zstd-3 against Zstd-19, no predictor | — | +0.60% | +0.02% … +6.84% | — |
| Zstd-3 against Zstd-19, linear | — | +0.60% | +0.02% … +7.25% | — |
| Zstd-3 against Zstd-19, full search | — | +0.60% | +0.02% … +7.25% | — |

## Time and memory, block 256

Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process (interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so the memory of the encoder itself is not isolated by this measurement.

| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |
|---|---:|---:|---:|---:|---:|
| no predictor, Z3 | 0.09 | 2.26 | 0.286 | 6.49 | 132 |
| no predictor, Z19 | 0.09 | 2.57 | 0.310 | 7.39 | 132 |
| linear, Z3 | 0.29 | 2.91 | 0.270 | 8.80 | 132 |
| linear, Z19 | 0.30 | 3.26 | 0.305 | 9.77 | 132 |
| full search, Z3 | 0.83 | 2.97 | 0.288 | 10.91 | 132 |
| full search, Z19 | 0.89 | 3.26 | 0.299 | 12.49 | 132 |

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
| psm | 25 | linear 4 (linear mode: 4) | 1 |
| uci360 | 13 | linear 6 (linear mode: 6) | 121 |
| uci501 | 11 | linear 2 (linear mode: 2) | 31 |
| white* | 12 | none (linear mode: 0) | 1 |
| walk* | 12 | none (linear mode: 0) | 1 |

## Check against N1

The TCZ file size for full search, Zstd-19 equals `payload_bytes` of TCZ in N1 in 10 cases of 24: differences ett/256: 303034 against 318211, ett/4096: 167308 against 175396, opsd/256: 239331 against 362020, opsd/4096: 127225 against 134257, psm/256: 5499118 against 5645810, psm/4096: 5081758 against 5248655, smd/256: 1015607 against 1015661, uci360/256: 85230 against 85694, uci360/4096: 80047 against 80079, uci374/256: 714107 against 714124, uci791/256: 375690 against 379345, uci791/4096: 246890 against 246922, white/256: 5695537 against 5715823, white/4096: 5493590 against 5620585. Sizes are compared, not contents: N1 stores the hash of the archive with its own framing. N1 ran on codec f8df72a5ff3a, before the negative-zero fix, which is why uci501 has no N1 reference.

## Reproduce

Environment and inputs are described in docs/reproducibility.md (`inputs` is the folder with the pinned `*.dat` files). Sizes are deterministic and must match to the byte; times depend on the machine and its load.

```bash
python -B -m experiments.ablation.run "$INPUTS" "$OUT" --workers 6 --baseline 9f936d241c13fb5542a756800c7c62c94479366a320ef6c497767f0ebc0c5370
python -B -m experiments.ablation.report "$OUT"
```
