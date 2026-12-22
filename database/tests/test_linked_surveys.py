import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research import britain, britain_links
from scripts.build_sweden import cup_size


PUBLIC = Path(__file__).resolve().parents[2] / 'website' / 'public'


class BritishPlaceLinks(unittest.TestCase):
    def test_gallery_links_are_reproducible(self):
        pairs = britain_links.build(PUBLIC)
        folder = PUBLIC / 'catalogue-data'
        self.assertEqual(pairs, json.loads((folder / 'britain-links.json').read_bytes()))
        with (folder / 'britain-links.csv').open(newline='', encoding='utf-8') as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[0], ['observation_id', 'tracing_id'])
        self.assertEqual(rows[1:], [[site, drawing] for site, drawings in pairs for drawing in drawings])
        self.assertEqual(len({r[1] for r in rows[1:]}), len(rows) - 1)
        self.assertEqual((len(pairs), len(rows) - 1), (37, 580))

    def test_unreviewed_change_to_a_place_is_rejected(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'rules.csv'
            with (britain.DIRECTORY / 'britain-links.csv').open(encoding='utf-8', newline='') as f:
                header, rule, *_ = csv.reader(f)
            rule[header.index('drawing_ids_sha256')] = '0' * 64
            with path.open('w', encoding='utf-8', newline='') as f:
                csv.writer(f).writerows([header, rule])
            with self.assertRaisesRegex(ValueError, 'Changed or ambiguous'):
                britain_links.build(PUBLIC, path)


class SwedishCupSizes(unittest.TestCase):
    def test_sizes_and_evidence_span(self):
        for words, expected in [
            ('5 skålgropar, 4–7 cm i diam och 0,5-2 cm dj.', ('cup_group', 40, 70, 5, 20)),
            ('1 skålgrop, 6 cm diam och 12 mm dj.', ('single_cup', 60, 60, 12, 12)),
            ('älvkvarnar, 35-65 mm diam. och 1 cm djupa.', ('cup_group', 35, 65, 10, 10)),
        ]:
            text = 'Hällristning, bestående av ' + words
            *facts, start, end, fingerprint = cup_size(text)
            self.assertEqual(tuple(facts), expected)
            self.assertEqual(sha256(text[start:end].encode()).hexdigest(), fingerprint)

    def test_no_uncertain_conflicting_or_lossy_size(self):
        for words in [
            '2 skålgropar, 5 cm diam och 1 cm dj?',
            'möjliga skålgropar, 5 cm diam och 1 cm dj.',
            'skålgropar, 6-5 cm diam och 1 cm dj.',
            '1 skålgrop, 5-6 cm diam och 1 cm dj.',
            '2 skålgropar, 5 cm diam och 0,35 cm dj.',
            'skålgrop, 5 cm diam och 6 cm dj.',
            'skålgrop, 5 cm diam.',
            'skålgrop, 5 cm diam och 1 cm dj. Även en annan, 4 cm diam.',
            '2 hällar med skålgropar, 5 cm diam och 1 cm dj.',
        ]:
            with self.subTest(words=words):
                self.assertIsNone(cup_size('Hällristning, ' + words))
