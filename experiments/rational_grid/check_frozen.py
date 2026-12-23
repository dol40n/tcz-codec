"""Decode saved 26A files with a separate version of the codec."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from src import tcz, tcz_rs

files, binary = Path(sys.argv[1]), Path(sys.argv[2])
same = lambda a, b: len(a) == len(b) and all(np.array_equal(np.asarray(x).view(np.int64), np.asarray(y).view(np.int64))
                                             for x, y in zip(a, b))
ok = {'python': 0, 'rust': 0, 'files': 0}
with tempfile.TemporaryDirectory() as t:
    for f in sorted(files.glob('*.tcz')):
        cols = tcz_rs.read_plain(files / (f.name.split('.')[0] + '.tczd'))
        ok['files'] += 1
        ok['python'] += same(tcz.decode(f.read_bytes()), cols)
        subprocess.run([str(binary), 'decode', str(f), t + '/x.tczd'], check=True, capture_output=True)
        ok['rust'] += same(tcz_rs.read_plain(Path(t) / 'x.tczd'), cols)
print(json.dumps(dict(ok, decoder_tree=tcz.__file__, binary=str(binary))))
