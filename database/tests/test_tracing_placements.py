import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import tracing_placements as places


def source(key, x, scale=1, site='Hill', **kwargs):
    return dict(id=key, source_image_sha256='f' * 64, site=site, source_image_size=[100, 50],
                crop_xyxy_pixels=[x, 5, x+10, 25], view_box=f'0 0 {10 * scale} {20 * scale}', **kwargs)


class TracingPlacements(unittest.TestCase):
    def test_coordinate_systems(self):
        self.assertTrue(places.aligns('10 5 10 20', 10, 5, 10, 20))
        self.assertTrue(places.aligns('0 0 20 40', 10, 5, 10, 20))
        self.assertFalse(places.aligns('0 0 20 20', 10, 5, 10, 20))
        self.assertFalse(places.aligns('9 5 10 20', 10, 5, 10, 20))
        self.assertFalse(places.aligns('0 0 5 5', -1, 0, 5, 5))
        with self.assertRaisesRegex(ValueError, 'bounds'):
            places.placement(source('past-edge', 95), '0 0 10 20')

    def test_matching_raster_and_scope_are_required(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            index = dict(records=[], chunks=[])
            for n, entries in enumerate([
                [source('b', 30, 2), source('other', 50, site='Elsewhere'), source('clash', 30, panel='P')],
                [source('a', 0), source('page', 10, source_raster_sha256='c'*64),
                 source('other-clash', 30, panel='P'), source('single', 10, source_figure='4')],
            ]):
                group = f'part-{n}'
                (directory / f'{group}.json').write_text(json.dumps(entries))
                paths = {r['id']: [r['view_box'], 'M0 0Z', 'evenodd'] for r in entries}
                name = f'{group}.gz'
                (directory / name).write_bytes(gzip.compress(json.dumps(paths).encode()))
                index['chunks'].append(dict(file=name))
                index['records'].extend([[key, key, group, n] for key in paths])
            (directory / 'index.json').write_text(json.dumps(index))
            rows = places.build(directory, directory)
            self.assertEqual([r[0] for r in rows], ['a', 'b'])
            self.assertEqual(rows[0][1], rows[1][1])
            self.assertEqual(rows[1][2:], (30, 5, 10, 20))
            places.write(rows, directory)
            self.assertEqual(len((directory / places.FILENAME).read_text().splitlines()), 3)
