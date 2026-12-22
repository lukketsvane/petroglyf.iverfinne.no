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

from research import britain, public_catalogue, source_observations, uk_measurements
from scripts.append_britain import append


class BritishSurveys(unittest.TestCase):
    def test_sites_panels_and_exact_register_links(self):
        with TemporaryDirectory() as tmp, sqlite3.connect(':memory:') as db:
            root = Path(tmp)
            source_observations.apply(db, dict(britain.inventories()))
            results = db.execute('SELECT source_id, count(*), count(reported_count) FROM source_observations GROUP BY 1')
            self.assertEqual({source: (n, totals) for source, n, totals in results}, {
                britain.NRHE: (3200, 0), britain.SCRAP: (887, 0), britain.NISMR: (45, 0),
                britain.NHLE: (462, 0), britain.CADW: (9, 0), britain.NMRW: (10, 0)})
            bundle = root / 'britain.zip'
            keys = britain.public_bundle(bundle)
            self.assertEqual(len(keys), 4613)
            with ZipFile(bundle) as z:
                info = json.loads(z.read('metadata.json'))
                features = list(csv.DictReader(io.StringIO(z.read('panel-features.csv').decode())))
                records, counts = (list(csv.DictReader(io.StringIO(z.read(f).decode())))
                                   for f in ('records.csv', 'panel-counts.csv'))
            self.assertEqual(sum(s['records'] for s in info['surveys']), len(records))
            self.assertTrue(next(s for s in info['surveys'] if s['survey'] == 'NHLE')['sub_licences'])
            self.assertEqual({r['observation_id'] for r in records}, keys)
            view = json.loads((root / 'britain.json').read_bytes())
            self.assertEqual(len(view), len(records))
            self.assertEqual({row[0] for row in view}, keys)
            self.assertEqual(sum(row[3]['linked_panels'] for row in view), 856)
            self.assertEqual(sum(len(row[3]['panel_counts']) for row in view), len(counts))
            self.assertEqual(sum(len(row[3]['panel_features']) for row in view), len(features))
            self.assertEqual(len(features), 5379)
            self.assertEqual(sum(bool(row[3]['reported_rock_type']) for row in view), 433)
            self.assertEqual(sum(bool(row['reported_rock_type']) for row in records), 433)
            self.assertEqual(sum(row['reported_protection'] == 'Scheduled' for row in records), 21)
            self.assertEqual(sorted(int(r['reported_stones']) for r in records if r['reported_stones']), [2, 2, 2, 6])
            self.assertEqual({row[3]['name_cy'] for row in view}, {r['name_cy'] for r in records})
            self.assertFalse({'longitude', 'latitude', 'canmore_id', 'easting', 'northing'} & records[0].keys())
            sites = {r['observation_id'] for r in records if r['record_kind'] == 'rock_art_site'}
            parents = [r['site_observation_id'] for r in records if r['site_observation_id']]
            self.assertEqual((len(parents), len(set(parents))), (856, 826))
            self.assertLessEqual(set(parents), sites)
            self.assertEqual(len(counts), 4432)
            self.assertEqual({c['panel_observation_id'] for c in counts}, keys - sites)
            self.assertEqual({r['panel_observation_id'] for r in features}, keys - sites)
            self.assertTrue(all(int(c['reported_count']) > 0 for c in counts))
            self.assertEqual({r['nation'] for r in records}, {'Scotland', 'Northern Ireland', 'England', 'Wales'})
            self.assertEqual(sum(r['nation'] == 'England' for r in records), 462)
            self.assertEqual(sum(r['nation'] == 'Wales' for r in records), 19)
            self.assertTrue(all(not r['site_observation_id'] for r in records if r['nation'] != 'Scotland'))
            self.assertEqual({r['survey'] for r in records if 'Maen Cattwg' in r['name']}, {'NMRW', 'Cadw'})
            self.assertIn('Siambr Gladdu Cist Cerrig & Carreg Gafn-Nod', {r['name_cy'] for r in records})
            self.assertIn('WHITEHILL – FAIFLEY ROCKS', {r['name'] for r in records})
            self.assertTrue({'csi test', 'pytest', ''}.isdisjoint({r['name'] for r in records}))
            self.assertEqual(public_catalogue.export(db, b'x' * 32, root)['total'], len(keys))
            with (root / 'catalogue.csv').open() as stream:
                self.assertEqual({r['observation_id'] for r in csv.DictReader(stream)}, keys)

    def test_qualified_statement_units_and_links(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'britain.zip'
            britain.public_bundle(path)
            view = {r[0]: r[3] for r in json.loads(path.with_suffix('.json').read_bytes())}
            tables, sites = {}, set()
            with ZipFile(path) as z:
                meta = json.loads(z.read('metadata.json'))
                for key, columns in uk_measurements.COLUMNS.items():
                    content = z.read(key.replace('_', '-') + '.csv').decode()
                    rows = tables[key] = list(csv.DictReader(io.StringIO(content)))
                    self.assertEqual(tuple(rows[0]), columns)
                    self.assertEqual(len(rows), meta['site_details'][key])
                    self.assertEqual(len(rows), sum(len(data[key]) for data in view.values()))
                    for row in rows:
                        parent = row['site_observation_id']
                        sites.add(parent)
                        self.assertIn(view[parent]['survey'], ('NHLE', 'Cadw'))
                        item = {k: int(v) if k in uk_measurements.NUMBERS else v for k, v in row.items()
                                if k != 'site_observation_id' and v}
                        self.assertIn(item, view[parent][key])
            self.assertEqual(len(sites), meta['sites_with_details'])
            self.assertEqual({view[k]['survey'] for k in sites}, {'NHLE', 'Cadw'})
            reports = tables['cup_reports']
            self.assertTrue(any(r['qualifier'] == 'alternatives' and (r['low'], r['high']) == ('9', '10')
                                for r in reports))
            for r in reports:
                self.assertEqual(bool(r['reported_count']), r['qualifier'] == 'exact')
                self.assertEqual(bool(r['estimate']), r['qualifier'] == 'approximate')
                self.assertEqual(bool(r['low']), r['qualifier'] in ('range', 'alternatives', 'at_least', 'more_than'))
                self.assertEqual(bool(r['high']), r['qualifier'] in ('range', 'alternatives', 'up_to', 'at_most'))
            uk_measurements.verify_parents(tables)
            tables['cup_measurements'][0]['site_observation_id'] = 'a' * 32
            with self.assertRaisesRegex(ValueError, 'cup_report_id'):
                uk_measurements.verify_parents(tables)

    def test_append_preserves_historical_ids_and_is_idempotent(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            groups = defaultdict(list)
            groups['individual_motif'] = [('a' * 32, 'Ship', 1)]
            public_catalogue.write_outputs(groups, 2, root)
            self.assertEqual(append(root), {'added': 4613, 'total': 4614})
            before = {p.name: sha256(p.read_bytes()).digest() for p in root.iterdir()}
            self.assertEqual(append(root)['added'], 0)
            self.assertEqual({p.name: sha256(p.read_bytes()).digest() for p in root.iterdir()}, before)
            self.assertEqual(json.loads((root / 'manifest.json').read_bytes())['under_review'], 2)
            self.assertEqual(json.loads((root / 'individual_motif.json').read_bytes()), [['a' * 32, 'Ship', 1]])
            (root / 'rock_art_site.json').write_text('[]')
            with self.assertRaisesRegex(ValueError, 'Conflicting'):
                append(root)

    def test_english_panels_are_counted_once_from_private_inputs_only(self):
        files = {
            'ERA_PANELS.csv': b'PANEL_ID,ERA_ID,IS_PUBLIC,VERSION\n12,1,1,1\n13,2,0,1\n14,3,1,1\n',
            'ERA_MOTIFS.csv': b'PANEL_ID,MOTIF_TYPE_ID,VALUE\n12,1,5\n12,2,2\n13,1,1\n14,1,0\n',
            'ERA_MOTIF_TYPES.csv': b'MOTIF_TYPE_ID,NAME\n1,Cup\n2,Ring\n',
        }
        panels = list(source_observations.era_panels(files))
        self.assertEqual([row[:5] for row in panels], [('1', '12', '', 'unique', None)])
        self.assertNotIn(britain.ERA, dict(britain.inventories()))

    def test_rejects_duplicate_ids_unrelated_sites_and_zero_counts(self):
        for source, files in britain.inventories():
            name, = files
            header, row = list(csv.reader(io.StringIO(files[name].decode())))[:2]
            for bad in ([row, row], [[*row[:2], 'FARMSTEAD', *row[3:5], 'FARMSTEAD', *row[6:]]] if source != britain.SCRAP
                        else [[*row[:-1], '[["1","Cup",0]]']]):
                with self.subTest(source=source), self.assertRaises(ValueError):
                    list(britain.observations({name: britain.csv_data([header, *bad])}))
