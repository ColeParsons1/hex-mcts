"""Elo estimates and confidence intervals for tournament results."""

import math
import unittest

from hexmcts.game import (bradley_terry, elo_from_score, elo_interval, format_elo,
                          format_ratings)


class EloTests(unittest.TestCase):
    def test_elo_from_score(self):
        self.assertEqual(elo_from_score(0.5), 0)
        self.assertAlmostEqual(elo_from_score(0.75), 190.85, places=1)
        self.assertAlmostEqual(elo_from_score(0.25), -190.85, places=1)
        self.assertEqual(elo_from_score(1.0), math.inf)
        self.assertEqual(elo_from_score(0.0), -math.inf)

    def test_interval_brackets_estimate(self):
        for wins, games in ((10, 20), (15, 20), (3, 40), (39, 40)):
            elo, low, high = elo_interval(wins, games)
            self.assertLess(low, elo)
            self.assertLess(elo, high)

    def test_even_score_is_symmetric(self):
        elo, low, high = elo_interval(10, 20)
        self.assertEqual(elo, 0)
        self.assertAlmostEqual(low, -high, places=6)

    def test_interval_narrows_with_more_games(self):
        _, lo20, hi20 = elo_interval(15, 20)
        _, lo200, hi200 = elo_interval(150, 200)
        self.assertLess(hi200 - lo200, hi20 - lo20)

    def test_clean_sweep_has_finite_lower_bound(self):
        elo, low, high = elo_interval(20, 20)
        self.assertEqual(elo, math.inf)
        self.assertEqual(high, math.inf)
        self.assertTrue(0 < low < math.inf)

    def test_even_pair_prints_plus_zero(self):
        self.assertIn("Elo    +0  (95% CI -204 .. +204)",
                      format_elo(["a", "b"], {("a", "b"): 5, ("b", "a"): 5}))

    def test_rejects_no_games(self):
        with self.assertRaises(ValueError):
            elo_interval(0, 0)

    def test_format_elo(self):
        text = format_elo(["a", "bb"], {("a", "bb"): 15, ("bb", "a"): 5})
        self.assertEqual(text, "a  vs bb  15-5   Elo  +191  (95% CI +22 .. +360)")


class BradleyTerryTests(unittest.TestCase):
    def test_even_results_give_equal_ratings(self):
        r = bradley_terry(["a", "b"], {("a", "b"): 5, ("b", "a"): 5})
        self.assertAlmostEqual(r["a"], 0, places=6)
        self.assertAlmostEqual(r["b"], 0, places=6)

    def test_two_players_match_smoothed_score(self):
        # With a 0.5-win prior each way, 15-5 behaves like 15.5 of 21.
        r = bradley_terry(["a", "b"], {("a", "b"): 15, ("b", "a"): 5})
        self.assertAlmostEqual(r["a"] - r["b"], elo_from_score(15.5 / 21), places=3)
        self.assertAlmostEqual(r["a"] + r["b"], 0, places=6)

    def test_sweeps_stay_finite_and_ordered(self):
        names = ["weak", "mid", "strong"]
        results = {("mid", "weak"): 10, ("weak", "mid"): 0,
                   ("strong", "weak"): 10, ("weak", "strong"): 0,
                   ("strong", "mid"): 7, ("mid", "strong"): 3}
        r = bradley_terry(names, results)
        self.assertTrue(all(math.isfinite(v) for v in r.values()))
        self.assertGreater(r["strong"], r["mid"])
        self.assertGreater(r["mid"], r["weak"])
        lines = format_ratings(names, results).splitlines()
        self.assertTrue(lines[0].startswith(" 1. strong"))
        self.assertTrue(lines[2].startswith(" 3. weak"))


if __name__ == "__main__":
    unittest.main()
