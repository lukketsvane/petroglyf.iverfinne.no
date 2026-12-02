import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
import unittest


RESULTS = Path(__file__).resolve().parents[1] / "research/results"


class RegionalTransferTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.transfer = json.loads((RESULTS/"levin-transfer.json").read_text(encoding="utf-8"))
        cls.folds = json.loads((RESULTS/"levin-gap.json").read_text(encoding="utf-8"))["folds"]

    def test_external_panels_and_boats_are_held_out(self):
        rows = self.transfer["eligible"]
        ids = {r["id"] for r in rows}
        training = {r["id"] for fold in self.folds.values() for r in fold["ships"]}
        calibration = self.transfer["calibration"]["records"]
        self.assertEqual(len(ids), len(rows))
        self.assertTrue(ids.isdisjoint(training | {r["id"] for r in calibration}))
        self.assertTrue({r["panel"] for r in rows}.isdisjoint(set(self.folds) | {r["panel"] for r in calibration}))
        self.assertGreater(min(r["distance_km"] for r in rows), 1)
        self.assertEqual(sum(self.transfer["flow"].values()), self.transfer["region_total"])

    def test_checkpoints_match_lf_canonical_json(self):
        source = json.loads((RESULTS/"levin-gap.json").read_text(encoding="utf-8"))
        for record, paths in [(source,[RESULTS.parent/source["plan"]]),
                              (self.transfer,[RESULTS/"levin-gap.json",RESULTS.parent/self.transfer["plan"]])]:
            self.assertIn("LF", record["sha256_method"])
            for path in paths:
                content = path.read_text(encoding="utf-8").encode("utf-8")
                self.assertEqual(hashlib.sha256(content).hexdigest(), record["sha256"][path.name])

    def test_direction_gate_is_replayed_from_individual_angles(self):
        cal = self.transfer["calibration"]
        panels = defaultdict(list)
        for row in cal["records"]:
            panels[row["panel"]].append(row["angle_error_deg"] <= 45)
        agreement = mean(mean(v) for v in panels.values())
        passed = len(cal["records"]) >= 40 and len(panels) >= 5 and agreement >= .75
        self.assertEqual(sum(map(sum, panels.values())), cal["correct"])
        self.assertAlmostEqual(agreement, cal["by_panel_accuracy"])
        self.assertEqual(cal["passed"], passed)
        self.assertFalse(passed)

    def test_panel_weight_and_buffer_are_replayed_from_boats(self):
        for name, boundary in [("primary", 1), ("five_km", 5), ("boat_weighted", 1)]:
            result = self.transfer[name]
            panels = defaultdict(list)
            for row in self.transfer["eligible"]:
                if row["distance_km"] > boundary:
                    panels[row["panel"]].append(row["rms"])
            self.assertEqual((len(panels), sum(map(len, panels.values()))), (result["panels"], result["ships"]))
            for model in ["chord", "smooth", "template"]:
                by_site = {p:mean(r[model] for r in rows) for p, rows in panels.items()}
                for p, value in by_site.items():
                    self.assertAlmostEqual(value, result["panel_errors"][p][model])
                weighted = mean(r[model] for rows in panels.values() for r in rows)
                expected = weighted if name == "boat_weighted" else mean(by_site.values())
                self.assertAlmostEqual(expected, result["rms"][model])

    def test_post_hoc_rule_changes_only_the_template(self):
        diagnostic = self.transfer["same_geometry_diagnostic"]
        alternative = diagnostic["ship_template_rms"]
        rows = self.transfer["eligible"]
        self.assertEqual(set(alternative), {r["id"] for r in rows})
        for name in ["primary", "five_km", "boat_weighted"]:
            locked, after = self.transfer[name], diagnostic[name]
            self.assertEqual(set(locked["panel_errors"]), set(after["panel_errors"]))
            groups = defaultdict(list)
            for r in rows:
                if r["distance_km"] > (5 if name == "five_km" else 1):
                    groups[r["panel"]].append(alternative[r["id"]])
            for p, values in groups.items():
                self.assertAlmostEqual(mean(values), after["panel_errors"][p]["template"])
                for rival in ["chord", "smooth"]:
                    self.assertEqual(after["panel_errors"][p][rival], locked["panel_errors"][p][rival])
