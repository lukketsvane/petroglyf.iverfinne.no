import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np

import trace_source as trace


class TraceSourceTests(unittest.TestCase):
    def test_exact_masks_with_holes_and_disconnected_parts(self):
        rng = np.random.default_rng(42)
        masks = []
        for _ in range(30):
            mask = rng.random((19, 23)) > .65
            mask[0, 0] = mask[-1, -1] = True
            masks.append(mask)
        for mask in masks:
            d = trace.exact_path(mask, 3, 5)
            actual, bounds = trace.rasterize(d, 40, 40)
            self.assertEqual(bounds, (3, 5, 26, 24))
            np.testing.assert_array_equal(actual, mask)

    def test_fractional_axis_aligned_and_diagonal_paths(self):
        for d, expected in (
            ("M0.2 0.2H10.6V9.6H0.2Z", 110),
            ("M0 0H10V10H0Z M2 2H8V8H2Z", 64),
            ("M0 0L12 12L0 12Z", 66),
        ):
            mask, _ = trace.rasterize(d, 15, 15)
            self.assertEqual(int(mask.sum()), expected)

    def test_roundtrip_detects_missing_and_displaced_ink(self):
        labels = np.zeros((30, 50), dtype=np.int32)
        labels[2:8, 3:9] = 1
        labels[20:23, 40:45] = 2
        expected = {"frame": [50, 30], "elements": [{"path_id": "new-fixture", "components": [1, 2]}]}
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            np.save(folder / "labels.npy", labels)
            (folder / "scene.json").write_text(json.dumps(expected), encoding="utf8")
            svg = folder / "candidate.svg"
            for path, want in (
                (trace.exact_path(labels > 0, 0, 0), 0),
                ("M3 2H9V8H3Z", 15),
                ("M10 10H16V16H10Z", 87),
            ):
                svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="50" height="30" viewBox="0 0 50 30"><path id="new-fixture" d="{path}" fill="#171717" fill-rule="evenodd"/></svg>', encoding="utf8")
                with contextlib.redirect_stdout(io.StringIO()):
                    trace.roundtrip(SimpleNamespace(build=folder, svg=svg))
                result = json.loads((folder / "figma-roundtrip.json").read_text(encoding="utf8"))
                self.assertEqual(result["roundtrip_differing_pixels"], want)
                self.assertEqual(result["verified"], want == 0)


if __name__ == "__main__":
    unittest.main()
