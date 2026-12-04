import hashlib, io, unittest
from pathlib import Path
from zipfile import ZipFile
from research.source_observations import SOURCES, seradina_r12

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def book(cats, subs, counts, total=None):
    strings = []
    def s(text):
        if text not in strings:
            strings.append(text)
        return strings.index(text)
    letters = "BCDEFGH"
    def row(n, cells):
        return f'<row r="{n}">' + "".join(cells) + "</row>"
    def sc(ref, text):
        return f'<c r="{ref}" t="s"><v>{s(text)}</v></c>'
    r1 = [sc("A1", "Categoria")] + [sc(f"{letters[i]}1", c) for i, c in enumerate(cats) if c]
    r2 = [sc("A2", "Sotto-categoria")] + [sc(f"{letters[i]}2", t) for i, t in enumerate(subs)]
    r3 = [sc("A3", "Totale")] + [f'<c r="{letters[i]}3"><v>{c}</v></c>' for i, c in enumerate(counts)]
    r3.append(f'<c r="{letters[len(counts)]}3"><v>{sum(counts) if total is None else total}</v></c>')
    sheet = f"<worksheet {NS}><sheetData>{row(1, r1)}{row(2, r2)}{row(3, r3)}</sheetData></worksheet>"
    sst = f"<sst {NS}>" + "".join(f"<si><t>{t}</t></si>" for t in strings) + "</sst>"
    out = io.BytesIO()
    with ZipFile(out, "w") as z:
        z.writestr("xl/sharedStrings.xml", sst)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return {"CatalogoSintetico_ver_online.xlsx": out.getvalue()}


class SeradinaTest(unittest.TestCase):
    def test_valid(self):
        files = book(["Antropomorfo", None, "Zoomorfo"], ["Appiedato", "Cavaliere", "Cane"], [5, 2, 3])
        rows = list(seradina_r12(files))
        self.assertEqual([r[0] for r in rows], ["SERADINA-I-R12:Appiedato", "SERADINA-I-R12:Cavaliere", "SERADINA-I-R12:Cane"])
        self.assertEqual([r[4] for r in rows], [5, 2, 3])
        self.assertIn("Antropomorfo", rows[1][5])

    def test_repeated(self):
        with self.assertRaises(ValueError):
            list(seradina_r12(book(["Antropomorfo", None], ["Cane", "Cane"], [1, 2])))

    def test_total_mismatch(self):
        with self.assertRaises(ValueError):
            list(seradina_r12(book(["Antropomorfo", None], ["A", "B"], [1, 2], total=9)))

    def test_zero_count(self):
        with self.assertRaises(ValueError):
            list(seradina_r12(book(["Antropomorfo"], ["A"], [0])))



if __name__ == "__main__":
    unittest.main()
