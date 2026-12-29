"""Numerical comparison with the three original scripts at c5cf8d0.

The original scripts used a fixed synthetic dependency parse in place of
spaCy. The values below come from their document-level output lists.
"""

import unittest
from dataclasses import astuple

from study.metrics import Pair, summarize
from study.reference import Criteria, Reference


class LegacyComparison(unittest.TestCase):
    def test_defaults_match_original_on_nine_overlapping_windows(self):
        words = []
        for i in range(63):
            verb = "examine" if i % 5 else "review"
            adj = "new" if i % 4 else "good"
            words.extend([
                None, None, Pair("advmod_adj", "very", adj), Pair("amod", adj, "model"),
                Pair("dobj", verb, "model"), Pair("advmod_v", "carefully", verb),
            ])
            if i % 6 == 0:
                words.append(Pair("amod", "daily", "model"))
        self.assertEqual(len(words), 389)
        criteria = Criteria()
        lemmas = "examine review the very new good model carefully daily".split()
        ref = Reference()
        ref.lemmas.update(dict.fromkeys(lemmas, 50_000))
        ref.total = sum(ref.lemmas.values()) + 99_500_000
        ref.pairs.update({
            ("amod", "new", "model"): 10_000, ("amod", "good", "model"): 12,
            ("advmod", "carefully", "examine"): 11_000,
            ("advmod", "carefully", "review"): 17, ("advmod", "very", "good"): 9999,
            ("dobj", "examine", "model"): 12_000, ("dobj", "review", "model"): 10,
        })
        for year in criteria.years:
            ref.sizes[year] = 1_000_000
            for key in [("new", "model"), ("examine", "model"), ("carefully", "examine")]:
                ref.annual[(year, *key)] = 500
        scores = {p: ref.score(p, criteria) for p in set(words) if p}
        # Types, tokens, TTR, PMI, qualifying occurrences, density ratio.
        expected = {
            "amod": (3, 56.888888888889, .052739607640, 6.206446341947, 36.444444444444, .640638953706),
            "advmod": (4, 97.222222222222, .041143605208, 6.920851389046, 38.888888888889, .800831443689),
            "dobj": (2, 48.555555555556, .041194255480, 6.868910016334, 38.888888888889, .800831443689),
        }
        for row in summarize(words, scores):
            self.assertEqual(row.windows, 9)
            for value, original in zip(astuple(row)[2:], expected[row.relation], strict=True):
                self.assertAlmostEqual(value, original, places=10)
