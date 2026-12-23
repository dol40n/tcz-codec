"""Input windows for the N2 study (docs/results/n2/PROTOCOL.md)."""
import csv
import io
import json
import zipfile
from datetime import datetime, timezone
from decimal import Decimal
from itertools import islice
from pathlib import Path

import numpy as np

from experiments.data import ROOT, TRAIN, Table, digest
from experiments.n1.inputs import CONTROLS, MAX_TEST, build, number

STUDY = ROOT / 'docs/results/n2'
LIMIT = TRAIN + MAX_TEST
KEYS = ('gas322', 'elec321', 'elder799', 'mhealth', 'pamap2', 'opportunity', 'kelmarsh', 'gpuz', 'bitbrains')
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def validate_inputs(folder: Path) -> None:
    pinned = json.loads((STUDY/'candidates.json').read_text())
    if set(pinned) != set(KEYS):
        raise ValueError('unexpected candidate list')
    for key in KEYS:
        file = folder.resolve(strict=True) / f'{key}.dat'
        if not file.is_file() or file.is_symlink() or file.stat().st_size != pinned[key]['bytes']:
            raise ValueError(f'missing or resized input: {key}')
        if digest(file) != pinned[key]['sha256']:
            raise ValueError(f'SHA-256 mismatch: {key}')


def train_count(case: str) -> int:
    return TRAIN


def micros(moment: datetime) -> int:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    delta = moment - EPOCH
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def text(z: zipfile.ZipFile, member: str, encoding='utf-8-sig'):
    return io.TextIOWrapper(z.open(member), encoding=encoding, newline='')


def increasing(stamps: list[int]) -> bool:
    return all(b > a for a, b in zip(stamps, stamps[1:]))


def indexed(names, values, count, stamps, time_name, notes) -> Table:
    if increasing(stamps):
        return build(names, values, count, stamps)
    notes['time_kept_as_channel'] = time_name
    return build([time_name, *names], [[float(t), *row] for t, row in zip(stamps, values)], count + 1)


def gas(z: zipfile.ZipFile, notes: dict) -> Table:
    lines = text(z, 'ethylene_CO.txt', 'ascii')
    header = next(lines)
    if not header.startswith('Time (seconds), CO conc (ppm), Ethylene conc (ppm)'):
        raise ValueError('gas322 schema')
    names = ['co_ppm', 'ethylene_ppm', *[f'sensor_{i}' for i in range(1, 17)]]
    data = []
    for line in islice(lines, LIMIT):
        fields = line.split()
        if len(fields) != 19:
            raise ValueError('gas322 width')
        data.append([number(x) for x in fields])
    notes['member'] = 'ethylene_CO.txt'
    if increasing([row[0] for row in data]):
        raise ValueError('gas322: time unexpectedly increasing; protocol assumes channel')
    notes['time_kept_as_channel'] = 'time_s'
    return build(['time_s', *names], data, 19)


def electricity(z: zipfile.ZipFile, notes: dict) -> Table:
    rows = csv.reader(text(z, 'LD2011_2014.txt'), delimiter=';', strict=True)
    header = next(rows)
    start, stamps, values, skipped = datetime(2013, 1, 1, 0, 15), [], [], 0
    for row in rows:
        if len(row) != len(header):
            raise ValueError('elec321 width')
        moment = datetime.fromisoformat(row[0])
        if moment < start:
            skipped += 1
            continue
        stamps.append(micros(moment))
        values.append([number(x.replace(',', '.')) for x in row[1:]])
        if len(values) == LIMIT:
            break
    notes.update(skipped_prefix=skipped, start=start.isoformat())
    return build(header[1:], values, len(header) - 1, stamps)


def elder(z: zipfile.ZipFile, notes: dict) -> Table:
    rows = csv.reader(text(z, 'DB elder monitoring/database_gas.csv'), strict=True)
    header = next(rows)
    stamps, values = [], []
    for row in islice(rows, LIMIT):
        if len(row) != 10:
            raise ValueError('elder799 width')
        stamps.append(micros(datetime.fromisoformat(row[0])))
        values.append([number(x) for x in row[1:]])
    return indexed(header[1:], values, 9, stamps, 'timestamp_us', notes)


def mhealth(z: zipfile.ZipFile, notes: dict) -> Table:
    names = ['chest_acc_x', 'chest_acc_y', 'chest_acc_z', 'ecg_1', 'ecg_2',
             'ankle_acc_x', 'ankle_acc_y', 'ankle_acc_z', 'ankle_gyro_x', 'ankle_gyro_y', 'ankle_gyro_z',
             'ankle_mag_x', 'ankle_mag_y', 'ankle_mag_z',
             'arm_acc_x', 'arm_acc_y', 'arm_acc_z', 'arm_gyro_x', 'arm_gyro_y', 'arm_gyro_z',
             'arm_mag_x', 'arm_mag_y', 'arm_mag_z']
    data = []
    for line in islice(text(z, 'MHEALTHDATASET/mHealth_subject1.log', 'ascii'), LIMIT):
        fields = line.split('\t')
        if len(fields) != 24:
            raise ValueError('mhealth width')
        data.append([number(x) for x in fields[:23]])
    notes.update(member='mHealth_subject1.log', excluded_columns=['activity_label'])
    return build(names, data, 23)


def gpuz(z: zipfile.ZipFile, notes: dict) -> Table:
    lines = text(z, 'data_package/raw_logs/4080/4080slog.txt', 'gb18030')
    header = [x.strip() for x in next(lines).split(',')]
    if header[0] != 'Date' or header[-1] != '' or len(header) != 29:
        raise ValueError('gpuz schema')
    stamps, values = [], []
    for line in islice(lines, LIMIT):
        fields = [x.strip() for x in line.split(',')]
        if len(fields) != 29 or fields[-1] != '':
            raise ValueError('gpuz width')
        stamps.append(micros(datetime.strptime(fields[0], '%Y-%m-%d %H:%M:%S')))
        values.append([np.nan if x == '-' else number(x) for x in fields[1:28]])
    notes.update(member='raw_logs/4080/4080slog.txt', encoding='gb18030', local_time_as_utc=True, missing_marker='-')
    return indexed(header[1:28], values, 27, stamps, 'timestamp_us', notes)


def relative_us(text: str) -> int:
    value = Decimal(text) * 1_000_000
    if value != value.to_integral_value():
        raise ValueError(f'sub-microsecond time: {text}')
    return int(value)


def pamap2(z: zipfile.ZipFile, notes: dict) -> Table:
    parts = ['temp', 'acc16_x', 'acc16_y', 'acc16_z', 'acc6_x', 'acc6_y', 'acc6_z', 'gyro_x', 'gyro_y', 'gyro_z',
             'mag_x', 'mag_y', 'mag_z', 'orient_0', 'orient_1', 'orient_2', 'orient_3']
    names = ['heart_rate', *[f'{unit}_{p}' for unit in ('hand', 'chest', 'ankle') for p in parts]]
    with zipfile.ZipFile(io.BytesIO(z.read('PAMAP2_Dataset.zip'))) as inner:
        lines = text(inner, 'PAMAP2_Dataset/Protocol/subject101.dat', 'ascii')
        stamps, values = [], []
        for line in islice(lines, LIMIT):
            fields = line.split()
            if len(fields) != 54:
                raise ValueError('pamap2 width')
            stamps.append(relative_us(fields[0]))
            values.append([number(x) for x in fields[2:]])
    notes.update(member='PAMAP2_Dataset/Protocol/subject101.dat', excluded_columns=['activity_id'], nan_token='NaN')
    return build(names, values, 52, stamps, 'time_us')


def opportunity(z: zipfile.ZipFile, notes: dict) -> Table:
    legend = text(z, 'OpportunityUCIDataset/dataset/column_names.txt', 'ascii').read().splitlines()
    columns = [line.split(' ', 2)[2] for line in legend if line.startswith('Column: ')]
    if len(columns) != 250 or columns[0] != 'MILLISEC' or columns[243] != 'Locomotion':
        raise ValueError('opportunity schema')
    stamps, values = [], []
    for line in islice(text(z, 'OpportunityUCIDataset/dataset/S1-ADL1.dat', 'ascii'), LIMIT):
        fields = line.split()
        if len(fields) != 250:
            raise ValueError('opportunity width')
        stamps.append(int(fields[0]))
        values.append([number(x) for x in fields[1:243]])
    notes.update(member='dataset/S1-ADL1.dat', excluded_columns=columns[243:], nan_token='NaN')
    return build([f'{i}: {c.split(";")[0]}' for i, c in enumerate(columns[1:243], 2)], values, 242, stamps, 'time_ms')


def kelmarsh(z: zipfile.ZipFile, notes: dict) -> Table:
    member = 'Turbine_Data_Kelmarsh_1_2022-01-01_-_2023-01-01_228.csv'
    rows = csv.reader(text(z, member), strict=True)
    preamble = list(islice(rows, 9))
    if '# Time zone: UTC' not in [r[0] for r in preamble if r]:
        raise ValueError('kelmarsh time zone')
    header = next(rows)
    if header[0] != '# Date and time' or len(header) != 303:
        raise ValueError('kelmarsh schema')
    stamps, values = [], []
    for row in islice(rows, LIMIT):
        if len(row) != 303:
            raise ValueError('kelmarsh width')
        stamps.append(micros(datetime.fromisoformat(row[0])))
        values.append([number(x) for x in row[1:]])
    notes.update(member=member, turbine='Kelmarsh 1', time_zone='UTC', nan_token='NaN')
    return build(header[1:], values, 302, stamps)


def bitbrains(z: zipfile.ZipFile, notes: dict) -> Table:
    lines = text(z, 'fastStorage/2013-8/1.csv', 'ascii')
    header = [x.strip() for x in next(lines).split(';')]
    if header[0] != 'Timestamp [ms]' or len(header) != 11:
        raise ValueError('bitbrains schema')
    stamps, values = [], []
    for line in islice(lines, LIMIT):
        fields = [x.strip() for x in line.split(';')]
        if len(fields) != 11:
            raise ValueError('bitbrains width')
        stamps.append(int(fields[0]) * 1_000_000)
        values.append([number(x) for x in fields[1:]])
    notes.update(member='fastStorage/2013-8/1.csv', vm=1, source_time='Unix seconds despite the [ms] label')
    return build(header[1:], values, 10, stamps)


READERS = {'gas322': gas, 'elec321': electricity, 'elder799': elder, 'mhealth': mhealth, 'gpuz': gpuz, 'pamap2': pamap2, 'opportunity': opportunity, 'kelmarsh': kelmarsh, 'bitbrains': bitbrains}


def load(folder: Path, case: str, notes: dict) -> Table:
    if case in CONTROLS:
        from experiments.n1.inputs import load as control
        return control(folder, case, notes)
    if case not in READERS:
        raise ValueError('unknown dataset')
    with zipfile.ZipFile(folder.resolve() / f'{case}.dat') as z:
        return READERS[case](z, notes)
