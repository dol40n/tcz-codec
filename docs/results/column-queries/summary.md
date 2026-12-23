Binary `34b83cdbbd84…`, seed 42, groups <= 100, pointer 4 B.

## gpuz: 78 928 rows, 28 columns (time included)

### Block 4096

Whole file: without predictors 261 722 B, with predictors 234 237 B (+10.50% saved). Plan: 5 predictors written, 5 used in at least one block, dropped by the encoder: 0. Plan bytes in the header: 102.
Isolation: records without a predictor, byte-identical 634, different 0; records with a predictor 66. Sum of all fields equals the file size: True. Bit-exact (Rust/Python): without True/True, with True/True.

Dependencies (target <- sources, blocks using them): 12 ← [10, 1, 25, 2] (1); 17 ← [15, 16] (20); 18 ← [17, 1, 26, 22] (6); 19 ← [15, 21, 23] (19); 23 ← [15, 17, 16] (20)

| query | metric | sum without, B | sum with, B | saving, % | queries | lost | median, % | worst, % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| time + 1 channel | a) existing decoder (whole file) | 7 066 494 | 6 324 399 | +10.50 | 27 | 0 (0%) | +10.50 | +10.50 |
| time + 1 channel | b1) walk over record headers, no index | 305 517 | 504 078 | −64.99 | 27 | 25 (93%) | −5.68 | −429.87 |
| time + 1 channel | b2) ideal addressing, free index | 279 358 | 479 415 | −71.61 | 27 | 27 (100%) | −8.54 | −499.48 |
| time + 1 channel | b3) ideal addressing, 4 B per record | 284 238 | 485 235 | −70.71 | 27 | 27 (100%) | −7.52 | −491.55 |
| time + 4 channels | a) existing decoder (whole file) | 26 172 200 | 23 423 700 | +10.50 | 100 | 0 (0%) | +10.50 | +10.50 |
| time + 4 channels | b1) walk over record headers, no index | 3 752 665 | 6 220 412 | −65.76 | 100 | 96 (96%) | −30.94 | −414.33 |
| time + 4 channels | b2) ideal addressing, free index | 3 608 228 | 6 086 773 | −68.69 | 100 | 100 (100%) | −31.75 | −472.15 |
| time + 4 channels | b3) ideal addressing, 4 B per record | 3 656 388 | 6 147 249 | −68.12 | 100 | 100 (100%) | −31.78 | −456.59 |
| time + all channels | a) existing decoder (whole file) | 261 722 | 234 237 | +10.50 | 1 | 0 (0%) | +10.50 | +10.50 |
| time + all channels | b1) walk over record headers, no index | 261 722 | 234 237 | +10.50 | 1 | 0 (0%) | +10.50 | +10.50 |
| time + all channels | b2) ideal addressing, free index | 261 678 | 234 196 | +10.50 | 1 | 0 (0%) | +10.50 | +10.50 |
| time + all channels | b3) ideal addressing, 4 B per record | 264 478 | 236 996 | +10.39 | 1 | 0 (0%) | +10.39 | +10.39 |

Example: columns [0, 23]; with predictors these channels are also needed: [15, 16, 17]. Ideal addressing: 11 854 to 71 062 B (−499.48%), header walk: 13 731 to 72 756 B, records 60 to 120.

### Block 256

Whole file: without predictors 381 061 B, with predictors 352 130 B (+7.59% saved). Plan: 5 predictors written, 5 used in at least one block, dropped by the encoder: 0. Plan bytes in the header: 102.
Isolation: records without a predictor, byte-identical 9572, different 0; records with a predictor 1243. Sum of all fields equals the file size: True. Bit-exact (Rust/Python): without True/True, with True/True.

Dependencies (target <- sources, blocks using them): 12 ← [10, 1, 25, 2] (25); 17 ← [15, 16] (309); 18 ← [17, 1, 26, 22] (309); 19 ← [15, 21, 23] (291); 23 ← [15, 17, 16] (309)

| query | metric | sum without, B | sum with, B | saving, % | queries | lost | median, % | worst, % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| time + 1 channel | a) existing decoder (whole file) | 10 288 647 | 9 507 510 | +7.59 | 27 | 0 (0%) | +7.59 | +7.59 |
| time + 1 channel | b1) walk over record headers, no index | 981 602 | 1 294 633 | −31.89 | 27 | 25 (93%) | −0.64 | −184.15 |
| time + 1 channel | b2) ideal addressing, free index | 608 957 | 941 944 | −54.68 | 27 | 27 (100%) | −0.93 | −337.90 |
| time + 1 channel | b3) ideal addressing, 4 B per record | 684 353 | 1 037 156 | −51.55 | 27 | 27 (100%) | −0.76 | −318.41 |
| time + 4 channels | a) existing decoder (whole file) | 38 106 100 | 35 213 000 | +7.59 | 100 | 0 (0%) | +7.59 | +7.59 |
| time + 4 channels | b1) walk over record headers, no index | 8 041 600 | 12 109 612 | −50.59 | 100 | 96 (96%) | −33.86 | −173.31 |
| time + 4 channels | b2) ideal addressing, free index | 6 026 030 | 10 266 411 | −70.37 | 100 | 100 (100%) | −43.56 | −286.37 |
| time + 4 channels | b3) ideal addressing, 4 B per record | 6 770 102 | 11 267 787 | −66.43 | 100 | 100 (100%) | −42.79 | −255.92 |
| time + all channels | a) existing decoder (whole file) | 381 061 | 352 130 | +7.59 | 1 | 0 (0%) | +7.59 | +7.59 |
| time + all channels | b1) walk over record headers, no index | 381 061 | 352 130 | +7.59 | 1 | 0 (0%) | +7.59 | +7.59 |
| time + all channels | b2) ideal addressing, free index | 380 443 | 351 512 | +7.60 | 1 | 0 (0%) | +7.60 | +7.60 |
| time + all channels | b3) ideal addressing, 4 B per record | 423 703 | 394 772 | +6.83 | 1 | 0 (0%) | +6.83 | +6.83 |

Example: columns [0, 19]; with predictors these channels are also needed: [15, 16, 17, 21, 23]. Ideal addressing: 30 726 to 134 549 B (−337.90%), header walk: 54 716 to 155 478 B, records 927 to 2382.

## psm: 132 481 rows, 26 columns (time included)

### Block 4096

Whole file: without predictors 10 858 459 B, with predictors 10 807 656 B (+0.47% saved). Plan: 4 predictors written, 4 used in at least one block, dropped by the encoder: 0. Plan bytes in the header: 64.
Isolation: records without a predictor, byte-identical 1221, different 0; records with a predictor 132. Sum of all fields equals the file size: True. Bit-exact (Rust/Python): without True/True, with True/True.

Dependencies (target <- sources, blocks using them): 9 ← [10] (33); 11 ← [9, 15] (33); 13 ← [14] (33); 14 ← [15] (33)

| query | metric | sum without, B | sum with, B | saving, % | queries | lost | median, % | worst, % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| time + 1 channel | a) existing decoder (whole file) | 271 461 475 | 270 191 400 | +0.47 | 25 | 0 (0%) | +0.47 | +0.47 |
| time + 1 channel | b1) walk over record headers, no index | 10 941 017 | 13 411 384 | −22.58 | 25 | 25 (100%) | −0.04 | −113.35 |
| time + 1 channel | b2) ideal addressing, free index | 10 882 120 | 13 353 195 | −22.71 | 25 | 25 (100%) | −0.04 | −113.83 |
| time + 1 channel | b3) ideal addressing, 4 B per record | 10 890 700 | 13 362 699 | −22.70 | 25 | 25 (100%) | −0.04 | −113.81 |
| time + 4 channels | a) existing decoder (whole file) | 1 085 845 900 | 1 080 765 600 | +0.47 | 100 | 0 (0%) | +0.47 | +0.47 |
| time + 4 channels | b1) walk over record headers, no index | 189 955 361 | 228 563 644 | −20.32 | 100 | 99 (99%) | −15.95 | −79.45 |
| time + 4 channels | b2) ideal addressing, free index | 189 658 299 | 228 277 952 | −20.36 | 100 | 99 (99%) | −15.97 | −79.70 |
| time + 4 channels | b3) ideal addressing, 4 B per record | 189 761 259 | 228 395 432 | −20.36 | 100 | 99 (99%) | −15.97 | −79.66 |
| time + all channels | a) existing decoder (whole file) | 10 858 459 | 10 807 656 | +0.47 | 1 | 0 (0%) | +0.47 | +0.47 |
| time + all channels | b1) walk over record headers, no index | 10 858 459 | 10 807 656 | +0.47 | 1 | 0 (0%) | +0.47 | +0.47 |
| time + all channels | b2) ideal addressing, free index | 10 858 360 | 10 807 557 | +0.47 | 1 | 0 (0%) | +0.47 | +0.47 |
| time + all channels | b3) ideal addressing, 4 B per record | 10 863 772 | 10 812 969 | +0.47 | 1 | 0 (0%) | +0.47 | +0.47 |

Example: columns [0, 11]; with predictors these channels are also needed: [9, 10, 15]. Ideal addressing: 824 090 to 1 762 159 B (−113.83%), header walk: 827 337 to 1 765 103 B, records 132 to 231.

### Block 256

Whole file: without predictors 11 705 313 B, with predictors 11 639 694 B (+0.56% saved). Plan: 4 predictors written, 4 used in at least one block, dropped by the encoder: 0. Plan bytes in the header: 64.
Isolation: records without a predictor, byte-identical 19170, different 0; records with a predictor 2068. Sum of all fields equals the file size: True. Bit-exact (Rust/Python): without True/True, with True/True.

Dependencies (target <- sources, blocks using them): 9 ← [10] (518); 11 ← [9, 15] (517); 13 ← [14] (518); 14 ← [15] (515)

| query | metric | sum without, B | sum with, B | saving, % | queries | lost | median, % | worst, % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| time + 1 channel | a) existing decoder (whole file) | 292 632 825 | 290 992 350 | +0.56 | 25 | 0 (0%) | +0.56 | +0.56 |
| time + 1 channel | b1) walk over record headers, no index | 12 906 117 | 15 384 689 | −19.20 | 25 | 25 (100%) | −0.03 | −105.29 |
| time + 1 channel | b2) ideal addressing, free index | 12 029 464 | 14 517 333 | −20.68 | 25 | 25 (100%) | −0.03 | −111.94 |
| time + 1 channel | b3) ideal addressing, 4 B per record | 12 164 144 | 14 666 481 | −20.57 | 25 | 25 (100%) | −0.03 | −111.58 |
| time + 4 channels | a) existing decoder (whole file) | 1 170 531 300 | 1 163 969 400 | +0.56 | 100 | 0 (0%) | +0.56 | +0.56 |
| time + 4 channels | b1) walk over record headers, no index | 208 088 792 | 246 736 749 | −18.57 | 100 | 99 (99%) | −14.73 | −67.90 |
| time + 4 channels | b2) ideal addressing, free index | 203 622 850 | 242 441 369 | −19.06 | 100 | 99 (99%) | −15.08 | −70.71 |
| time + 4 channels | b3) ideal addressing, 4 B per record | 205 239 010 | 244 284 945 | −19.02 | 100 | 99 (99%) | −15.06 | −70.34 |
| time + all channels | a) existing decoder (whole file) | 11 705 313 | 11 639 694 | +0.56 | 1 | 0 (0%) | +0.56 | +0.56 |
| time + all channels | b1) walk over record headers, no index | 11 705 313 | 11 639 694 | +0.56 | 1 | 0 (0%) | +0.56 | +0.56 |
| time + all channels | b2) ideal addressing, free index | 11 703 760 | 11 638 141 | +0.56 | 1 | 0 (0%) | +0.56 | +0.56 |
| time + all channels | b3) ideal addressing, 4 B per record | 11 788 712 | 11 723 093 | +0.56 | 1 | 0 (0%) | +0.56 | +0.56 |

Example: columns [0, 11]; with predictors these channels are also needed: [9, 10, 15]. Ideal addressing: 847 187 to 1 795 506 B (−111.94%), header walk: 896 227 to 1 839 893 B, records 2072 to 3623.

## h100: skipped: reduced fingerprint mismatch

