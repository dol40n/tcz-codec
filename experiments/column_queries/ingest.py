"""Strict CSV reading against an explicit schema."""
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np

from experiments.column_queries.schema import Schema

FLOAT = re.compile(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')
INT = re.compile(r'[+-]?\d+')
EPOCH = datetime(1970, 1, 1)
SCALE = {'epoch_s': 1_000_000, 'epoch_ms': 1_000, 'epoch_us': 1}


class InputError(ValueError):
    pass


@dataclass
class Sample:
    names: list[str]
    types: list[str]
    cols: list[np.ndarray]
    line_starts: np.ndarray
    header_bytes: int
    stats: dict = field(default_factory=dict)

    @property
    def rows(self) -> int:
        return len(self.cols[0])


def micros(text: str, fmt: str) -> tuple[int, bool]:
    if fmt in SCALE:
        try:
            value = Decimal(text) * SCALE[fmt]
        except InvalidOperation:
            raise ValueError('not a number') from None
        if not value.is_finite() or value != value.to_integral_value():
            raise ValueError('sub-microsecond or non-finite time')
        return int(value), str(int(Decimal(text))) == text
    if fmt == 'iso':
        dt = datetime.fromisoformat(text)
        back = dt.isoformat(sep=text[10] if len(text) > 10 else 'T')
    else:
        dt = datetime.strptime(text, fmt)
        back = dt.strftime(fmt)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    delta = dt - EPOCH
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds, back == text


def split_lines(raw: bytes) -> tuple[list[bytes], list[int], str]:
    ends = '\n' if raw.endswith(b'\n') else 'none'
    lines = raw.split(b'\n')
    if ends == '\n':
        lines.pop()
    starts, at = [], 0
    for line in lines:
        starts.append(at)
        at += len(line) + 1
    crlf = [line.endswith(b'\r') for line in lines]
    if any(crlf):
        if not all(crlf[:-1] if ends == 'none' else crlf):
            raise InputError('mixed line endings (\\n and \\r\\n)')
        lines = [line[:-1] if line.endswith(b'\r') else line for line in lines]
        ends = '\r\n'
    return lines, starts, ends


def fields(line: bytes, number: int, schema: Schema) -> list[str]:
    try:
        text = line.decode(schema.encoding)
    except UnicodeDecodeError:
        raise InputError(f'line {number}: not valid {schema.encoding}') from None
    if '"' in text:
        raise InputError(f'line {number}: quoted fields are not supported')
    parts = text.split(schema.delimiter)
    if schema.trailing_delimiter:
        if parts[-1].strip() if schema.trim else parts[-1]:
            raise InputError(f'line {number}: expected a trailing delimiter')
        parts.pop()
    if len(parts) != len(schema.columns):
        raise InputError(f'line {number}: {len(parts)} fields, schema has {len(schema.columns)}')
    return [p.strip(' \t') for p in parts] if schema.trim else parts


def read(path: Path, schema: Schema) -> Sample:
    raw = Path(path).read_bytes()
    if raw.startswith(b'\xef\xbb\xbf') and schema.encoding.lower().replace('_', '-') in ('utf-8', 'utf8'):
        raise InputError('file starts with a UTF-8 byte order mark: set encoding = "utf-8-sig"')
    lines, starts, ending = split_lines(raw)
    first = schema.skip_lines + 1
    if len(lines) <= first:
        raise InputError('no data rows after the header')
    header = fields(lines[schema.skip_lines], first, schema)
    expected = [c.name for c in schema.columns]
    if header != expected:
        bad = next(i for i, (a, b) in enumerate(zip(header, expected)) if a != b)
        raise InputError(f'header column {bad + 1} does not match the schema')
    ncols = len(schema.columns)
    texts = [[] for _ in range(ncols)]
    for n, line in enumerate(lines[first:], start=first + 1):
        if not line:
            raise InputError(f'line {n}: empty line')
        for store, value in zip(texts, fields(line, n, schema)):
            store.append(value)
    rows = len(texts[0])
    tokens = set(schema.missing)
    stats = dict(rows=rows, line_ending=ending, skipped_columns=sum(c.type == 'skip' for c in schema.columns),
                 missing_tokens=len(tokens))
    t = schema.time_index
    stamps, time_same = np.empty(rows, dtype=np.int64), 0
    for i, s in enumerate(texts[t]):
        try:
            stamps[i], same = micros(s, schema.time_format)
        except (ValueError, OverflowError) as e:
            raise InputError(f'line {first + 1 + i}: time "{s}" does not match the format ({e})') from None
        time_same += same
    cols, names, types, missing, same_text, values = [stamps], [], [], [], 0, 0
    for c in schema.values:
        kind, store = schema.columns[c].type, texts[c]
        pattern = FLOAT if kind == 'float64' else INT
        out = np.empty(rows, dtype=np.float64 if kind == 'float64' else np.int64)
        gaps = 0
        for i, s in enumerate(store):
            if s in tokens:
                if kind == 'int64':
                    raise InputError(f'line {first + 1 + i}: missing value in an int64 column; declare it float64')
                out[i] = np.nan
                gaps += 1
            elif pattern.fullmatch(s):
                v = float(s) if kind == 'float64' else int(s)
                if kind == 'int64' and not -2**63 <= v < 2**63:
                    raise InputError(f'line {first + 1 + i}: integer out of int64 range')
                out[i] = v
                same_text += (repr(v) if kind == 'float64' else str(v)) == s
            elif s == '':
                raise InputError(f'line {first + 1 + i}: empty value and no missing token "" in the schema')
            else:
                raise InputError(f'line {first + 1 + i}: value is not a {kind} number')
        if kind == 'float64' and np.isinf(out).any():
            raise InputError('a value overflows float64')
        values += rows - gaps
        cols.append(out)
        names.append(schema.columns[c].name)
        types.append(kind)
        missing.append(gaps)
    order = np.diff(stamps)
    stats.update(
        time_text_same=time_same, value_text_same=same_text, numeric_fields=values,
        missing_values=int(sum(missing)), missing_per_column=missing,
        duplicate_times=int((order == 0).sum()), backward_times=int((order < 0).sum()),
        csv_text_from_numbers=(time_same == rows and same_text == values and stats['skipped_columns'] == 0
                               and (sum(missing) == 0 or len(tokens) == 1) and not schema.trim))
    return Sample(names, types, cols, np.asarray(starts[first:], dtype=np.int64), starts[first], stats)
