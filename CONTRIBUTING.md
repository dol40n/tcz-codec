# Contributing

Bug reports, measurements on new data, integrations and joint research are welcome. For anything larger than a small fix, open an issue first.

## Reports

- A wrong decode is the most important kind of bug. Include the smallest input that shows it, the package versions and the output of `python -m experiments.source_id`.
- For measurements, state the data source, its licence, the training and test rows, the block size and the compared versions. Results where TCZ loses are as useful as gains.
- Do not attach data that you are not allowed to share.

## Changes

- Run the tests listed in [Reproducibility](docs/reproducibility.md#tests).
- A change to the encoder or decoder needs a round-trip test and a size comparison on the N1 inputs. Files written by earlier versions must stay readable.
- Changes to the TCZ2 byte layout need a new format signature.

## Licence of contributions

TCZ is offered under the AGPL-3.0 and under separate commercial licences. This works only if the maintainer may license every part of the code both ways. By submitting a contribution you confirm that:

1. you wrote it or have the right to submit it;
2. you license it under `AGPL-3.0-only`;
3. you also grant the maintainer of TCZ a perpetual, worldwide, non-exclusive, royalty-free, irrevocable right to use, change, distribute and sublicense it under other terms, including commercial ones.

You keep the copyright to your work. Please state your agreement in the pull request. If you cannot agree to point 3, open an issue instead, so that the idea can be discussed without code.
