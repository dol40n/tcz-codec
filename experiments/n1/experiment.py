"""N1: train-only duplicate selection, charged reconstruction, one trial per process."""
import contextlib
import io
import json
import resource
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np
import zstandard as zs

from experiments import codecs
from experiments.codecs import frame, read
from experiments.data import Table, check, pack, sha
from experiments.gpu import project, timed


def rules_for(training: Table) -> dict:
    """Keys map to constant uint64 bits or to an earlier retained column name."""
    rules, retained = {}, {}
    for name, col in zip(training.names[1:], training.cols[1:]):
        bits = col.view('u8')
        if np.all(bits == bits[0]):
            rules[name] = int(bits[0])
            continue
        for key, previous in retained.items():
            if np.array_equal(previous, bits):
                rules[name] = key
                break
        else:
            retained[name] = bits
    return rules


def predictor(rule: str | int, values: dict, count: int) -> np.ndarray:
    if isinstance(rule, str):
        return values[rule].view('u8')
    return np.full(count, rule, dtype='u8')


def corrections(table: Table, rules: dict, block: int) -> bytes:
    values = dict(zip(table.names, table.cols))
    rows = len(table.cols[0])
    xor = np.stack([values[k].view('u8') ^ predictor(rules[k], values, rows) for k in sorted(rules)])
    compressor = zs.ZstdCompressor(level=19)
    return b''.join(frame(compressor.compress(xor[:, i:i+block].tobytes())) for i in range(0, rows, block))


def restore(core: Table, header: dict, source: io.BytesIO) -> Table:
    rows, rules, block = header['rows'], header['rules'], header['block']
    values = dict(zip(core.names, core.cols))
    chunks = []
    for i in range(0, rows, block):
        raw = zs.decompress(read(source))
        chunks.append(np.frombuffer(raw, dtype='u8').reshape(len(rules), min(block, rows-i)))
    for key, diff in zip(sorted(rules), np.concatenate(chunks, axis=1), strict=True):
        values[key] = (predictor(rules[key], values, rows) ^ diff).view('f8')
    return Table(header['names'], [values[k] for k in header['names']])


def dataframe(table: Table):
    import pandas as pd
    return pd.DataFrame(dict(zip(table.names, table.cols)))


def train(training: Table, mode: str, method: str):
    rules = rules_for(training) if mode != 'original' else {}
    part = project(training, rules)
    if method == 'virtual':
        import virtual
        state = virtual.train(dataframe(part), sample_size=len(part.cols[0]))
    else:
        state = codecs.train(method, part)
    return rules, state


def archive(test: Table, mode: str, method: str, block: int, rules: dict, state):
    core = project(test, rules)
    if method == 'virtual':
        import virtual
        virtual.to_format(dataframe(core), 'case.parquet', functions=state)
        payload = Path('case.parquet').read_bytes()
    else:
        payload = codecs.encode(method, core, block, state)
    extra = rules if mode == 'restored' else {}
    names = test.names if extra else core.names
    header = dict(method=method, mode=mode, block=block, names=names, rules=extra, rows=len(test.cols[0]))
    head = frame(pack(header))
    side = corrections(test, extra, block or len(test.cols[0])) if extra else b''
    data = head + frame(payload) + side
    return data, dict(schema_framing_bytes=len(head)+4, payload_bytes=len(payload), correction_bytes=len(side),
                      rules_json_bytes=len(pack(extra)) if extra else 0)


def unpack(data: bytes) -> Table:
    source = io.BytesIO(data)
    h = json.loads(read(source))
    payload = read(source)
    names = [name for name in h['names'] if name not in h['rules']]
    if h['method'] == 'virtual':
        import virtual
        Path('read.parquet').write_bytes(payload)
        result = virtual.from_format('read.parquet')
        core = Table(list(result.columns), [result.iloc[:, i].to_numpy() for i in range(len(result.columns))])
    else:
        core = codecs.decode(h['method'], names, h['rows'], h['block'], payload)
    if len(core.cols[0]) != h['rows']:
        raise ValueError('row count mismatch')
    if h['rules']:
        if core.names != names:
            raise ValueError('schema mismatch before restoration')
        h['block'] = h['block'] or h['rows']
        core = restore(core, h, source)
    if source.read(1):
        raise ValueError('trailing bytes')
    return core


def verify_table(expected: Table, actual: Table, record: dict) -> None:
    record['table_sha256'] = actual.fingerprint()
    if len(expected.names) != len(actual.names):
        raise ValueError('column count mismatch')
    record['time_exact'] = np.array_equal(expected.cols[0], actual.cols[0])
    record['masks_exact'] = all(np.array_equal(np.isnan(x), np.isnan(y))
                                for x, y in zip(expected.cols[1:], actual.cols[1:]))
    if expected.names != actual.names:
        record['name_changes'] = [i for i, (x, y) in enumerate(zip(expected.names, actual.names)) if x != y]
    check(expected.cols, actual.cols)
    if expected.names != actual.names or record['table_sha256'] != expected.fingerprint():
        raise ValueError('column name, order or hash mismatch')


def measure(table: Table, ntrain: int, mode: str, method: str, block: int) -> dict:
    record = dict(exact=False)
    training, test = table.subset(slice(ntrain)), table.subset(slice(ntrain, None))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('once')
        try:
            stage = 'import'
            if method == 'parquet':
                import pyarrow.parquet  # noqa: F401
            elif method == 'openzl':
                import openzl.ext  # noqa: F401
            elif method == 'virtual':
                import pandas, virtual  # noqa: F401
                np.random.seed(1)
            stage = 'train'
            (rules, state), record['train'] = timed(lambda: train(training, mode, method))
            stage = 'encode'
            (data, components), record['encode'] = timed(lambda: archive(test, mode, method, block, rules, state))
            expected = project(test, rules) if mode == 'reduced' else test
            count, rows = len(expected.cols)-1, len(expected.cols[0])
            record.update(components, rows=rows, channels=count, bytes=len(data), archive_sha256=sha(data),
                          bits_per_value=round(8*len(data)/rows/count, 8), expected_sha256=expected.fingerprint())
            stage = 'read'
            actual, record['read'] = timed(lambda: unpack(data))
            stage = 'verify'
            verify_table(expected, actual, record)
            record['exact'] = True
        except Exception as exc:
            record.update(failed_at=stage, error=f'{type(exc).__name__}: {exc}'[:400])
    record['warnings'] = sorted({f'{Path(w.filename).name}:{w.lineno}: {w.message}' for w in caught})[:10]
    record['peak_rss_bytes'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)
    return record


if __name__ == '__main__':
    path, fingerprint, ntrain, mode, method, block = sys.argv[1:]
    with np.load(path, allow_pickle=False) as data:
        table = Table(data['names'].tolist(), [data['time'], *data['values']])
    if table.fingerprint() != fingerprint:
        raise ValueError('worker input changed')
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), contextlib.redirect_stdout(sys.stderr):
        result = measure(table, int(ntrain), mode, method, int(block))
    print(json.dumps(result, separators=(',', ':')))
