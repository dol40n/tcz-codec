"""Encode a table, decode it, check every bit, and show what the predictor saved.

    python -m examples.roundtrip            # Python only
    python -m examples.roundtrip --rust     # also the Rust encoder and decoder (build rust/ first)
"""
import argparse

import numpy as np

from examples.synthetic_meter import columns
from src import tcz, tcz_discover, tcz_rs


def bits(column: np.ndarray) -> np.ndarray:
    return column.view(np.int64)


def check(before: list, after: list) -> None:
    for a, b in zip(before, after, strict=True):
        assert a.dtype == b.dtype and np.array_equal(bits(a), bits(b))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--rust', action='store_true')
    args = parser.parse_args()

    names, cols = columns()
    blob = tcz.encode(cols, block_rows=4096, checksum=True)
    check(cols, tcz.decode(blob))
    alone = tcz.encode(cols, block_rows=4096, checksum=True, discover=False)
    print(f'as float64/int64:           {sum(c.nbytes for c in cols):9,} B')
    print(f'TCZ2 without predictors:    {len(alone):9,} B')
    print(f'TCZ2:                       {len(blob):9,} B, restored bit for bit')

    plan = tcz_discover.discover(tcz.internal(cols)[1][:2048], measure=tcz.quick_bytes)
    for target, p in plan.items():
        if target < len(names):
            print(f'predictor: {names[target]} from {[names[s] for s in p.sources if s < len(names)]}, kind {p.kind}')

    if args.rust:
        learned = tcz_rs.learn_plan(cols)
        native, info = tcz_rs.encode(cols, learned, checksum=True)
        check(cols, tcz.decode(native))
        check(cols, tcz_rs.decode(blob))
        print(f'Rust encoder:               {len(native):9,} B, plan_dropped={info["plan_dropped"]}; '
              'Python reads Rust files and Rust reads Python files')


if __name__ == '__main__':
    main()
