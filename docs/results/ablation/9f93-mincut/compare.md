# Minimum cut against greedy, codec 9f936d241c13

Base `9f936d241c13` (run `0b3a088b17a4`) against candidate `9f936d241c13` (run `9e135de540ac`). Same inputs, harness and machine (x86_64, 6 processes, 3 repeats). Common configurations: 144; failed runs: base 0, candidate 0. Every candidate file was decoded and compared bit for bit.

The file grew in 0 of 144 configurations.

## Block 4096: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 167 308 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci374 | 489 755 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| opsd | 127 225 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci551 | 528 434 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 218 998 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 246 890 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| smd | 845 882 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| psm | 5 081 758 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci360 | 80 047 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci501 | 225 947 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| white* | 5 493 590 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 245 385 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range +0.00% … +0.00%.

## Block 4096: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | −0.07% | −4.78% … +5.59% | +0.97% | −11.92% … +23.00% |
| no predictor, Z19 | −0.29% | −7.39% … +5.37% | +0.37% | −27.80% … +42.17% |
| linear, Z3 | −0.12% | −5.13% … +6.23% | +0.25% | −5.94% … +16.66% |
| linear, Z19 | −0.61% | −5.47% … +5.27% | +0.62% | −13.38% … +23.97% |
| full search, Z3 | +2.75% | −3.13% … +5.40% | +0.10% | −21.83% … +8.25% |
| full search, Z19 | +0.91% | −11.30% … +4.28% | +4.12% | −8.02% … +36.29% |

Sets where encoding or reading changed by more than 15% in all six configurations:


## Block 256: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 303 034 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci374 | 714 107 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| opsd | 239 331 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci551 | 571 091 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 247 930 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 375 690 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| smd | 1 015 607 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| psm | 5 499 118 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci360 | 85 230 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci501 | 263 050 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| white* | 5 695 537 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 334 735 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range +0.00% … +0.00%.

## Block 256: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | +1.15% | −4.42% … +2.81% | −0.30% | −13.24% … +17.02% |
| no predictor, Z19 | −1.29% | −5.28% … +4.60% | −3.92% | −16.22% … +2.98% |
| linear, Z3 | +0.23% | −1.16% … +3.74% | +1.09% | −6.70% … +10.39% |
| linear, Z19 | −1.21% | −7.66% … +0.96% | −4.79% | −19.57% … +1.88% |
| full search, Z3 | −0.70% | −4.44% … +2.57% | +0.73% | −7.09% … +11.85% |
| full search, Z19 | −0.04% | −3.04% … +2.86% | +3.61% | −15.52% … +24.24% |

Sets where encoding or reading changed by more than 15% in all six configurations:


