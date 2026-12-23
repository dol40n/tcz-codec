"""One worker per measurement. Replication on known GPU data, not a blind trial."""
import argparse
import io
import json
import multiprocessing as mp
import resource
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import zstandard as zs

from experiments import codecs
from experiments.codecs import frame, read
from experiments.data import TRAIN, Table, check, gpu_tables, pack, sha

BLOCKS = (256, 4096)
MODES = ('original', 'reduced', 'restored')


def project(table: Table, rules: dict) -> Table:
    pairs = [(k, v) for k, v in zip(table.names, table.cols) if k not in rules]
    return Table([k for k, _ in pairs], [v for _, v in pairs])


def rules_for(training: Table, watts: int) -> dict:
    """Predeclared redundant fields only. Even apparent constants need corrections."""
    rules = {}
    for name, c in zip(training.names, training.cols):
        if name.endswith('_Power_TDP'):
            source = name.removesuffix('_Power_TDP') + '_power_W'
            if source not in training.names:
                raise ValueError('missing power channel')
            rules[name] = [source, watts]
        elif name.endswith('_mem_total_MB') or name in ('cpu_power_W', 'cpu_temp_C'):
            bits = c.view('u8')
            if np.all(bits == bits[0]):
                rules[name] = [int(bits[0])]
    return rules


def prediction(rule: list, kept: dict, n: int) -> np.ndarray:
    if len(rule) == 1:
        return np.full(n, rule[0], dtype='u8')
    key, watts = rule
    return (kept[key] / watts * 100).view('u8')


def corrections(full: Table, rules: dict, block: int) -> bytes:
    kept = dict(zip(full.names, full.cols))
    rows = len(full.cols[0])
    xor = np.stack([kept[k].view('u8') ^ prediction(rules[k], kept, rows) for k in sorted(rules)])
    ctx = zs.ZstdCompressor(level=19)
    return b''.join(frame(ctx.compress(xor[:, i:i+block].tobytes())) for i in range(0, rows, block))


def restore(kept: Table, names: list[str], rules: dict, block: int, side: bytes) -> Table:
    values = dict(zip(kept.names, kept.cols))
    rows = len(kept.cols[0])
    parts, source = [], io.BytesIO(side)
    for i in range(0, rows, block):
        raw = zs.decompress(read(source))
        parts.append(np.frombuffer(raw, dtype='u8').reshape(len(rules), min(block, rows-i)))
    if source.read(1):
        raise ValueError('trailing corrections')
    for key, x in zip(sorted(rules), np.concatenate(parts, axis=1), strict=True):
        values[key] = (prediction(rules[key], values, rows) ^ x).view('f8')
    return Table(names, [values[k] for k in names])


def archive(method: str, mode: str, test: Table, rules: dict, block: int, state) -> tuple[bytes, dict]:
    core = test if mode == 'original' else project(test, rules)
    payload = codecs.encode(method, core, block, state)
    extra = mode == 'restored'
    header = {'method': method, 'mode': mode, 'rows': len(test.cols[0]), 'block': block,
              'names': test.names if extra else core.names, 'rules': rules if extra else {}}
    head = frame(pack(header))
    side = corrections(test, rules, block) if extra else b''
    data = head + frame(payload) + side
    return data, dict(schema_framing_bytes=len(head)+4, rules_json_bytes=len(pack(rules)) if extra else 0,
                      correction_bytes=len(side), payload_bytes=len(payload))


def unpack(data: bytes) -> Table:
    source = io.BytesIO(data)
    h = json.loads(read(source))
    names = [k for k in h['names'] if k not in h['rules']]
    core = codecs.decode(h['method'], names, h['rows'], h['block'], read(source))
    if core.names != names or len(core.cols[0]) != h['rows']:
        raise ValueError('schema or row count mismatch')
    if h['mode'] == 'restored':
        return restore(core, h['names'], h['rules'], h['block'], source.read())
    if source.read(1):
        raise ValueError('trailing data')
    return core


def timed(task):
    start, cpu = time.perf_counter(), time.process_time()
    value = task()
    return value, dict(wall_s=round(time.perf_counter()-start, 6), cpu_s=round(time.process_time()-cpu, 6))


def measure(table: Table, watts: int, block: int, mode: str, method: str) -> dict:
    if method == 'parquet':
        import pyarrow.parquet  # noqa: F401
    if method == 'openzl':
        import openzl.ext  # noqa: F401
    training, test = table.subset(slice(TRAIN)), table.subset(slice(TRAIN, None))
    record = dict(block=block, mode=mode, codec=method, exact=False)

    def fit():
        rules = rules_for(training, watts) if mode != 'original' else {}
        return rules, codecs.train(method, project(training, rules))

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('once')
        try:
            (rules, state), record['train'] = timed(fit)
            (data, components), record['encode'] = timed(lambda: archive(method, mode, test, rules, block, state))
            record.update(components, bytes=len(data), archive_sha256=sha(data))
            decoded, record['read'] = timed(lambda: unpack(data))
            expected = project(test, rules) if mode == 'reduced' else test
            if decoded.names != expected.names:
                raise ValueError('column order or name mismatch')
            check(expected.cols, decoded.cols)
            n = len(expected.cols)-1
            rows = len(expected.cols[0])
            record.update(exact=True, rows=rows, channels=n, bits_per_value=round(8*len(data)/rows/n, 6),
                          table_sha256=expected.fingerprint())
        except Exception as exc:
            record['error'] = f'{type(exc).__name__}: {exc}'
    record['warnings'] = sorted({f'{Path(w.filename).name}:{w.lineno}: {w.message}' for w in caught})
    record['peak_rss_bytes'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)
    return record


def run(folder: Path) -> dict:
    report = {}
    for name, tab, info in gpu_tables(folder):
        train, test = tab.subset(slice(TRAIN)), tab.subset(slice(TRAIN, None))
        rules = rules_for(train, info['tdp_w'])
        records = []
        report[name] = dict(info, columns=tab.names, train_rows=TRAIN, test_rows=len(test.cols[0]),
                            train_sha256=train.fingerprint(), test_sha256=test.fingerprint(),
                            reduced_sha256=project(test, rules).fingerprint(), rules=rules, measurements=records,
                            train_last_us=int(train.cols[0][-1]), test_first_us=int(test.cols[0][0]),
                            missing_test_values=sum(int(np.isnan(c).sum()) for c in test.cols[1:]))
        for block in BLOCKS:
            for mode in MODES:
                for method in codecs.CODECS:
                    with ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context('spawn')) as pool:
                        result = pool.submit(measure, tab, info['tdp_w'], block, mode, method).result()
                    records.append(result)
                    print(name, block, mode, method, result.get('error', result.get('bytes')), file=sys.stderr, flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    print(json.dumps(run(parser.parse_args().folder), indent=1))
