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

import pyarrow.parquet as pq

from research import bohuslan, public_catalogue, source_observations
from scripts.append_britain import append


class BohuslanSurveyTests(unittest.TestCase):
    def test_linked_tracings_are_examples_within_counts(self):
        with TemporaryDirectory() as temp, sqlite3.connect(':memory:') as db:
            source_observations.apply(db, dict(bohuslan.inventories()))
            root = Path(temp)
            file = root / 'sample.parquet'
            summary = public_catalogue.export(db, b'x' * 32, root, parquet=file)
            self.assertEqual(summary['total'], 3385)
            self.assertEqual(summary['kinds'][0]['kind'], 'panel_motif_count')
            table = pq.read_table(file)
            public_catalogue.validate_table(table)
            catalogue = {r['observation_id']: r for r in table.to_pylist()}
            keys = bohuslan.public_bundle(root / bohuslan.BUNDLE)
            self.assertEqual(keys, catalogue.keys())
            with ZipFile(root / bohuslan.BUNDLE) as z:
                self.assertEqual(set(z.namelist()), {'counts.csv', 'tracings.csv', 'metadata.json'})
                meta = json.loads(z.read('metadata.json'))
                counts = list(csv.DictReader(StringIO(z.read('counts.csv').decode())))
                links = list(csv.DictReader(StringIO(z.read('tracings.csv').decode())))
            self.assertEqual(len({r['survey_entry'] for r in counts}), 1635)
            self.assertEqual(Counter(r['scope'] for r in counts),
                             {'catalogue_entry': 3010, 'multi_surface_total': 321, 'named_surface': 54})
            self.assertEqual({r['observation_id'] for r in counts}, keys)
            view = json.loads((root / 'bohuslan.json').read_bytes())
            self.assertEqual(len(view), len(counts))
            self.assertEqual({v[0] for v in view}, keys)
            self.assertCountEqual([(v[0], t) for v in view for t in v[3]['tracings']],
                                  [(r['observation_id'], r['tracing_id']) for r in links])
            self.assertEqual(len({r['tracing_id'] for r in links}), len(links))
            self.assertEqual(len(links), meta['tracings'])
            observed = Counter(r['observation_id'] for r in links)
            self.assertEqual(len(observed), meta['linked_observations'])
            self.assertLessEqual(observed.keys(), keys)
            self.assertTrue(links)
            for row in counts:
                key = row['observation_id']
                self.assertEqual(catalogue[key]['reported_count'], int(row['reported_count']))
                self.assertLessEqual(observed[key], catalogue[key]['reported_count'])
                self.assertEqual(catalogue[key]['classification'], bohuslan.LABELS[row['reported_category']])
                if row['survey_entry'] == 'Lyse 619:1' and row['reported_category'] == 'human':
                    self.assertEqual((observed[key], catalogue[key]['reported_count']), (1, 1))

    def test_append_twice_keeps_history_and_rejects_partial_overlap(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            group = defaultdict(list, panel_motif_count=[('a' * 32, 'Cup mark', 3)])
            public_catalogue.write_outputs(group, 7, path)
            self.assertEqual(append(path, bohuslan), {'total': 3386, 'added': 3385})
            previous = {p.name: sha256(p.read_bytes()).digest() for p in path.iterdir()}
            self.assertEqual(append(path, bohuslan)['added'], 0)
            self.assertEqual({p.name: sha256(p.read_bytes()).digest() for p in path.iterdir()}, previous)
            self.assertEqual(json.loads((path / 'manifest.json').read_bytes())['under_review'], 7)
            rows = json.loads((path / 'panel_motif_count.json').read_bytes())
            self.assertIn(['a' * 32, 'Cup mark', 3], rows)
            group['panel_motif_count'] = [tuple(r) for r in rows[:5]]
            public_catalogue.write_outputs(group, 7, path)
            with self.assertRaisesRegex(ValueError, 'Partial overlap'):
                append(path, bohuslan)

    def test_rejects_repeated_or_unverified_observations(self):
        _, files = next(bohuslan.inventories())
        header, row = files[bohuslan.SNAPSHOT].splitlines()[:2]
        meta = json.loads(files[bohuslan.EVIDENCE])
        for invalid in [row, row.replace(b',boat,1,', b',boat,0,'),
                        row.replace(b',boat,1,', b',boat,about 20,'),
                        row.replace(b'catalogue_entry', b'named_surface')]:
            raw = b'\n'.join([header, row, invalid])
            meta['inventory_sha256'] = sha256(raw).hexdigest()
            with self.assertRaisesRegex(ValueError, 'repeated|Invalid survey observation'):
                list(bohuslan.observations({bohuslan.SNAPSHOT: raw, bohuslan.EVIDENCE: json.dumps(meta).encode()}))
