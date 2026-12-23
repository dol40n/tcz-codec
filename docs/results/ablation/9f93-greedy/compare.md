# Joint raw-bits decision, greedy, against off, codec 9f936d241c13

Base `9f936d241c13` (run `cf56a8fa2000`) against candidate `9f936d241c13` (run `0b3a088b17a4`). Same inputs, harness and machine (x86_64, 6 processes, 3 repeats). Common configurations: 144; failed runs: base 0, candidate 0. Every candidate file was decoded and compared bit for bit.

The file grew in 0 of 144 configurations.

## Block 4096: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 175 396 | −3.70% | −4.61% | −3.70% | −4.61% | −3.70% | −4.61% |
| uci374 | 489 755 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| opsd | 127 225 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci551 | 528 434 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 218 998 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 246 890 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| smd | 845 882 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| psm | 5 248 655 | −3.15% | −3.18% | −3.15% | −3.18% | −3.15% | −3.18% |
| uci360 | 80 047 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci501 | 225 947 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| white* | 5 620 585 | −2.26% | −2.26% | −2.26% | −2.26% | −2.26% | −2.26% |
| walk* | 245 385 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range −4.61% … +0.00%.

## Block 4096: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | +9.39% | −4.78% … +49.14% | +0.06% | −20.79% … +41.39% |
| no predictor, Z19 | +10.53% | −2.46% … +54.53% | −0.61% | −12.50% … +41.45% |
| linear, Z3 | +9.40% | −0.62% … +46.13% | −0.29% | −28.45% … +24.79% |
| linear, Z19 | +11.80% | −4.13% … +48.21% | +3.86% | −27.24% … +25.13% |
| full search, Z3 | +7.76% | +1.00% … +49.68% | −0.54% | −10.71% … +34.16% |
| full search, Z19 | +16.27% | −3.19% … +51.04% | +0.81% | −3.30% … +31.39% |

Sets where encoding or reading changed by more than 15% in all six configurations:

- ett, reading: 0.018 → 0.024 s (median over configurations), change +24.79% … +41.39%
- uci374, encoding: 3.324 → 4.977 s (median over configurations), change +46.13% … +54.53%
- uci551, encoding: 1.247 → 1.609 s (median over configurations), change +18.92% … +42.98%
- uci791, encoding: 2.957 → 4.036 s (median over configurations), change +32.24% … +45.94%

## Block 256: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 318 211 | −4.84% | −4.77% | −4.84% | −4.77% | −4.84% | −4.77% |
| uci374 | 714 107 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| opsd | 239 331 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci551 | 571 091 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 247 930 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 375 690 | −0.55% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| smd | 1 015 607 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| psm | 5 645 810 | −2.60% | −2.60% | −2.60% | −2.60% | −2.60% | −2.60% |
| uci360 | 85 230 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci501 | 263 050 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| white* | 5 715 823 | −0.35% | −0.35% | −0.35% | −0.35% | −0.35% | −0.35% |
| walk* | 334 735 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range −4.84% … +0.00%.

## Block 256: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | +12.98% | −2.99% … +60.68% | −3.78% | −43.25% … +14.55% |
| no predictor, Z19 | +16.33% | −0.25% … +69.56% | +1.56% | −41.09% … +18.07% |
| linear, Z3 | +16.67% | −4.78% … +65.90% | −1.50% | −53.13% … +5.42% |
| linear, Z19 | +19.23% | −3.28% … +69.99% | −1.92% | −39.80% … +8.90% |
| full search, Z3 | +15.52% | −0.41% … +61.89% | −1.43% | −47.39% … +11.11% |
| full search, Z19 | +21.28% | −2.67% … +60.77% | −2.20% | −40.99% … +19.10% |

Sets where encoding or reading changed by more than 15% in all six configurations:

- ett, encoding: 1.533 → 1.875 s (median over configurations), change +18.37% … +24.97%
- ett, reading: 0.023 → 0.013 s (median over configurations), change −53.13% … −39.80%
- uci374, encoding: 5.780 → 9.474 s (median over configurations), change +60.68% … +69.99%
- uci551, encoding: 2.619 → 3.467 s (median over configurations), change +17.82% … +34.83%
- uci791, encoding: 5.145 → 7.277 s (median over configurations), change +37.84% … +48.54%
- psm, reading: 1.651 → 1.261 s (median over configurations), change −30.41% … −21.38%

