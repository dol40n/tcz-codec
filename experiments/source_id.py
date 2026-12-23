"""Content ID of the codec: SHA-256 over the hashes of its sources. It identifies an implementation, not the TCZ2 format.

    python -m experiments.source_id              # ID of this tree
    python -m experiments.source_id --files      # with the hash of every file
"""
import argparse
import json
from pathlib import Path

from .data import ROOT, digest, pack, sha

CURRENT = '866dea9e4a34'


def group(paths) -> dict:
    hashes = {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(paths)}
    return dict(id=sha(pack(hashes)), files=hashes)


def codec() -> dict:
    src, rust = ROOT/'src', ROOT/'rust'
    return group([*src.glob('*.py'), *(rust/'src').glob('*.rs'), rust/'Cargo.toml', rust/'Cargo.lock',
                  ROOT/'requirements.txt'])


def harness(*folders: str) -> dict:
    root = ROOT/'experiments'
    return group([*root.glob('*.py'), *(p for f in folders for p in (root/f).glob('*.py'))])


def require(expected: str | None) -> dict:
    """The codec group; with `expected` (a full ID or a prefix), refuse to measure a different codec."""
    found = codec()
    if expected and not found['id'].startswith(expected):
        raise ValueError(f'codec {found["id"]} is not the expected {expected}')
    return found


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--files', action='store_true')
    found = codec()
    print(json.dumps(found, indent=2) if parser.parse_args().files else found['id'])
