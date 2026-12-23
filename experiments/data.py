"""Pinned public inputs of the GPU and cooling-loop series. No download or code execution from data."""
import csv
import hashlib
import io
import json
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = {
    '47812750': '56a48dd66382896890dfc2e4940ec90f894bb85795ee8e85ea2708dda05796bf',
    '62953543': 'c0ccebea568612f5445b70c3baa7ce659935a949e5cc8f345a0af907739fa6f3',
}
TRAIN = 2048


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(path: Path) -> str:
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def verified(folder: Path, key: str) -> Path:
    path = folder.resolve() / key
    if digest(path) != ARCHIVES[key]:
        raise ValueError(f'Figshare {key}: SHA-256 mismatch')
    return path


def pack(obj: object) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode()


def check(expected: list[np.ndarray], actual: list[np.ndarray]) -> None:
    if len(actual) != len(expected):
        raise ValueError('column count mismatch')
    for i, (x, y) in enumerate(zip(expected, actual)):
        if y.dtype != x.dtype or y.shape != x.shape:
            raise ValueError(f'type/shape mismatch column {i}')
        diff = np.flatnonzero(x.view('u8') != y.view('u8'))
        if len(diff):
            raise ValueError(f'bit mismatch column {i}, row {diff[0]}, changed: {len(diff)}')


@dataclass
class Table:
    names: list[str]
    cols: list[np.ndarray]

    def __post_init__(self):
        if len(set(self.names)) != len(self.names) or len(self.names) != len(self.cols) or len(self.cols) < 2:
            raise ValueError('bad schema')
        ts = self.cols[0]
        if ts.ndim != 1 or ts.dtype != np.int64 or not len(ts) or np.any(ts[1:] <= ts[:-1]):
            raise ValueError('expected strictly increasing int64 timestamps')
        if any(c.shape != ts.shape or c.dtype != np.float64 for c in self.cols[1:]):
            raise ValueError('expected float64 columns matching timestamp length')

    def fingerprint(self) -> str:
        h = hashlib.sha256(pack(self.names))
        for c in self.cols:
            h.update(c.tobytes())
        return h.hexdigest()

    def subset(self, rows: slice) -> 'Table':
        return Table(self.names, [x[rows] for x in self.cols])


def frontier(folder: Path) -> tuple[Table, dict]:
    import openpyxl
    epoch = datetime(1970, 1, 1)
    rows, rejected = [], []
    with verified(folder, '47812750').open('rb') as f:
        book = openpyxl.load_workbook(f, read_only=True, data_only=True)
        source = book['Frontier2023'].iter_rows(max_col=18, values_only=True)
        names = ['timestamp_ms', *[s.strip() for s in next(source)[1:]]]
        next(source)  # units
        for i, (stamp, *values) in enumerate(source, 3):
            if not isinstance(stamp, datetime) or not all(isinstance(x, (int, float)) for x in values):
                rejected.append(i)
                continue
            rows.append([int((stamp - epoch).total_seconds() * 1000), *values])
        book.close()
    if len(rows) != 49747 or len(rejected) != 127:
        raise ValueError('unexpected Frontier cohort')
    data = np.asarray(rows, dtype='f8').T
    tab = Table(names, [data[0].astype('i8'), *data[1:]])
    return tab, {'sheet': 'Frontier2023', 'excluded_excel_rows': rejected, 'columns': names,
                 'rows': len(rows), 'table_sha256': tab.fingerprint()}


def gpu_tables(folder: Path):
    with zipfile.ZipFile(verified(folder, '62953543')) as z:
        for chip, watts in [('H100', 700), ('B200', 1000)]:
            for job, suffix in [('llm', f'{chip}/Batch_size/LLM_{chip}_8GPU_Node_Lamma8B_SeqLength2048_Deepspeedds_z3_BatchSize16.csv'),
                                ('diffusion', f'{chip}/Batch_size_impact/Image_generation_{chip}_8GPU_Node_ModelSize128_ImageSize32_BatchSize128.csv')]:
                member, = [s for s in z.namelist() if s.endswith('/' + suffix)]
                raw = z.read(member)
                reader = csv.reader(io.StringIO(raw.decode('utf-8')))
                names = next(reader)
                if names[0] != 'timestamp' or len(names) != 61:
                    raise ValueError('unexpected GPU header')
                stamps, values = [], []
                for stamp, *v in reader:
                    if len(v) != len(names) - 1:
                        raise ValueError('unexpected GPU row width')
                    stamps.append(stamp)
                    values.append([float(x) if x else np.nan for x in v])
                if len(stamps) != 45000:
                    raise ValueError('unexpected GPU row count')
                ts = np.array(stamps, dtype='datetime64[us]').view('i8')
                if (ts == np.iinfo('i8').min).any():
                    raise ValueError('missing timestamp')
                tab = Table(['timestamp_us', *names[1:]], [ts, *np.array(values).T])
                yield f'{chip}_{job}', tab, {'member': member, 'csv_sha256': sha(raw), 'tdp_w': watts}
