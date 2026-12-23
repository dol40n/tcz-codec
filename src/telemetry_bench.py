#!/usr/bin/env python3
"""Reproduce a lossless numeric telemetry experiment on the public UCI sample."""

import argparse
import csv
import ctypes as ct
import ctypes.util
import hashlib
import io
import itertools
import json
import re
import struct
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

SOURCE = 'https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption'
UCI_URL = 'https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip'
UCI_SHA256 = '9f84b46ade8a2d8e1286ec4b2b6c2987a45a755c59f263be3b3b3d10dfbda3ff'
MEMBER = 'household_power_consumption.txt'
CHANNELS = ('Global_active_power', 'Global_reactive_power', 'Voltage', 'Global_intensity',
            'Sub_metering_1', 'Sub_metering_2', 'Sub_metering_3')
SCALES = (1000, 1000, 1000, 1000, 1, 1, 1)
HEADER = ('Date', 'Time', *CHANNELS)
LEVEL = 3
MODES = ('int32_le', 'byte_shuffle', 'delta_varint', 'delta2_varint')
PREDICTORS = ('independent', 'voltage_times_current', 'sum_submeters')
MAX_ZIP_BYTES = 64 * 1024 * 1024


class Zstd:
    """Use the native libzstd one-shot API; no Python packages required."""

    def __init__(self, library: str | None = None):
        candidates = [library] if library else [ctypes.util.find_library('zstd'), 'libzstd.so.1',
                                                '/opt/homebrew/lib/libzstd.dylib',
                                                '/usr/local/lib/libzstd.dylib', 'libzstd.dll']
        for path in filter(None, candidates):
            try:
                lib = ct.CDLL(path)
                break
            except OSError:
                continue
        else:
            raise ValueError('libzstd not found; install it or set --libzstd PATH')
        s, p = ct.c_size_t, ct.c_void_p
        signatures = {
            'ZSTD_compressBound': ([s], s),
            'ZSTD_compress': ([p, s, p, s, ct.c_int], s),
            'ZSTD_decompress': ([p, s, p, s], s),
            'ZSTD_isError': ([s], ct.c_uint),
            'ZSTD_getErrorName': ([s], ct.c_char_p),
            'ZSTD_versionString': ([], ct.c_char_p),
        }
        for name, (args, result) in signatures.items():
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = args, result
        self.lib = lib

    @property
    def version(self) -> str:
        return self.lib.ZSTD_versionString().decode('ascii')

    def check(self, size: int) -> int:
        if self.lib.ZSTD_isError(size):
            raise ValueError(self.lib.ZSTD_getErrorName(size).decode('ascii'))
        return size

    def compress(self, raw: bytes) -> tuple[bytes, int]:
        out = ct.create_string_buffer(self.lib.ZSTD_compressBound(len(raw)))
        size = self.check(self.lib.ZSTD_compress(out, len(out), raw, len(raw), LEVEL))
        return out.raw[:size], len(raw)

    def decompress(self, frame: tuple[bytes, int]) -> bytes:
        payload, size = frame  # size is measured by the encoder in this in-memory experiment
        out = ct.create_string_buffer(size)
        if self.check(self.lib.ZSTD_decompress(out, size, payload, len(payload))) != size:
            raise ValueError('unexpected uncompressed size')
        return out.raw


def deltas(values: tuple[int, ...]) -> tuple[int, ...]:
    return (values[0], *(b - a for a, b in itertools.pairwise(values)))


def pack_varints(values: tuple[int, ...]) -> bytes:
    out = bytearray()
    for x in values:
        n = 2 * x if x >= 0 else -2 * x - 1  # ZigZag
        while n >= 128:
            out.append((n & 127) | 128)
            n >>= 7
        out.append(n)
    return bytes(out)


def unpack_varints(raw: bytes) -> tuple[int, ...]:
    out = []
    value = shift = 0
    for b in raw:
        value |= (b & 127) << shift
        if b & 128:
            shift += 7
        else:
            out.append((value >> 1) ^ -(value & 1))
            value = shift = 0
    if shift:
        raise ValueError('truncated varint')
    return tuple(out)


def transform(values: tuple[int, ...], mode: str) -> bytes:
    if mode in ('int32_le', 'byte_shuffle'):
        raw = struct.pack(f'<{len(values)}i', *values)
        return raw if mode == 'int32_le' else b''.join(raw[i::4] for i in range(4))
    if mode == 'delta_varint':
        return pack_varints(deltas(values))
    if mode == 'delta2_varint':
        return pack_varints(deltas(deltas(values)))
    raise ValueError(f'unknown transform: {mode}')


def invert(raw: bytes, mode: str, rows: int) -> tuple[int, ...]:
    if mode in ('int32_le', 'byte_shuffle'):
        if len(raw) != rows * 4:
            raise ValueError('wrong size for an int32 column')
        if mode == 'byte_shuffle':
            raw = bytes(b for t in zip(*(raw[i*rows:(i+1)*rows] for i in range(4))) for b in t)
        return struct.unpack(f'<{rows}i', raw)
    if mode not in ('delta_varint', 'delta2_varint'):
        raise ValueError(f'unknown transform: {mode}')
    values = unpack_varints(raw)
    if len(values) != rows:
        raise ValueError('wrong number of decoded values')
    values = tuple(itertools.accumulate(values))
    return tuple(itertools.accumulate(values)) if mode == 'delta2_varint' else values


def prediction(columns: tuple[tuple[int, ...], ...], mode: str) -> tuple[int, ...]:
    if mode == 'independent':
        return (0,) * len(columns[0])
    if mode == 'voltage_times_current':
        # mV * mA -> W, nearest integer; exact integer arithmetic.
        return tuple((v * i + 500_000) // 1_000_000 for v, i in zip(columns[2], columns[3]))
    if mode == 'sum_submeters':
        # Wh per one-minute interval -> W; only the instrumented circuits.
        return tuple(60 * sum(row) for row in zip(*columns[4:7]))
    raise ValueError(f'unknown predictor: {mode}')


def milli(value: str) -> int:
    match = re.fullmatch(r'([+-]?)([0-9]+)(?:\.([0-9]{1,3}))?', value)
    if match is None:
        raise ValueError(f'invalid UCI numeric field: {value!r}')
    sign, whole, fraction = match.groups()
    magnitude = 1000 * int(whole) + int((fraction or '').ljust(3, '0'))
    return -magnitude if sign == '-' else magnitude


def iter_numeric_rows(stream):
    reader = csv.reader(stream, delimiter=';')
    if tuple(next(reader, ())) != HEADER:
        raise ValueError('unexpected UCI column names or ordering')
    for row in reader:
        if len(row) != len(HEADER):
            raise ValueError(f'wrong field count at line {reader.line_num}')
        fields = row[2:]
        if any(field in ('?', '') for field in fields):
            continue
        pp, qp, v, i, *sub = map(milli, fields)
        if any(x % 1000 for x in sub):
            raise ValueError(f'nonintegral submeter reading at line {reader.line_num}')
        yield pp, qp, v, i, *(x // 1000 for x in sub)


def measure(rows: tuple[tuple[int, ...], ...], zstd: Zstd) -> tuple[dict[str, int], str]:
    columns = tuple(zip(*rows, strict=True))

    def options(values):
        # Validate every candidate; the test never counts an unverified transform.
        sizes = {}
        for mode in MODES:
            frame = zstd.compress(transform(values, mode))
            if invert(zstd.decompress(frame), mode, len(rows)) != values:
                raise ValueError(f'round trip failed for {mode}')
            sizes[mode] = len(frame[0])
        return sizes

    independent = [options(column) for column in columns]
    independent_size = sum(min(sizes.values()) for sizes in independent)
    power_sizes = {'independent': min(independent[0].values())}
    for mode in PREDICTORS[1:]:
        predicted = prediction(columns, mode)
        residual = tuple(x - y for x, y in zip(columns[0], predicted))
        power_sizes[mode] = min(options(residual).values())
        if tuple(r + p for r, p in zip(residual, predicted)) != columns[0]:
            raise ValueError(f'predictor round trip failed for {mode}')
    winner = min(power_sizes, key=power_sizes.__getitem__)  # ties prefer independent
    saved = power_sizes['independent'] - power_sizes[winner]
    # Count a hypothetical block header: 4 bytes for rows plus 1 mode/predictor
    # byte and a 4-byte frame length for each column. No file is serialized.
    metadata = 4 + 5 * len(CHANNELS)
    return {
        'int32_zstd': metadata + sum(s['int32_le'] for s in independent),
        'delta_varint_zstd': metadata + sum(s['delta_varint'] for s in independent),
        'best_independent': metadata + independent_size,
        'best_with_predictor': metadata + independent_size - saved,
        'bytes_saved': saved,
    }, winner


def benchmark(raw: bytes, zstd: Zstd, blocks: int, block_rows: int) -> dict:
    fingerprint = hashlib.sha256(raw).hexdigest()
    if fingerprint != UCI_SHA256:
        raise ValueError(f'UCI ZIP SHA-256 mismatch: {fingerprint}; expected {UCI_SHA256}')
    totals: Counter[str] = Counter()
    wins: Counter[str] = Counter(dict.fromkeys(PREDICTORS, 0))
    with zipfile.ZipFile(io.BytesIO(raw)) as archive, archive.open(MEMBER) as member:
        with io.TextIOWrapper(member, encoding='ascii', newline='') as stream:
            rows = iter_numeric_rows(stream)
            for _ in range(blocks):
                batch = tuple(itertools.islice(rows, block_rows))
                if len(batch) != block_rows:
                    raise ValueError('requested more valid rows than the archive contains')
                sizes, winner = measure(batch, zstd)
                totals.update(sizes)
                wins[winner] += 1
    return {
        'source': SOURCE, 'zip_sha256': fingerprint, 'python': sys.version.split()[0],
        'zstd': zstd.version, 'zstd_level': LEVEL, 'blocks': blocks, 'block_rows': block_rows,
        'rows': blocks * block_rows, 'numeric_channels': dict(zip(CHANNELS, SCALES)),
        'block_metadata_bytes_estimated': 4 + 5 * len(CHANNELS),
        'bytes': dict(totals), 'predictor_wins': dict(wins),
        'percent_saved_vs_best_independent': 100 * totals['bytes_saved'] / totals['best_independent'],
        'numeric_round_trip_verified': True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--download-uci', action='store_true', help='download the pinned public UCI ZIP using curl')
    source.add_argument('--zip', type=Path, help='read the same UCI ZIP from disk; no network')
    parser.add_argument('--libzstd', help='override native libzstd path')
    parser.add_argument('--blocks', type=int, default=32)
    parser.add_argument('--block-rows', type=int, default=4096)
    args = parser.parse_args()
    if not 1 <= args.blocks or not 1 <= args.block_rows <= 65_536:
        parser.error('--blocks must be positive and --block-rows must be in [1, 65536]')
    try:
        zstd = Zstd(args.libzstd)
        if args.download_uci:
            raw = subprocess.check_output([
                'curl', '-fsSL', '--max-time', '45', '--max-filesize', str(MAX_ZIP_BYTES), UCI_URL,
            ])
        else:
            with args.zip.open('rb') as file:
                raw = file.read(MAX_ZIP_BYTES + 1)
        if len(raw) > MAX_ZIP_BYTES:
            raise ValueError('input ZIP exceeds 64 MiB')
        report = benchmark(raw, zstd, args.blocks, args.block_rows)
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile, KeyError) as exc:
        parser.exit(1, f'benchmark failed: {exc}\n')
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
