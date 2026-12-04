from hashlib import sha256
from io import BytesIO
import json
import unittest
from zipfile import ZipFile

from research.toro_muerto import INDEX, verified_outcrops


def snapshot(second_id='9', digest=None):
    data = (f'Elementos 1…2 de 2<table class="results">'
            f'<tr><td><a href="?dest=piedra&amp;id=17">1</a></td><td>–</td><td>3 caras</td><td>500 msnm</td></tr>'
            f'<tr><td><a href="?dest=piedra&amp;id={second_id}">2</a></td><td>–</td><td>0 caras</td><td>700 msnm</td></tr></table>').encode()
    with BytesIO() as stream:
        with ZipFile(stream,'w') as archive:
            archive.writestr('01.html',data)
            archive.writestr('manifest.json',json.dumps({'total':2,'pages':[{'name':'01.html','url':INDEX,
                'sha256':digest or sha256(data).hexdigest()}]}))
        return stream.getvalue()


class ToroMuertoTests(unittest.TestCase):
    def test_stone_number_is_distinct_from_detail_id_and_faces(self):
        rows = list(verified_outcrops(snapshot()))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][:5],('1','1','Toro Muerto','unique',None))
        attributes = json.loads(rows[0][5])
        self.assertEqual(attributes['decorated_face_count'],3)
        self.assertEqual(attributes['record_url'],INDEX+'?dest=piedra&id=17')
        self.assertNotIn('altitude',attributes)

    def test_duplicate_detail_id_and_changed_checksum_are_refused(self):
        with self.assertRaisesRegex(ValueError,'Repeated'):
            list(verified_outcrops(snapshot(second_id='17')))
        with self.assertRaisesRegex(ValueError,'source checksum'):
            list(verified_outcrops(snapshot(digest='0'*64)))
