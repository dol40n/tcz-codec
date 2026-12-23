"""Synthetic control data."""
import sys
from pathlib import Path

import numpy as np

from src import tcz_rs

ROWS = 17 * 256 + 100


def columns() -> list:
    g = np.random.default_rng(20261219)
    t = np.arange(ROWS, dtype=np.int64) * 15 + 1_700_000_000
    dec = np.round(np.cumsum(g.normal(0, 1, ROWS)) * 100) / 100
    thirds = np.cumsum(g.integers(-5, 6, ROWS)) / 3.0
    sevenths = (np.cumsum(g.integers(-50, 51, ROWS)) / 7.0) * 1e-3
    late = np.where(np.arange(ROWS) < 256, np.round(g.normal(0, 50, ROWS)) + 0.0, np.cumsum(g.integers(-30, 31, ROWS)) * 0.1)
    noise = g.normal(0, 1, ROWS)
    special = np.round(g.normal(0, 10, ROWS), 1)
    special[::97] = np.nan
    special[5::131] = np.inf
    const = np.full(ROWS, 2.5)
    return [t, dec, thirds, sevenths, late, noise, special, const]


def main(out: Path) -> None:
    tcz_rs.write_plain(out, columns())
    print(out, ROWS)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
