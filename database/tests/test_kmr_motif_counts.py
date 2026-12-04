from unittest import TestCase

from research.kmr_motif_counts import cup_count


class KmrCountTests(TestCase):
    def test_exact_composition(self):
        description = "Hällristning, bestående av 1 skepp och 13 skålgropar."
        result = cup_count(description)
        self.assertEqual(result[0], 13)
        self.assertEqual(description[result[1]:result[2]], "13 skålgropar")

    def test_simple_dimensions(self):
        description = "Hällristning, bestående av 6 älvkvarnar, 4–6 cm diam och 0,5 cm dj."
        result = cup_count(description)
        self.assertEqual(result[0], 6)
        self.assertEqual(description[result[1]:result[2]], "6 älvkvarnar")

    def test_ambiguous_and_repeated_counts(self):
        descriptions = (
            "Hällristning, bestående av ca 2 skålgropar.",
            "Hällristning, bestående av 2–4 skålgropar.",
            "Hällristning, bestående av 2 skålgropar och 4 älvkvarnar.",
            "Hällristning, bestående av 8 skålgropar. Ytterligare 3 skålgropar finns.",
            "Hällristning, bestående av 7 skålgropar. Beskrivningen är inte kvalitetssäkrad.",
            "Hällristning, bestående av 2 skålgropar. 2) Hällristning.",
            "Hällristning, bestående av 2 skålgropar?",
            "Hällristning, bestående av 1 skålgrop.",
        )
        for description in descriptions:
            with self.subTest(description=description):
                self.assertIsNone(cup_count(description))
