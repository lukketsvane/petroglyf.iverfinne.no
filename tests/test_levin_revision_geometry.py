import unittest
from shapely.affinity import rotate, scale
from shapely.geometry import box

from research.levin_revision_geometry import measure, screen_contact, surface


class RevisionGeometryTest(unittest.TestCase):
    def test_area_and_end_are_invariant_to_rotation(self):
        old, tip = box(0,0,1,.1), box(1,0,1.1,.1)
        new = old.union(tip)
        for angle in (0, 57, 180):
            pair = measure(rotate(old,angle,origin=(0,0)), rotate(new,angle,origin=(0,0)))
            self.assertAlmostEqual(pair["fraction_retained"], 1)
            self.assertAlmostEqual(pair["gained_m2"], .01)
            mid = next(s for s in pair["settings"] if s["mm"]==2 and s["cutoff"]==.2)
            self.assertAlmostEqual(mid["end_share"], 1)
            self.assertAlmostEqual(mid["boundary_share"], 1/2.2)

    def test_uniform_scaling_is_its_own_control(self):
        old = box(0,0,1,.1)
        pair = measure(old,scale(old,xfact=1.12,yfact=1.12,origin="centroid"))
        raw = next(s for s in pair["settings"] if s["mm"]==0 and s["cutoff"]==.2)
        self.assertAlmostEqual(raw["end_share"], pair["controls"]["scaled"]["end_share"])

    def test_ring_hole_and_basal_band(self):
        outer = list(box(0,0,3,3).exterior.coords)
        hole = list(box(1,1,2,2).exterior.coords)[::-1]
        polygon, repaired = surface([outer,hole])
        self.assertEqual((polygon.area,repaired), (8,0))
        body = box(0,0,1,10)
        deck = box(-3,8.5,4,9)
        # Viewer to north means that larger Y is nearer the base of the image.
        result = screen_contact(body,deck,0)
        self.assertAlmostEqual(result["deepest"], .9)
        self.assertAlmostEqual(result["bands"][1]["central_basal_mm2"], 500000)
        self.assertEqual(screen_contact(body,deck,180)["bands"][1]["basal_mm2"], 0)
