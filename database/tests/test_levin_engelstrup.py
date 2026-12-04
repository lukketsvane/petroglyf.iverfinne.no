import unittest

from research.levin_engelstrup import compare_midsections


class ChordControlTest(unittest.TestCase):
    def test_straight_registered_hull_ties_its_chord(self):
        line = [[0, 0], [10, 5], [40, 20]]
        self.assertAlmostEqual(compare_midsections(line, line)["gain_pp"], 0)

    def test_curved_trace_beats_chord_only_if_reference_supports_it(self):
        curved = [[0, 0], [10, 5], [20, 9], [30, 5], [40, 0]]
        result = compare_midsections(curved, curved)
        self.assertEqual(result["trace_rms_pct"], 0)
        self.assertGreater(result["gain_pp"], 0)
        flat = [[0, 5], [40, 5]]
        result = compare_midsections(flat, curved)
        self.assertLess(result["gain_pp"], 0)
        self.assertEqual(result["chord_rms_pct"], 0)
        # Changing target heights must not change the predictor's endpoints.
        shifted = [[0, 15], [40, 15]]
        self.assertEqual(compare_midsections(shifted, curved)["chord_endpoints"],
                         result["chord_endpoints"])

    def test_incomplete_registration_cannot_be_extrapolated(self):
        with self.assertRaises(ValueError):
            compare_midsections([[0, 0], [40, 0]], [[11, 0], [30, 0]])
