"""Approved N1 input windows. Read only pinned files, never sort, impute or resample."""
import csv
import io
import json
import zipfile
from datetime import datetime
from decimal import Decimal
from itertools import islice
from pathlib import Path

import numpy as np

from experiments.candidates import KEYS, verify
from experiments.data import ROOT, TRAIN, Table

STUDY = ROOT / 'docs/results'
CONTROLS = ('white', 'walk')
MAX_TEST = 65536
LIMIT = TRAIN + MAX_TEST


def validate_inputs(folder: Path) -> None:
    pinned = json.loads((STUDY/'n1/candidates.json').read_text())
    if verify(folder, pinned) != pinned:
        raise ValueError('unconfirmed N1 input')


def train_count(case: str) -> int:
    return 6000 if case == 'uci447' else TRAIN


def number(value: str) -> float:
    text = value.strip()
    return np.nan if text in ('NA', '') else float(text)


def timestamp(text: str) -> int:
    delta = datetime.fromisoformat(text.removesuffix('Z')) - datetime(1970, 1, 1)
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def minutes(text: str) -> int:
    value = Decimal(text)
    if not value.is_finite() or value != value.to_integral_value():
        raise ValueError(f'non-integer minute: {text}')
    return int(value)


def build(names, values, count: int, stamps=None, unit='timestamp_us') -> Table:
    data = np.asarray(values, dtype='<f8', order='F')
    if data.ndim != 2 or data.shape[1] != count or len(names) != count:
        raise ValueError('unexpected channel count')
    if stamps is None:
        unit, ts = 'sample_index', np.arange(len(data), dtype='<i8')
    else:
        ts = np.asarray(stamps, dtype='<i8')
    bad = np.flatnonzero(ts[1:] <= ts[:-1])
    if len(bad):
        raise ValueError(f'non-increasing time at zero-based row {bad[0]+1} ({len(bad)} cases)')
    return Table([unit, *names], [ts, *data.T])


def csv_rows(file, sep=','):
    return csv.reader(io.TextIOWrapper(file, encoding='utf-8-sig', newline=''), delimiter=sep, strict=True)


def timed_csv(case: str, file, notes: dict) -> Table:
    rows = csv_rows(file)
    header = next(rows)
    time_field, count = {'ett': ('date', 7), 'uci374': ('date', 28), 'opsd': ('utc_timestamp', 20),
                         'uci791': ('timestamp', 15), 'psm': ('timestamp_(min)', 25)}[case]
    time_index = header.index(time_field)
    if case == 'opsd':
        use = [i for i, name in enumerate(header) if name.startswith('DE_KN_industrial3_')]
    else:
        use = [i for i, name in enumerate(header) if i != time_index and not (case == 'uci791' and name == '')]
    parse = minutes if case == 'psm' else timestamp
    values, stamps = [], []
    skipped = 0
    cutoff = timestamp('2017-01-01T00:00:00Z')
    for row in rows:
        if len(row) != len(header):
            raise ValueError(f'bad CSV width at {rows.line_num}')
        stamp = parse(row[time_index])
        if case == 'opsd' and stamp < cutoff:
            skipped += 1
            continue
        stamps.append(stamp)
        values.append([number(row[i]) for i in use])
        if len(stamps) == LIMIT:
            break
    notes.update(skipped_prefix=skipped, excluded_columns=[k for i, k in enumerate(header) if i not in use and i != time_index])
    return build([header[i] for i in use], values, count, stamps, 'time_min' if case == 'psm' else 'timestamp_us')


def pressure(z: zipfile.ZipFile) -> Table:
    names = [f'PS{i}' for i in range(1, 7)]
    cols = []
    for name in names:
        writer = []
        with z.open(name + '.txt') as file:
            for cycle in islice(csv_rows(file, '\t'), 11):
                if len(cycle) != 6000:
                    raise ValueError(f'{name} cycle length')
                writer.extend(map(number, cycle))
        if len(writer) != 66000:
            raise ValueError(f'{name} cycle count')
        cols.append(np.array(writer))
    return Table(['sample_index', *names], [np.arange(66000, dtype='<i8'), *cols])


def turbine(z: zipfile.ZipFile, notes: dict) -> Table:
    data, names, sizes = [], None, {}
    for year in range(2011, 2016):
        source = csv_rows(z.open(f'gt_{year}.csv'))
        header = next(source)
        if names is not None and names != header:
            raise ValueError('turbine schema drift')
        names = header
        start = len(data)
        data.extend([number(v) for v in row] for row in source)
        sizes[year] = len(data)-start
    notes['by_year'] = sizes
    return build(names, data[:LIMIT], 11)


def air(z: zipfile.ZipFile, notes: dict) -> Table:
    rows = csv_rows(z.open('AirQualityUCI.csv'), ';')
    header = next(rows)
    values, stamps, tail = [], [], 0
    for row in rows:
        if not any(row):
            tail += 1
            continue
        if tail or len(row) != len(header) or any(row[15:]):
            raise ValueError('unexpected blank line or nonempty trailing fields')
        dt = datetime.strptime(' '.join(row[:2]), '%d/%m/%Y %H.%M.%S')
        stamps.append(timestamp(dt.isoformat()))
        values.append([number(x.replace(',', '.')) for x in row[2:15]])
    notes.update(empty_tail=tail, unnamed_empty_fields=len(header)-15)
    return build(header[2:15], values[:LIMIT], 13, stamps[:LIMIT])


def beijing(z: zipfile.ZipFile, notes: dict) -> Table:
    member = 'PRSA_Data_20130301-20170228/PRSA_Data_Aotizhongxin_20130301-20170228.csv'
    names = 'PM2.5 PM10 SO2 NO2 CO O3 TEMP PRES DEWP RAIN WSPM'.split()
    stamps, values = [], []
    with zipfile.ZipFile(io.BytesIO(z.read('PRSA2017_Data_20130301-20170228.zip'))) as archive:
        rows = csv_rows(archive.open(member))
        header = next(rows)
        use = [header.index(k) for k in names]
        for row in islice(rows, LIMIT):
            if len(row) != len(header) or row[-1] != 'Aotizhongxin':
                raise ValueError('bad station/schema')
            stamps.append(timestamp(datetime(*map(int, row[1:5])).isoformat()))
            values.append([number(row[i]) for i in use])
    notes.update(station='Aotizhongxin', excluded_columns=['No', 'wd', 'station'])
    return build(names, values, 11, stamps)


def load(folder: Path, case: str, notes: dict) -> Table:
    if case in CONTROLS:
        shape = (LIMIT, 12)
        seed = 887 if case == 'white' else 888
        rng = np.random.Generator(np.random.PCG64(seed))
        values = rng.standard_normal(shape) if case == 'white' else rng.integers(-2, 3, size=shape, dtype='i8').cumsum(axis=0)
        notes.update(seed=seed, generator='PCG64')
        return build([f'x{i}' for i in range(12)], values, 12)
    if case not in KEYS:
        raise ValueError('unknown dataset')
    path = folder.resolve() / f'{case}.dat'
    if case.startswith('uci'):
        with zipfile.ZipFile(path) as z:
            if case == 'uci447':
                return pressure(z)
            if case == 'uci551':
                return turbine(z, notes)
            if case == 'uci360':
                return air(z, notes)
            if case == 'uci501':
                return beijing(z, notes)
            member = 'energydata_complete.csv' if case == 'uci374' else 'MetroPT3(AirCompressor).csv'
            return timed_csv(case, z.open(member), notes)
    with path.open('rb') as f:
        if case == 'smd':
            values = [[number(x) for x in row] for row in islice(csv_rows(f), LIMIT)]
            return build([f'feature_{i}' for i in range(38)], values, 38)
        return timed_csv(case, f, notes)
