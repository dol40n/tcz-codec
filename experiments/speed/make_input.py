"""Prepare the Kelmarsh test window as a TCZD file."""
import hashlib
import json
import resource
import sys
import tempfile
from pathlib import Path

import numpy as np

from src import tcz_rs
from experiments.data import Table, digest
from experiments.gpu import project
from experiments.n1.experiment import rules_for
from experiments.n2.inputs import STUDY, train_count
from experiments.n2.run import describe, prepare

CASE, ROWS, COLUMNS = 'kelmarsh', 50512, 263
INPUT_SHA = 'a87a57332296319fbf0a12f7cd84dafcfff665b4e49418f0393b7551ad56e2e8'
REDUCED_SHA = '613430a99ddd08fadd36bbe30b349515d3a2bf9bd7fc02b69eb183681779dc0f'


def need(ok: bool, what: str) -> None:
    if not ok:
        print(json.dumps(dict(ok=False, why=what)))
        sys.exit(2)


def main(inputs: Path, out: Path, info_out: Path) -> None:
    pinned = json.loads((STUDY / 'candidates.json').read_text())[CASE]
    source = inputs.resolve(strict=True) / f'{CASE}.dat'
    need(source.is_file() and not source.is_symlink() and source.stat().st_size == pinned['bytes'], 'input size')
    need(digest(source) == pinned['sha256'], 'kelmarsh.dat SHA-256 differs')
    with tempfile.TemporaryDirectory() as tmp:
        info = prepare(inputs, CASE, Path(tmp))
        with np.load(Path(tmp) / f'{CASE}.npz', allow_pickle=False) as data:
            table = Table(data['names'].tolist(), [data['time'], *data['values']])
    need(info['input_sha256'] == INPUT_SHA and info['reduced']['sha256'] == REDUCED_SHA, 'lock hashes differ')
    ntrain = train_count(CASE)
    test = table.subset(slice(ntrain, None))
    reduced = project(test, rules_for(table.subset(slice(ntrain))))
    desc = describe(reduced)
    need(desc['sha256'] == REDUCED_SHA and len(reduced.cols) == COLUMNS and desc['rows'] == ROWS, 'reduced differs')
    need(reduced.cols[0].dtype == np.int64 and all(c.dtype == np.float64 for c in reduced.cols[1:]), 'dtypes')
    tcz_rs.write_plain(out, reduced.cols)
    raw = out.read_bytes()
    s = resource.getrusage(resource.RUSAGE_SELF)
    res = dict(ok=True, case=CASE, rows=ROWS, columns=COLUMNS, input_sha256=INPUT_SHA, reduced_sha256=REDUCED_SHA,
               tczd_bytes=len(raw), tczd_sha256=hashlib.sha256(raw).hexdigest(), nan_values=int(sum(desc['nan_by_channel'])),
               cpu_s=round(s.ru_utime + s.ru_stime, 2))
    info_out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res))


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
