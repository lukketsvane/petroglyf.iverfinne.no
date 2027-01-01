from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from scripts import hub_dataset, open_files


class PictureTests(unittest.TestCase):
    def test_a_picture_has_the_proportions_and_the_hole_of_the_drawing(self):
        # A frame, twice as wide as high, whose inner edge is half as large as the outer one.
        data = hub_dataset.picture(('10 20 40 20', 'M10 20H50V40H10Z M20 25V35H40V25Z'))
        picture = Image.open(BytesIO(data))
        self.assertEqual((picture.format, picture.mode, picture.size), ('PNG', 'L', (256, 256)))
        ink = np.asarray(picture) < 128
        rows, columns = (np.flatnonzero(ink.any(axis)) for axis in (1, 0))
        self.assertEqual((rows[0], rows[-1], columns[0], columns[-1]), (68, 187, 8, 247))
        self.assertEqual(ink.sum(), 240 * 120 - 120 * 60)


class OrderTests(unittest.TestCase):
    def test_countries_take_turns_and_the_named_and_clear_drawings_come_first(self):
        people, unsure = open_files.FAMILIES['human'], open_files.FAMILIES['scene_or_unclassified']
        rows = [{'id': key, 'country': country, 'name_basis': basis, 'family': family, 'class': ''} for key, country, basis, family in (
            ('a swastika', 'Sweden', 'plate', people), ('no name', 'Sweden', 'none', unsure), ('in pieces', 'Sweden', 'plate', people),
            ('clear', 'Sweden', 'plate', people), ('only one', 'Norway', 'none', unsure))]
        shapes = {row['id']: ('0 0 9 9', 'M0 0H9V9Z' * (2 if row['id'] == 'in pieces' else 1), 'evenodd') for row in rows}
        self.assertEqual([row['id'] for row in hub_dataset.in_turn(rows, shapes)], ['clear', 'only one', 'in pieces', 'no name', 'a swastika'])


class ContentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        links = hub_dataset.source_links()
        cls.rows = [row | {'source_url': links.get(row['id'])} for row in open_files.drawings()]
        cls.places, cls.records = list(open_files.nordic_places()), list(hub_dataset.catalogue())

    def test_nearly_every_drawing_leads_back_to_its_source(self):
        links = [row['source_url'] for row in self.rows]
        self.assertTrue(all(link is None or re.match(r'https?://[^/@]+/', link) for link in links))
        self.assertGreater(len(links) - links.count(None), .98 * len(links))
        for cleared in ('iealbacetenses.dipualba.es', 'digar.ee/arhiiv/en/books', 'krc.karelia.ru', 'lasarga.org', 'libreria.cultura.gob.es'):
            self.assertFalse(any(link and cleared in link for link in links), cleared)
        self.assertTrue(any(link and 'unimus.no/portal/#/photos/' in link for link in links))
        self.assertFalse(any(link and re.fullmatch(r'https?://[^/#?]+/?', link) for link in links))

    def test_the_catalogue_is_whole_and_the_open_surveys_say_where(self):
        about = json.loads((hub_dataset.REGISTERS / 'manifest.json').read_bytes())
        kinds = Counter(row['record_kind'] for row in self.records)
        self.assertEqual(kinds, {kind['kind']: kind['count'] for kind in about['kinds']})
        self.assertEqual(sum(kinds.values()), len({row['observation_id'] for row in self.records}))
        self.assertEqual({row['country_code'] for row in self.records}, {'SE', 'GB', 'IE', None})
        self.assertTrue(all(row['country_code'] for row in self.records if row['record_kind'] == 'site_motif_presence'))

    def test_the_card_is_filled_in(self):
        with TemporaryDirectory() as folder:
            for name in hub_dataset.FILES:
                (Path(folder) / name).write_bytes(b'0' * 250_000)
            card = hub_dataset.card(Path(folder), self.rows, self.places, self.records)
        self.assertNotIn('$', card)
        self.assertIn('pip install datasets pandas pillow', card)
        self.assertIn('usecols=', card)
        self.assertIn('Iver Finne', card)
        self.assertNotIn('https://petroglyf.iverfinne.no', card)
        self.assertNotIn('on the site', card)
        for number in (len(self.rows), len(self.places), len(self.records)):
            self.assertIn(f'{number:,}', card)
        for table in (hub_dataset.DRAWINGS, hub_dataset.PLACES):
            for name in table.names:
                self.assertRegex(card, rf'(?m)^\| `{name}` \| .+\|$')

    def test_publish_refuses_an_unfinished_folder(self):
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(AssertionError, 'The folder is not finished: build it again'):
                hub_dataset.publish(Path(folder))

    def test_dataset_csv_and_workbook_include_source_url_without_site_links(self):
        import csv
        from xml.etree import ElementTree as ET
        from zipfile import ZipFile
        links = {row['id']: row['source_url'] for row in self.rows}
        with TemporaryDirectory() as folder:
            out = Path(folder)
            open_files.write_files(out, hub_dataset.MAKER, dataset=hub_dataset.REPO, links=links)
            with (out / 'petroglyf-drawings.csv').open(encoding='utf-8-sig', newline='') as stream:
                header = next(csv.reader(stream))
            self.assertIn('source_url', header)
            with ZipFile(out / 'petroglyf.xlsx') as book:
                sheet = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
                strings = [item.find(sheet + 't').text for item in ET.fromstring(book.read('xl/sharedStrings.xml'))]
                read_me = ' '.join(
                    strings[int(cell.find(sheet + 'v').text)]
                    for row in ET.fromstring(book.read('xl/worksheets/sheet1.xml')).iter(sheet + 'row')
                    for cell in row if cell.get('t') == 's'
                )
        self.assertIn('source_url', read_me)
        self.assertIn('Iver Finne', read_me)
        self.assertNotIn('https://petroglyf.iverfinne.no', read_me)
        self.assertNotIn('on the site', read_me)


if __name__ == '__main__':
    unittest.main()
