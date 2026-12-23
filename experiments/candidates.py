"""Check local N1 files; print proposed hashes without writing or running any codec."""
import argparse
import json
from pathlib import Path

from experiments.data import ROOT, digest


KEYS = ('ett', 'uci374', 'opsd', 'uci551', 'uci447', 'uci791', 'smd', 'psm', 'uci360', 'uci501')


def verify(folder: Path, manifest: dict) -> dict:
    folder = folder.resolve(strict=True)
    if set(KEYS) != set(manifest):
        raise ValueError('unexpected candidate list')
    result = {}
    for key in KEYS:
        file = folder / f'{key}.dat'
        if not file.is_file() or file.is_symlink():
            raise ValueError(f'missing regular input: {key}.dat')
        entry = manifest[key]
        size = file.stat().st_size
        if not size or size != entry.get('bytes', size):
            raise ValueError(f'unexpected size: {key}')
        fingerprint = digest(file)
        if entry['sha256'] is not None and entry['sha256'] != fingerprint:
            raise ValueError(f'SHA-256 mismatch: {key}')
        result[key] = dict(url=entry['url'], bytes=size, sha256=fingerprint)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    manifest = json.loads((ROOT/'docs/results/n1/candidates.json').read_text())
    print(json.dumps(verify(parser.parse_args().folder, manifest), indent=2))
