import unittest

from research.figma_review import validate_candidate, svg_bytes


class FigmaReviewTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {
            "view_box": [0, 0, 545, 678],
            "elements": [{"id": "hr_original", "excluded": False},
                         {"id": "hr_scale", "excluded": True}],
        }

    def candidate(self, paths, box="0 0 545 678"):
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="545" height="678" '
                f'viewBox="{box}" fill="none"><g id="CANDIDATE | source">{paths}</g></svg>').encode()

    def test_accept_figma_paths_and_record_changes(self):
        svg = self.candidate('<path id="new-01" d="M2 2H5V5Z" fill="#18181B"/>')
        self.assertEqual(validate_candidate(svg, self.manifest),
                         {"paths": ["new-01"], "added": ["new-01"], "omitted": ["hr_original"]})

    def test_reject_excluded_annotation(self):
        with self.assertRaisesRegex(ValueError, "Excluded"):
            validate_candidate(self.candidate('<path id="hr_scale" d="M0 0L1 2Z"/>'), self.manifest)

    def test_reject_changed_frame(self):
        with self.assertRaisesRegex(ValueError, "viewBox"):
            validate_candidate(self.candidate('<path id="hr_original" d="M0 0L1 2Z"/>', "0 0 100 100"), self.manifest)

    def test_reject_raster_script_and_external_reference(self):
        for bad in ('<image href="https://example.org/a.png"/>', '<script>test</script>',
                    '<path id="hr_original" d="M0 0L1 2Z" fill="url(https://example.org/x)"/>'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_candidate(self.candidate(bad), self.manifest)

    def test_reject_duplicate_and_unrecognised_ids(self):
        for names in (("new-01", "new-01"), ("unknown", "hr_original")):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, "unique"):
                validate_candidate(self.candidate("".join(f'<path id="{n}" d="M0 0L1 2Z"/>' for n in names)), self.manifest)

    def test_native_archive_export_preserves_matrix(self):
        e = {"id": "hr_original", "path": "M 1 2 L 3 4 Z", "fill_rule": "evenodd",
             "matrix": [1, 0, 0, 1, 100, 200]}
        svg = svg_bytes(self.manifest["view_box"], [e])
        self.assertIn(b'transform="matrix(1 0 0 1 100 200)"', svg)
        self.assertEqual(validate_candidate(svg, self.manifest)["paths"], ["hr_original"])


if __name__ == "__main__":
    unittest.main()
