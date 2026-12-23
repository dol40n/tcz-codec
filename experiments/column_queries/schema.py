"""Explicit input schema (TOML): every CSV column is named with its type; nothing is inferred at run time."""
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

TYPES = ('timestamp', 'float64', 'int64', 'skip')
TIME_FORMATS = ('epoch_s', 'epoch_ms', 'epoch_us', 'iso')


class SchemaError(ValueError):
    pass


@dataclass
class Column:
    name: str
    type: str


@dataclass
class Schema:
    columns: list[Column]
    time_format: str
    encoding: str = 'utf-8'
    delimiter: str = ','
    skip_lines: int = 0
    trim: bool = False
    trailing_delimiter: bool = False
    missing: list[str] = field(default_factory=list)

    @property
    def time_index(self) -> int:
        return next(i for i, c in enumerate(self.columns) if c.type == 'timestamp')

    @property
    def values(self) -> list[int]:
        return [i for i, c in enumerate(self.columns) if c.type in ('float64', 'int64')]


def _get(table: dict, key: str, kind, default=None):
    value = table.get(key, default)
    if value is None:
        raise SchemaError(f'schema: missing "{key}"')
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise SchemaError(f'schema: "{key}" must be {kind.__name__}')
    return value


def parse(text: str) -> Schema:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise SchemaError(f'schema: not valid TOML ({e})') from None
    unknown = set(raw) - {'csv', 'time', 'missing', 'columns'}
    if unknown:
        raise SchemaError(f'schema: unknown sections {sorted(unknown)}')
    csv, time, missing = raw.get('csv', {}), raw.get('time', {}), raw.get('missing', {})
    for name, table, allowed in (('csv', csv, {'encoding', 'delimiter', 'skip_lines', 'trim', 'trailing_delimiter'}),
                                 ('time', time, {'format'}), ('missing', missing, {'tokens'})):
        if set(table) - allowed:
            raise SchemaError(f'schema: unknown keys in [{name}]: {sorted(set(table) - allowed)}')
    cols = raw.get('columns')
    if not isinstance(cols, list) or not cols:
        raise SchemaError('schema: [[columns]] must list every CSV column')
    columns = []
    for c in cols:
        if not isinstance(c, dict) or set(c) - {'name', 'type'}:
            raise SchemaError('schema: each [[columns]] entry has only "name" and "type"')
        col = Column(_get(c, 'name', str), _get(c, 'type', str))
        if col.type not in TYPES:
            raise SchemaError(f'schema: column type must be one of {TYPES}')
        columns.append(col)
    names = [c.name for c in columns]
    if len(set(names)) != len(names):
        raise SchemaError('schema: duplicate column names')
    if sum(c.type == 'timestamp' for c in columns) != 1:
        raise SchemaError('schema: exactly one column must have type "timestamp"')
    if not any(c.type in ('float64', 'int64') for c in columns):
        raise SchemaError('schema: no measured columns')
    tokens = missing.get('tokens', [])
    if not isinstance(tokens, list) or not all(isinstance(t, str) for t in tokens):
        raise SchemaError('schema: [missing] tokens must be a list of strings')
    fmt = _get(time, 'format', str)
    if fmt not in TIME_FORMATS and '%' not in fmt:
        raise SchemaError(f'schema: time format must be one of {TIME_FORMATS} or a strptime pattern')
    delimiter = _get(csv, 'delimiter', str, ',')
    if len(delimiter) != 1 or delimiter in '"\'\r\n':
        raise SchemaError('schema: delimiter must be one plain character')
    skip = _get(csv, 'skip_lines', int, 0)
    if skip < 0:
        raise SchemaError('schema: skip_lines must be >= 0')
    encoding = _get(csv, 'encoding', str, 'utf-8')
    try:
        'x'.encode(encoding)
    except LookupError:
        raise SchemaError(f'schema: unknown encoding {encoding}') from None
    return Schema(columns, fmt, encoding, delimiter, skip, _get(csv, 'trim', bool, False),
                  _get(csv, 'trailing_delimiter', bool, False), tokens)


def load(path: Path) -> Schema:
    return parse(Path(path).read_text(encoding='utf-8'))
