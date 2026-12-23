# raw_fallback on against off, codec 836a7cfd8b02

Base `836a7cfd8b02` (run `7de5389e2e2e`) against candidate `836a7cfd8b02` (run `e1ad7e813022`). Same inputs, harness and machine (x86_64, 6 processes, 3 repeats). Common configurations: 144; failed runs: base 0, candidate 0. Every candidate file was decoded and compared bit for bit.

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
| no predictor, Z3 | +3.98% | −4.49% … +11.36% | +0.71% | −4.90% … +29.71% |
| no predictor, Z19 | +1.40% | −10.11% … +15.99% | +0.39% | −17.35% … +51.08% |
| linear, Z3 | +2.72% | −10.14% … +13.56% | +0.47% | −21.63% … +20.96% |
| linear, Z19 | +2.18% | −13.32% … +17.57% | +0.27% | −40.03% … +37.83% |
| full search, Z3 | −1.09% | −9.47% … +18.11% | −3.20% | −12.54% … +26.76% |
| full search, Z19 | +2.91% | −9.12% … +15.74% | +4.90% | −21.02% … +26.87% |

Sets where encoding or reading changed by more than 15% in all six configurations:

- ett, reading: 0.018 → 0.023 s (median over configurations), change +20.96% … +51.08%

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
| no predictor, Z3 | +5.02% | −1.91% … +23.23% | −0.40% | −45.11% … +16.37% |
| no predictor, Z19 | +3.68% | −7.96% … +23.51% | −2.18% | −42.71% … +20.78% |
| linear, Z3 | +5.95% | −8.24% … +20.69% | +0.40% | −37.82% … +11.36% |
| linear, Z19 | +5.82% | −7.53% … +27.24% | +2.97% | −39.17% … +20.72% |
| full search, Z3 | +6.65% | −10.26% … +26.87% | +3.84% | −43.81% … +12.39% |
| full search, Z19 | +5.60% | −10.80% … +18.83% | −1.54% | −42.44% … +9.99% |

Sets where encoding or reading changed by more than 15% in all six configurations:

- ett, reading: 0.023 → 0.013 s (median over configurations), change −45.11% … −37.82%
- uci374, encoding: 5.827 → 7.285 s (median over configurations), change +18.79% … +27.24%
- psm, reading: 1.643 → 1.271 s (median over configurations), change −24.58% … −20.83%

