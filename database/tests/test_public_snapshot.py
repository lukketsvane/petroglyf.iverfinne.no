from collections import defaultdict
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import pyarrow.parquet as pq

from scripts import public_snapshot as snapshot


class PublicSnapshotTests(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        root = Path(home.name)
        self.public, self.out = root / 'public', root / 'snapshot'
        catalogue = self.public / 'catalogue-data'
        site, panel = '1' * 32, '2' * 32
        groups = defaultdict(list, rock_art_site=[(site, None, None)], rock_art_surface=[(panel, None, None)])
        observation, cup = '3' * 32, '4' * 32
        groups['panel_motif_count'] = [(observation, 'Boat', 2)]
        groups['individual_motif'] = [(cup, 'Cup mark', 1)]
        snapshot.public_catalogue.write_outputs(groups, 0, catalogue)
        with ZipFile(catalogue / 'ireland.zip', 'w') as z:
            z.writestr('metadata.json', json.dumps({'records': 1, 'panels': 1}))
            z.writestr('observations.csv', ','.join(snapshot.ireland.PUBLIC) + '\n'
                       f'{cup},{"5" * 32},Kerry,measured_motif,cup_mark,1,35,35,8,\n')
        with ZipFile(catalogue / 'bohuslan.zip', 'w') as z:
            z.writestr('metadata.json', json.dumps({'records': 1, 'survey_entries': 1,
                                                   'tracings': 1, 'linked_observations': 1}))
            z.writestr('counts.csv', 'observation_id,survey_entry,scope,reported_category,reported_count\n'
                       f'{observation},Value,catalogue_entry,boat,2\n')
            z.writestr('tracings.csv', f'observation_id,tracing_id\n{observation},one\n')
        with ZipFile(catalogue / 'britain.zip', 'w') as z:
            details = snapshot.uk_measurements.COLUMNS
            z.writestr('metadata.json', json.dumps({'records': 2, 'count_rows': 1, 'feature_rows': 1,
                                                   'site_details': dict.fromkeys(details, 0)}))
            for name, columns in details.items():
                z.writestr(name.replace('_', '-') + '.csv', ','.join(columns) + '\n')
            z.writestr('records.csv', 'observation_id,record_kind\n'
                       f'{site},rock_art_site\n{panel},rock_art_surface\n')
            z.writestr('panel-counts.csv', f'panel_observation_id,reported_count\n{panel},8\n')
            z.writestr('panel-features.csv', f'panel_observation_id,feature_group,reported_feature\n{panel},Group,Test\n')
        self.lib = self.public / 'vector-data'
        self.lib.mkdir()
        (self.lib / 'placements.csv').write_text(','.join(snapshot.PLACEMENTS.names) + '\n')
        index = dict(records=[['one', 'A drawing', 'test', 0]], chunks=[dict(file='one.json.gz', count=1)],
                     groups=[dict(key='test', count=1)], total=1)
        (self.lib / 'index.json').write_text(json.dumps(index))
        md = {k: ['', 'Value'] for k in snapshot.METADATA_KEYS}
        md['classes'][1] = 'boat'
        md.update(total=1, items={'one': [1] * 7 + [None] * 5})
        (self.lib / 'metadata.json.gz').write_bytes(gzip.compress(json.dumps(md).encode()))
        self.set_geometry('M0 0L10 10L10 0Z')

    def set_geometry(self, d):
        payload = {'one': ['0 0 10 10', d, 'evenodd']}
        (self.lib / 'one.json.gz').write_bytes(gzip.compress(json.dumps(payload).encode()))

    def test_round_trip_preserves_units_and_geometry(self):
        manifest = snapshot.build(self.out, self.public)
        self.assertEqual(manifest['rows'], dict(catalogue=4, tracings=1, placements=0, britain_records=2, britain_panel_counts=1,
                                                britain_panel_features=1, bohuslan_counts=1, bohuslan_tracings=1,
                                                ireland_observations=1, britain_rock_dimensions=0,
                                                britain_cup_reports=0, britain_cup_measurements=0))
        self.assertEqual(pq.read_table(self.out / 'ireland_observations.parquet')['cup_depth_mm'].to_pylist(), [8])
        self.assertEqual(pq.read_table(self.out / 'britain_panel_counts.parquet')['reported_count'].to_pylist(), [8])
        with ZipFile(self.out / 'tracings.zip') as z:
            self.assertEqual(z.namelist(), ['test/one.svg'])
            self.assertIn(b'fill-rule="evenodd" d="M0 0L10 10L10 0Z"', z.read('test/one.svg'))
        second = self.out.with_name('copy')
        self.assertEqual(snapshot.build(second, self.public), manifest)
        (second / 'unrelated.txt').touch()
        with self.assertRaisesRegex(ValueError, 'Unexpected snapshot files'):
            snapshot.validate(second)
        (self.out / 'tracings.zip').write_bytes(b'incomplete')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            snapshot.validate(self.out)

    def test_unrelated_geometry_cannot_enter_a_layout(self):
        with (self.lib / 'placements.csv').open('a') as stream:
            stream.write('one,' + 'b' * 32 + ',0,0,11,10\n')
        with self.assertRaisesRegex(ValueError, 'Invalid tracing placement'):
            snapshot.build(self.out, self.public)
        self.assertFalse(self.out.exists())

    def test_malformed_path_and_stale_index_do_not_publish(self):
        self.set_geometry('M0 0" onload="x')
        with self.assertRaisesRegex(ValueError, 'Unexpected path'):
            snapshot.build(self.out, self.public)
        self.assertFalse(self.out.exists())

    def test_wrong_survey_category_does_not_publish(self):
        path = self.lib / 'metadata.json.gz'
        md = json.loads(gzip.decompress(path.read_bytes()))
        md['classes'][1] = 'cup_mark'
        path.write_bytes(gzip.compress(json.dumps(md).encode()))
        with self.assertRaisesRegex(ValueError, 'Invalid survey tracing link'):
            snapshot.build(self.out, self.public)
        self.assertFalse(self.out.exists())

    def test_stale_chunk_does_not_publish(self):
        (self.lib / 'one.json.gz').write_bytes(gzip.compress(b'{}'))
        with self.assertRaisesRegex(ValueError, 'Unaligned'):
            snapshot.build(self.out, self.public)
        self.assertFalse(self.out.exists())

    def test_group_is_not_a_measured_motif(self):
        with ZipFile(self.public / 'catalogue-data' / 'ireland.zip', 'w') as z:
            z.writestr('metadata.json', json.dumps({'records': 1, 'panels': 1}))
            z.writestr('observations.csv', ','.join(snapshot.ireland.PUBLIC) + '\n'
                       f'{"4" * 32},{"5" * 32},Kerry,explicit_group,cup_mark,3,35,35,8,\n')
        with self.assertRaisesRegex(ValueError, 'Irish survey unit'):
            snapshot.build(self.out, self.public)
        self.assertFalse(self.out.exists())
