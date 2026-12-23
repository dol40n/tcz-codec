"""Probe virtual-parquet with its native layout, outside the fixed-block ranking."""
import argparse
import contextlib
import json
from pathlib import Path
import resource
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
import sys
import tempfile

import numpy as np
import pandas as pd
import virtual

from experiments.data import TRAIN, Table, check, digest, gpu_tables
from experiments.gpu import project, rules_for, timed


def probe(table: Table) -> dict:
    train = pd.DataFrame(dict(zip(table.names, table.cols))).iloc[:TRAIN].copy()
    test = table.subset(slice(TRAIN, None))
    frame = pd.DataFrame(dict(zip(test.names, test.cols)))
    report = dict(train_sha256=table.subset(slice(TRAIN)).fingerprint(), test_sha256=test.fingerprint(), exact=False)
    np.random.seed(1)
    with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder), contextlib.redirect_stdout(sys.stderr):
        path = 'case.parquet'
        try:
            state, report['train'] = timed(lambda: virtual.train(train, sample_size=TRAIN))
            _, report['encode'] = timed(lambda: virtual.to_format(frame, path, functions=state))
            report.update(bytes=Path(path).stat().st_size, archive_sha256=digest(Path(path)))
            result, report['read'] = timed(lambda: virtual.from_format(path))
            report.update(rows=len(result), channels=len(result.columns)-1, bits_per_value=report['bytes']*8/len(frame)/(len(test.names)-1))
            report['name_changes'] = {k: v for k, v in zip(test.names, result.columns) if k != v}
            report['bit_errors'] = {}
            if result.shape != frame.shape:
                raise ValueError('different table dimensions')
            for i, (key, col) in enumerate(zip(test.names, test.cols)):
                try:
                    check([col], [result.iloc[:, i].to_numpy()])
                except ValueError as exc:
                    report['bit_errors'][key] = str(exc)
            if report['name_changes'] or report['bit_errors']:
                raise ValueError('schema or value mismatch; see name_changes and bit_errors')
            report['exact'] = True
        except Exception as exc:
            report['error'] = f'{type(exc).__name__}: {exc}'[:400]
    report['peak_rss_bytes'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    results = {}
    for name, table, info in gpu_tables(parser.parse_args().folder):
        rules = rules_for(table.subset(slice(TRAIN)), info['tdp_w'])
        results[name] = {}
        for mode, data in [('original', table), ('reduced', project(table, rules))]:
            with ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context('spawn')) as pool:
                results[name][mode] = pool.submit(probe, data).result()
        print(name, results[name], file=sys.stderr, flush=True)
    print(json.dumps(results, indent=1))
