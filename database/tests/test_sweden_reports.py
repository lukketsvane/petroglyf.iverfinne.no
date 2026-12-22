"""Compact synthetic parser fixtures, with no copied site descriptions or source records."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from research import public_catalogue, source_observations, sweden as se
from scripts.build_sweden_reports import extract
from scripts.build_sweden import flag


MARKS = {'ship', 'cup_mark', 'animal', 'human', 'circle', 'grinding_groove'}
INTRO = 'Hällristningsområde, bestående av 2 hällristningsytor. '
FIRST = 'Yta A: Hällristning, 2,5x0,75 m, bestående av 3 skepp och 2 skålgropar. '
SECOND = 'Yta B: Hällristning i block, 2x1x0,4 m, bestående av 4 djurfigurer. '
FULL = INTRO + FIRST + SECOND


class KmrCases(unittest.TestCase):
    def quantities(self, text, marks=MARKS):
        return [r[:3] for r in extract(text, marks)[1]]

    def test_literal_scope(self):
        surfaces, counts = extract(FULL, MARKS)
        self.assertEqual([(u[0],u[1]) for u in surfaces], [('A','2'),('B','2')])
        self.assertEqual(surfaces[0][6:9], (2500,750,'reported'))
        self.assertEqual(surfaces[1][6:9], ('','',''))
        self.assertEqual(self.quantities(FULL), [('A','ship',3),('A','cup_mark',2),('B','animal',4)])
        self.assertEqual([FULL[q[4]:q[5]] for q in counts], ['3 skepp','2 skålgropar','4 djurfigurer'])

    def test_numeric_sequence(self):
        fixture = FULL.replace('Yta A:', 'Yta 1:').replace('Yta B:', 'Yta 2:')
        self.assertEqual(self.quantities(fixture), [('1','ship',3),('1','cup_mark',2),('2','animal',4)])

    def test_do_not_expand_aggregate_or_fill_missing_surfaces(self):
        for text in (INTRO, INTRO+FIRST, INTRO+SECOND+FIRST, INTRO+FIRST+FIRST,
                     FULL.replace('2 hällristningsytor', '3 hällristningsytor'),
                     FULL.replace('Yta B:', 'Yta C:'), FULL.replace('Yta B:', 'Yta 2:'),
                     FULL.replace('2 hällristningsytor','ca 2 hällristningsytor')):
            self.assertEqual(extract(text, MARKS), ([],[]), text)

    def test_legacy_scope_exclusions(self):
        self.assertEqual(self.quantities('Hällristning, bestående av 4 skålgropar.'), [])
        self.assertEqual(self.quantities('Hällristning, bestående av 1 skepp och 4 älvkvarnar.'), [])
        self.assertEqual(self.quantities('Hällristning, bestående av 9 skepp och 4 älvkvarnar.'),
                         [('', 'ship', 9)])

    def test_absent_or_different_category(self):
        self.assertEqual(self.quantities('Hällristning, bestående av 3 skepp.', {'cup_mark'}), [])
        self.assertEqual(self.quantities('Hällristning, bestående av 3 skepp.', {'ship'}), [('', 'ship',3)])

    def test_no_dimensions_or_crew_as_quantities(self):
        text = 'Hällristning, 3x2 m, bestående av 1 skepp. Skeppet har 8 bemanningsstreck.'
        self.assertEqual(self.quantities(text), [])
        text = 'Hällristning, 3x2 m, bestående av 7 skepp. Skeppen är 14-19 cm långa.'
        self.assertEqual(self.quantities(text), [('', 'ship',7)])

    def test_no_conflicting_or_approximate_claims(self):
        for clause in ['2 skepp och 3 skeppsfigurer', '2 skepp och 1 skepp', '2 skepp och 1 skeppsfigur',
                       '2–3 skepp', 'ca 6 skepp', 'ett tiotal skepp', 'minst 6 skepp', '4 skadade skepp',
                       '6 skepp?', '7 skepp, varav 2 osäkra', 'flera skepp', '6,2 cm']:
            self.assertEqual(self.quantities('Hällristning, bestående av '+clause+'.'), [],clause)

    def test_flagged_prose(self):
        self.assertEqual(flag('Beskrivningen är inte kvalitetssäkrad.'), 'quality_warning')
        self.assertEqual(flag('Skepp?'), 'question_mark')
        self.assertEqual(flag(''), 'missing')
        self.assertEqual(flag('Hällristning.'), 'no_flag')
        self.assertEqual(extract(FULL+'Äldre ej kvalitetssäkrad beskrivning.', MARKS), ([],[]))
        self.assertEqual(extract(FULL+'Modern ristning.',MARKS), ([],[]))

    def test_no_inferred_unit(self):
        surfaces, _ = extract(FULL.replace('2,5x0,75 m','2,5x0,75'),MARKS)
        self.assertEqual(surfaces[0][6:9], ('','',''))


class SwedishReportTests(unittest.TestCase):
    def test_published_reports_link_to_register_features_and_surfaces(self):
        with TemporaryDirectory() as temp, sqlite3.connect(':memory:') as db:
            root = Path(temp)
            source_observations.apply(db, dict(se.inventories()))
            public_catalogue.export(db, b'x' * 32, root)
            keys = se.public_bundle(root / se.BUNDLE)
            with (root / 'catalogue.csv').open(encoding='utf-8', newline='') as stream:
                catalogue = {r['observation_id']: r for r in csv.DictReader(stream)}
            view = json.loads((root / 'sweden.json').read_bytes())
            by_id = {r[0]: r for r in view}
            self.assertEqual(keys, catalogue.keys())
            self.assertEqual(keys, by_id.keys())
            with ZipFile(root / se.BUNDLE) as z:
                self.assertEqual(set(z.namelist()), {'site-types.csv', 'cup-sizes.csv', 'surfaces.csv',
                                                    'feature-counts.csv', 'metadata.json'})
                meta = json.loads(z.read('metadata.json'))
                surfaces = list(csv.DictReader(StringIO(z.read('surfaces.csv').decode())))
                counts = list(csv.DictReader(StringIO(z.read('feature-counts.csv').decode())))
            self.assertEqual((len(surfaces), len(counts)), (363, 342))
            self.assertEqual(sum(bool(r['first_mm']) for r in surfaces), 230)
            self.assertEqual(meta['counts_by_scope'], {'register_site': 181, 'named_surface': 161})
            for key, label, n, details in view:
                record = catalogue[key]
                self.assertEqual((label, str(n or ''), details['record_kind']),
                                 (record['classification'], record['reported_count'], record['record_kind']))
                self.assertFalse({'uuid', 'site_fid', 'description_sha256', 'source_url', 'lat', 'lon'} & details.keys())
            for r in surfaces:
                _, label, n, details = by_id[r['observation_id']]
                self.assertEqual((label, n), ('Carved surface', None))
                for k in ('surface_label', 'register_id', 'declared_surfaces', 'first_mm', 'second_mm', 'precision'):
                    self.assertEqual(str(details[k] or ''), r[k])
            for r in counts:
                _, label, n, details = by_id[r['observation_id']]
                self.assertEqual((label, n), (r['feature_type'], int(r['reported_count'])))
                self.assertGreaterEqual(n, 2)
                feature = by_id[details['feature_observation_id']][3]
                self.assertEqual(feature['record_kind'], se.KIND)
                self.assertEqual(feature['register_id'], r['register_id'])
                if r['scope'] == 'named_surface':
                    surface = by_id[details['surface_observation_id']][3]
                    self.assertEqual(surface['record_kind'], 'rock_art_surface')
                    self.assertEqual(surface['surface_label'], r['surface_label'])
                    self.assertEqual(surface['register_id'], r['register_id'])
                else:
                    self.assertIsNone(details['surface_observation_id'])
                    self.assertNotEqual(label, 'Cup mark')

    def test_strict_source_scope_after_rehashing(self):
        files = dict(se.inventories())[se.COUNT]
        for filename, header, section, column, value in [
                (se.COUNTS, se.COUNT_FIELDS, 'counts', 'quantity', '1'),
                (se.COUNTS, se.COUNT_FIELDS, 'counts', 'surface_label', 'Z'),
                (se.SURFACES, se.SURFACE_FIELDS, 'surfaces', 'declared_surfaces', '99'),
                (se.SURFACES, se.SURFACE_FIELDS, 'surfaces', 'second_mm', '')]:
            with self.subTest(column=column):
                rows = list(se.table(files[filename], header))
                rows[0][column] = value
                data = se.csv_data([header, *[list(r.values()) for r in rows]])
                meta = json.loads(files[se.REPORTS])
                meta[section]['inventory_sha256'] = sha256(data).hexdigest()
                with self.assertRaises(ValueError):
                    list(se.report_entries({**files, filename: data, se.REPORTS: json.dumps(meta).encode()}))



if __name__ == '__main__':
    unittest.main()
