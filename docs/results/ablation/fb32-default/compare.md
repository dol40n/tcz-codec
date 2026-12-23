# Gram solver (default) against lstsq, codec fb32cc50c311

Base `fb32cc50c311` (run `d071874b2bec`) against candidate `fb32cc50c311` (run `3810a5e3cd11`). Same inputs, harness and machine (x86_64, 6 processes, 3 repeats). Common configurations: 144; failed runs: base 0, candidate 0. Every candidate file was decoded and compared bit for bit.

The file grew in 4 of 144 configurations: opsd/full/Z3/256 +0.38%, opsd/full/Z19/256 +0.36%, opsd/linear/Z3/256 +0.38%, opsd/linear/Z19/256 +0.36%.

## Block 4096: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 175 396 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci374 | 489 755 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| opsd | 127 225 | +0.00% | +0.00% | −0.00% | −0.00% | −0.00% | −0.00% |
| uci551 | 528 434 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 218 998 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 246 890 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| smd | 845 882 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| psm | 5 248 655 | +0.00% | +0.00% | −0.00% | −0.00% | −0.00% | −0.00% |
| uci360 | 80 047 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci501 | 225 947 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| white* | 5 620 585 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 245 385 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range −0.00% … +0.00%.

## Block 4096: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | −8.11% | −16.99% … −1.97% | −12.14% | −30.56% … +7.80% |
| no predictor, Z19 | −5.52% | −14.38% … −0.01% | −8.50% | −29.81% … +14.21% |
| linear, Z3 | −7.51% | −12.01% … −3.80% | −4.98% | −30.01% … +15.57% |
| linear, Z19 | −7.51% | −16.15% … +0.82% | −13.81% | −19.66% … +26.78% |
| full search, Z3 | −7.07% | −16.39% … +12.95% | −5.59% | −23.53% … +0.70% |
| full search, Z19 | −8.04% | −24.57% … −2.99% | −5.51% | −29.82% … +11.18% |

Sets where encoding or reading changed by more than 15% in all six configurations:


## Block 256: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 318 211 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci374 | 714 107 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| opsd | 239 331 | +0.00% | +0.00% | +0.38% | +0.36% | +0.38% | +0.36% |
| uci551 | 571 091 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci447 | 247 930 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci791 | 375 690 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| smd | 1 015 607 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| psm | 5 645 810 | +0.00% | +0.00% | −0.00% | −0.00% | −0.00% | −0.00% |
| uci360 | 85 230 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci501 | 263 050 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| white* | 5 715 823 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| walk* | 334 735 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |

Real sets, all configurations: median +0.00%, range −0.00% … +0.38%.

## Block 256: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | −4.53% | −11.10% … −2.53% | −7.00% | −15.57% … +3.03% |
| no predictor, Z19 | −5.72% | −15.96% … +4.93% | −13.82% | −23.88% … −5.93% |
| linear, Z3 | −6.33% | −15.15% … +1.55% | −12.50% | −24.68% … +1.58% |
| linear, Z19 | −8.07% | −11.66% … −2.02% | −10.57% | −20.10% … +8.66% |
| full search, Z3 | −7.45% | −12.77% … +4.76% | −4.61% | −20.02% … +9.38% |
| full search, Z19 | −7.38% | −9.61% … −3.12% | −7.04% | −26.66% … +3.43% |

Sets where encoding or reading changed by more than 15% in all six configurations:


