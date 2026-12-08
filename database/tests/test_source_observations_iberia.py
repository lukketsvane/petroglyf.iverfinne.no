import hashlib, os, sqlite3, tempfile, unittest
from research import source_observations as importer

F1 = "Rock_Art_of_the_Mediterranean_Basin_on_the_Iberian_Peninsula.gpkg"
F2 = "Prehistoric_Rock_Art_Sites_in_the_Coa_Valley_and_Siega_Verde.gpkg"


def gpkg(rows, second=False):
    path = tempfile.mktemp(suffix=".gpkg")
    c = sqlite3.connect(path)
    c.execute("create table gpkg_contents(table_name, data_type)")
    c.execute("insert into gpkg_contents values('UNESCO World Heritage - X','features')")
    c.execute('create table "UNESCO World Heritage - X"(fid, geom, "ID", "Name & Location", "State Party", "Coordinates", "Coordinates_1", "lon x", "lat y")')
    c.executemany('insert into "UNESCO World Heritage - X" values(?,?,?,?,?,?,?,?,?)', rows)
    c.commit(); c.close()
    with open(path, "rb") as f:
        data = f.read()
    os.remove(path)
    return data


GOOD = (1, b"", "874-001 ", "La Pedra de les Orenetes ", "Spain ", "N41 34 0.60", "E2 19 28.90 ", 2.324694, 41.566833)


class T(unittest.TestCase):
    def run_one(self, rows, tweak=True):
        small = {F1: ("874", "t", {"Spain"}, len(rows)), F2: ("866", "t", {"Portugal"}, 0)}
        old = dict(importer._UNESCO_FILES)
        importer._UNESCO_FILES.clear(); importer._UNESCO_FILES[F1] = small[F1]
        try:
            return list(importer.unesco_iberian_sites({F1: gpkg(rows)}))
        finally:
            importer._UNESCO_FILES.clear(); importer._UNESCO_FILES.update(old)

    def test_valid(self):
        out = self.run_one([GOOD])
        self.assertEqual(out[0][:5], ("874-001", "874-001", "874", "unique", None))

    def test_repeated(self):
        with self.assertRaises(ValueError):
            self.run_one([GOOD, GOOD])

    def test_bad_coordinates(self):
        bad = GOOD[:7] + (9.0, 41.566833)
        with self.assertRaises(ValueError):
            self.run_one([bad])



if __name__ == "__main__":
    unittest.main()
