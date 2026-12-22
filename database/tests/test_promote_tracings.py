import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts import promote_tracings as batch


class TracingPromotion(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.library = home / 'vector-data'
        self.library.mkdir()
        self.audit = home / 'audit.json'
        self.audit.write_text('{"coverage":{"old":1}}')
        self.manifest = home / 'example.json'
        (home / 'example').mkdir()
        (self.library / 'old.gz').write_bytes(gzip.compress(b'{"prior":["0 0 5 6","M0 0L1 1L1 0Z","evenodd"]}'))
        (self.library / 'index.json').write_text(json.dumps({
            'total': 1, 'records': [['prior', 'Prior', 'old', 0]],
            'groups': [{'key': 'old', 'label': 'Old', 'count': 1}], 'chunks': [{'file': 'old.gz', 'count': 1}]}))
        base = dict(version=1, total=1, items={'prior': [1] * 7 + [None] * 4 + ['First']})
        base.update({k: ['', 'Prior'] for k in batch.metadata.METADATA_KEYS})
        (self.library / 'metadata.json.gz').write_bytes(gzip.compress(json.dumps(base).encode()))
        d = 'M0 1L1 0L4 1L1 4Z'
        data = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 4">'
                f'<path d="{d}" fill-rule="evenodd"/></svg>').encode()
        (home / 'example' / 'new.svg').write_bytes(data)
        self.asset = dict(id='new', label='Ring', svg='example/new.svg', svg_sha256=sha256(data).hexdigest(),
                          geometry_sha256=sha256(d.encode()).hexdigest(), source_sha256='a' * 64,
                          source_raster_sha256='b' * 64, mask_sha256='c' * 64, mask_iou=1,
                          crop_xyxy_pixels=[2, 3, 4, 5], source_image_size=[10, 10], view_box='0 0 4 4',
                          source_id='plate1', source_url='https://example.org', source_locator='Plate 1',
                          country='GB', region='Scotland', site='Balmae', motif_class='ring',
                          family='symbol', period='Unknown', technique='engraving')

    def run_batch(self, **changes):
        self.manifest.write_text(json.dumps([{**self.asset, **changes}]))
        return batch.promote(self.manifest, 'Example', self.library, self.audit)

    def snapshot(self):
        return {p: sha256(p.read_bytes()).hexdigest() for p in self.library.parent.rglob('*')
                if p.is_file() and p != self.manifest}

    def test_repeat_preserves_index_metadata_and_archive(self):
        prior = (self.library / 'old.gz').read_bytes()
        self.assertEqual(self.run_batch()['added'], 1)
        meta = json.loads(gzip.decompress((self.library / 'metadata.json.gz').read_bytes()))
        self.assertEqual(meta['items']['prior'], [1] * 7 + [None] * 4 + ['First'])
        self.assertEqual(meta['items']['new'], [2] * 7 + [None] * 4 + ['Plate 1'])
        self.assertEqual((self.library / 'old.gz').read_bytes(), prior)
        self.assertEqual(json.loads(self.audit.read_bytes())['items_count'], 2)
        with ZipFile(self.library.parent / 'vector-supplements/example.zip') as z:
            self.assertEqual(z.namelist(), ['new.svg'])
        before = self.snapshot()
        self.assertEqual(self.run_batch()['added'], 0)
        self.assertEqual(self.snapshot(), before)
        with self.assertRaisesRegex(ValueError, 'Conflicting metadata'):
            self.run_batch(site='Other')
        self.assertEqual(self.snapshot(), before)

    def test_invalid_inputs_do_not_change_any_public_files(self):
        previous = self.snapshot()
        for changes in ({'svg_sha256': 'bad'}, {'source_sha256': ''}, {'region': ''}, {'mask_iou': 0.8},
                        {'crop_xyxy_pixels': [-1, 3, 4, 5]}, {'svg': '../new.svg'}, {'date_from': -2000}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_batch(**changes)
            self.assertEqual(self.snapshot(), previous)
