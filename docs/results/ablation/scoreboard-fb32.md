Mode `linear`, Zstd-19. Gain = 100 * (1 - TCZ / best exact competitor); plus means TCZ is smaller.

| Set | Block | Best competitor | Bytes | base, bytes | base, % | gate, bytes | gate, % |
|---|---:|---|---:|---:|---:|---:|---:|
| ett | 256 | pco | 311 308 | 318 360 | -2.27 | 318 361 | -2.27 |
| opsd | 256 | zstd_dict | 236 028 | 240 874 | -2.05 | 241 294 | -2.23 |
| psm | 256 | pco | 5 546 318 | 5 646 049 | -1.80 | 5 646 079 | -1.80 |
| smd | 256 | pco_grid | 1 221 777 | 1 016 726 | +16.78 | 1 018 411 | +16.65 |
| uci360 | 256 | pco_grid | 112 857 | 85 470 | +24.27 | 85 470 | +24.27 |
| uci374 | 256 | zstd_dict | 712 768 | 714 413 | -0.23 | 715 603 | -0.40 |
| uci447 | 256 | zstd_dict | 276 499 | 248 062 | +10.28 | 248 065 | +10.28 |
| uci501 * | 256 | pco | 412 304 | 263 224 | +36.16 | 263 497 | +36.09 |
| uci551 | 256 | pco_grid | 648 109 | 571 350 | +11.84 | 571 388 | +11.84 |
| uci791 | 256 | zstd_dict | 363 479 | 375 917 | -3.42 | 378 478 | -4.13 |
| walk (control) | 256 | zstd_dict | 307 541 | 334 899 | -8.90 | 334 899 | -8.90 |
| white (control) | 256 | pco | 5 701 883 | 5 715 987 | -0.25 | 5 715 987 | -0.25 |
| ett | 4096 | openzl | 156 711 | 175 546 | -12.02 | 175 546 | -12.02 |
| opsd | 4096 | zstd_dict | 156 870 | 127 895 | +18.47 | 128 101 | +18.34 |
| psm | 4096 | pco | 5 147 813 | 5 248 882 | -1.96 | 5 248 882 | -1.96 |
| smd | 4096 | pco_grid | 1 016 653 | 846 458 | +16.74 | 851 339 | +16.26 |
| uci360 | 4096 | pco_grid | 93 462 | 80 288 | +14.10 | 80 290 | +14.09 |
| uci374 | 4096 | pco_grid | 539 044 | 490 062 | +9.09 | 490 493 | +9.01 |
| uci447 | 4096 | pco_grid | 248 106 | 219 131 | +11.68 | 219 183 | +11.66 |
| uci501 * | 4096 | pco | 295 234 | 226 122 | +23.41 | 226 226 | +23.37 |
| uci551 | 4096 | pco_grid | 550 650 | 528 606 | +4.00 | 528 606 | +4.00 |
| uci791 | 4096 | zstd_dict | 301 305 | 247 118 | +17.98 | 248 201 | +17.62 |
| walk (control) | 4096 | pco_grid | 245 849 | 245 550 | +0.12 | 245 550 | +0.12 |
| white (control) | 4096 | pco | 5 494 021 | 5 620 750 | -2.31 | 5 620 750 | -2.31 |

| Block | base | gate |
|---|---|---|
| 256 | median -0.23%, wins 4 of 9 | median -0.40%, wins 4 of 9 |
| 4096 | median +11.68%, wins 7 of 9 | median +11.66%, wins 7 of 9 |

\* Some competitors did not restore this set exactly in N1 (the shared normalisation lost the sign of a zero); it is compared with the exact ones only and is not in the median. Controls (white noise, random walk) are not in the median.
