import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np

from scripts import verify_live_milestone as verifier


class LiveMilestoneTest(unittest.TestCase):
    def check_pair(self, a, b, native=True, box=(0, 0, 48, 36)):
        a = {k: (d, "evenodd", "#111") for k, d in a.items()} if native else a
        b = {k: (d, "evenodd", "#111") for k, d in b.items()} if native else b
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for i, records in enumerate((a, b)):
                root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox=" ".join(map(str, box)))
                for name, (d, rule, fill) in records.items():
                    ET.SubElement(root, "path", id=name, d=d, fill=fill, **{"fill-rule":rule})
                path = Path(folder) / f"{i}.svg"
                ET.ElementTree(root).write(path)
                paths.append(path)
            expected = {k: 0 if a[k] == b[k] else int(np.count_nonzero(
                verifier.mask(box, [a[k]]) != verifier.mask(box, [b[k]]))) for k in a}
            full = int(np.count_nonzero(verifier.mask(box, a.values()) != verifier.mask(box, b.values())))
            with patch.object(verifier, "mask", wraps=verifier.mask) as fallback:
                result = verifier.compare(*paths)
                self.assertEqual(fallback.call_count == 0, native)
            self.assertEqual(result["individual_differing_pixels"], sum(expected.values()))
            self.assertEqual(result["composition_differing_pixels"], full)
            self.assertEqual(result["changed_ids"], [k for k in a if expected[k]])
            self.assertEqual(result["path_count"], len(a))
            return result

    def test_native_equivalent_encodings(self):
        a = {"a": "M1 1 H15 V15 H1 Z M5 5 H10 V10 H5 Z"}
        b = {"a": "M1 1 L15 1 L15 15 L1 15 Z M5 5 L10 5 L10 10 L5 10 Z"}
        self.assertEqual(self.check_pair(a, b)["individual_differing_pixels"], 0)

    def test_native_equal_paths(self):
        a = {"a": "M1 1 H15 V15 H1 Z"}
        self.assertEqual(self.check_pair(a, a)["composition_differing_pixels"], 0)

    def test_native_changed_path_hidden_by_other_shape(self):
        a = {"a": "M3 3 H8 V8 H3 Z", "b": "M1 1 H15 V15 H1 Z"}
        b = {"a": "M4 4 H8 V8 H4 Z", "b": a["b"]}
        result = self.check_pair(a, b)
        self.assertGreater(result["individual_differing_pixels"], 0)
        self.assertEqual(result["composition_differing_pixels"], 0)

    def test_native_fractional_and_clipped_paths(self):
        a = {"a": "M-2.5 4.25 L18.125 16.75 L51 5 Z", "b": "M5.5 3.5 L20.5 25.25 L5.5 15 Z"}
        b = {"a": "M-2.5 4.25 L18.375 16.75 L51 5 Z", "b": a["b"]}
        self.check_pair(a, b)

    def test_native_reordered_paths(self):
        a = {"a": "M1 1 L15.25 8 L1 15 Z", "b": "M15 1 L1.25 8 L15 15 Z"}
        self.check_pair(a, dict(reversed(list(a.items()))))

    def test_curve_fallback(self):
        a = {"a": ("M2 2 C15 4 8 20 4 15 Z", "evenodd", "#111")}
        b = {"a": ("M2 2 C15 4 9 20 4 15 Z", "evenodd", "#111")}
        self.check_pair(a, b, native=False)

    def test_nonzero_fallback(self):
        a = {"a": ("M2 2 H15 V15 H2 Z", "nonzero", "#111")}
        b = {"a": ("M2 2 H14 V15 H2 Z", "nonzero", "#111")}
        self.check_pair(a, b, native=False)

    def test_non_native_origin_fallback(self):
        a = {"a": ("M5 5 H15 V15 H5 Z", "evenodd", "#111")}
        b = {"a": ("M5 5 H14 V15 H5 Z", "evenodd", "#111")}
        self.check_pair(a, b, native=False, box=(2, 3, 48, 36))


if __name__ == "__main__":
    unittest.main()
