import unittest

from research.panel_signal import test_panel_signal, geographic_signal


class PanelSignalTest(unittest.TestCase):
    def test_distinct_sources_and_panel_signal(self):
        rows = []
        for p in range(8):
            for s in range(2):
                for k in range(3):
                    rows.append((str(p), str(p*2+s), 10, 10, 10+p*10, 0.1+p*0.1, 0.05+p*0.05, p, 1))
        result = test_panel_signal(rows, 2, 99)
        self.assertEqual(result['panels'], 8)
        self.assertEqual(result['source_frames'], 16)
        self.assertEqual(result['records'], 48)
        self.assertEqual(result['primary_excluding_aspect']['observed_mean_distance'], 0)
        self.assertEqual(result['primary_excluding_aspect']['nearest_other_source_same_panel_percent'], 100)
        self.assertEqual(test_panel_signal(rows,4,99)['panels'], 0)


    def test_geographic_separation(self):
        rows = []
        for cluster, lon in enumerate((11.2,11.55)):
            for i in range(4):
                for k in range(3):
                    rows.append((str(cluster*4+i),str(cluster*4+i),10,10,20+cluster*60,0.2+cluster*0.6,0.1+cluster*0.6,cluster,1,58.4+i*0.006,lon))
        result = geographic_signal(rows,3,99)
        self.assertEqual(result['focal_locations'],8)
        self.assertEqual(result['primary']['near_distance'],0)
        self.assertGreater(result['primary']['far_distance'],0)
