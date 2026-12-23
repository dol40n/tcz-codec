"""A synthetic electricity meter: made-up readings for examples, not a benchmark."""
import numpy as np


def columns(rows: int = 20_000, seed: int = 1) -> tuple[list[str], list[np.ndarray]]:
    rng = np.random.default_rng(seed)
    voltage = np.round(230 + np.cumsum(rng.normal(0, 0.03, rows)), 1)
    current = np.round(np.abs(8 + np.cumsum(rng.normal(0, 0.05, rows))), 2)
    factor = np.round(np.clip(0.93 + np.cumsum(rng.normal(0, 0.0005, rows)), 0.7, 1.0), 3)
    power = np.round(voltage * current * factor + rng.normal(0, 0.4, rows), 1)
    time = 1_700_000_000 + 60 * np.arange(rows, dtype=np.int64)
    voltage[100:103] = np.nan
    return ['time', 'voltage', 'current', 'factor', 'power'], [time, voltage, current, factor, power]


if __name__ == '__main__':
    import sys
    names, cols = columns()
    with open(sys.argv[1], 'w') as f:
        f.write(','.join(names) + '\n')
        for row in zip(*cols):
            f.write(','.join('nan' if v != v else repr(v.item()) for v in row) + '\n')
