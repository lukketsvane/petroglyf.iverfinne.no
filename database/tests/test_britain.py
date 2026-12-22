from collections import defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from research import britain, public_catalogue, source_observations
from scripts.append_britain import append


class BritishSurveys(unittest.TestCase):
    def test_sites_panels_and_exact_register_links(self):
        with TemporaryDirectory() as tmp, sqlite3.connect(':memory:') as db:
            root = Path(tmp)
            source_observations.apply(db, dict(britain.inventories()))
            results = db.execute('SELECT source_id, count(*), count(reported_count) FROM source_observations GROUP BY 1')
            self.assertEqual({source: (n, totals) for source, n, totals in results}, {
                britain.NRHE: (3200, 0), britain.ERA: (1856, 0), britain.SCRAP: (887, 0), britain.NISMR: (45, 0)})
            bundle = root / 'britain.zip'
            keys = britain.public_bundle(bundle)
            self.assertEqual(len(keys), 5988)
            with ZipFile(bundle) as z:
                records, counts = (list(csv.DictReader(io.StringIO(z.read(f).decode())))
                                   for f in ('records.csv', 'panel-counts.csv'))
            self.assertEqual({r['observation_id'] for r in records}, keys)
            self.assertFalse({'longitude', 'latitude', 'canmore_id', 'easting', 'northing'} & records[0].keys())
            sites = {r['observation_id'] for r in records if r['record_kind'] == 'rock_art_site'}
            parents = [r['site_observation_id'] for r in records if r['site_observation_id']]
            self.assertEqual((len(parents), len(set(parents))), (856, 826))
            self.assertLessEqual(set(parents), sites)
            self.assertEqual(len(counts), 9947)
            self.assertEqual({c['panel_observation_id'] for c in counts}, keys - sites)
            self.assertTrue(all(int(c['reported_count']) > 0 for c in counts))
            self.assertEqual({c['category_code'] for c in counts if c['reported_category'] == 'Chevron'
                              and c['panel_observation_id'] == britain.public_id(britain.ERA, '1056')}, {'28', '89'})
            self.assertIn('WHITEHILL – FAIFLEY ROCKS', {r['name'] for r in records})
            self.assertTrue({'csi test', 'pytest', ''}.isdisjoint({r['name'] for r in records}))
            self.assertEqual(public_catalogue.export(db, b'x' * 32, root)['total'], len(keys))
            with (root / 'catalogue.csv').open() as stream:
                self.assertEqual({r['observation_id'] for r in csv.DictReader(stream)}, keys)

    def test_append_preserves_historical_ids_and_is_idempotent(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            groups = defaultdict(list)
            groups['individual_motif'] = [('a' * 32, 'Ship', 1)]
            public_catalogue.write_outputs(groups, 2, root)
            self.assertEqual(append(root), {'added': 5988, 'total': 5989})
            before = {p.name: sha256(p.read_bytes()).digest() for p in root.iterdir()}
            self.assertEqual(append(root)['added'], 0)
            self.assertEqual({p.name: sha256(p.read_bytes()).digest() for p in root.iterdir()}, before)
            self.assertEqual(json.loads((root / 'manifest.json').read_bytes())['under_review'], 2)
            self.assertEqual(json.loads((root / 'individual_motif.json').read_bytes()), [['a' * 32, 'Ship', 1]])
            (root / 'rock_art_site.json').write_text('[]')
            with self.assertRaisesRegex(ValueError, 'Conflicting'):
                append(root)

    def test_rejects_duplicate_ids_unrelated_sites_and_zero_counts(self):
        for source, files in britain.inventories():
            name, = files
            header, row = list(csv.reader(io.StringIO(files[name].decode())))[:2]
            for bad in ([row, row], [[*row[:2], 'FARMSTEAD', *row[3:5], 'FARMSTEAD', *row[6:]]] if source in (britain.NRHE, britain.NISMR)
                        else [[*row[:-1], '[["1","Cup",0]]']]):
                with self.subTest(source=source), self.assertRaises(ValueError):
                    list(britain.observations({name: britain.csv_data([header, *bad])}))
