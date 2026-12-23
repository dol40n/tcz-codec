"""One TCZ configuration (plan search x Zstd level x block) per process."""
import collections
import contextlib
import json
import resource
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np

from src import tcz, tcz_validate
from src import tcz_discover as disc
from experiments.data import Table, sha
from experiments.gpu import project, timed
from experiments.n1.experiment import rules_for, verify_table
from experiments.tczp import pool

MODES = {'none': 'none', 'linear': {disc.LINEAR}, 'full': None}
LEVELS = (3, 19)
KIND_NAMES = {disc.PROD: 'prod', disc.RATIO: 'ratio', disc.HYPOT: 'hypot', disc.HYPOT_RATIO: 'hypot_ratio',
              disc.LINEAR: 'linear', disc.PROD3: 'prod3'}


def peak_rss() -> int:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)


def measure(table: Table, ntrain: int, mode: str, level: int, block: int, opts: dict | None = None) -> dict:
    rules = rules_for(table.subset(slice(ntrain)))
    training = project(table.subset(slice(ntrain)), rules)
    test = project(table.subset(slice(ntrain, None)), rules)
    record = dict(exact=False, rss_after_load_bytes=peak_rss())
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        stage = 'train'
        try:
            opts = dict(opts or {})
            gram = opts.pop('discover_gram', True)
            pooled = opts.pop('container', 'tcz2') == 'pool'
            from_train = opts.pop('pool_classes', 'file') == 'train'
            encode, decode = (pool.encode, pool.decode) if pooled else (tcz.encode, tcz.decode)
            (plan, grids), record['train'] = timed(lambda: tcz_validate.learn(training.cols, MODES[mode], gram))
            extra = tcz.internal(test.cols)[1].shape[1] - len(grids)
            stage = 'encode'
            kw = dict(opts, info=record.setdefault('encode_info', {})) if opts or pooled else {}
            if from_train:
                train_extra = tcz.internal(training.cols)[1].shape[1] - len(grids)
                kw['class_map'], record['pool_train'] = timed(lambda: pool.train_classes(
                    tcz.encode(training.cols, plan=plan, grids=grids + [(0, 1)] * train_extra, block_rows=block,
                               level=level, checksum=False)))
            blob, record['encode'] = timed(lambda: encode(test.cols, plan=plan, grids=grids + [(0, 1)] * extra,
                                                          block_rows=block, level=level, **kw))
            stage = 'read'
            cols, record['read'] = timed(lambda: decode(blob))
            stats = {}
            if not pooled:
                tcz.decode(blob, stats)
            stage = 'verify'
            verify_table(test, Table(test.names, cols), record)
            rows, channels = len(test.cols[0]), len(test.cols) - 1
            record.update(bytes=len(blob), archive_sha256=sha(blob), rows=rows, channels=channels,
                          bits_per_value=round(8 * len(blob) / rows / channels, 8), parts=stats,
                          plan_kinds=dict(collections.Counter(KIND_NAMES[p.kind] for p in plan.values())),
                          internal_channels=len(grids) + extra, exact=True)
        except Exception as exc:
            record.update(failed_at=stage, error=f'{type(exc).__name__}: {exc}'[:400])
    record['warnings'] = sorted({f'{Path(w.filename).name}:{w.lineno}: {w.message}' for w in caught})[:10]
    record['peak_rss_bytes'] = peak_rss()
    return record


if __name__ == '__main__':
    path, fingerprint, ntrain, mode, level, block, opts = sys.argv[1:]
    with np.load(path, allow_pickle=False) as data:
        table = Table(data['names'].tolist(), [data['time'], *data['values']])
    if table.fingerprint() != fingerprint:
        raise ValueError('worker input changed')
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), contextlib.redirect_stdout(sys.stderr):
        result = measure(table, int(ntrain), mode, int(level), int(block), json.loads(opts))
    print(json.dumps(result, separators=(',', ':')))
