import hashlib, json, os, unittest
from research import source_observations as importer

U1 = "11111111-1111-4111-8111-111111111111"
U2 = "22222222-2222-4222-8222-222222222222"


def collection(features, crs):
    return json.dumps({"type": "FeatureCollection", "features": features, "numberReturned": len(features),
                       "crs": {"type": "name", "properties": {"name": crs}}}).encode()


def kmr_feature(pk_id, lamning, coords=(11.0, 58.0), **over):
    p = {"pk_id": pk_id, "url": f"https://pub.raa.se/visa/objekt/lamning/{lamning}", "raa_nummer": "Tanum 365:1",
         "lamningsnummer": "L1960:1", "lamningstyp": "Hällristning", "lamningsnamn": None, "lan": "Västra Götaland",
         "kommun": "Tanum", "antikvariskbedomning": "Fornlämning", "aktualitetstatus": "Bekräftad i fält"}
    p.update(over)
    return {"type": "Feature", "properties": p, "geometry": {"type": "Point", "coordinates": list(coords)},
            "bbox": list(coords) * 2}


def kmr_files(features):
    data = {name: collection([], importer.KMR_CRS) for name in importer.SOURCES["kmr_rock_art_se"][3]}
    data["kmr_rockart_part1.json"] = collection(features, importer.KMR_CRS)
    return data


def ff_feature(system, **over):
    p = {"lokalitet_punkt_lbnr": 1000 + system, "systemnr": system, "stednr": "060302", "loknr": 94, "sbext": "",
         "frednr": None, "anlaegstype": "Skåltegn", "datering": "Bronzealder",
         "url": f"{importer.DK_URL}{system}"}
    p.update(over)
    return {"type": "Feature", "properties": p, "geometry": {"type": "Point", "coordinates": [867536.0, 6125503.0]}}


def ff_files(land, marin=(), areal=()):
    return {
        "ff_punkt_fredet_rockart.json": collection([], importer.DK_CRS),
        "ff_punkt_ikkefredet_rockart.json": collection(land, importer.DK_CRS),
        "ff_punkt_marin_rockart.json": collection(list(marin), importer.DK_CRS),
        "ff_areal_alle_rockart.json": collection(list(areal), importer.DK_CRS),
    }


class KmrTests(unittest.TestCase):
    def test_valid_and_multipart(self):
        rows = list(importer.kmr_rock_art_se(kmr_files([
            kmr_feature("a", U1), kmr_feature("b", U1, coords=(11.1, 58.1)), kmr_feature("c", U2, raa_nummer=""),
        ])))
        self.assertEqual([r[0] for r in rows], [U1, U2])
        self.assertEqual(rows[0][1:5], ("Tanum 365:1", "Tanum", "unique", None))
        self.assertEqual(json.loads(rows[0][5])["geometry_parts"], 2)
        self.assertEqual(rows[1][1], "L1960:1")

    def test_repeated_pk_id(self):
        with self.assertRaises(ValueError):
            list(importer.kmr_rock_art_se(kmr_files([kmr_feature("a", U1), kmr_feature("a", U2)])))

    def test_unknown_type(self):
        with self.assertRaises(ValueError):
            list(importer.kmr_rock_art_se(kmr_files([kmr_feature("a", U1, lamningstyp="Gravhög")])))

    def test_inconsistent_parts(self):
        with self.assertRaises(ValueError):
            list(importer.kmr_rock_art_se(kmr_files([kmr_feature("a", U1), kmr_feature("b", U1, kommun="Other")])))



class FfTests(unittest.TestCase):
    def test_valid(self):
        areal = ff_feature(1)
        areal["properties"]["lokalitet_areal_lbnr"] = 7
        areal["geometry"] = {"type": "Polygon", "coordinates": [[[0, 0], [2, 0], [2, 3], [0, 0]]]}
        rows = list(importer.ff_rock_art_dk(ff_files([ff_feature(1), ff_feature(2, anlaegstype="Helleristning/billedsten")],
                                                     marin=[ff_feature(1)], areal=[areal])))
        self.assertEqual([r[0] for r in rows], ["1", "2"])
        self.assertEqual(rows[0][1:5], ("060302-94", "060302", "unique", None))
        attrs = json.loads(rows[0][5])
        self.assertTrue(attrs["also_in_punkt_marin"])
        self.assertEqual(attrs["areal_parts"][0]["bbox"], [0, 0, 2, 3])

    def test_repeated_systemnr(self):
        with self.assertRaises(ValueError):
            list(importer.ff_rock_art_dk(ff_files([ff_feature(1), ff_feature(1)])))

    def test_unknown_type(self):
        with self.assertRaises(ValueError):
            list(importer.ff_rock_art_dk(ff_files([ff_feature(1, anlaegstype="Gravrøse")])))

    def test_orphan_marin(self):
        with self.assertRaises(ValueError):
            list(importer.ff_rock_art_dk(ff_files([ff_feature(1)], marin=[ff_feature(2)])))



if __name__ == "__main__":
    unittest.main()
