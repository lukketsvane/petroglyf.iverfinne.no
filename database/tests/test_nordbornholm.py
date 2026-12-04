from hashlib import sha256
from io import BytesIO
import json
import unittest
from zipfile import ZipFile

from research.nordbornholm import INDEX, observations


def snapshot(coverage='2', mismatch=False):
    pages = {
        'OMRÅDEH72': ('h72', 'Område H72', '<h2>Panel (H72)</h2><p>Resume: Mindst 7 helleristningsskibe.</p>'),
        'H72OMR1': ('h72/h72-omr1', 'H72 Omr1', '<p>Fokus på ' + coverage + ' af i alt 19 helleristningsskibe. Område 1 med skib 3-4</p>'),
        'HIST1': ('historisk', 'Hist1', '<p>Resume: 4 spor efter stenbrydning.</p>'),
    }
    index = ''.join(f'<a href="{INDEX}/{url}">{label}</a>' for url, label, _ in pages.values()).encode()
    output = BytesIO()
    manifest = {'index_sha256': sha256(index).hexdigest(), 'pages': []}
    with ZipFile(output, 'w') as archive:
        archive.writestr('index.html', index)
        for code, (url, _, body) in pages.items():
            data = body.encode('utf-8')
            archive.writestr(f'{code}.html', data)
            manifest['pages'].append({'code':code,'url':f'{INDEX}/{url}','file':f'{code}.html',
                                      'sha256': '0'*64 if mismatch else sha256(data).hexdigest()})
        archive.writestr('manifest.json', json.dumps(manifest))
    return output.getvalue()


class NordbornholmTests(unittest.TestCase):
    def test_panel_totals_and_source_numbered_motifs(self):
        data = snapshot()
        panels = list(observations(data, 'panel'))
        self.assertEqual([record[0] for record in panels], ['H72'])
        self.assertEqual(json.loads(panels[0][5])['reported_counts'], {'ship': {'qualifier': 'minimum', 'quantity': 7}})
        self.assertEqual([(r[0], r[2]) for r in observations(data, 'motif')], [('H72-ship-3','H72'), ('H72-ship-4','H72')])

    def test_invalid_checksum_and_numbering_stop_import(self):
        with self.assertRaisesRegex(ValueError, 'source checksum'):
            list(observations(snapshot(mismatch=True), 'panel'))
        with self.assertRaisesRegex(ValueError, 'numbering differs'):
            list(observations(snapshot(coverage='3'), 'motif'))
