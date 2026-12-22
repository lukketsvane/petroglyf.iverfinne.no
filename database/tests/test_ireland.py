from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from research import ireland, public_catalogue, source_observations
from scripts.append_britain import append


class IrishSurveyTests(unittest.TestCase):
    def test_units_coverage_and_measurements(self):
        with TemporaryDirectory() as temp, sqlite3.connect(':memory:') as db:
            root = Path(temp)
            source_observations.apply(db, dict(ireland.inventories()))
            meta = public_catalogue.export(db, b'x' * 32, root)
            self.assertEqual({k['kind']: k['count'] for k in meta['kinds']},
                             {'individual_motif': 204, 'panel_motif_count': 180})
            with (root / 'catalogue.csv').open() as stream:
                by_id = {r['observation_id']: r for r in csv.DictReader(stream)}
            self.assertEqual(ireland.public_bundle(root / 'ireland.zip'), by_id.keys())
            with ZipFile(root / 'ireland.zip') as z:
                self.assertEqual(set(z.namelist()), {'observations.csv', 'metadata.json'})
                rows = list(csv.DictReader(StringIO(z.read('observations.csv').decode())))
                self.assertEqual(json.loads(z.read('metadata.json'))['panels'], 264)
            self.assertEqual(len({r['panel_id'] for r in rows}), 264)
            self.assertEqual(set(rows[0]), set(ireland.PUBLIC))
            view = json.loads((root / 'ireland.json').read_bytes())
            self.assertEqual({row[0] for row in view}, by_id.keys())
            panels = Counter(r['panel_id'] for r in rows)
            self.assertTrue(all(row[3]['panel_records'] == panels[row[3]['panel_id']] for row in view))
            groups = set()
            for row in rows:
                obs = by_id[row['observation_id']]
                self.assertEqual(ireland.LABELS[row['reported_category']], obs['classification'])
                self.assertEqual(row['reported_count'], obs['reported_count'])
                if row['scope'] == 'explicit_group':
                    self.assertEqual(obs['record_kind'], 'panel_motif_count')
                    self.assertGreater(int(obs['reported_count']), 1)
                    self.assertFalse(any(row[k] for k in ireland.DIMENSIONS))
                    groups.add((row['panel_id'], row['reported_category']))
            motifs = [r for r in rows if r['scope'] == 'measured_motif']
            self.assertEqual(Counter(r['reported_category'] for r in motifs), {'cup_mark': 101, 'cup_and_ring': 103})
            self.assertEqual(sum(r['county'] == 'Kerry' for r in motifs), 188)
            self.assertEqual(sum(bool(r['cup_depth_mm']) for r in motifs), 183)
            self.assertEqual(sum(bool(r['explicit_rings']) for r in motifs), 54)
            self.assertTrue(all(r['diameter_mm'] and r['reported_count'] == '1' for r in motifs))
            self.assertTrue(groups.isdisjoint((r['panel_id'], r['reported_category']) for r in motifs))

    def test_invalid_evidence_and_dimensions(self):
        source, files = next(ireland.inventories())
        name, evidence = ireland.SOURCES[source][3]
        files[name] = files[name].replace(b',50,50,20,', b',50,50,75,', 1)
        with self.assertRaisesRegex(ValueError, 'checksum'):
            list(ireland.observations(files))
        proof = json.loads(files[evidence])
        proof['outputs'][name]['sha256'] = sha256(files[name]).hexdigest()
        files[evidence] = json.dumps(proof).encode()
        with self.assertRaisesRegex(ValueError, 'dimensions'):
            list(ireland.observations(files))

    def test_non_destructive_append(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            groups = defaultdict(list, rock_art_surface=[('f' * 32, None, None)])
            public_catalogue.write_outputs(groups, 56, root)
            self.assertEqual(append(root, ireland), {'added': 384, 'total': 385})
            prev = {f: f.read_bytes() for f in root.iterdir()}
            self.assertEqual(append(root, ireland)['added'], 0)
            self.assertEqual(prev, {f: f.read_bytes() for f in root.iterdir()})
