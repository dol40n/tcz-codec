"""Check that relative links and anchors in the Markdown files resolve."""
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r'!?\[[^\]]*\]\(([^)\s]+)\)')


def anchors(path: Path) -> set[str]:
    out = set()
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('#'):
            title = line.lstrip('#').strip().lower()
            out.add(re.sub(r'[^\w\- ]', '', title).replace(' ', '-'))
    return out


def files() -> list[Path]:
    skip = {'target', '.venv', 'venv', 'node_modules', '.git'}
    return [p for p in ROOT.rglob('*.md') if not skip & set(p.relative_to(ROOT).parts)]


def main() -> int:
    bad = []
    for page in files():
        for target in LINK.findall(page.read_text(encoding='utf-8')):
            if re.match(r'[a-z]+:', target):
                continue
            name, _, anchor = target.partition('#')
            path = (page.parent/unquote(name)).resolve() if name else page
            if not path.exists() or not path.is_relative_to(ROOT):
                bad.append(f'{page.relative_to(ROOT)}: {target}')
            elif anchor and path.suffix == '.md' and unquote(anchor) not in anchors(path):
                bad.append(f'{page.relative_to(ROOT)}: no anchor {target}')
    print('\n'.join(bad) if bad else f'{len(files())} files, all relative links resolve')
    return int(bool(bad))


if __name__ == '__main__':
    sys.exit(main())
