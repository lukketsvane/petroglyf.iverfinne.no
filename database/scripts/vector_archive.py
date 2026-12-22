"""Write the full gallery ZIP using only the Python standard library."""

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


PATH_CHARS = re.compile(r"[MmZzLlHhVvCcSsQqTtAa0-9eE+.,\s-]+")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def svg(box, path, rule):
    coords = [float(v) for v in box.split()]
    require(len(coords) == 4 and all(map(math.isfinite, coords)) and min(coords[2:]) > 0, 'Invalid SVG bounds')
    require(path.lstrip().startswith(('M', 'm')) and PATH_CHARS.fullmatch(path) and rule in ('nonzero', 'evenodd'),
            'Unexpected path data')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">'
            f'<path fill-rule="{rule}" d="{path}"/></svg>' + '\n').encode()


def write_archive(source, output, on_chunk=None):
    index = json.loads((source / 'index.json').read_bytes())
    pending = defaultdict(dict)
    ids, groups = [], Counter()
    for key, label, group, chunk in index['records']:
        require(all(re.fullmatch('[A-Za-z0-9_.-]+', v) and v not in {'.', '..'} for v in (key, group)),
                'Unsafe SVG name')
        ids.append(key)
        pending[chunk][key] = label, group
        groups[group] += 1
    require(len(ids) == len(set(ids)) == index['total'],
            'Mismatched tracing IDs')
    require(groups == {g['key']: g['count'] for g in index['groups']} and
            set(pending) == set(range(len(index['chunks']))), 'Invalid collection or chunk counts')
    with ZipFile(output, 'w') as bundle:
        for pos, desc in enumerate(index['chunks']):
            name = desc['file']
            require(re.fullmatch(r'[a-zA-Z0-9_.-]+\.json\.gz', name), 'Invalid tracing shard name')
            shard = json.loads(gzip.decompress((source / name).read_bytes()))
            require(shard.keys() == pending[pos].keys() and len(shard) == desc['count'], 'Unaligned tracing shard')
            rows = [] if on_chunk else None
            for key, (label, group) in pending.pop(pos).items():
                box, path, rule = shard[key]
                data = svg(box, path, rule)
                bundle.writestr(ZipInfo(f'{group}/{key}.svg'), data, compress_type=ZIP_DEFLATED)
                if rows is not None:
                    rows.append((key, label, group, box, path, rule, sha256(data).hexdigest()))
            if on_chunk:
                on_chunk(rows)
    return dict(groups)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    directory = parser.parse_args().source
    dest = directory / 'tracings.zip'
    counts = write_archive(directory, dest)
    check = sha256()
    with dest.open('rb') as stream:
        for block in iter(lambda: stream.read(2 ** 20), b''):
            check.update(block)
    dest.with_suffix('.zip.sha256').write_text(f'{check.hexdigest()}  {dest.name}\n', encoding='ascii')
    print(f'{sum(counts.values())} SVG files in {dest}')
