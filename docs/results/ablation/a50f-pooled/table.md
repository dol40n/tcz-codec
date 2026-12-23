# Plan search mode x Zstd level

Codec `a50f2e533866`, harness `22e64a0bab9c`, run `373ae3bbed08`. Machine: x86_64, Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43; 6 parallel processes, 3 repeats per configuration. Inputs, train/test split and duplicate removal as in N1 (`reduced`).
Real sets: 10, complete in every configuration: 10; controls `*` are not in the medians. Failed runs: 0.

Modes: **no predictor**: empty plan, only normalisation, grid and backend choice; **linear**: LINEAR predictors only; **full search**: as in N1. Backends Zstd/Rice/Pcodec, chosen per channel and block as in N1; only the Zstd level changes. Size is the whole TCZ2 file (time column included), without the N1 outer framing. Every file was decoded and compared bit for bit.

## Size, block 4096

Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.

| Set | Full, Z19, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 |
|---|---:|---:|---:|---:|---:|---:|
| ett | 172 848 | +1.77% | +0.00% | +1.77% | +0.00% | +1.77% |
| uci374 | 484 051 | +3.50% | +0.00% | +3.50% | +0.00% | +3.50% |
| opsd | 126 299 | +4.83% | −0.02% | +4.85% | +0.00% | +4.85% |
| uci551 | 528 409 | +2.83% | +2.69% | +0.14% | +0.00% | +0.14% |
| uci447 | 219 025 | +3.71% | +3.57% | +0.33% | +0.00% | +0.33% |
| uci791 | 246 899 | +16.63% | +8.61% | +7.12% | +0.00% | +7.12% |
| smd | 845 941 | +14.57% | +13.44% | +1.10% | +0.01% | +1.09% |
| psm | 5 248 687 | +0.09% | −0.00% | +0.09% | +0.00% | +0.09% |
| uci360 | 80 047 | +10.52% | +10.45% | +0.12% | +0.00% | +0.12% |
| uci501 | 223 589 | +1.69% | +0.55% | +1.15% | +0.00% | +1.15% |
| white* | 5 616 744 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 234 537 | −0.49% | +0.00% | −0.49% | +0.00% | −0.49% |

Median and range over the real sets:

| Configuration | Median against full, Z19 | Range |
|---|---:|---|
| no predictor, Z3 | +3.60% | +0.09% … +16.63% |
| no predictor, Z19 | +1.62% | −0.02% … +13.44% |
| linear, Z3 | +1.12% | +0.09% … +7.12% |
| linear, Z19 | +0.00% | +0.00% … +0.01% |
| full search, Z3 | +1.12% | +0.09% … +7.12% |

Contribution of each step at equal Zstd level (minus: the step shrinks the file):

| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |
|---|---:|---:|---|---:|
| linear links against no predictor | 3 | −1.57% | −11.76% … +0.02% | 6 of 10 |
| linear links against no predictor | 19 | −1.58% | −11.84% … +0.02% | 6 of 10 |
| nonlinear search against linear | 3 | +0.00% | −0.01% … +0.00% | 0 of 10 |
| nonlinear search against linear | 19 | +0.00% | −0.01% … +0.00% | 0 of 10 |
| Zstd-3 against Zstd-19, no predictor | — | +1.07% | +0.07% … +7.39% | — |
| Zstd-3 against Zstd-19, linear | — | +1.12% | +0.09% … +7.12% | — |
| Zstd-3 against Zstd-19, full search | — | +1.12% | +0.09% … +7.12% | — |

## Time and memory, block 4096

Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process (interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so the memory of the encoder itself is not isolated by this measurement.

| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |
|---|---:|---:|---:|---:|---:|
| no predictor, Z3 | 0.10 | 1.32 | 0.096 | 3.75 | 132 |
| no predictor, Z19 | 0.11 | 1.72 | 0.121 | 4.91 | 132 |
| linear, Z3 | 0.31 | 1.48 | 0.104 | 4.84 | 132 |
| linear, Z19 | 0.31 | 1.90 | 0.128 | 6.58 | 132 |
| full search, Z3 | 0.94 | 1.47 | 0.104 | 6.25 | 132 |
| full search, Z19 | 0.93 | 1.88 | 0.132 | 8.53 | 132 |

## Size, block 256

Bytes for full search, Zstd-19 (the N1 mode); the other columns give the size change against it, plus means a larger file.

| Set | Full, Z19, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 |
|---|---:|---:|---:|---:|---:|---:|
| ett | 315 567 | +0.68% | +0.00% | +0.68% | +0.00% | +0.68% |
| uci374 | 681 752 | +3.66% | +0.00% | +3.66% | +0.00% | +3.66% |
| opsd | 230 959 | +2.94% | −0.14% | +3.00% | +0.00% | +3.00% |
| uci551 | 568 889 | +3.01% | +2.94% | +0.08% | +0.02% | +0.07% |
| uci447 | 245 789 | +5.50% | +5.51% | −0.01% | +0.00% | −0.01% |
| uci791 | 350 975 | +16.22% | +6.59% | +10.81% | +0.00% | +10.81% |
| smd | 1 014 652 | +12.16% | +11.36% | +1.19% | +0.06% | +1.11% |
| psm | 5 639 358 | +0.04% | −0.00% | +0.04% | +0.00% | +0.04% |
| uci360 | 84 190 | +10.29% | +10.21% | +0.07% | +0.00% | +0.07% |
| uci501 | 246 328 | +2.06% | +1.00% | +1.07% | +0.00% | +1.07% |
| white* | 5 705 086 | −0.00% | +0.00% | −0.00% | +0.00% | −0.00% |
| walk* | 277 009 | +0.16% | +0.00% | +0.16% | +0.00% | +0.16% |

Median and range over the real sets:

| Configuration | Median against full, Z19 | Range |
|---|---:|---|
| no predictor, Z3 | +3.33% | +0.04% … +16.22% |
| no predictor, Z19 | +1.97% | −0.14% … +11.36% |
| linear, Z3 | +0.87% | −0.01% … +10.81% |
| linear, Z19 | +0.00% | +0.00% … +0.06% |
| full search, Z3 | +0.87% | −0.01% … +10.81% |

Contribution of each step at equal Zstd level (minus: the step shrinks the file):

| Step | Zstd | Median | Range | Sets with an effect of at least 0.5% |
|---|---:|---:|---|---:|
| linear links against no predictor | 3 | −1.91% | −9.78% … +0.06% | 6 of 10 |
| linear links against no predictor | 19 | −1.91% | −10.14% … +0.14% | 6 of 10 |
| nonlinear search against linear | 3 | +0.00% | −0.07% … +0.00% | 0 of 10 |
| nonlinear search against linear | 19 | +0.00% | −0.06% … +0.00% | 0 of 10 |
| Zstd-3 against Zstd-19, no predictor | — | +0.70% | −0.01% … +9.03% | — |
| Zstd-3 against Zstd-19, linear | — | +0.87% | −0.01% … +10.81% | — |
| Zstd-3 against Zstd-19, full search | — | +0.87% | −0.01% … +10.81% | — |

## Time and memory, block 256

Median over the real sets of the medians of three repeats; CPU seconds of the Python process. RSS is the peak of the whole process (interpreter, libraries, input and check). The codec does not raise it above the peak of loading the input, so the memory of the encoder itself is not isolated by this measurement.

| Configuration | Training, s | Encoding, s | Reading, s | Training + encoding, us/value | RSS, MB |
|---|---:|---:|---:|---:|---:|
| no predictor, Z3 | 0.12 | 3.21 | 0.360 | 8.81 | 132 |
| no predictor, Z19 | 0.11 | 3.42 | 0.342 | 10.14 | 132 |
| linear, Z3 | 0.32 | 3.55 | 0.380 | 10.42 | 132 |
| linear, Z19 | 0.34 | 3.77 | 0.358 | 11.28 | 132 |
| full search, Z3 | 0.95 | 3.66 | 0.352 | 12.36 | 132 |
| full search, Z19 | 0.96 | 3.72 | 0.369 | 12.82 | 132 |

## Plans under full search

| Set | Channels | Predictors in the plan | Plan bytes |
|---|---:|---|---:|
| ett | 7 | none (linear mode: 0) | 0 |
| uci374 | 27 | none (linear mode: 0) | 0 |
| opsd | 18 | linear 1 (linear mode: 1) | 0 |
| uci551 | 11 | linear 3, ratio 1 (linear mode: 4) | 0 |
| uci447 | 5 | linear 1 (linear mode: 1) | 0 |
| uci791 | 11 | linear 2 (linear mode: 2) | 0 |
| smd | 30 | hypot_ratio 2, linear 7 (linear mode: 7) | 0 |
| psm | 25 | linear 4 (linear mode: 4) | 0 |
| uci360 | 13 | linear 6 (linear mode: 6) | 0 |
| uci501 | 11 | linear 2 (linear mode: 2) | 0 |
| white* | 12 | none (linear mode: 0) | 0 |
| walk* | 12 | none (linear mode: 0) | 0 |

## Check against N1

The TCZ file size for full search, Zstd-19 equals `payload_bytes` of TCZ in N1 in 0 cases of 24: differences ett/256: 315567 against 318211, ett/4096: 172848 against 175396, opsd/256: 230959 against 362020, opsd/4096: 126299 against 134257, psm/256: 5639358 against 5645810, psm/4096: 5248687 against 5248655, smd/256: 1014652 against 1015661, smd/4096: 845941 against 845882, uci360/256: 84190 against 85694, uci360/4096: 80047 against 80079, uci374/256: 681752 against 714124, uci374/4096: 484051 against 489755, uci447/256: 245789 against 247930, uci447/4096: 219025 against 218998, uci501/256: 246328 against 263050, uci501/4096: 223589 against 225947, uci551/256: 568889 against 571091, uci551/4096: 528409 against 528434, uci791/256: 350975 against 379345, uci791/4096: 246899 against 246922, walk/256: 277009 against 334735, walk/4096: 234537 against 245385, white/256: 5705086 against 5715823, white/4096: 5616744 against 5620585. Sizes are compared, not contents: N1 stores the hash of the archive with its own framing. N1 ran on codec f8df72a5ff3a, before the negative-zero fix, which is why uci501 has no N1 reference.

## Reproduce

Environment and inputs are described in docs/reproducibility.md (`inputs` is the folder with the pinned `*.dat` files). Sizes are deterministic and must match to the byte; times depend on the machine and its load.

```bash
python -B -m experiments.ablation.run "$INPUTS" "$OUT" --workers 6 --baseline a50f2e533866e79d93c027cf2a0af51038e817a5fbe5607533c5e442f76d0e7c
python -B -m experiments.ablation.report "$OUT"
```
