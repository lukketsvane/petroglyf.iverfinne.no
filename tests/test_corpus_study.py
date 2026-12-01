import unittest
from research.corpus_study import matched, qa_stats

class CorpusStudyTest(unittest.TestCase):
    def test_equal_panel_weight_and_frame_matching(self):
        rows = [('SE','shfa','p','s','human',1,2,0.3,0.2),
                ('SE','shfa','p','s','vessel',2,1,0.5,0.4),
                ('SE','shfa','q','t','human',2,1,0.5,0.4),
                ('SE','shfa','q','t','vessel',1,2,0.3,0.2),
                ('SE','shfa','q','unmatched','vessel',200,1,0.9,0.9)]
        result = matched(rows)['overall']
        self.assertEqual(result['panel_archive_units'],2)
        self.assertEqual(result['matched_source_frames'],2)
        self.assertEqual(result['median_vessel_to_human_aspect_ratio'],1)
        self.assertEqual(result['vessel_aspect_ratio_higher_units'],1)
        self.assertEqual(matched(rows,2)['overall']['panel_archive_units'],0)

    def test_source_weighting(self):
        rows = [('a','bw','pass',1,False),('a','bw','pass',1,False),
                ('b','bw','major',0,False)]
        result = qa_stats(rows)['overall']
        self.assertEqual(result['mean_iou'],0.66667)
        self.assertEqual(result['equal_source_weight_mean_iou'],0.5)
