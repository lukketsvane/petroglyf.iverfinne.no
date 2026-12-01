import unittest

import numpy as np

import auto_trace as trace


def component(i, bbox, pixels, guess="figure"):
    return {"id": i, "bbox": bbox, "pixels": pixels, "guess": guess}


class AnnotationTests(unittest.TestCase):
    def test_text_rows_do_not_absorb_neighbouring_carvings(self):
        glyphs = [component(i, [100 + 14*i, 100, 110 + 14*i, 116], 65) for i in range(1, 5)]
        boat = component(5, [115, 125, 220, 154], 900)
        human = component(6, [166, 70, 190, 125], 500)
        dots = [component(i, [100+14*i, 180, 108+14*i, 188], 50, "dot") for i in range(7, 11)]
        self.assertEqual(trace.text_like(glyphs+[boat,human]+dots, 1000, 800), {1,2,3,4})

    def test_page_frame_and_scale_not_boat(self):
        labels = np.zeros((800,1000), dtype=np.int32)
        labels[10:790,10:13] = 1
        labels[10:13,10:990] = 1
        labels[785:790,10:990] = 1
        labels[10:790,985:990] = 1
        labels[760:765,100:400] = 2
        labels[760:772,100:105] = 2
        labels[400:410,300:600] = 3
        labels[370:410,300:308] = 3
        labels[370:410,592:600] = 3
        cs = [component(i,b,int((labels==i).sum())) for i,b in enumerate(([10,10,990,790],[100,760,400,772],[300,370,600,410]),1)]
        self.assertEqual(trace.structural_annotations(cs,labels,1000,800), {1,2})

    def test_small_isolated_glyph_is_not_eligible(self):
        labels = np.zeros((1600,2000), dtype=np.int32)
        labels[100:130,100:118]=1
        labels[200:260,200:260]=2
        cs=[component(1,[100,100,118,130],270),component(2,[200,200,260,260],3600)]
        self.assertEqual(trace.eligible_by_rule(cs,labels,set()), [2])


if __name__ == "__main__":
    unittest.main()
