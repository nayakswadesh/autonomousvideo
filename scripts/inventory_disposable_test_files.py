"""Inventory a narrowly scoped set of regenerable test folders; never delete files."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    candidates = [p for p in ROOT.iterdir() if p.is_dir() and
                  (p.name.startswith('.pytest') or p.name.startswith('.test-run')
                   or p.name == '.ruff_cache')]
    candidates += [p for p in (ROOT/'tests').iterdir() if p.is_dir() and
                   (p.name.startswith('_tmp_') or p.name == '__pycache__')]
    candidates += [p for p in (ROOT/'projects').iterdir() if p.is_dir() and
                   (p.name.startswith('test-temp-') or p.name.startswith('test-cache-'))]
    candidates += [p for p in (ROOT/'projects/runtime').iterdir() if p.is_dir() and
                   (p.name.endswith('-tests-20261023-a') or p.name.endswith('-tests-20261023-b')
                    or p.name.endswith('-tests-20261023-c') or p.name.endswith('-tests-20261023-d')
                    or p.name == 'pytest-spoken-numbers-20261012-a'
                    or p.name in ('v04-package-check','v05-package-check'))]
    if (ROOT/'output/test-temp').is_dir():
        candidates.append(ROOT/'output/test-temp')
    records, skipped = [], []
    for path in sorted(candidates):
        resolved = path.resolve()
        if not resolved.is_relative_to(ROOT) or path.is_symlink() or path.is_junction():
            skipped.append({'path':str(path),'reason':'outside workspace or link'})
            continue
        files, size, problem = 0, 0, None
        for current, directories, names in os.walk(path, followlinks=False):
            for name in directories+names:
                item = Path(current)/name
                if item.is_symlink() or item.is_junction():
                    problem = 'contains link; left intact'
                    break
            if problem:
                break
            for name in names:
                item = Path(current)/name
                files += 1
                size += item.stat().st_size
        if problem:
            skipped.append({'path':str(path),'reason':problem})
        else:
            records.append({'path':str(resolved),'relative':resolved.relative_to(ROOT).as_posix(),
                            'files':files,'bytes':size})
    output = ROOT/'output/maintenance/cleanup-20261112-inventory.json'
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({'workspace':str(ROOT),'targets':records,'skipped':skipped},indent=2),encoding='utf-8')
    print(json.dumps({'directories':len(records),'files':sum(x['files'] for x in records),
                      'bytes':sum(x['bytes'] for x in records),'skipped':skipped,
                      'manifest':str(output)},indent=2))


if __name__ == '__main__':
    main()
