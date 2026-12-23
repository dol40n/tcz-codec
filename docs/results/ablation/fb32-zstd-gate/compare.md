# Zstd gate against exhaustive choice, codec fb32cc50c311

Base `fb32cc50c311` (run `3810a5e3cd11`) against candidate `fb32cc50c311` (run `15452224aa8d`). Same inputs, harness and machine (x86_64, 6 processes, 3 repeats). Common configurations: 144; failed runs: base 0, candidate 0. Every candidate file was decoded and compared bit for bit.

The file grew in 48 of 144 configurations: ett/full/Z19/256 +0.00%, ett/linear/Z19/256 +0.00%, ett/none/Z19/256 +0.00%, opsd/full/Z19/256 +0.17%, opsd/full/Z19/4096 +0.16%, opsd/linear/Z19/256 +0.17%, opsd/linear/Z19/4096 +0.16%, opsd/none/Z19/256 +0.17%, opsd/none/Z19/4096 +0.16%, psm/full/Z19/256 +0.00%, psm/linear/Z19/256 +0.00%, psm/none/Z19/256 +0.00%, smd/full/Z19/256 +0.17%, smd/full/Z19/4096 +0.58%, smd/linear/Z19/256 +0.17%, smd/linear/Z19/4096 +0.58%, smd/none/Z19/256 +0.12%, smd/none/Z19/4096 +0.56%, uci360/full/Z19/4096 +0.00%, uci360/linear/Z19/4096 +0.00%, uci360/none/Z19/4096 +0.00%, uci374/full/Z19/256 +0.17%, uci374/full/Z19/4096 +0.09%, uci374/linear/Z19/256 +0.17%, uci374/linear/Z19/4096 +0.09%, uci374/none/Z19/256 +0.17%, uci374/none/Z19/4096 +0.09%, uci447/full/Z19/256 +0.00%, uci447/full/Z19/4096 +0.02%, uci447/linear/Z19/256 +0.00%, uci447/linear/Z19/4096 +0.02%, uci447/none/Z19/256 +0.00%, uci447/none/Z19/4096 +0.06%, uci501/full/Z19/256 +0.10%, uci501/full/Z19/4096 +0.05%, uci501/linear/Z19/256 +0.10%, uci501/linear/Z19/4096 +0.05%, uci501/none/Z19/256 +0.10%, uci501/none/Z19/4096 +0.05%, uci551/full/Z19/256 +0.01%, uci551/linear/Z19/256 +0.01%, uci551/none/Z19/256 +0.01%, uci791/full/Z19/256 +0.68%, uci791/full/Z19/4096 +0.44%, uci791/linear/Z19/256 +0.68%, uci791/linear/Z19/4096 +0.44%, uci791/none/Z19/256 +0.70%, uci791/none/Z19/4096 +0.39%.

## Block 4096: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 175 396 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci374 | 489 755 | +0.00% | +0.09% | +0.00% | +0.09% | +0.00% | +0.09% |
| opsd | 127 222 | +0.00% | +0.16% | +0.00% | +0.16% | +0.00% | +0.16% |
| uci551 | 528 434 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 218 998 | +0.00% | +0.06% | +0.00% | +0.02% | +0.00% | +0.02% |
| uci791 | 246 890 | +0.00% | +0.39% | +0.00% | +0.44% | +0.00% | +0.44% |
| smd | 845 882 | +0.00% | +0.56% | +0.00% | +0.58% | +0.00% | +0.58% |
| psm | 5 248 468 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci360 | 80 047 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci501 | 225 947 | +0.00% | +0.05% | +0.00% | +0.05% | +0.00% | +0.05% |
| white* | 5 620 585 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 245 385 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range +0.00% … +0.58%.

## Block 4096: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | +9.08% | −4.57% … +19.71% | +11.25% | −1.61% … +50.30% |
| no predictor, Z19 | −4.86% | −17.96% … +11.29% | +11.76% | −7.06% … +45.49% |
| linear, Z3 | +4.98% | +1.06% … +15.87% | +11.45% | −7.98% … +59.00% |
| linear, Z19 | −10.20% | −27.04% … −0.23% | +5.43% | −14.44% … +41.91% |
| full search, Z3 | +9.80% | −8.99% … +16.72% | +8.30% | −8.80% … +40.46% |
| full search, Z19 | −6.72% | −21.00% … +19.81% | +12.30% | −16.24% … +44.26% |

Sets where encoding or reading changed by more than 15% in all six configurations:


## Block 256: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 318 211 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci374 | 714 107 | +0.00% | +0.17% | +0.00% | +0.17% | +0.00% | +0.17% |
| opsd | 240 202 | +0.00% | +0.17% | +0.00% | +0.17% | +0.00% | +0.17% |
| uci551 | 571 091 | +0.00% | +0.01% | +0.00% | +0.01% | +0.00% | +0.01% |
| uci447 | 247 930 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 375 690 | +0.00% | +0.70% | +0.00% | +0.68% | +0.00% | +0.68% |
| smd | 1 015 607 | +0.00% | +0.12% | +0.00% | +0.17% | +0.00% | +0.17% |
| psm | 5 645 636 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci360 | 85 230 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci501 | 263 050 | +0.00% | +0.10% | +0.00% | +0.10% | +0.00% | +0.10% |
| white* | 5 715 823 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 334 735 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range +0.00% … +0.70%.

## Block 256: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | +6.79% | −1.63% … +14.13% | +13.71% | −7.29% … +32.65% |
| no predictor, Z19 | +3.38% | −6.26% … +19.68% | +10.30% | +5.70% … +17.01% |
| linear, Z3 | +6.58% | −0.53% … +16.59% | +5.25% | −4.76% … +35.21% |
| linear, Z19 | +1.69% | −6.35% … +19.68% | +6.75% | −2.77% … +22.67% |
| full search, Z3 | +6.58% | −5.93% … +18.10% | +10.25% | −3.04% … +31.88% |
| full search, Z19 | +4.99% | −4.76% … +9.58% | +4.71% | −15.11% … +30.48% |

Sets where encoding or reading changed by more than 15% in all six configurations:


