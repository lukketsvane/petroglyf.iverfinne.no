"""Match gallery drawings to their recorded pixel rectangles on the same source image."""

from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5

if __package__:
    from .build_vector_rich_metadata import TRACING_SOURCES_DIR, VECTOR_DATA_DIR
else:
    from build_vector_rich_metadata import TRACING_SOURCES_DIR, VECTOR_DATA_DIR


COLUMNS = ('tracing_id', 'layout_id', 'x_px', 'y_px', 'width_px', 'height_px')
FILENAME = 'placements.csv'


def aligns(box, x, y, width, height):
    u, v, w, h = map(float, box.split())
    return (min(x, y) >= 0 and min(width, height) > 0
            and ((u, v) == (0, 0) or (u, v, w, h) == (x, y, width, height))
            and (w, h) in {(scale * width, scale * height) for scale in (0.5, 1, 2)})


def placement(record, box):
    raster = record.get('source_raster_sha256') or record.get('source_image_sha256')
    rect = record.get('crop_xyxy_pixels')
    if not raster or not rect or not re.fullmatch('[a-f0-9]{64}', raster):
        return
    x, y, right, bottom = rect
    if not all(type(v) is int for v in rect) or not aligns(box, x, y, right - x, bottom - y):
        return
    if record.get('source_image_size'):
        w, h = record['source_image_size']
        if right > w or bottom > h:
            raise ValueError('Crop exceeds source bounds')
    if list(map(float, record['view_box'].split())) != list(map(float, box.split())):
        return
    scope = [raster, record.get('site'), record.get('panel'), record.get('source_figure')]
    layout = uuid5(NAMESPACE_URL, 'petroglyf/image/' + json.dumps(scope, separators=(',', ':'))).hex
    return record['id'], layout, x, y, right - x, bottom - y


def build(public=VECTOR_DATA_DIR, sources=TRACING_SOURCES_DIR):
    index = json.loads((public / 'index.json').read_bytes())
    groups = defaultdict(lambda: defaultdict(set))
    for key, _, group, chunk in index['records']:
        groups[group][chunk].add(key)
    layouts = defaultdict(list)
    for group, shards in groups.items():
        path = sources / f'{group}.json'
        if not path.exists():
            continue
        records = {r['id']: r for r in json.loads(path.read_bytes()) if r.get('crop_xyxy_pixels')}
        for n, ids in shards.items():
            shared = ids & records.keys()
            if not shared:
                continue
            chunk = json.loads(gzip.decompress((public / index['chunks'][n]['file']).read_bytes()))
            for key in shared:
                if row := placement(records[key], chunk[key][0]):
                    layouts[row[1]].append(row)
    rows = []
    for layout in sorted(layouts):
        group = layouts[layout]
        if len(group) > 1 and len({r[2:] for r in group}) == len(group):
            rows.extend(sorted(group, key=lambda r: (r[3], r[2], r[0])))
    if not rows or len({r[0] for r in rows}) != len(rows):
        raise ValueError('Empty or repeated tracing placements')
    return rows


def write(rows, directory=VECTOR_DATA_DIR):
    with (directory / FILENAME).open('w', encoding='ascii', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(COLUMNS)
        writer.writerows(rows)


if __name__ == '__main__':
    data = build()
    write(data)
    print(len(data), 'drawings in', len({row[1] for row in data}), 'source image groups')
