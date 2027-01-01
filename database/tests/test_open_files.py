import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from scripts import open_files


SHEET = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
TWO_DECIMALS = re.compile(r'-?\d{1,3}(\.\d{1,2})?')
NAMELESS = 'unclassified_motif'


def sheet_rows(book, name, strings):
    """The cells of each row as text, at their own place, as a spreadsheet reads them."""
    with book.open(name) as stream:
        for _, row in ET.iterparse(stream):
            if row.tag == SHEET + 'row':
                cells = {}
                for cell in row:
                    value = cell.find(SHEET + 'v').text
                    letter, number = re.fullmatch(r'([A-Z])(\d+)', cell.get('r')).groups()
                    assert number == row.get('r')
                    cells[ord(letter) - 65] = strings[int(value)] if cell.get('t') == 's' else value
                row.clear()
                yield [cells.get(n, '') for n in range(max(cells, default=-1) + 1)]


class CollectionsTests(unittest.TestCase):
    def test_every_collection_is_described(self):
        collections, index = open_files.read('app/collections.json'), open_files.read('public/vector-data/index.json')
        meta = open_files.read('public/vector-data/metadata.json.gz')
        self.assertEqual(set(collections), {group['key'] for group in index['groups']})
        named, dated = set(), set()
        for key, _, group, _ in index['records']:
            row = meta['items'][key]
            if meta['classes'][row[4]] != NAMELESS:
                named.add(group)
            if row[7:9] != [None, None]:
                dated.add(group)
        for key, collection in collections.items():
            with self.subTest(key):
                self.assertEqual(set(collection), {'title', 'source', 'kind', 'named', 'dated'})
                self.assertTrue(collection['title'] and collection['source'])
                self.assertNotRegex(collection['title'], r'(?i)\b(wave|batch)\b')
                self.assertIn(collection['kind'], {'book', 'archive', 'survey', 'model', 'catalogue'})
                self.assertIn(collection['named'], {'source', 'spot', 'plate', 'archive', 'unknown', 'none'})
                self.assertIn(collection['dated'], {'figure', 'name', 'collection', 'none'})
                # It says "none" where no drawing has a name or a date, and only there.
                self.assertEqual(collection['named'] == 'none', key not in named)
                self.assertEqual(collection['dated'] == 'none', key not in dated)


class ReadmeTests(unittest.TestCase):
    def test_numbers_written_by_hand_follow_the_files(self):
        meta = open_files.read('public/vector-data/metadata.json.gz')
        countries = {meta['countries'][row[0]] for row in meta['items'].values()} - {'', 'NO/SE'}
        drawings = open_files.read('public/vector-data/index.json')['total']
        places = len(open_files.read('atlas/register.json')['rows'])
        for name in ('README.md', 'CITATION.cff'):
            words = (open_files.WEBSITE.parent / name).read_text('utf-8')
            self.assertIn(f'{drawings:,} drawings of rock carvings and paintings from {len(countries)} countries', words)
            self.assertIn(f'a register of {places:,} places', words)


class OpenFilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        archive = Path(folder.name) / 'vector-data' / 'tracings.zip'
        archive.parent.mkdir()
        archive.write_bytes(b'all drawings')
        cls.archive, cls.output = archive, Path(folder.name) / 'data'
        cls.counts = open_files.write_files(cls.output)
        cls.columns = open_files.read('app/data-columns.json')
        cls.register = open_files.read('atlas/register.json')
        cls.table = (cls.output / 'petroglyf-drawings.csv').read_bytes()
        cls.names, *cls.rows = csv.reader(StringIO(cls.table.decode('utf-8-sig'), newline=''))

    def assert_same(self, found, expected):
        """Names the first row that differs. The comparison that assertEqual prints takes hours for this many rows."""
        self.assertEqual(len(found), len(expected))
        self.assertIsNone(next((pair for pair in zip(found, expected) if pair[0] != pair[1]), None))

    def column(self, name):
        return [row[self.names.index(name)] for row in self.rows]

    def test_table_has_every_drawing_and_explains_every_word(self):
        index = open_files.read('public/vector-data/index.json')
        self.assertTrue(self.table.startswith(b'\xef\xbb\xbf'))
        self.assertEqual(self.names, [column['name'] for column in self.columns['drawings']])
        self.assertEqual(self.counts[0], index['total'])
        self.assert_same(sorted(self.column('id')), sorted(record[0] for record in index['records']))
        self.assert_same(sorted(self.column('svg_file')), sorted(f'{group}/{key}.svg' for key, _, group, _ in index['records']))
        for column in self.columns['drawings']:
            with self.subTest(column['name']):
                self.assertTrue(column['meaning'] and column['empty'])
                if column['empty'].startswith('Never empty.'):
                    self.assertNotIn('', self.column(column['name']))
                if column['name'] in {'name_basis', 'family', 'date_basis', 'technique'}:
                    for word in set(self.column(column['name'])) - {''}:
                        self.assertRegex(column['meaning'], rf'(: |; |\. ){re.escape(word)}[:;.]')
        for code, country in set(zip(self.column('country_code'), self.column('country'))):
            self.assertEqual(open_files.COUNTRIES.get(code, ''), country)
        for name, motif, basis, dated in zip(*map(self.column, ('name', 'class', 'name_basis', 'date_basis'))):
            self.assertEqual((name == 'no name yet', basis == 'none'), (motif == NAMELESS, motif == NAMELESS))
            self.assertFalse(motif == NAMELESS and dated == 'name')

    def test_pictures_of_the_swedish_archive_say_who_made_them_and_when(self):
        record = open_files.read('../database/research/results/shfa-pictures-20270101.json')['pictures']
        words = open_files.swedish_pictures()
        self.assertEqual(words['115530'], ' (Sven-Gunnar Broström and Kenneth Ihrestam, 1992)')
        numbers = {number[1] for number in map(re.compile(r'SHFA image (\d+)').match, self.column('source')) if number}
        self.assertGreater(len(numbers), 2700)
        self.assertLessEqual(numbers, set(record))

    def test_no_drawing_is_placed_finer_than_about_a_kilometre(self):
        # The same numbers as on the pages, where a half goes away from zero.
        self.assertEqual([open_files.rounded(degrees) for degrees in (-20.625, 20.625, 58.6, None)], [-20.63, 20.63, 58.6, None])
        for name in ('latitude', 'longitude'):
            self.assertTrue(all(value == '' or TWO_DECIMALS.fullmatch(value) for value in self.column(name)), name)
        layer = json.loads((self.output / 'petroglyf-drawing-places.geojson').read_text(encoding='utf8'))
        points = set()
        for feature in layer['features']:
            facts, (longitude, latitude) = feature['properties'], feature['geometry']['coordinates']
            self.assertTrue(TWO_DECIMALS.fullmatch(str(longitude)) and TWO_DECIMALS.fullmatch(str(latitude)))
            self.assertEqual((facts['longitude'], facts['latitude']), (longitude, latitude))
            self.assertEqual(facts['drawings'], sum(facts[name] for name in (
                'animals', 'people', 'ships_and_boats', 'signs_and_symbols', 'scenes_or_no_name_yet')))
            points.add((str(latitude), str(longitude)))
        placed = [place for place in zip(self.column('latitude'), self.column('longitude')) if place != ('', '')]
        self.assertEqual(len(points), len(layer['features']))
        self.assertFalse(points ^ set(placed))
        self.assertEqual(sum(feature['properties']['drawings'] for feature in layer['features']), len(placed))

    def test_nordic_places_stand_where_the_registers_put_them(self):
        layer = json.loads((self.output / 'petroglyf-nordic-places.geojson').read_text(encoding='utf8'))
        places = [dict(zip(self.register['fields'], row)) for row in self.register['rows']]
        names = [column['name'] for column in self.columns['places'] if column['name'] not in {'latitude', 'longitude'}]
        self.assertEqual(self.counts[1], len(places))
        self.assert_same([(feature['properties']['id'], feature['geometry']['coordinates']) for feature in layer['features']],
                         [(place['id'], [place['lon'], place['lat']]) for place in places])
        for feature in layer['features']:
            facts = feature['properties']
            self.assertEqual(list(facts), names)
            self.assertIn('yes', (facts['carvings'], facts['cup_marks'], facts['paintings'], facts['not_stated']))
            if facts['recorded_types']:
                self.assertEqual(facts['cup_marks'] == 'yes', 'Cup mark' in facts['recorded_types'])

    def test_workbook_is_whole_and_says_the_same_as_the_table(self):
        with ZipFile(self.output / 'petroglyf.xlsx') as book:
            self.assertIsNone(book.testzip())
            for name in book.namelist():
                if 'sheet' not in name:
                    ET.fromstring(book.read(name))
            strings = [item.find(SHEET + 't').text for item in ET.fromstring(book.read('xl/sharedStrings.xml'))]
            self.assertEqual(len(strings), len(set(strings)))
            sheets = ET.fromstring(book.read('xl/workbook.xml')).find(SHEET + 'sheets')
            self.assertEqual([sheet.get('name') for sheet in sheets], ['Read me', 'Drawings', 'Nordic places'])
            read_me = list(sheet_rows(book, 'xl/worksheets/sheet1.xml', strings))
            drawings = list(sheet_rows(book, 'xl/worksheets/sheet2.xml', strings))
            places = list(sheet_rows(book, 'xl/worksheets/sheet3.xml', strings))
        for columns in self.columns.values():
            for column in columns:
                self.assertIn([column['name'], column['meaning'], column['empty']], read_me)
        text = ' '.join(cell for row in read_me for cell in row)
        self.assertIn('We ask for no payment and no credit.', text)
        self.assertNotRegex(text, r'(?i)licen[cs]e|creative commons|cc by|attribution|contributor')
        self.assert_same(drawings, [self.names, *self.rows])
        self.assertEqual(places[0], [column['name'] for column in self.columns['places']])
        self.assertEqual(len(places), len(self.register['rows']) + 1)

    def test_checksums(self):
        sums = dict(line.split('  ')[::-1] for line in (self.output / 'SHA256SUMS.txt').read_text().splitlines())
        files = [path for path in self.output.iterdir() if path.name != 'SHA256SUMS.txt'] + [self.archive]
        self.assertEqual(sums, {path.name: sha256(path.read_bytes()).hexdigest() for path in files})
        self.assertEqual(len(files), 5)


if __name__ == '__main__':
    unittest.main()
