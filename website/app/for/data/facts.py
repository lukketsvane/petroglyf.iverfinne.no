"""What the page for people who work with data says about the files, counted in the files themselves.

The site makes the files after its pages, so here they are made once more, in a folder that is thrown away."""

from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.append(str(Path(__file__).resolve().parents[4] / 'database' / 'scripts'))
import open_files

# What the files are made from, for the lines on the page that make them again.
needed, read = set(), open_files.read
open_files.read = lambda name: needed.add(name) or read(name)

with TemporaryDirectory() as folder:
    open_files.write_files(Path(folder))
    sizes = {path.name: path.stat().st_size for path in Path(folder).iterdir()}
    with open(Path(folder) / 'petroglyf-drawings.csv', encoding='utf-8-sig', newline='') as table:
        rows = list(csv.DictReader(table))

years = Counter((row['date_from'], row['date_to']) for row in rows if row['date_basis'] != 'none')
points = Counter((row['latitude'], row['longitude'], row['country']) for row in rows if row['latitude'])
early = [row for row in rows if row['name'] == 'ship' and row['date_basis'] == 'figure'
         and row['date_to'] and int(row['date_to']) <= -1400]  # the ships that ships.py picks from
print(json.dumps({
    'rows': len(rows),
    'missing': {
        'size': sum(not row['height_mm'] + row['width_mm'] for row in rows),
        'name': sum(row['name_basis'] == 'none' for row in rows),
        'position': len(rows) - sum(points.values()),
        'date': len(rows) - sum(years.values())
    },
    'years': len(years),
    'dated': sum(row['date_basis'] == 'figure' for row in rows),
    'points': len({(north, east) for north, east, _ in points}),
    'fullest': points.most_common(1)[0],
    'sized': sorted({(row['collection'].split(',')[0], row['country']) for row in rows if row['height_mm'] + row['width_mm']}),
    'early': len(early),
    'oldest': min(int(row['date_from']) for row in early),
    'list': sha256(' '.join(row['id'] for row in early).encode()).hexdigest()[:12],  # from another list the seed in ships.py picks other ships
    'example': next(row for row in rows if row['id'] == sys.argv[1]),
    'needed': sorted(needed),
    'sizes': sizes,
    'outlines': sum((open_files.WEBSITE / 'public/vector-data' / chunk['file']).stat().st_size
                    for chunk in read('public/vector-data/index.json')['chunks'])
}))
