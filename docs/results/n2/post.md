# N2: independent post-analysis

run_id `f66f738c2e1800c4beea58c0c9aa1a83bddd9d298108d765c1a5f3c27b1350be`, series `main`: records 1221, planned 1221; configurations planned 407 recorded 407.
Completeness: every configuration is present with exactly repeats 1-3, no duplicates or extras.
Outcomes by method: openzl exact 132; parquet exact 132; pco exact 132; pco_grid exact 132; tcz2 exact 132; tcz2_gate exact 132; tczp exact 132; virtual error: read 3; virtual error: verify 9; virtual exact 21; zstd exact 132; zstd_dict exact 132.
Deterministic methods with different archives between repeats: elec321/tczp/1024: repeat 1 34 094 250 B, repeat 2 34 094 250 B, repeat 3 34 094 151 B; elec321/tcz2/1024: repeat 1 34 367 112 B, repeat 2 34 367 211 B, repeat 3 34 367 112 B.

Supplementary series:
run_id `25082f8390dc46cca41ef6b666b95e9da255582ceafe5e5d22893b50fb7909d3`, series `train_classes`: records 132, planned 132; configurations planned 44 recorded 44.
Completeness: every configuration is present with exactly repeats 1-3, no duplicates or extras.
Outcomes by method: tczp_train exact 132.
Deterministic methods with different archives between repeats: elec321/tczp_train/1024: repeat 1 34 161 971 B, repeat 2 34 162 070 B, repeat 3 34 162 070 B.

If the size varied between repeats, the comparison takes the largest one seen (the worst for TCZ); the "smaller size" row shows the sensitivity.

## Main sample (8 sets)

| Block, comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) |
|---|---:|---:|---:|---|
| 256: tczp against best competitor | +6.98 | +0.66 | 7 / 1 | -13.82 (elec321) |
| 256: tcz2 against best competitor | +5.62 | -1.85 | 7 / 1 | -17.56 (elec321) |
| 256: tcz2_gate against best competitor | +5.59 | -1.88 | 7 / 1 | -17.59 (elec321) |
| 256: tczp against tcz2 | +2.12 | +2.47 | 8 / 0 | +1.00 (gas322) |
| 256: tczp_train against best competitor | +7.42 | -0.62 | 7 / 1 | -15.82 (elec321) |
| 256: tczp_train against tczp | -0.42 | -1.29 | 3 / 5 | -2.18 (bitbrains) |
| 256: tczp_train against tcz2 | +1.47 | +1.21 | 8 / 0 | +0.84 (kelmarsh) |
| 4096: tczp against best competitor | +4.00 | -1.57 | 7 / 1 | -8.07 (kelmarsh) |
| 4096: tcz2 against best competitor | +3.56 | -1.92 | 7 / 1 | -8.60 (kelmarsh) |
| 4096: tcz2_gate against best competitor | +3.55 | -1.94 | 7 / 1 | -8.61 (kelmarsh) |
| 4096: tczp against tcz2 | +0.47 | +0.35 | 8 / 0 | +0.09 (elec321) |
| 4096: tczp_train against best competitor | +3.90 | -1.55 | 7 / 1 | -8.00 (kelmarsh) |
| 4096: tczp_train against tczp | -0.01 | +0.02 | 3 / 4 | -0.17 (bitbrains) |
| 4096: tczp_train against tcz2 | +0.49 | +0.37 | 8 / 0 | +0.04 (elec321) |
| 64: tczp against best competitor | +6.38 | -0.84 | 7 / 1 | -11.54 (elec321) |
| 64: tcz2 against best competitor | +2.94 | -9.68 | 5 / 3 | -25.27 (elec321) |
| 64: tcz2_gate against best competitor | +2.79 | -9.71 | 5 / 3 | -25.29 (elec321) |
| 64: tczp against tcz2 | +5.65 | +8.05 | 8 / 0 | +1.86 (pamap2) |
| 64: tczp_train against best competitor | +6.38 | -1.60 | 7 / 1 | -12.59 (elec321) |
| 64: tczp_train against tczp | -0.21 | -0.75 | 3 / 5 | -2.05 (bitbrains) |
| 64: tczp_train against tcz2 | +4.33 | +7.37 | 8 / 0 | +1.79 (mhealth) |
| 1024: tczp against best competitor | +4.19 | +1.22 | 7 / 1 | -2.11 (kelmarsh) |
| 1024: tczp against best competitor (smaller size) | +4.19 | +1.22 | 7 / 1 | -2.11 (kelmarsh) |
| 1024: tcz2 against best competitor | +3.85 | +0.55 | 7 / 1 | -2.86 (kelmarsh) |
| 1024: tcz2 against best competitor (smaller size) | +3.85 | +0.55 | 7 / 1 | -2.86 (kelmarsh) |
| 1024: tcz2_gate against best competitor | +3.82 | +0.53 | 7 / 1 | -2.86 (kelmarsh) |
| 1024: tczp against tcz2 | +0.62 | +0.68 | 8 / 0 | +0.18 (opportunity) |
| 1024: tczp against tcz2 (smaller size) | +0.62 | +0.68 | 8 / 0 | +0.18 (opportunity) |
| 1024: tczp_train against best competitor | +4.41 | +1.03 | 7 / 1 | -2.39 (kelmarsh) |
| 1024: tczp_train against best competitor (smaller size) | +4.41 | +1.03 | 7 / 1 | -2.39 (kelmarsh) |
| 1024: tczp_train against tczp | +0.05 | -0.19 | 5 / 3 | -0.28 (kelmarsh) |
| 1024: tczp_train against tczp (smaller size) | +0.05 | -0.19 | 5 / 3 | -0.28 (kelmarsh) |
| 1024: tczp_train against tcz2 | +0.53 | +0.49 | 8 / 0 | +0.14 (opportunity) |
| 1024: tczp_train against tcz2 (smaller size) | +0.53 | +0.49 | 8 / 0 | +0.14 (opportunity) |

## All 9 real sets

| Block, comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) |
|---|---:|---:|---:|---|
| 256: tczp against best competitor | +8.05 | +0.72 | 8 / 1 | -13.82 (elec321) |
| 256: tcz2 against best competitor | +7.12 | -1.81 | 8 / 1 | -17.56 (elec321) |
| 256: tcz2_gate against best competitor | +7.08 | -1.84 | 8 / 1 | -17.59 (elec321) |
| 256: tczp against tcz2 | +2.15 | +2.48 | 9 / 0 | +1.00 (gas322) |
| 256: tczp_train against best competitor | +7.96 | -0.56 | 8 / 1 | -15.82 (elec321) |
| 256: tczp_train against tczp | -0.11 | -1.28 | 4 / 5 | -2.18 (bitbrains) |
| 256: tczp_train against tcz2 | +1.47 | +1.23 | 9 / 0 | +0.84 (kelmarsh) |
| 4096: tczp against best competitor | +5.39 | -1.54 | 8 / 1 | -8.07 (kelmarsh) |
| 4096: tcz2 against best competitor | +4.59 | -1.90 | 8 / 1 | -8.60 (kelmarsh) |
| 4096: tcz2_gate against best competitor | +4.59 | -1.91 | 8 / 1 | -8.61 (kelmarsh) |
| 4096: tczp against tcz2 | +0.49 | +0.35 | 9 / 0 | +0.09 (elec321) |
| 4096: tczp_train against best competitor | +5.23 | -1.52 | 8 / 1 | -8.00 (kelmarsh) |
| 4096: tczp_train against tczp | -0.02 | +0.02 | 3 / 5 | -0.81 (elder799) |
| 4096: tczp_train against tcz2 | +0.48 | +0.37 | 9 / 0 | +0.04 (elec321) |
| 64: tczp against best competitor | +6.01 | -0.85 | 7 / 2 | -11.54 (elec321) |
| 64: tcz2 against best competitor | +2.85 | -9.70 | 5 / 4 | -25.27 (elec321) |
| 64: tcz2_gate against best competitor | +2.78 | -9.74 | 5 / 4 | -25.29 (elec321) |
| 64: tczp against tcz2 | +6.00 | +8.07 | 9 / 0 | +1.86 (pamap2) |
| 64: tczp_train against best competitor | +5.92 | -1.59 | 8 / 1 | -12.59 (elec321) |
| 64: tczp_train against tczp | -0.10 | -0.73 | 4 / 5 | -2.05 (bitbrains) |
| 64: tczp_train against tcz2 | +4.58 | +7.40 | 9 / 0 | +1.79 (mhealth) |
| 1024: tczp against best competitor | +5.77 | +1.25 | 8 / 1 | -2.11 (kelmarsh) |
| 1024: tczp against best competitor (smaller size) | +5.77 | +1.25 | 8 / 1 | -2.11 (kelmarsh) |
| 1024: tcz2 against best competitor | +5.60 | +0.57 | 8 / 1 | -2.86 (kelmarsh) |
| 1024: tcz2 against best competitor (smaller size) | +5.60 | +0.57 | 8 / 1 | -2.86 (kelmarsh) |
| 1024: tcz2_gate against best competitor | +5.59 | +0.55 | 8 / 1 | -2.86 (kelmarsh) |
| 1024: tczp against tcz2 | +0.73 | +0.69 | 9 / 0 | +0.18 (opportunity) |
| 1024: tczp against tcz2 (smaller size) | +0.73 | +0.69 | 9 / 0 | +0.18 (opportunity) |
| 1024: tczp_train against best competitor | +5.82 | +1.06 | 8 / 1 | -2.39 (kelmarsh) |
| 1024: tczp_train against best competitor (smaller size) | +5.82 | +1.06 | 8 / 1 | -2.39 (kelmarsh) |
| 1024: tczp_train against tczp | +0.04 | -0.19 | 5 / 4 | -0.40 (elder799) |
| 1024: tczp_train against tczp (smaller size) | +0.04 | -0.19 | 5 / 4 | -0.40 (elder799) |
| 1024: tczp_train against tcz2 | +0.60 | +0.49 | 9 / 0 | +0.14 (opportunity) |
| 1024: tczp_train against tcz2 (smaller size) | +0.60 | +0.49 | 9 / 0 | +0.14 (opportunity) |

## Synthetic controls

| Block, comparison | Median, % | By total bytes, % | Wins / losses | Worst, % (set) |
|---|---:|---:|---:|---|
| 256: tczp against best competitor | +0.55 | -0.00 | 1 / 1 | -0.06 (white) |
| 256: tcz2 against best competitor | -9.84 | -1.15 | 0 / 2 | -19.43 (walk) |
| 256: tcz2_gate against best competitor | -9.84 | -1.15 | 0 / 2 | -19.43 (walk) |
| 256: tczp against tcz2 | +8.71 | +1.13 | 2 / 0 | +0.19 (white) |
| 256: tczp_train against best competitor | +0.55 | -0.01 | 1 / 1 | -0.06 (white) |
| 256: tczp_train against tczp | -0.00 | -0.01 | 0 / 1 | -0.01 (white) |
| 256: tczp_train against tcz2 | +8.71 | +1.13 | 2 / 0 | +0.18 (white) |
| 4096: tczp against best competitor | +1.15 | -1.95 | 1 / 1 | -2.24 (white) |
| 4096: tcz2 against best competitor | -1.09 | -2.20 | 1 / 1 | -2.31 (white) |
| 4096: tcz2_gate against best competitor | -1.09 | -2.20 | 1 / 1 | -2.31 (white) |
| 4096: tczp against tcz2 | +2.24 | +0.25 | 2 / 0 | +0.07 (white) |
| 4096: tczp_train against best competitor | -1.10 | -2.21 | 1 / 1 | -2.31 (white) |
| 4096: tczp_train against tczp | -2.35 | -0.25 | 0 / 2 | -4.64 (walk) |
| 4096: tczp_train against tcz2 | -0.01 | -0.00 | 0 / 2 | -0.01 (walk) |
| 64: tczp against best competitor | +4.22 | +5.99 | 2 / 0 | +2.23 (walk) |
| 64: tcz2 against best competitor | -16.29 | +3.29 | 1 / 1 | -38.21 (walk) |
| 64: tcz2_gate against best competitor | -16.29 | +3.29 | 1 / 1 | -38.21 (walk) |
| 64: tczp against tcz2 | +14.93 | +2.79 | 2 / 0 | +0.61 (white) |
| 64: tczp_train against best competitor | +4.20 | +5.95 | 2 / 0 | +2.23 (walk) |
| 64: tczp_train against tczp | -0.02 | -0.04 | 0 / 1 | -0.04 (white) |
| 64: tczp_train against tcz2 | +14.91 | +2.75 | 2 / 0 | +0.57 (white) |
| 1024: tczp against best competitor | +2.13 | -1.71 | 1 / 1 | -2.10 (white) |
| 1024: tcz2 against best competitor | -2.82 | -2.36 | 0 / 2 | -3.32 (walk) |
| 1024: tcz2_gate against best competitor | -2.82 | -2.36 | 0 / 2 | -3.32 (walk) |
| 1024: tczp against tcz2 | +4.79 | +0.64 | 2 / 0 | +0.22 (white) |
| 1024: tczp_train against best competitor | +1.95 | -1.91 | 1 / 1 | -2.30 (white) |
| 1024: tczp_train against tczp | -0.18 | -0.20 | 0 / 2 | -0.20 (white) |
| 1024: tczp_train against tcz2 | +4.62 | +0.44 | 2 / 0 | +0.02 (white) |

## TCZP acceptance criteria on size

1. No exactness errors in the TCZ variants: met. (The frozen report also counts errors of the competitor Virtual and therefore says no; the criterion is about TCZ.)
2. Median against the best competitor at 256 rows > 0: met (+6.98%).
3. At 4096 rows: against the competitor +4.00% > 0, against TCZ2 +0.47% >= -0.25%: met.
4a. TCZP is not larger than TCZ2 by more than 1% (any block): met.
4b. TCZP is not larger than the best competitor by more than 10% (256 and 4096): NOT met: elec321@256 -13.82%.

## Four sets in detail

| Set | Block | Best competitor | Bytes | TCZ2, % | TCZP, % | TCZP against TCZ2, % | Blocks with a pool |
|---|---:|---|---:|---:|---:|---:|---:|
| kelmarsh | 64 | zstd_dict | 61 147 719 | +2.85 | +8.00 | +5.30 | 790/790 |
| kelmarsh | 256 | pco_grid | 57 613 842 | +7.18 | +9.12 | +2.09 | 198/198 |
| kelmarsh | 1024 | openzl | 48 759 675 | -2.86 | -2.11 | +0.73 | 50/50 |
| kelmarsh | 4096 | openzl | 43 964 555 | -8.60 | -8.07 | +0.49 | 13/13 |
| gpuz | 64 | zstd_dict | 404 413 | -14.53 | +1.61 | +14.09 | 1024/1024 |
| gpuz | 256 | zstd | 298 610 | +1.84 | +5.70 | +3.93 | 214/256 |
| gpuz | 1024 | zstd | 257 709 | +12.41 | +13.42 | +1.15 | 26/64 |
| gpuz | 4096 | zstd | 241 292 | +18.39 | +18.79 | +0.49 | 3/16 |
| elec321 | 64 | pco | 64 814 887 | -25.27 | -11.54 | +10.96 | 1024/1024 |
| elec321 | 256 | pco | 43 657 723 | -17.56 | -13.82 | +3.19 | 256/256 |
| elec321 | 1024 | pco | 34 951 411 | +1.66 | +2.44 | +0.79 | 64/64 |
| elec321 | 4096 | pco_grid | 27 113 647 | +2.53 | +2.61 | +0.09 | 14/16 |
| bitbrains | 64 | zstd | 60 742 | +23.52 | +28.11 | +6.00 | 101/103 |
| bitbrains | 256 | pco_grid | 37 602 | +14.50 | +21.47 | +8.15 | 26/26 |
| bitbrains | 1024 | pco_grid | 27 679 | +6.49 | +10.22 | +3.99 | 7/7 |
| bitbrains | 4096 | pco_grid | 22 071 | +4.59 | +5.39 | +0.84 | 2/2 |

