# N1 results (codec f8df72a5ff3a)

One vote per real set. Plus means the TCZ archive is smaller. The alternative is the best of the exact configurations. Methods that failed any of the three repeats are not ranked. Controls are marked `*`.

## Main check: duplicates removed, block 4096

| Set | TCZ, B | Alternative | Bytes | Gain |
|---|---:|---|---:|---:|
| ett | 175546 | openzl | 156711 | -12.02% |
| uci374 | 490062 | pco_grid | 539044 | +9.09% |
| opsd | 134930 | zstd_dict | 156870 | +13.99% |
| uci551 | 528601 | pco_grid | 550650 | +4.00% |
| uci447 | 219131 | pco_grid | 248106 | +11.68% |
| uci791 | 247150 | zstd_dict | 301305 | +17.97% |
| smd | 846367 | pco_grid | 1016653 | +16.75% |
| psm | 5249069 | pco | 5147813 | -1.97% |
| uci360 | 80320 | pco_grid | 93462 | +14.06% |
| uci501 | — | pco | 295234 | no comparison |
| white* | 5620750 | pco | 5494021 | -2.31% |
| walk* | 245550 | pco_grid | 245849 | +0.12% |

## Real sets with a valid comparison

| Block | Input | Valid | Wins | Median of the valid | Range | Losses |
|---:|---|---:|---:|---:|---|---|
| 256 | original | 9/10 | 4 | -1.80% | -59.62…+23.86% | ett, uci374, opsd, uci791, psm |
| 256 | reduced | 9/10 | 4 | -0.23% | -53.66…+23.86% | ett, uci374, opsd, uci791, psm |
| 256 | restored | 9/10 | 4 | -0.23% | -51.12…+23.86% | ett, uci374, opsd, uci791, psm |
| 4096 | original | 9/10 | 7 | +11.68% | -12.02…+18.00% | ett, psm |
| 4096 | reduced | 9/10 | 7 | +11.68% | -12.02…+17.97% | ett, psm |
| 4096 | restored | 9/10 | 7 | +11.66% | -12.02…+17.94% | ett, psm |

Without duplicates `original` and `restored` refer to the same `reduced` measurement and are not additional independent results. All variants: [comparisons](comparisons.csv), [sizes and resources](summary.csv), [failures](failures.jsonl).
