# Plan search mode x Zstd level

Codec `fb32cc50c311`, harness `5a2c7e068865`, run `15452224aa8d`. Machine: x86_64, Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43; 6 parallel processes, 3 repeats per configuration. Inputs, train/test split and duplicate removal as in N1 (`reduced`).
Real sets: 10, complete in every configuration: 10; controls `*` are not in the medians. Failed runs: 0.

Modes: **no predictor**: empty plan, only normalisation, grid and backend choice; **linear**: LINEAR predictors only; **full search**: as in N1. Backends Zstd/Rice/Pcodec, chosen per channel and block as in N1; only the Zstd level changes. Size is the whole TCZ2 file (time column included), without the N1 outer framing. Every file was decoded and compared bit for bit.

## Size, block 4096

Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.

| Set | Full, Z19, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 |
|---|---:|---:|---:|---:|---:|---:|
| ett | 175 396 | +3.06% | +0.00% | +3.06% | +0.00% | +3.06% |
| uci374 | 490 186 | +3.32% | +0.00% | +3.32% | +0.00% | +3.32% |
| opsd | 127 428 | +4.47% | −0.02% | +4.49% | +0.00% | +4.49% |
| uci551 | 528 434 | +2.85% | +2.71% | +0.15% | +0.00% | +0.15% |
| uci447 | 219 050 | +3.75% | +3.61% | +0.31% | +0.00% | +0.31% |
| uci791 | 247 973 | +16.53% | +8.85% | +6.64% | +0.00% | +6.64% |
| smd | 850 763 | +13.91% | +13.42% | +0.52% | +0.01% | +0.51% |
| psm | 5 248 468 | +0.09% | +0.00% | +0.09% | +0.00% | +0.09% |
| uci360 | 80 049 | +11.00% | +10.93% | +0.09% | +0.00% | +0.09% |
| uci501 | 226 051 | +1.66% | +0.54% | +1.12% | +0.00% | +1.12% |
| white* | 5 620 585 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 245 385 | +0.01% | +0.00% | +0.01% | +0.00% | +0.01% |

Median and range over the real sets:

| Configuration | Median against full, Z19 | Range |
|---|---:|---|
| no predictor, Z3 | +3.53% | +0.09% … +16.53% |
| no predictor, Z19 | +1.62% | −0.02% … +13.42% |
| linear, Z3 | +0.82% | +0.09% … +6.64% |
| linear, Z19 | +0.00% | +0.00% … +0.01% |
| full search, Z3 | +0.82% | +0.09% … +6.64% |

Contribution of each step at equal Zstd level (minus: the step shrinks the file):

| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |
|---|---:|---:|---|---:|
| linear links against no predictor | 3 | −1.58% | −11.76% … +0.02% | 6 of 10 |
| linear links against no predictor | 19 | −1.59% | −11.82% … +0.02% | 6 of 10 |
| nonlinear search against linear | 3 | +0.00% | −0.01% … +0.00% | 0 of 10 |
| nonlinear search against linear | 19 | +0.00% | −0.01% … +0.00% | 0 of 10 |
| Zstd-3 against Zstd-19, no predictor | — | +0.78% | +0.06% … +7.06% | — |
| Zstd-3 against Zstd-19, linear | — | +0.81% | +0.09% … +6.64% | — |
| Zstd-3 against Zstd-19, full search | — | +0.82% | +0.09% … +6.64% | — |

## Time and memory, block 4096

Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process (interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so the memory of the encoder itself is not isolated by this measurement.

| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |
|---|---:|---:|---:|---:|---:|
| no predictor, Z3 | 0.17 | 1.63 | 0.113 | 4.81 | 132 |
| no predictor, Z19 | 0.15 | 1.88 | 0.143 | 5.46 | 132 |
| linear, Z3 | 0.35 | 1.87 | 0.104 | 6.01 | 132 |
| linear, Z19 | 0.34 | 2.00 | 0.143 | 7.19 | 132 |
| full search, Z3 | 1.24 | 1.90 | 0.096 | 8.25 | 132 |
| full search, Z19 | 1.25 | 2.03 | 0.153 | 9.30 | 132 |

## Size, block 256

Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.

| Set | Full, Z19, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 |
|---|---:|---:|---:|---:|---:|---:|
| ett | 318 212 | +0.39% | +0.00% | +0.39% | +0.00% | +0.39% |
| uci374 | 715 297 | +4.17% | +0.00% | +4.17% | +0.00% | +4.17% |
| opsd | 240 622 | +2.58% | +0.06% | +2.49% | +0.00% | +2.49% |
| uci551 | 571 129 | +2.97% | +2.95% | +0.04% | +0.02% | +0.03% |
| uci447 | 247 933 | +5.52% | +5.50% | +0.02% | +0.00% | +0.02% |
| uci791 | 378 251 | +16.46% | +9.17% | +6.53% | +0.00% | +6.53% |
| smd | 1 017 292 | +12.19% | +11.26% | +1.03% | +0.06% | +0.95% |
| psm | 5 645 666 | +0.04% | +0.00% | +0.04% | +0.00% | +0.04% |
| uci360 | 85 230 | +10.38% | +10.27% | +0.13% | +0.00% | +0.13% |
| uci501 | 263 323 | +1.72% | +0.94% | +0.78% | +0.00% | +0.78% |
| white* | 5 715 823 | −0.00% | +0.00% | −0.00% | +0.00% | −0.00% |
| walk* | 334 735 | −0.08% | +0.00% | −0.08% | +0.00% | −0.08% |

Median and range over the real sets:

| Configuration | Median against full, Z19 | Range |
|---|---:|---|
| no predictor, Z3 | +3.57% | +0.04% … +16.46% |
| no predictor, Z19 | +1.94% | +0.00% … +11.26% |
| linear, Z3 | +0.59% | +0.02% … +6.53% |
| linear, Z19 | +0.00% | +0.00% … +0.06% |
| full search, Z3 | +0.59% | +0.02% … +6.53% |

Contribution of each step at equal Zstd level (minus: the step shrinks the file):

| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |
|---|---:|---:|---|---:|
| linear links against no predictor | 3 | −1.88% | −9.95% … +0.00% | 6 of 10 |
| linear links against no predictor | 19 | −1.89% | −10.07% … +0.00% | 6 of 10 |
| nonlinear search against linear | 3 | +0.00% | −0.07% … +0.00% | 0 of 10 |
| nonlinear search against linear | 19 | +0.00% | −0.06% … +0.00% | 0 of 10 |
| Zstd-3 against Zstd-19, no predictor | — | +0.58% | +0.01% … +6.68% | — |
| Zstd-3 against Zstd-19, linear | — | +0.59% | +0.02% … +6.53% | — |
| Zstd-3 against Zstd-19, full search | — | +0.59% | +0.02% … +6.53% | — |

## Time and memory, block 256

Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process (interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so the memory of the encoder itself is not isolated by this measurement.

| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |
|---|---:|---:|---:|---:|---:|
| no predictor, Z3 | 0.15 | 3.87 | 0.483 | 10.98 | 132 |
| no predictor, Z19 | 0.18 | 3.93 | 0.538 | 11.89 | 132 |
| linear, Z3 | 0.33 | 4.69 | 0.494 | 13.49 | 132 |
| linear, Z19 | 0.35 | 4.79 | 0.527 | 15.03 | 132 |
| full search, Z3 | 1.26 | 4.55 | 0.518 | 15.12 | 132 |
| full search, Z19 | 1.21 | 4.90 | 0.518 | 16.18 | 132 |

## Plans under full search

| Set | Channels | Predictors in the plan | Plan bytes |
|---|---:|---|---:|
| ett | 7 | none (linear mode: 0) | 1 |
| uci374 | 27 | none (linear mode: 0) | 1 |
| opsd | 18 | linear 1 (linear mode: 1) | 24 |
| uci551 | 11 | linear 3, ratio 1 (linear mode: 4) | 76 |
| uci447 | 5 | linear 1 (linear mode: 1) | 22 |
| uci791 | 11 | linear 2 (linear mode: 2) | 37 |
| smd | 30 | hypot_ratio 2, linear 7 (linear mode: 7) | 164 |
| psm | 25 | linear 4 (linear mode: 4) | 64 |
| uci360 | 13 | linear 6 (linear mode: 6) | 121 |
| uci501 | 11 | linear 2 (linear mode: 2) | 31 |
| white* | 12 | none (linear mode: 0) | 1 |
| walk* | 12 | none (linear mode: 0) | 1 |

## Check against N1

The TCZ file size for full search, Zstd-19 equals `payload_bytes` of TCZ in N1 in 6 cases of 24: differences ett/256: 318212 against 318211, opsd/256: 240622 against 362020, opsd/4096: 127428 against 134257, psm/256: 5645666 against 5645810, psm/4096: 5248468 against 5248655, smd/256: 1017292 against 1015661, smd/4096: 850763 against 845882, uci360/256: 85230 against 85694, uci360/4096: 80049 against 80079, uci374/256: 715297 against 714124, uci374/4096: 490186 against 489755, uci447/256: 247933 against 247930, uci447/4096: 219050 against 218998, uci501/256: 263323 against 263050, uci501/4096: 226051 against 225947, uci551/256: 571129 against 571091, uci791/256: 378251 against 379345, uci791/4096: 247973 against 246922. Sizes are compared, not contents: N1 stores the hash of the archive with its own framing. N1 ran on codec f8df72a5ff3a, before the negative-zero fix, which is why uci501 has no N1 reference.

## Reproduce

Environment and inputs are described in docs/reproducibility.md (`inputs` is the folder with the pinned `*.dat` files). Sizes are deterministic and must match to the byte; times depend on the machine and its load.

```bash
python -B -m experiments.ablation.run "$INPUTS" "$OUT" --workers 6 --baseline fb32cc50c311497c873b6c178a90ea659b4b337af94de54d355c9f56b8f45bb1
python -B -m experiments.ablation.report "$OUT"
```
