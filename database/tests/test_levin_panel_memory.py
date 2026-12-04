import unittest

from research.levin_panel_memory import horizons, overlaps, predict


def ship(panel, phase, y, x=0):
    return dict(panel=panel, parish=panel, phase=phase, hull="outlined", y=y, xy=(x, 0))


def crossing(upper, lower, motif, target):
    return dict(Panel="Tanum 1", Over=upper, Under=lower, OverType=motif, UnderType=target, OverPhase="1")


class PanelMemoryTest(unittest.TestCase):
    def test_forecast_uses_only_older_local_outcomes(self):
        other = [ship(p, t, y) for p, y in [("B", 0), ("C", 1)] for t in [1, 2]]
        local = [ship("A", 1, 1), ship("A", 2, 1), ship("A", 2, 0)]
        score = next(s for s in predict(local + other) if s["panel"] == "A")
        self.assertEqual(score["n"], 2)
        self.assertEqual(score["reference"], .25)
        # Regional p=.5; one older local success gives p=.6 for BOTH targets.
        self.assertAlmostEqual(score["memory"], (.4**2 + .6**2) / 2)

    def test_repeated_upper_object_stays_together(self):
        rows = [crossing("a","b","Human","Ship"), crossing("a","c","Human","Ship"),
                crossing("d","e","Animal","Ship"), crossing("f","g","Human","Cupmark")]
        r = overlaps(rows)
        self.assertEqual(r["observed"], 2)
        self.assertEqual(r["expected"], 2.5)
        self.assertEqual(set(r["histogram"]), {"2", "3"})
        with self.assertRaises(ValueError):
            overlaps(rows + rows[:1])

    def test_horizon_uses_same_targets_and_excludes_distant_isolated_panel(self):
        ships = [ship(p,t,1,x) for p,x in [("A",0),("B",500),("C",10000)] for t in (1,2,3)]
        result = horizons(ships)
        self.assertEqual((result["ships"], result["panels"]), (2, 2))
        self.assertEqual(len(result["cells"]), 4)
        self.assertEqual(len({c["gain"] for c in result["cells"]}), 1)
