import sys
import hashlib, os, unittest
from research import source_observations as importer

HEAD = ('<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns:ao="https://ariadne-infrastructure.eu/aocat/" xmlns:raraa="https://doi.org/10.34622/datarepositorium/VVCF9M#" '
        'xmlns:dbo="http://dbpedia.org/ontology/">'
        '<rdf:Description rdf:about="https://doi.org/10.34622/datarepositorium/CQ42YJ"/>')
SITE_T = "http://cidoc-crm.org/cidoc-crm/7.1.1/E27_Site"
ROCK_T = "http://cidoc-crm.org/cidoc-crm/7.1.1/E26_Physical_Feature"
SCENE_T = "https://doi.org/10.34622/datarepositorium/VVCF9M#Scene"
MOTIF_T = "https://doi.org/10.34622/datarepositorium/VVCF9M#Motif"
D = "https://doi.org/10.34622/datarepositorium/"


def node(about, type_, body):
    return f'<rdf:Description rdf:about="{about}"><rdf:type rdf:resource="{type_}"/>{body}</rdf:Description>'


def doc(*nodes):
    return (HEAD + "".join(nodes) + "</rdf:RDF>").encode()


def fixture(extra_motif=False):
    motifs = [node(D + "AAA111", MOTIF_T, "<ao:has_original_id>VRM003-001</ao:has_original_id>"),
              node(D + "BBB222", MOTIF_T, "<ao:has_original_id>VRM003-002</ao:has_original_id>")]
    if extra_motif:
        motifs.append(node(D + "CCC333", MOTIF_T, "<ao:has_original_id>VRM003-001</ao:has_original_id>"))
    return {
        "siteV1_1.rdf": doc(node("#1", SITE_T, '<raraa:siteName>S</raraa:siteName><dbo:municipality>M</dbo:municipality>'
                                 '<ao:has_original_id>1</ao:has_original_id><ao:has_part rdf:resource="#Af2"/>')),
        "outcropV2_1.rdf": doc(node("#Af2", ROCK_T, '<ao:has_original_id>VRM003</ao:has_original_id>'
                                    '<ao:has_original_id>Af2</ao:has_original_id><ao:has_part rdf:resource="#CN1"/>'
                                    f'<ao:has_part rdf:resource="{D}BBB222"/>')),
        "sceneV2_1.rdf": doc(node("#CN1", SCENE_T, '<ao:has_original_id>VRM003_A</ao:has_original_id>'
                                  '<raraa:sceneName>Cena</raraa:sceneName>'
                                  f'<ao:has_part rdf:resource="{D}AAA111"/>')),
        "motifV2_1.rdf": doc(*motifs),
    }


class RaraaRdfTests(unittest.TestCase):
    def test_valid_inline(self):
        files = fixture()
        site = list(importer.raraa_vermelhosa_sites(files))
        rock = list(importer.raraa_vermelhosa_outcrops(files))
        scene = list(importer.raraa_vermelhosa_scenes(files))
        self.assertEqual([r[0] for r in site], ["1"])
        self.assertEqual(rock[0][:3], ("VRM003", "Af2", "1"))
        self.assertEqual(scene[0][:3], ("VRM003_A", "VRM003_A", "VRM003"))
        self.assertIn('"motif_ids":["VRM003-001"]', scene[0][5])

    def test_repeated_motif_id_raises(self):
        with self.assertRaises(ValueError):
            list(importer.raraa_vermelhosa_scenes(fixture(extra_motif=True)))

    def test_unknown_part_raises(self):
        files = fixture()
        files["sceneV2_1.rdf"] = files["sceneV2_1.rdf"].replace(b"AAA111", b"ZZZ999")
        with self.assertRaises(ValueError):
            list(importer.raraa_vermelhosa_scenes(files))



if __name__ == "__main__":
    unittest.main()
