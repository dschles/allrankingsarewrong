import math
import unittest
from statistics import NormalDist

from sat_adjustment import (
    adjusted_normal_params, sat_pctl_from_params,
    scores_below_thresholds, submission_adjusted_quartiles,
)


class SubmissionAdjustmentTests(unittest.TestCase):
    def test_calibrated_example_and_percent_units(self):
        # Penn, fall 2025: 1500-1560 at 70% submission; 1440-1550 once required.
        q25, q75 = submission_adjusted_quartiles(1500, 1560, 70)
        self.assertAlmostEqual(q25, 1434.4, places=1)
        self.assertAlmostEqual(q75, 1537.7, places=1)
        self.assertEqual(submission_adjusted_quartiles(1500, 1560, 100), (1500, 1560))
        self.assertLess(submission_adjusted_quartiles(1500, 1560, 1)[0], 1300)
        for q in (0, 1):
            scores = [submission_adjusted_quartiles(1500, 1560, p)[q] for p in (0, 1, 20, 40, 100)]
            self.assertEqual(scores, sorted(scores))

    def test_fit_uses_adjusted_quartiles(self):
        params = adjusted_normal_params(1400, 1540, 40)
        normal = NormalDist(**params)
        q25, q75 = submission_adjusted_quartiles(1400, 1540, 40)
        self.assertAlmostEqual(normal.inv_cdf(0.25), q25)
        self.assertAlmostEqual(normal.inv_cdf(0.75), q75)
        self.assertEqual(sat_pctl_from_params(**params, p=50), 1390)
        self.assertEqual(sat_pctl_from_params(1545, 20, 50), 1550)

    def test_band_shares_form_a_distribution(self):
        for rate in (1, 40, 100):
            below = scores_below_thresholds(1400, 1540, rate)
            cumulative = list(below.values())
            self.assertEqual(cumulative, sorted(cumulative))
            shares = [cumulative[0]] + [b-a for a, b in zip(cumulative, cumulative[1:])] + [100-cumulative[-1]]
            self.assertTrue(all(0 <= v <= 100 for v in shares))
            self.assertAlmostEqual(sum(shares), 100)

    def test_invalid_rates_and_missing_distribution(self):
        for rate in (-1, 101, math.nan, math.inf):
            with self.assertRaises(ValueError):
                submission_adjusted_quartiles(1500, 1560, rate)
        for p25, p75, rate in ((1540, 1400, 50), (1400, 1400, 50), (1400, 1540, 0)):
            with self.assertRaises(ValueError):
                adjusted_normal_params(p25, p75, rate)


if __name__ == '__main__':
    unittest.main()
