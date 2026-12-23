# N2 · PRELIMINARY report of series `main`

run_id `f66f738c2e1800c4beea58c0c9aa1a83bddd9d298108d765c1a5f3c27b1350be`. Records: 1221 of 1221 planned; complete configurations: 401 of 407. Competitors: pco, pco_grid, zstd, zstd_dict, openzl, parquet.

## Missing data and errors

- **size or SHA-256 differs between repeats**: 2
  - elec321/tcz2/1024
  - elec321/tczp/1024
- **exactness error**: 9
  - gas322/virtual/0 r1 at verify: ValueError: column name, order or hash mismatch
  - gas322/virtual/0 r2 at verify: ValueError: column name, order or hash mismatch
  - gas322/virtual/0 r3 at verify: ValueError: column name, order or hash mismatch
  - opportunity/virtual/0 r1 at verify: ValueError: bit mismatch column 111, row 96, changed: 653
  - opportunity/virtual/0 r2 at verify: ValueError: bit mismatch column 111, row 96, changed: 653
  - opportunity/virtual/0 r3 at verify: ValueError: bit mismatch column 111, row 96, changed: 653
  - pamap2/virtual/0 r1 at verify: ValueError: bit mismatch column 3, row 1, changed: 30551
  - pamap2/virtual/0 r2 at verify: ValueError: bit mismatch column 3, row 1, changed: 30551
  - pamap2/virtual/0 r3 at verify: ValueError: bit mismatch column 3, row 1, changed: 30551
- **run error**: 3
  - kelmarsh/virtual/0 r1 at read: BinderException: Binder Error: Referenced column "Stator temperature 1 (°C)" not found in FROM clause!
Candidate binding
  - kelmarsh/virtual/0 r2 at read: BinderException: Binder Error: Referenced column "Stator temperature 1 (°C)" not found in FROM clause!
Candidate binding
  - kelmarsh/virtual/0 r3 at read: BinderException: Binder Error: Referenced column "Stator temperature 1 (°C)" not found in FROM clause!
Candidate binding

## Main sample: sets never measured before the freeze: bitbrains, elec321, gas322, gpuz, kelmarsh, mhealth, opportunity, pamap2

| Block | Comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) | Competitors without a complete result (excluded) |
|---:|---|---:|---:|---:|---|---|
| 256 | tcz2 against best competitor | +5.62 | -1.85 | 7 / 1 of 8 | -17.56 (elec321) | — |
| 256 | tcz2_gate against best competitor | +5.59 | -1.88 | 7 / 1 of 8 | -17.59 (elec321) | — |
| 256 | tczp against best competitor | +6.98 | +0.66 | 7 / 1 of 8 | -13.82 (elec321) | — |
| 256 | tczp against tcz2 | +2.12 | +2.47 | 8 / 0 of 8 | +1.00 (gas322) | — |
| 4096 | tcz2 against best competitor | +3.56 | -1.92 | 7 / 1 of 8 | -8.60 (kelmarsh) | — |
| 4096 | tcz2_gate against best competitor | +3.55 | -1.94 | 7 / 1 of 8 | -8.61 (kelmarsh) | — |
| 4096 | tczp against best competitor | +4.00 | -1.57 | 7 / 1 of 8 | -8.07 (kelmarsh) | — |
| 4096 | tczp against tcz2 | +0.47 | +0.35 | 8 / 0 of 8 | +0.09 (elec321) | — |
| 64 | tcz2 against best competitor | +2.94 | -9.68 | 5 / 3 of 8 | -25.27 (elec321) | — |
| 64 | tcz2_gate against best competitor | +2.79 | -9.71 | 5 / 3 of 8 | -25.29 (elec321) | — |
| 64 | tczp against best competitor | +6.38 | -0.84 | 7 / 1 of 8 | -11.54 (elec321) | — |
| 64 | tczp against tcz2 | +5.65 | +8.05 | 8 / 0 of 8 | +1.86 (pamap2) | — |
| 1024 | tcz2 against best competitor | incomplete data | | | | |
| 1024 | tcz2_gate against best competitor | +3.82 | +0.53 | 7 / 1 of 8 | -2.86 (kelmarsh) | — |
| 1024 | tczp against best competitor | incomplete data | | | | |
| 1024 | tczp against tcz2 | incomplete data | | | | |

## All real sets (including elder799, measured before the freeze): bitbrains, elder799, elec321, gas322, gpuz, kelmarsh, mhealth, opportunity, pamap2

| Block | Comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) | Competitors without a complete result (excluded) |
|---:|---|---:|---:|---:|---|---|
| 256 | tcz2 against best competitor | +7.12 | -1.81 | 8 / 1 of 9 | -17.56 (elec321) | — |
| 256 | tcz2_gate against best competitor | +7.08 | -1.84 | 8 / 1 of 9 | -17.59 (elec321) | — |
| 256 | tczp against best competitor | +8.05 | +0.72 | 8 / 1 of 9 | -13.82 (elec321) | — |
| 256 | tczp against tcz2 | +2.15 | +2.48 | 9 / 0 of 9 | +1.00 (gas322) | — |
| 4096 | tcz2 against best competitor | +4.59 | -1.90 | 8 / 1 of 9 | -8.60 (kelmarsh) | — |
| 4096 | tcz2_gate against best competitor | +4.59 | -1.91 | 8 / 1 of 9 | -8.61 (kelmarsh) | — |
| 4096 | tczp against best competitor | +5.39 | -1.54 | 8 / 1 of 9 | -8.07 (kelmarsh) | — |
| 4096 | tczp against tcz2 | +0.49 | +0.35 | 9 / 0 of 9 | +0.09 (elec321) | — |
| 64 | tcz2 against best competitor | +2.85 | -9.70 | 5 / 4 of 9 | -25.27 (elec321) | — |
| 64 | tcz2_gate against best competitor | +2.78 | -9.74 | 5 / 4 of 9 | -25.29 (elec321) | — |
| 64 | tczp against best competitor | +6.01 | -0.85 | 7 / 2 of 9 | -11.54 (elec321) | — |
| 64 | tczp against tcz2 | +6.00 | +8.07 | 9 / 0 of 9 | +1.86 (pamap2) | — |
| 1024 | tcz2 against best competitor | incomplete data | | | | |
| 1024 | tcz2_gate against best competitor | +5.59 | +0.55 | 8 / 1 of 9 | -2.86 (kelmarsh) | — |
| 1024 | tczp against best competitor | incomplete data | | | | |
| 1024 | tczp against tcz2 | incomplete data | | | | |

## Synthetic controls (apart): walk, white

| Block | Comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) | Competitors without a complete result (excluded) |
|---:|---|---:|---:|---:|---|---|
| 256 | tcz2 against best competitor | -9.84 | -1.15 | 0 / 2 of 2 | -19.43 (walk) | — |
| 256 | tcz2_gate against best competitor | -9.84 | -1.15 | 0 / 2 of 2 | -19.43 (walk) | — |
| 256 | tczp against best competitor | +0.55 | -0.00 | 1 / 1 of 2 | -0.06 (white) | — |
| 256 | tczp against tcz2 | +8.71 | +1.13 | 2 / 0 of 2 | +0.19 (white) | — |
| 4096 | tcz2 against best competitor | -1.09 | -2.20 | 1 / 1 of 2 | -2.31 (white) | — |
| 4096 | tcz2_gate against best competitor | -1.09 | -2.20 | 1 / 1 of 2 | -2.31 (white) | — |
| 4096 | tczp against best competitor | +1.15 | -1.95 | 1 / 1 of 2 | -2.24 (white) | — |
| 4096 | tczp against tcz2 | +2.24 | +0.25 | 2 / 0 of 2 | +0.07 (white) | — |
| 64 | tcz2 against best competitor | -16.29 | +3.29 | 1 / 1 of 2 | -38.21 (walk) | — |
| 64 | tcz2_gate against best competitor | -16.29 | +3.29 | 1 / 1 of 2 | -38.21 (walk) | — |
| 64 | tczp against best competitor | +4.22 | +5.99 | 2 / 0 of 2 | +2.23 (walk) | — |
| 64 | tczp against tcz2 | +14.93 | +2.79 | 2 / 0 of 2 | +0.61 (white) | — |
| 1024 | tcz2 against best competitor | -2.82 | -2.36 | 0 / 2 of 2 | -3.32 (walk) | — |
| 1024 | tcz2_gate against best competitor | -2.82 | -2.36 | 0 / 2 of 2 | -3.32 (walk) | — |
| 1024 | tczp against best competitor | +2.13 | -1.71 | 1 / 1 of 2 | -2.10 (white) | — |
| 1024 | tczp against tcz2 | +4.79 | +0.64 | 2 / 0 of 2 | +0.22 (white) | — |

## By set

### Block 256

| Set | Best competitor, B | tcz2, B | tcz2, % | tcz2_gate, B | tcz2_gate, % | tczp, B | tczp, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitbrains | pco_grid 37 602 | 32 149 | +14.50 | 32 199 | +14.37 | 29 528 | +21.47 |
| elder799 * | zstd_dict 426 817 | 385 650 | +9.65 | 386 618 | +9.42 | 355 486 | +16.71 |
| elec321 | pco 43 657 723 | 51 325 208 | -17.56 | 51 337 924 | -17.59 | 49 689 770 | -13.82 |
| gas322 | pco_grid 1 845 476 | 1 714 142 | +7.12 | 1 714 825 | +7.08 | 1 696 943 | +8.05 |
| gpuz | zstd 298 610 | 293 121 | +1.84 | 294 164 | +1.49 | 281 590 | +5.70 |
| kelmarsh | pco_grid 57 613 842 | 53 476 905 | +7.18 | 53 484 573 | +7.17 | 52 360 136 | +9.12 |
| mhealth | pco_grid 3 232 113 | 3 107 741 | +3.85 | 3 112 068 | +3.71 | 3 040 981 | +5.91 |
| opportunity | zstd_dict 8 535 069 | 7 764 621 | +9.03 | 7 766 191 | +9.01 | 7 642 607 | +10.46 |
| pamap2 | pco_grid 5 977 904 | 5 731 945 | +4.11 | 5 733 171 | +4.09 | 5 658 095 | +5.35 |
| walk (control) | zstd 280 412 | 334 899 | -19.43 | 334 899 | -19.43 | 277 173 | +1.16 |
| white (control) | pco 5 701 883 | 5 715 987 | -0.25 | 5 715 987 | -0.25 | 5 705 250 | -0.06 |

### Block 4096

| Set | Best competitor, B | tcz2, B | tcz2, % | tcz2_gate, B | tcz2_gate, % | tczp, B | tczp, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitbrains | pco_grid 22 071 | 21 059 | +4.59 | 21 059 | +4.59 | 20 882 | +5.39 |
| elder799 * | pco_grid 315 033 | 298 402 | +5.28 | 298 402 | +5.28 | 295 290 | +6.27 |
| elec321 | pco_grid 27 113 647 | 26 427 511 | +2.53 | 26 434 199 | +2.51 | 26 404 918 | +2.61 |
| gas322 | zstd 1 857 719 | 1 611 899 | +13.23 | 1 611 936 | +13.23 | 1 606 999 | +13.50 |
| gpuz | zstd 241 292 | 196 930 | +18.39 | 197 137 | +18.30 | 195 961 | +18.79 |
| kelmarsh | openzl 43 964 555 | 47 747 430 | -8.60 | 47 751 748 | -8.61 | 47 514 386 | -8.07 |
| mhealth | pco_grid 2 631 526 | 2 599 968 | +1.20 | 2 600 230 | +1.19 | 2 578 739 | +2.01 |
| opportunity | pco_grid 7 980 939 | 7 026 037 | +11.96 | 7 026 310 | +11.96 | 7 018 212 | +12.06 |
| pamap2 | pco_grid 5 342 935 | 5 239 326 | +1.94 | 5 239 547 | +1.94 | 5 216 052 | +2.37 |
| walk (control) | pco_grid 245 849 | 245 550 | +0.12 | 245 550 | +0.12 | 234 702 | +4.53 |
| white (control) | pco 5 494 021 | 5 620 750 | -2.31 | 5 620 750 | -2.31 | 5 616 909 | -2.24 |

### Block 64

| Set | Best competitor, B | tcz2, B | tcz2, % | tcz2_gate, B | tcz2_gate, % | tczp, B | tczp, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitbrains | zstd 60 742 | 46 455 | +23.52 | 46 490 | +23.46 | 43 666 | +28.11 |
| elder799 * | zstd_dict 479 387 | 565 504 | -17.96 | 567 312 | -18.34 | 494 315 | -3.11 |
| elec321 | pco 64 814 887 | 81 195 342 | -25.27 | 81 204 360 | -25.29 | 72 295 833 | -11.54 |
| gas322 | zstd_dict 2 021 257 | 1 895 136 | +6.24 | 1 895 136 | +6.24 | 1 854 569 | +8.25 |
| gpuz | zstd_dict 404 413 | 463 185 | -14.53 | 465 314 | -15.06 | 397 912 | +1.61 |
| kelmarsh | zstd_dict 61 147 719 | 59 407 158 | +2.85 | 59 429 867 | +2.81 | 56 258 620 | +8.00 |
| mhealth | zstd_dict 3 488 243 | 3 382 724 | +3.02 | 3 391 407 | +2.78 | 3 311 409 | +5.07 |
| opportunity | zstd_dict 9 033 399 | 9 168 257 | -1.49 | 9 176 146 | -1.58 | 8 490 357 | +6.01 |
| pamap2 | zstd_dict 6 473 409 | 6 151 108 | +4.98 | 6 151 389 | +4.97 | 6 036 786 | +6.74 |
| walk (control) | zstd 347 252 | 479 921 | -38.21 | 479 921 | -38.21 | 339 506 | +2.23 |
| white (control) | pco 6 169 736 | 5 822 373 | +5.63 | 5 822 373 | +5.63 | 5 786 924 | +6.20 |

### Block 1024

| Set | Best competitor, B | tcz2, B | tcz2, % | tcz2_gate, B | tcz2_gate, % | tczp, B | tczp, % |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitbrains | pco_grid 27 679 | 25 883 | +6.49 | 25 895 | +6.45 | 24 851 | +10.22 |
| elder799 * | pco_grid 350 232 | 326 671 | +6.73 | 326 759 | +6.70 | 320 574 | +8.47 |
| elec321 | pco 34 951 411 | none | — | 34 376 559 | +1.64 | none | — |
| gas322 | pco_grid 1 746 211 | 1 648 415 | +5.60 | 1 648 638 | +5.59 | 1 645 461 | +5.77 |
| gpuz | zstd 257 709 | 225 726 | +12.41 | 226 370 | +12.16 | 223 137 | +13.42 |
| kelmarsh | openzl 48 759 675 | 50 153 232 | -2.86 | 50 155 722 | -2.86 | 49 787 477 | -2.11 |
| mhealth | pco_grid 2 796 003 | 2 737 090 | +2.11 | 2 738 656 | +2.05 | 2 723 078 | +2.61 |
| opportunity | zstd_dict 8 319 859 | 7 235 304 | +13.04 | 7 236 009 | +13.03 | 7 222 441 | +13.19 |
| pamap2 | pco_grid 5 423 803 | 5 328 223 | +1.76 | 5 329 388 | +1.74 | 5 307 269 | +2.15 |
| walk (control) | zstd 263 595 | 272 355 | -3.32 | 272 355 | -3.32 | 246 834 | +6.36 |
| white (control) | pco 5 549 527 | 5 678 184 | -2.32 | 5 678 184 | -2.32 | 5 665 853 | -2.10 |

\* measured before the protocol was frozen; not in the main sample.

## Cost, Python harness (median of repeats, then median of the main sample)

MB/s is input bytes (8 per value) per second. To archive = training + encoding. Native speed is measured separately.

| Block | Method | Training CPU, s | Training wall, s | Encoding CPU, MB/s | Encoding wall, MB/s | Decoding CPU, MB/s | Decoding wall, MB/s | To archive CPU, s | To archive wall, s | Peak RSS, MiB | Blocks with a pool |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 256 | tcz2 | 2.38 | 2.38 | 0.8 | 0.8 | 12.5 | 12.5 | 18.84 | 18.84 | 1436 | — |
| 256 | tcz2_gate | 2.25 | 2.25 | 0.9 | 0.9 | 12.2 | 12.2 | 18.42 | 18.42 | 1436 | — |
| 256 | tczp | 2.21 | 2.21 | 0.7 | 0.7 | 7.9 | 7.9 | 23.73 | 23.73 | 1236 | 97% |
| 256 | pco | 0.00 | 0.00 | 28.8 | 28.8 | 353.2 | 353.3 | 0.66 | 0.66 | 1236 | — |
| 256 | pco_grid | 0.25 | 0.25 | 5.8 | 5.8 | 127.0 | 127.1 | 3.25 | 3.25 | 1236 | — |
| 256 | zstd | 0.00 | 0.00 | 7.4 | 7.4 | 14.5 | 14.5 | 2.38 | 2.38 | 1236 | — |
| 256 | zstd_dict | 0.36 | 0.36 | 7.2 | 7.2 | 14.1 | 14.1 | 2.88 | 2.88 | 1236 | — |
| 256 | openzl | 0.00 | 0.00 | 31.5 | 31.5 | 242.0 | 242.0 | 0.73 | 0.73 | 1236 | — |
| 256 | parquet | 0.00 | 0.00 | 11.6 | 11.6 | 60.1 | 65.0 | 1.35 | 1.35 | 1236 | — |
| 4096 | tcz2 | 2.29 | 2.29 | 1.8 | 1.8 | 37.6 | 37.6 | 11.15 | 11.15 | 1356 | — |
| 4096 | tcz2_gate | 2.23 | 2.23 | 2.0 | 2.0 | 31.9 | 31.9 | 10.30 | 10.30 | 1357 | — |
| 4096 | tczp | 2.17 | 2.17 | 1.3 | 1.3 | 21.9 | 21.9 | 14.58 | 14.58 | 1236 | 85% |
| 4096 | pco | 0.00 | 0.00 | 102.2 | 102.2 | 796.8 | 797.2 | 0.28 | 0.28 | 1236 | — |
| 4096 | pco_grid | 0.27 | 0.27 | 7.5 | 7.5 | 253.2 | 253.3 | 2.05 | 2.05 | 1236 | — |
| 4096 | zstd | 0.00 | 0.00 | 7.9 | 7.9 | 15.5 | 15.5 | 2.08 | 2.08 | 1236 | — |
| 4096 | zstd_dict | 0.31 | 0.31 | 9.7 | 9.7 | 13.5 | 13.5 | 2.11 | 2.11 | 1236 | — |
| 4096 | openzl | 0.00 | 0.00 | 82.7 | 82.7 | 463.7 | 463.8 | 0.20 | 0.20 | 1236 | — |
| 4096 | parquet | 0.00 | 0.00 | 17.0 | 17.0 | 204.6 | 209.8 | 1.28 | 1.28 | 1236 | — |
| 64 | tcz2 | 2.24 | 2.24 | 0.3 | 0.3 | 3.1 | 3.1 | 44.65 | 44.65 | 1602 | — |
| 64 | tcz2_gate | 2.15 | 2.15 | 0.3 | 0.3 | 3.0 | 3.0 | 43.99 | 43.99 | 1602 | — |
| 64 | tczp | 2.20 | 2.20 | 0.3 | 0.3 | 3.6 | 3.6 | 58.05 | 58.05 | 1365 | 100% |
| 64 | pco | 0.00 | 0.00 | 19.9 | 19.9 | 169.5 | 169.7 | 0.99 | 0.99 | 1236 | — |
| 64 | pco_grid | 0.22 | 0.22 | 4.1 | 4.1 | 50.0 | 50.0 | 4.54 | 4.54 | 1265 | — |
| 64 | zstd | 0.00 | 0.00 | 4.0 | 4.0 | 10.7 | 10.7 | 4.41 | 4.41 | 1236 | — |
| 64 | zstd_dict | 0.31 | 0.31 | 4.1 | 4.1 | 9.2 | 9.2 | 4.64 | 4.64 | 1236 | — |
| 64 | openzl | 0.00 | 0.00 | 26.7 | 26.7 | 99.1 | 99.2 | 0.62 | 0.62 | 1236 | — |
| 64 | parquet | 0.00 | 0.00 | 8.9 | 8.9 | 19.2 | 21.7 | 1.85 | 1.85 | 1463 | — |
| 1024 | tcz2 | 1.50 | 1.50 | 1.6 | 1.6 | 24.5 | 24.5 | 8.78 | 8.78 | 1281 | — |
| 1024 | tcz2_gate | 2.16 | 2.16 | 1.6 | 1.6 | 32.2 | 32.2 | 11.57 | 11.57 | 1376 | — |
| 1024 | tczp | 1.48 | 1.48 | 1.2 | 1.2 | 19.4 | 19.4 | 11.26 | 11.26 | 1236 | 83% |
| 1024 | pco | 0.00 | 0.00 | 54.9 | 54.9 | 585.5 | 585.6 | 0.44 | 0.44 | 1236 | — |
| 1024 | pco_grid | 0.22 | 0.22 | 7.3 | 7.3 | 215.7 | 215.7 | 2.28 | 2.28 | 1236 | — |
| 1024 | zstd | 0.00 | 0.00 | 8.5 | 8.5 | 14.4 | 14.4 | 2.02 | 2.02 | 1236 | — |
| 1024 | zstd_dict | 0.29 | 0.29 | 10.1 | 10.1 | 13.5 | 13.5 | 2.12 | 2.12 | 1236 | — |
| 1024 | openzl | 0.00 | 0.00 | 51.6 | 51.6 | 334.7 | 334.8 | 0.36 | 0.36 | 1236 | — |
| 1024 | parquet | 0.00 | 0.00 | 14.1 | 14.1 | 136.8 | 145.8 | 1.36 | 1.36 | 1236 | — |

Virtual (whole table, no blocks, outside the comparison): bitbrains 92 472 B (repeats 92 471…92 472), elder799 995 805 B (repeats 995 801…995 806), elec321 24 064 687 B (repeats 24 064 685…24 064 687), gas322 incomplete data, gpuz 988 853 B (repeats 988 853…988 854), kelmarsh incomplete data, mhealth 6 916 644 B (repeats 6 916 643…6 916 645), opportunity incomplete data, pamap2 incomplete data, walk 1 311 446 B (repeats 1 311 445…1 311 447), white 8 237 517 B (repeats 8 237 516…8 237 518).

## TCZP acceptance criteria on size (thresholds in PROTOCOL.md)

1. No exactness errors: no.
2. Median against the best competitor at 256 rows > 0: yes (+6.98%).
3. At 4096 rows, median against the best competitor > 0 and against TCZ2 >= -0.25%: yes (+4.00% and +0.47%).
4a. No set of the main sample where TCZP is larger than TCZ2 by more than 1.0% (any block): yes.
4b. No set of the main sample where TCZP is larger than the best exact competitor by more than 10% (256 and 4096 rows): no (elec321@256 -13.82%).
5. Cost: from the native measurement (`experiments.n2.native`), with its thresholds.
6. Independent block reading: a format property, tested separately.

Preliminary report: the criteria are not assessed finally.
