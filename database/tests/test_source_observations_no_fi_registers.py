import hashlib, io, json, os, sqlite3, struct, sys, tempfile, unittest, zipfile
from research import source_observations as importer

CODELISTS = {
    "kodeliste_enkeltminneart.json": json.dumps({"containeditems": [
        {"codevalue": "1102", "label": "Helleristning"}, {"codevalue": "1717", "label": "Annet"}]}).encode(),
    "kodeliste_kulturminnekategori.json": json.dumps({"containeditems": [
        {"codevalue": "E-BER", "label": "Bergkunst"}, {"codevalue": "E-ARK", "label": "Arkeologisk enkeltminne"}]}).encode(),
}


def feature(kid, category="E-BER", art="1102", lok=1, geometry="x"):
    props = {"kulturminneId": kid, "lokalId": kid, "lokalitetId": lok, "enkeltminnekategori": category,
             "enkeltminneart": art, "navn": "N", "kommune": "3303", "datering": "072", "dateringskvalitet": "1",
             "dateringsmetode": "typologisk", "opphav": "O", "vernetype": "AUT", "vernelov": "KML",
             "verneparagraf": "4", "vernedato": None, "målemetode": 96, "nøyaktighet": 100,
             "oppdateringsdato": None, "linkAskeladden": "https://askeladden.ra.no/askeladden/?kid=" + kid,
             "linkKulturminnesøk": "https://kulturminnesok.no/ra/lokalitet/" + kid.split("-")[0]}
    geom = {"type": "MultiPolygon", "coordinates": [[[[1.0, 2.0], [1.5, 2.0], [1.0, 2.5], [1.0, 2.0]]]]} if geometry == "x" else None
    return {"type": "Feature", "id": kid, "geometry": geom, "properties": props}


def askeladden_files(*features, extra=None):
    files = dict(CODELISTS)
    pages = [list(features)] + [[] for _ in range(4)]
    for number, page in enumerate(pages, 1):
        files[f"page{number}.json"] = json.dumps({"type": "FeatureCollection", "numberReturned": len(page),
                                                  "numberMatched": len(features), "features": page}).encode()
    return files


def gpkg_zip(rows, srs=3067):
    db = sqlite3.connect(":memory:")
    db.execute("create table gpkg_geometry_columns (table_name text, srs_id int, geometry_type_name text)")
    db.execute("insert into gpkg_geometry_columns values ('arkeologiset_kohteet_piste_t', ?, 'POINT')", (srs,))
    db.execute("create table arkeologiset_kohteet_piste_t (mjtunnus int, inspireID text, kohdenimi text, kunta text, "
               "Laji text, tyyppi text, alatyyppi text, ajoitus text, vedenalainen text, paikannustapa text, "
               "paikannustarkkuus text, url text, x real, y real, geom blob, luontipvm text, muutospvm text)")
    for mj, laji, alatyyppi in rows:
        blob = b"GP\x00\x01" + struct.pack("<i", 3067) + b"\x01" + struct.pack("<Idd", 1, 500000.5, 6800000.25)
        db.execute("insert into arkeologiset_kohteet_piste_t values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (mj, "i", "Nimi", "Mikkeli", laji, "taide, muistomerkit", alatyyppi, "kivikautinen", "E", None, None,
                    f"https://www.kyppi.fi/to.aspx?id=112.{mj}", 500000.0, 6800000.0, blob, None, None))
    data = db.serialize()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("arkeologiset_kohteet_piste_t.gpkg", data)
    return {"tutkija.zip": buffer.getvalue()}


class AskeladdenTest(unittest.TestCase):
    def test_valid(self):
        rows = list(importer.askeladden_bergkunst(askeladden_files(
            feature("1-1"), feature("2-1", category="E-ARK", art="1102", lok=2, geometry=None))))
        self.assertEqual([r[:5] for r in rows], [("1-1", "1-1", "1", "unique", None), ("2-1", "2-1", "2", "unique", None)])
        attrs = json.loads(rows[0][5])
        self.assertEqual(attrs["enkeltminneart_label"], "Helleristning")
        self.assertIsNone(json.loads(rows[1][5])["coordinates"])

    def test_repeated_id(self):
        with self.assertRaises(ValueError):
            list(importer.askeladden_bergkunst(askeladden_files(feature("1-1"), feature("1-1"))))

    def test_not_rock_art_and_unknown_vocabulary(self):
        with self.assertRaises(ValueError):
            list(importer.askeladden_bergkunst(askeladden_files(feature("1-1", category="E-ARK", art="1717"))))
        with self.assertRaises(ValueError):
            list(importer.askeladden_bergkunst(askeladden_files(feature("1-1", category="E-XXX"))))

    def test_empty(self):
        with self.assertRaises(ValueError):
            list(importer.askeladden_bergkunst(askeladden_files()))


class MuseovirastoTest(unittest.TestCase):
    def test_valid(self):
        rows = list(importer.museovirasto_kalliotaide(gpkg_zip([
            (1, "kiinteä muinaisjäännös", "kalliomaalaukset"),
            (2, "kiinteä muinaisjäännös", "ei määritelty, kuppikivet, hautaröykkiöt"),
            (3, "kiinteä muinaisjäännös", "hautaröykkiöt")])))
        self.assertEqual([r[0] for r in rows], ["1", "2"])
        attrs = json.loads(rows[1][5])
        self.assertEqual(attrs["matched_alatyyppi"], ["kuppikivet"])
        self.assertEqual((attrs["geom_x"], attrs["geom_y"]), (500000.5, 6800000.25))
        self.assertEqual(rows[0][2], "Mikkeli")

    def test_repeated_id(self):
        with self.assertRaises(ValueError):
            list(importer.museovirasto_kalliotaide(gpkg_zip([
                (1, "kiinteä muinaisjäännös", "kalliomaalaukset"), (1, "kiinteä muinaisjäännös", "kalliopiirrokset")])))

    def test_unknown_laji_wrong_crs_and_empty(self):
        with self.assertRaises(ValueError):
            list(importer.museovirasto_kalliotaide(gpkg_zip([(1, "tuntematon", "kalliomaalaukset")])))
        with self.assertRaises(ValueError):
            list(importer.museovirasto_kalliotaide(gpkg_zip([(1, "kiinteä muinaisjäännös", "kalliomaalaukset")], srs=4326)))
        with self.assertRaises(ValueError):
            list(importer.museovirasto_kalliotaide(gpkg_zip([(1, "kiinteä muinaisjäännös", "hautaröykkiöt")])))


if __name__ == "__main__":
    unittest.main()
