# TCZP pooled container against TCZ2, codec a50f2e533866

Base `3a502e99411e` (run `22f4d46d9dc3`) against candidate `a50f2e533866` (run `373ae3bbed08`). Same inputs, harness and machine (x86_64, 6 processes, 3 repeats). Common configurations: 144; failed runs: base 0, candidate 0. Every candidate file was decoded and compared bit for bit.

The file grew in 23 of 144 configurations: psm/full/Z3/4096 +0.00%, psm/full/Z19/4096 +0.00%, psm/linear/Z3/4096 +0.00%, psm/linear/Z19/4096 +0.00%, psm/none/Z3/4096 +0.00%, psm/none/Z19/4096 +0.00%, smd/full/Z3/4096 +0.01%, smd/full/Z19/4096 +0.01%, smd/linear/Z3/4096 +0.01%, smd/linear/Z19/4096 +0.01%, smd/none/Z3/4096 +0.00%, smd/none/Z19/4096 +0.00%, uci360/full/Z3/4096 +0.03%, uci360/linear/Z3/4096 +0.03%, uci447/full/Z3/4096 +0.01%, uci447/full/Z19/4096 +0.01%, uci447/linear/Z3/4096 +0.01%, uci447/linear/Z19/4096 +0.01%, uci447/none/Z19/4096 +0.01%, uci791/full/Z3/4096 +0.02%, uci791/full/Z19/4096 +0.00%, uci791/linear/Z3/4096 +0.02%, uci791/linear/Z19/4096 +0.00%.

## Block 4096: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 175 396 | −2.69% | −1.45% | −2.69% | −1.45% | −2.69% | −1.45% |
| uci374 | 489 755 | −1.08% | −1.16% | −1.08% | −1.16% | −1.08% | −1.16% |
| opsd | 127 225 | −0.55% | −0.73% | −0.55% | −0.73% | −0.55% | −0.73% |
| uci551 | 528 434 | −0.03% | −0.02% | −0.01% | −0.00% | −0.01% | −0.00% |
| uci447 | 218 998 | −0.04% | +0.01% | +0.01% | +0.01% | +0.01% | +0.01% |
| uci791 | 246 890 | −0.35% | −0.26% | +0.02% | +0.00% | +0.02% | +0.00% |
| smd | 845 882 | +0.00% | +0.00% | +0.01% | +0.01% | +0.01% | +0.01% |
| psm | 5 248 655 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| uci360 | 80 047 | −0.43% | −0.43% | +0.03% | +0.00% | +0.03% | +0.00% |
| uci501 | 225 947 | −1.06% | −1.04% | −1.06% | −1.04% | −1.06% | −1.04% |
| white* | 5 620 585 | −0.07% | −0.07% | −0.07% | −0.07% | −0.07% | −0.07% |
| walk* | 245 385 | −4.90% | −4.42% | −4.90% | −4.42% | −4.90% | −4.42% |

Real sets, all configurations: median −0.02%, range −2.69% … +0.03%.

## Block 4096: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | +25.68% | −13.70% … +33.17% | +36.51% | −17.04% … +146.29% |
| no predictor, Z19 | +25.61% | +7.46% … +33.14% | +39.96% | −0.63% … +170.53% |
| linear, Z3 | +18.26% | −11.52% … +32.75% | +56.71% | −16.50% … +162.69% |
| linear, Z19 | +24.50% | −3.33% … +31.02% | +50.91% | +13.51% … +118.29% |
| full search, Z3 | +17.52% | −4.90% … +36.58% | +62.10% | −2.31% … +194.56% |
| full search, Z19 | +23.56% | +8.18% … +33.87% | +39.62% | −23.67% … +171.69% |

Sets where encoding or reading changed by more than 15% in all six configurations:

- ett, reading: 0.019 → 0.049 s (median over configurations), change +118.29% … +171.69%
- uci374, reading: 0.090 → 0.158 s (median over configurations), change +33.76% … +128.01%
- opsd, encoding: 1.218 → 1.588 s (median over configurations), change +21.59% … +32.75%
- opsd, reading: 0.102 → 0.157 s (median over configurations), change +20.42% … +78.95%
- uci551, encoding: 1.248 → 1.474 s (median over configurations), change +15.80% … +27.41%
- uci551, reading: 0.030 → 0.059 s (median over configurations), change +87.33% … +137.31%
- uci791, encoding: 3.025 → 3.794 s (median over configurations), change +19.25% … +33.87%
- smd, encoding: 2.722 → 3.387 s (median over configurations), change +21.69% … +28.53%
- uci501, encoding: 1.270 → 1.636 s (median over configurations), change +25.11% … +36.58%
- uci501, reading: 0.073 → 0.155 s (median over configurations), change +51.62% … +194.56%

## Block 256: candidate size against base

Minus: the candidate file is smaller. Base bytes are for full search, Zstd-19.

| Set | Base, B | no predictor, Z3 | no predictor, Z19 | linear, Z3 | linear, Z19 | full search, Z3 | full search, Z19 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ett | 318 211 | −0.55% | −0.83% | −0.55% | −0.83% | −0.55% | −0.83% |
| uci374 | 714 107 | −5.15% | −4.53% | −5.15% | −4.53% | −5.15% | −4.53% |
| opsd | 239 331 | −3.67% | −4.04% | −3.16% | −3.50% | −3.16% | −3.50% |
| uci551 | 571 091 | −0.36% | −0.40% | −0.35% | −0.39% | −0.35% | −0.39% |
| uci447 | 247 930 | −0.88% | −0.85% | −0.89% | −0.86% | −0.89% | −0.86% |
| uci791 | 375 690 | −7.40% | −8.76% | −3.48% | −6.58% | −3.48% | −6.58% |
| smd | 1 015 607 | −0.29% | −0.06% | −0.10% | −0.09% | −0.10% | −0.09% |
| psm | 5 645 810 | −0.11% | −0.11% | −0.11% | −0.11% | −0.11% | −0.11% |
| uci360 | 85 230 | −1.30% | −1.27% | −1.27% | −1.22% | −1.27% | −1.22% |
| uci501 | 263 050 | −6.14% | −6.30% | −6.19% | −6.36% | −6.19% | −6.36% |
| white* | 5 715 823 | −0.19% | −0.19% | −0.19% | −0.19% | −0.19% | −0.19% |
| walk* | 334 735 | −17.05% | −17.25% | −17.05% | −17.25% | −17.05% | −17.25% |

Real sets, all configurations: median −1.05%, range −8.76% … −0.06%.

## Block 256: time

Python CPU seconds, median of three repeats per set. The change is computed per set, then the median and range are taken: a median of absolute seconds shifts when one set crosses the middle, which is not an effect of the change. Differences of a few percent are noise of a machine that was not isolated.

| Configuration | Encoding: median change | range | Reading: median change | range |
|---|---:|---|---:|---|
| no predictor, Z3 | +40.79% | −5.32% … +70.07% | +18.40% | −27.85% … +85.95% |
| no predictor, Z19 | +34.69% | +11.49% … +56.12% | +29.58% | −31.18% … +95.41% |
| linear, Z3 | +33.38% | +7.11% … +51.88% | +36.37% | −2.53% … +88.22% |
| linear, Z19 | +26.65% | −3.45% … +51.53% | +24.32% | −13.33% … +113.96% |
| full search, Z3 | +28.71% | +5.93% … +54.21% | +25.65% | −2.90% … +101.46% |
| full search, Z19 | +30.03% | +0.31% … +61.22% | +35.59% | −2.77% … +119.30% |

Sets where encoding or reading changed by more than 15% in all six configurations:

- ett, reading: 0.025 → 0.040 s (median over configurations), change +39.97% … +113.96%
- uci374, encoding: 6.180 → 7.417 s (median over configurations), change +17.18% … +27.98%
- uci374, reading: 0.331 → 0.430 s (median over configurations), change +19.66% … +39.10%
- opsd, reading: 0.140 → 0.232 s (median over configurations), change +32.82% … +95.41%
- uci551, encoding: 2.629 → 3.766 s (median over configurations), change +31.91% … +54.21%
- uci447, encoding: 2.247 → 3.362 s (median over configurations), change +34.33% … +57.09%
- uci791, encoding: 5.413 → 7.247 s (median over configurations), change +26.34% … +41.44%
- uci791, reading: 0.374 → 0.524 s (median over configurations), change +17.01% … +58.83%
- smd, encoding: 4.603 → 6.121 s (median over configurations), change +29.46% … +40.13%
- smd, reading: 0.290 → 0.374 s (median over configurations), change +16.28% … +37.41%
- uci360, encoding: 0.571 → 0.769 s (median over configurations), change +25.61% … +43.13%
- uci501, encoding: 1.985 → 2.944 s (median over configurations), change +45.41% … +70.07%
- uci501, reading: 0.177 → 0.345 s (median over configurations), change +66.25% … +119.30%

