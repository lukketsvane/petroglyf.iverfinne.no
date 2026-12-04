import unittest
from research.media_bias import paired_sites, paired_inference


class MediaBiasTests(unittest.TestCase):
    def test_source_balancing_and_conflicts(self):
        rows = [('1', 'a', 'x', 'bw_tracing', 'vessel'),
                ('2', 'a', 'x', 'bw_tracing', 'vessel'),
                ('3', 'a', 'y', 'bw_tracing', 'human'),
                ('4', 'a', 'z', 'rubbing_frottage', 'human'),
                ('5', 'a', 'z', 'rubbing_frottage', 'human'),
                ('6', 'a', 'z', 'rubbing_frottage', 'human'),
                ('7', 'b', 'x', 'bw_tracing', 'vessel')]
        pairs, conflicts = paired_sites(rows, 1)
        self.assertEqual(conflicts, 1)
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0][3][0]['vessel'], 0)
        pairs, _ = paired_sites(rows[:-1], 3)
        self.assertEqual(pairs[0][3][0]['vessel'], .5)
        pairs, _ = paired_sites(rows[:-1], 3, False)
        self.assertAlmostEqual(pairs[0][3][0]['vessel'], 2/3)

    def test_null(self):
        r = paired_inference([0, 0, 0], 99)
        self.assertEqual(r['paired_sign_flip_p_two_sided'], 1)
        self.assertEqual(r['bootstrap_95_interval_pp'], [0, 0])
        self.assertEqual(r['tied_sites'], 3)

