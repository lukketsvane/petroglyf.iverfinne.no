import hashlib, io, json, unittest
from zipfile import ZipFile
from research import source_observations as importer
from research.source_observations import sicg_iphan_rupestre, lindosa



def feature(code, name="Sítio Rupestre X", synth="pinturas rupestres", **over):
    props = {"id_bem": over.pop("id_bem", 1), "co_iphan": code, "identificacao_bem": name, "no_logradouro": None,
             "ds_natureza": "Bem Arqueológico", "ds_classificacao": "Pré-colonial", "ds_tipo_bem": "Sítio",
             "sintese_bem": synth, "dt_cadastro": "2015-01-28Z"}
    props.update(over)
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-44.3171, -2.562]}, "properties": props}


def sicg(features):
    return {"sitios_rupestre.json": json.dumps({"type": "FeatureCollection", "features": features,
            "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4674"}}}).encode()}


def lindosa_zip(rows):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("lindosa_summary.csv", "ID,Group,Panel,Captures,Alt,Lat,Lon\n" + rows)
    return {"Tables.zip": buf.getvalue()}


class Sicg(unittest.TestCase):
    def setUp(self):
        self.negated = importer.SICG_NEGATED
        importer.SICG_NEGATED = frozenset()

    def tearDown(self):
        importer.SICG_NEGATED = self.negated

    def test_valid(self):
        out = list(sicg_iphan_rupestre(sicg([feature("BA2921708BAST00041")])))
        self.assertEqual(out[0][:5], ("BA2921708BAST00041", "BA2921708BAST00041", "BA2921708", "unique", None))

    def test_repeated(self):
        f = feature("BA2921708BAST00041")
        with self.assertRaises(ValueError):
            list(sicg_iphan_rupestre(sicg([f, feature("BA2921708BAST00041", id_bem=2)])))

    def test_no_term(self):
        with self.assertRaises(ValueError):
            list(sicg_iphan_rupestre(sicg([feature("BA2921708BAST00041", name="Sítio", synth="cerâmica")])))


class Lindosa(unittest.TestCase):
    def test_valid_and_invalid(self):
        rows = "".join(f"{i},{'G' if i == 1 else ''},I{i},5,,2.5,-72.8\n" for i in range(1, 17))
        out = list(lindosa(lindosa_zip(rows)))
        self.assertEqual(len(out), 16)
        self.assertEqual(out[1][2], "G")
        with self.assertRaises(ValueError):
            list(lindosa(lindosa_zip(rows + "16,G,X,5,,2.5,-72.8\n")))



if __name__ == "__main__":
    unittest.main()
