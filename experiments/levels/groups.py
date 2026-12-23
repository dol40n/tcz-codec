"""Reporting groups for Elec321 and Kelmarsh."""
import json
import sys
from pathlib import Path

root = Path(sys.argv[1]) / 'docs/results'
dec = json.loads((root / 'speed/ladder-decisions.json').read_text())['decisions']
pairs = [d['column'] for d in dec if d['pair']]
rejected = [d['column'] for d in dec if d['candidate'] and not d['pair']]
b3g = [c['column'] for c in json.loads((root / 'audits/correction-bound-columns.json').read_text()) if c['mask']]
assert (len(pairs), len(rejected), len(b3g)) == (32, 178, 209)
out = dict(elec321=dict(pairs32=pairs, rejected178=rejected), kelmarsh=dict(b3g209=b3g))
Path(sys.argv[2]).write_text(json.dumps(out))
print({w: {g: len(c) for g, c in v.items()} for w, v in out.items()})
