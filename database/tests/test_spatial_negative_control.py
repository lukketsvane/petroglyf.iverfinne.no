import unittest
import numpy as np
from research.spatial_negative_control import matched_locations, compare, SCALE

class SpatialNegativeControlTest(unittest.TestCase):
    def test_match_source_and_location(self):
        rows=[]
        for label, source in [('ship','a'),('ship','a'),(SCALE,'a'),('ship','b'),(SCALE,'c')]:
            rows.append(('panel',source,58.4,11.2,label,10,10,30,0.5,0.4,1,1))
        coords,a,b,counts=matched_locations(rows,'ship',(SCALE,),2,1)
        self.assertEqual(len(coords),1)
        self.assertEqual(counts.tolist(),[[2,1,1]])
        self.assertEqual(len(matched_locations(rows,'ship',(SCALE,),3,1)[0]),0)

    def test_shared_spatial_graph(self):
        coords=np.array([(58.4+i*0.006,lon) for lon in (11.2,11.55) for i in range(4)])
        motifs=np.array([[0.2]*5]*4+[[0.8]*5]*4)
        counts=np.array([[3,1,1]]*8)
        result=compare(coords,motifs,motifs,counts,99)
        self.assertEqual(result['focal_locations'],8)
        self.assertEqual(result['primary']['motifs']['reduction_percent'],100)
        self.assertEqual(result['primary']['contrast_motif_minus_control_normalized_distance'],0)
        self.assertEqual(result['primary']['contrast_joint_randomization_p_one_sided'],1)
