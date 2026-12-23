# N2 · PRELIMINARY report of series `train_classes`

run_id `25082f8390dc46cca41ef6b666b95e9da255582ceafe5e5d22893b50fb7909d3`. Records: 132 of 132 planned; complete configurations: 43 of 44. Competitors: pco, pco_grid, zstd, zstd_dict, openzl, parquet.

## Missing data and errors

- **size or SHA-256 differs between repeats**: 1
  - elec321/tczp_train/1024
- **main series incomplete**: 3
  - size or SHA-256 differs between repeats: 2
  - exactness error: 9
  - run error: 3

## Main sample: sets never measured before the freeze: bitbrains, elec321, gas322, gpuz, kelmarsh, mhealth, opportunity, pamap2

| Block | Comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) | Competitors without a complete result (excluded) |
|---:|---|---:|---:|---:|---|---|
| 256 | tczp_train against best competitor | +7.42 | -0.62 | 7 / 1 of 8 | -15.82 (elec321) | — |
| 256 | tczp_train against tczp | -0.42 | -1.29 | 3 / 5 of 8 | -2.18 (bitbrains) | — |
| 256 | tczp_train against tcz2 | +1.47 | +1.21 | 8 / 0 of 8 | +0.84 (kelmarsh) | — |
| 4096 | tczp_train against best competitor | +3.90 | -1.55 | 7 / 1 of 8 | -8.00 (kelmarsh) | — |
| 4096 | tczp_train against tczp | -0.01 | +0.02 | 3 / 4 of 8 | -0.17 (bitbrains) | — |
| 4096 | tczp_train against tcz2 | +0.49 | +0.37 | 8 / 0 of 8 | +0.04 (elec321) | — |
| 64 | tczp_train against best competitor | +6.38 | -1.60 | 7 / 1 of 8 | -12.59 (elec321) | — |
| 64 | tczp_train against tczp | -0.21 | -0.75 | 3 / 5 of 8 | -2.05 (bitbrains) | — |
| 64 | tczp_train against tcz2 | +4.33 | +7.37 | 8 / 0 of 8 | +1.79 (mhealth) | — |
| 1024 | tczp_train against best competitor | incomplete data | | | | |
| 1024 | tczp_train against tczp | incomplete data | | | | |
| 1024 | tczp_train against tcz2 | incomplete data | | | | |

## All real sets (including elder799, measured before the freeze): bitbrains, elder799, elec321, gas322, gpuz, kelmarsh, mhealth, opportunity, pamap2

| Block | Comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) | Competitors without a complete result (excluded) |
|---:|---|---:|---:|---:|---|---|
| 256 | tczp_train against best competitor | +7.96 | -0.56 | 8 / 1 of 9 | -15.82 (elec321) | — |
| 256 | tczp_train against tczp | -0.11 | -1.28 | 4 / 5 of 9 | -2.18 (bitbrains) | — |
| 256 | tczp_train against tcz2 | +1.47 | +1.23 | 9 / 0 of 9 | +0.84 (kelmarsh) | — |
| 4096 | tczp_train against best competitor | +5.23 | -1.52 | 8 / 1 of 9 | -8.00 (kelmarsh) | — |
| 4096 | tczp_train against tczp | -0.02 | +0.02 | 3 / 5 of 9 | -0.81 (elder799) | — |
| 4096 | tczp_train against tcz2 | +0.48 | +0.37 | 9 / 0 of 9 | +0.04 (elec321) | — |
| 64 | tczp_train against best competitor | +5.92 | -1.59 | 8 / 1 of 9 | -12.59 (elec321) | — |
| 64 | tczp_train against tczp | -0.10 | -0.73 | 4 / 5 of 9 | -2.05 (bitbrains) | — |
| 64 | tczp_train against tcz2 | +4.58 | +7.40 | 9 / 0 of 9 | +1.79 (mhealth) | — |
| 1024 | tczp_train against best competitor | incomplete data | | | | |
| 1024 | tczp_train against tczp | incomplete data | | | | |
| 1024 | tczp_train against tcz2 | incomplete data | | | | |

## Synthetic controls (apart): walk, white

| Block | Comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) | Competitors without a complete result (excluded) |
|---:|---|---:|---:|---:|---|---|
| 256 | tczp_train against best competitor | +0.55 | -0.01 | 1 / 1 of 2 | -0.06 (white) | — |
| 256 | tczp_train against tczp | -0.00 | -0.01 | 0 / 1 of 2 | -0.01 (white) | — |
| 256 | tczp_train against tcz2 | +8.71 | +1.13 | 2 / 0 of 2 | +0.18 (white) | — |
| 4096 | tczp_train against best competitor | -1.10 | -2.21 | 1 / 1 of 2 | -2.31 (white) | — |
| 4096 | tczp_train against tczp | -2.35 | -0.25 | 0 / 2 of 2 | -4.64 (walk) | — |
| 4096 | tczp_train against tcz2 | -0.01 | -0.00 | 0 / 2 of 2 | -0.01 (walk) | — |
| 64 | tczp_train against best competitor | +4.20 | +5.95 | 2 / 0 of 2 | +2.23 (walk) | — |
| 64 | tczp_train against tczp | -0.02 | -0.04 | 0 / 1 of 2 | -0.04 (white) | — |
| 64 | tczp_train against tcz2 | +14.91 | +2.75 | 2 / 0 of 2 | +0.57 (white) | — |
| 1024 | tczp_train against best competitor | +1.95 | -1.91 | 1 / 1 of 2 | -2.30 (white) | — |
| 1024 | tczp_train against tczp | -0.18 | -0.20 | 0 / 2 of 2 | -0.20 (white) | — |
| 1024 | tczp_train against tcz2 | +4.62 | +0.44 | 2 / 0 of 2 | +0.02 (white) | — |

## By set

### Block 256

| Set | Best competitor, B | tczp_train, B | tczp_train, % | tczp, B | tczp, % | tcz2, B | tcz2, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitbrains | pco_grid 37 602 | 30 173 | +19.76 | 29 528 | +21.47 | 32 149 | +14.50 |
| elder799 * | zstd_dict 426 817 | 348 796 | +18.28 | 355 486 | +16.71 | 385 650 | +9.65 |
| elec321 | pco 43 657 723 | 50 562 505 | -15.82 | 49 689 770 | -13.82 | 51 325 208 | -17.56 |
| gas322 | pco_grid 1 845 476 | 1 696 857 | +8.05 | 1 696 943 | +8.05 | 1 714 142 | +7.12 |
| gpuz | zstd 298 610 | 278 064 | +6.88 | 281 590 | +5.70 | 293 121 | +1.84 |
| kelmarsh | pco_grid 57 613 842 | 53 026 121 | +7.96 | 52 360 136 | +9.12 | 53 476 905 | +7.18 |
| mhealth | pco_grid 3 232 113 | 3 063 045 | +5.23 | 3 040 981 | +5.91 | 3 107 741 | +3.85 |
| opportunity | zstd_dict 8 535 069 | 7 650 700 | +10.36 | 7 642 607 | +10.46 | 7 764 621 | +9.03 |
| pamap2 | pco_grid 5 977 904 | 5 647 531 | +5.53 | 5 658 095 | +5.35 | 5 731 945 | +4.11 |
| walk (control) | zstd 280 412 | 277 173 | +1.16 | 277 173 | +1.16 | 334 899 | -19.43 |
| white (control) | pco 5 701 883 | 5 705 587 | -0.06 | 5 705 250 | -0.06 | 5 715 987 | -0.25 |

### Block 4096

| Set | Best competitor, B | tczp_train, B | tczp_train, % | tczp, B | tczp, % | tcz2, B | tcz2, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitbrains | pco_grid 22 071 | 20 917 | +5.23 | 20 882 | +5.39 | 21 059 | +4.59 |
| elder799 * | pco_grid 315 033 | 297 682 | +5.51 | 295 290 | +6.27 | 298 402 | +5.28 |
| elec321 | pco_grid 27 113 647 | 26 417 525 | +2.57 | 26 404 918 | +2.61 | 26 427 511 | +2.53 |
| gas322 | zstd 1 857 719 | 1 606 451 | +13.53 | 1 606 999 | +13.50 | 1 611 899 | +13.23 |
| gpuz | zstd 241 292 | 195 961 | +18.79 | 195 961 | +18.79 | 196 930 | +18.39 |
| kelmarsh | openzl 43 964 555 | 47 480 175 | -8.00 | 47 514 386 | -8.07 | 47 747 430 | -8.60 |
| mhealth | pco_grid 2 631 526 | 2 579 483 | +1.98 | 2 578 739 | +2.01 | 2 599 968 | +1.20 |
| opportunity | pco_grid 7 980 939 | 7 019 857 | +12.04 | 7 018 212 | +12.06 | 7 026 037 | +11.96 |
| pamap2 | pco_grid 5 342 935 | 5 214 278 | +2.41 | 5 216 052 | +2.37 | 5 239 326 | +1.94 |
| walk (control) | pco_grid 245 849 | 245 585 | +0.11 | 234 702 | +4.53 | 245 550 | +0.12 |
| white (control) | pco 5 494 021 | 5 620 861 | -2.31 | 5 616 909 | -2.24 | 5 620 750 | -2.31 |

### Block 64

| Set | Best competitor, B | tczp_train, B | tczp_train, % | tczp, B | tczp, % | tcz2, B | tcz2, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitbrains | zstd 60 742 | 44 563 | +26.64 | 43 666 | +28.11 | 46 455 | +23.52 |
| elder799 * | zstd_dict 479 387 | 474 675 | +0.98 | 494 315 | -3.11 | 565 504 | -17.96 |
| elec321 | pco 64 814 887 | 72 977 405 | -12.59 | 72 295 833 | -11.54 | 81 195 342 | -25.27 |
| gas322 | zstd_dict 2 021 257 | 1 848 747 | +8.53 | 1 854 569 | +8.25 | 1 895 136 | +6.24 |
| gpuz | zstd_dict 404 413 | 389 801 | +3.61 | 397 912 | +1.61 | 463 185 | -14.53 |
| kelmarsh | zstd_dict 61 147 719 | 56 687 259 | +7.29 | 56 258 620 | +8.00 | 59 407 158 | +2.85 |
| mhealth | zstd_dict 3 488 243 | 3 322 152 | +4.76 | 3 311 409 | +5.07 | 3 382 724 | +3.02 |
| opportunity | zstd_dict 9 033 399 | 8 498 429 | +5.92 | 8 490 357 | +6.01 | 9 168 257 | -1.49 |
| pamap2 | zstd_dict 6 473 409 | 6 030 919 | +6.84 | 6 036 786 | +6.74 | 6 151 108 | +4.98 |
| walk (control) | zstd 347 252 | 339 506 | +2.23 | 339 506 | +2.23 | 479 921 | -38.21 |
| white (control) | pco 6 169 736 | 5 789 409 | +6.16 | 5 786 924 | +6.20 | 5 822 373 | +5.63 |

### Block 1024

| Set | Best competitor, B | tczp_train, B | tczp_train, % | tczp, B | tczp, % | tcz2, B | tcz2, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitbrains | pco_grid 27 679 | 24 688 | +10.81 | 24 851 | +10.22 | 25 883 | +6.49 |
| elder799 * | pco_grid 350 232 | 321 865 | +8.10 | 320 574 | +8.47 | 326 671 | +6.73 |
| elec321 | pco 34 951 411 | none | — | none | — | none | — |
| gas322 | pco_grid 1 746 211 | 1 644 556 | +5.82 | 1 645 461 | +5.77 | 1 648 415 | +5.60 |
| gpuz | zstd 257 709 | 222 912 | +13.50 | 223 137 | +13.42 | 225 726 | +12.41 |
| kelmarsh | openzl 48 759 675 | 49 924 569 | -2.39 | 49 787 477 | -2.11 | 50 153 232 | -2.86 |
| mhealth | pco_grid 2 796 003 | 2 712 060 | +3.00 | 2 723 078 | +2.61 | 2 737 090 | +2.11 |
| opportunity | zstd_dict 8 319 859 | 7 225 098 | +13.16 | 7 222 441 | +13.19 | 7 235 304 | +13.04 |
| pamap2 | pco_grid 5 423 803 | 5 305 054 | +2.19 | 5 307 269 | +2.15 | 5 328 223 | +1.76 |
| walk (control) | zstd 263 595 | 247 233 | +6.21 | 246 834 | +6.36 | 272 355 | -3.32 |
| white (control) | pco 5 549 527 | 5 677 183 | -2.30 | 5 665 853 | -2.10 | 5 678 184 | -2.32 |

\* measured before the protocol was frozen; not in the main sample.

## Cost, Python harness (median of repeats, then median of the main sample)

MB/s is input bytes (8 per value) per second. To archive = training + encoding. Native speed is measured separately.

| Block | Method | Training CPU, s | Training wall, s | Encoding CPU, MB/s | Encoding wall, MB/s | Decoding CPU, MB/s | Decoding wall, MB/s | To archive CPU, s | To archive wall, s | Peak RSS, MiB | Blocks with a pool |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 256 | tczp_train | 3.00 | 3.00 | 0.7 | 0.7 | 11.4 | 11.4 | 23.92 | 23.92 | 1236 | 98% |
| 256 | tczp | 2.21 | 2.21 | 0.7 | 0.7 | 7.9 | 7.9 | 23.73 | 23.73 | 1236 | 97% |
| 256 | tcz2 | 2.38 | 2.38 | 0.8 | 0.8 | 12.5 | 12.5 | 18.84 | 18.84 | 1436 | — |
| 256 | pco | 0.00 | 0.00 | 28.8 | 28.8 | 353.2 | 353.3 | 0.66 | 0.66 | 1236 | — |
| 256 | pco_grid | 0.25 | 0.25 | 5.8 | 5.8 | 127.0 | 127.1 | 3.25 | 3.25 | 1236 | — |
| 256 | zstd | 0.00 | 0.00 | 7.4 | 7.4 | 14.5 | 14.5 | 2.38 | 2.38 | 1236 | — |
| 256 | zstd_dict | 0.36 | 0.36 | 7.2 | 7.2 | 14.1 | 14.1 | 2.88 | 2.88 | 1236 | — |
| 256 | openzl | 0.00 | 0.00 | 31.5 | 31.5 | 242.0 | 242.0 | 0.73 | 0.73 | 1236 | — |
| 256 | parquet | 0.00 | 0.00 | 11.6 | 11.6 | 60.1 | 65.0 | 1.35 | 1.35 | 1236 | — |
| 4096 | tczp_train | 2.72 | 2.72 | 1.5 | 1.5 | 27.5 | 27.5 | 14.36 | 14.36 | 1236 | 83% |
| 4096 | tczp | 2.17 | 2.17 | 1.3 | 1.3 | 21.9 | 21.9 | 14.58 | 14.58 | 1236 | 85% |
| 4096 | tcz2 | 2.29 | 2.29 | 1.8 | 1.8 | 37.6 | 37.6 | 11.15 | 11.15 | 1356 | — |
| 4096 | pco | 0.00 | 0.00 | 102.2 | 102.2 | 796.8 | 797.2 | 0.28 | 0.28 | 1236 | — |
| 4096 | pco_grid | 0.27 | 0.27 | 7.5 | 7.5 | 253.2 | 253.3 | 2.05 | 2.05 | 1236 | — |
| 4096 | zstd | 0.00 | 0.00 | 7.9 | 7.9 | 15.5 | 15.5 | 2.08 | 2.08 | 1236 | — |
| 4096 | zstd_dict | 0.31 | 0.31 | 9.7 | 9.7 | 13.5 | 13.5 | 2.11 | 2.11 | 1236 | — |
| 4096 | openzl | 0.00 | 0.00 | 82.7 | 82.7 | 463.7 | 463.8 | 0.20 | 0.20 | 1236 | — |
| 4096 | parquet | 0.00 | 0.00 | 17.0 | 17.0 | 204.6 | 209.8 | 1.28 | 1.28 | 1236 | — |
| 64 | tczp_train | 3.71 | 3.71 | 0.3 | 0.3 | 4.4 | 4.4 | 55.98 | 55.98 | 1236 | 100% |
| 64 | tczp | 2.20 | 2.20 | 0.3 | 0.3 | 3.6 | 3.6 | 58.05 | 58.05 | 1365 | 100% |
| 64 | tcz2 | 2.24 | 2.24 | 0.3 | 0.3 | 3.1 | 3.1 | 44.65 | 44.65 | 1602 | — |
| 64 | pco | 0.00 | 0.00 | 19.9 | 19.9 | 169.5 | 169.7 | 0.99 | 0.99 | 1236 | — |
| 64 | pco_grid | 0.22 | 0.22 | 4.1 | 4.1 | 50.0 | 50.0 | 4.54 | 4.54 | 1265 | — |
| 64 | zstd | 0.00 | 0.00 | 4.0 | 4.0 | 10.7 | 10.7 | 4.41 | 4.41 | 1236 | — |
| 64 | zstd_dict | 0.31 | 0.31 | 4.1 | 4.1 | 9.2 | 9.2 | 4.64 | 4.64 | 1236 | — |
| 64 | openzl | 0.00 | 0.00 | 26.7 | 26.7 | 99.1 | 99.2 | 0.62 | 0.62 | 1236 | — |
| 64 | parquet | 0.00 | 0.00 | 8.9 | 8.9 | 19.2 | 21.7 | 1.85 | 1.85 | 1463 | — |
| 1024 | tczp_train | 1.84 | 1.84 | 1.3 | 1.3 | 20.8 | 20.8 | 10.76 | 10.76 | 1236 | 83% |
| 1024 | tczp | 1.48 | 1.48 | 1.2 | 1.2 | 19.4 | 19.4 | 11.26 | 11.26 | 1236 | 83% |
| 1024 | tcz2 | 1.50 | 1.50 | 1.6 | 1.6 | 24.5 | 24.5 | 8.78 | 8.78 | 1281 | — |
| 1024 | pco | 0.00 | 0.00 | 54.9 | 54.9 | 585.5 | 585.6 | 0.44 | 0.44 | 1236 | — |
| 1024 | pco_grid | 0.22 | 0.22 | 7.3 | 7.3 | 215.7 | 215.7 | 2.28 | 2.28 | 1236 | — |
| 1024 | zstd | 0.00 | 0.00 | 8.5 | 8.5 | 14.4 | 14.4 | 2.02 | 2.02 | 1236 | — |
| 1024 | zstd_dict | 0.29 | 0.29 | 10.1 | 10.1 | 13.5 | 13.5 | 2.12 | 2.12 | 1236 | — |
| 1024 | openzl | 0.00 | 0.00 | 51.6 | 51.6 | 334.7 | 334.8 | 0.36 | 0.36 | 1236 | — |
| 1024 | parquet | 0.00 | 0.00 | 14.1 | 14.1 | 136.8 | 145.8 | 1.36 | 1.36 | 1236 | — |
