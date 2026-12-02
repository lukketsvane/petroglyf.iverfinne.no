import unittest
from research.chronology_bias import date_template, sensitivity, site_dates, weights


def record(i, unit, source, cls, lo, hi, site_lo=-1400, site_hi=-1000):
    return {"figure_id": str(i), "unit": unit, "sha256": source, "motif_class": cls,
            "lo": lo, "hi": hi, "dating_method": "test", "dating_citation": "test",
            "site_lo": site_lo, "site_hi": site_hi, "country": "SE"}


class ChronologyBiasTest(unittest.TestCase):
    def test_weighting_and_interval_bounds(self):
        rows = [record(i, "a", "x", "ship", -1300, -1100) for i in range(8)]
        rows += [record(8, "a", "y", "human", -1700, -500),
                 record(9, "b", "z", "human", -900, -800)]
        out = sensitivity(rows, date_template(rows[0]))["weighting"]
        self.assertEqual(out["figure"]["motif_class_pct"]["ship"], 80)
        self.assertEqual(out["site"]["motif_class_pct"]["ship"], 44.4444)
        self.assertEqual(out["site_source"]["motif_class_pct"]["ship"], 25)
        self.assertEqual(out["site_source"]["window_forced_pct_of_dated"], 25)
        self.assertEqual(out["site_source"]["window_possible_pct_of_dated"], 50)
        for mode in ("figure", "source", "site", "site_source"):
            self.assertAlmostEqual(sum(weights(rows, mode)), 1)

    def test_missing_links_dates_and_disjoint_ranges(self):
        rows = [record(0, "a", "x", "human", -1300, -1100),
                record(1, "b", "y", "human", -900, -800),
                record(2, "b", "z", "human", None, None),
                record(3, None, "w", "human", -1300, -1100)]
        result = sensitivity(rows, date_template(rows[0]))
        self.assertEqual(result["linked_figures"], 3)
        self.assertEqual(result["dated_linked_figures"], 2)
        self.assertEqual(site_dates(rows)["disjoint_figure_ids"], ["1"])
        self.assertEqual(site_dates(rows)["counts"], {"overlapping_different": 1, "disjoint": 1})


if __name__ == "__main__":
    unittest.main()