# Constant block stored as CONST: 80c4dbc457fe against 471761aa4568

Base `471761aa4568` (run `18d559c6b7c0`) against candidate `80c4dbc457fe` (run `021ff0c2c6d7`). Same inputs, harness and machine (x86_64, 6 processes, 3 repeats). Common configurations: 144; failed runs: base 0, candidate 0. Every candidate file was decoded and compared bit for bit.

The file grew in 0 of 144 configurations.

## Block 4096: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 175 396 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci374 | 489 755 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| opsd | 134 257 | −5.26% | −5.26% | −5.25% | −5.24% | −5.25% | −5.24% |
| uci551 | 528 434 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 218 998 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 246 922 | −0.01% | −0.01% | −0.01% | −0.01% | −0.01% | −0.01% |
| smd | 845 882 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| psm | 5 248 655 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci360 | 80 079 | −0.04% | −0.04% | −0.04% | −0.04% | −0.04% | −0.04% |
| uci501 | 225 947 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| white* | 5 620 585 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 245 385 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range −5.26% … +0.00%.

## Block 4096: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | −1.09% | −71.02% … +2.68% | −5.07% | −84.12% … +22.47% |
| no predictor, Z19 | +0.80% | −68.41% … +2.86% | +0.49% | −84.45% … +15.54% |
| linear, Z3 | −1.91% | −70.76% … +3.00% | −1.50% | −83.44% … +14.45% |
| linear, Z19 | −2.17% | −65.96% … +2.26% | −1.44% | −83.32% … +33.43% |
| full search, Z3 | −0.93% | −69.67% … +2.51% | −1.63% | −83.72% … +2.14% |
| full search, Z19 | −0.86% | −65.27% … +1.84% | +1.02% | −84.10% … +5.62% |

Sets where encoding or reading changed by more than 15% in all six configurations:

- opsd, encoding: 3.734 → 1.153 s (median over configurations), change −71.02% … −65.27%
- opsd, reading: 0.597 → 0.098 s (median over configurations), change −84.45% … −83.32%

## Block 256: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 318 211 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci374 | 714 124 | −0.00% | −0.00% | −0.00% | −0.00% | −0.00% | −0.00% |
| opsd | 362 020 | −33.24% | −33.83% | −33.31% | −33.89% | −33.31% | −33.89% |
| uci551 | 571 091 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 247 930 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 379 345 | −0.82% | −0.88% | −0.90% | −0.96% | −0.90% | −0.96% |
| smd | 1 015 661 | −0.00% | −0.00% | −0.01% | −0.01% | −0.01% | −0.01% |
| psm | 5 645 810 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci360 | 85 694 | −0.49% | −0.49% | −0.54% | −0.54% | −0.54% | −0.54% |
| uci501 | 263 050 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| white* | 5 715 823 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 334 735 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median −0.00%, range −33.89% … +0.00%.

## Block 256: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | −0.69% | −76.95% … +3.59% | −1.78% | −81.54% … +12.40% |
| no predictor, Z19 | −0.00% | −75.43% … +2.06% | −1.28% | −82.72% … +10.06% |
| linear, Z3 | −0.83% | −74.29% … +1.35% | −1.14% | −81.59% … +7.51% |
| linear, Z19 | −1.27% | −72.70% … +1.64% | −4.69% | −80.15% … +7.31% |
| full search, Z3 | −2.00% | −74.01% … +2.07% | −3.49% | −84.06% … +5.25% |
| full search, Z19 | −0.63% | −72.33% … +1.49% | −4.02% | −80.87% … +5.14% |

Sets where encoding or reading changed by more than 15% in all six configurations:

- opsd, encoding: 9.287 → 2.401 s (median over configurations), change −76.95% … −72.33%
- opsd, reading: 0.699 → 0.125 s (median over configurations), change −84.06% … −80.15%

