"""Submission-adjusted SAT: standardize reported quartiles to 100% submission.

One log-score coefficient per quartile, calibrated on the five colleges that
went back to requiring tests (Harvard, Brown, Dartmouth, Stanford, Penn): the
fall in each quartile in the first required year against the share of the
class that withheld scores the year before. Mirrors src/sat_distribution.rs.
Submission rates are always percentages (0–100), never fractions.
"""

import math
from statistics import NormalDist

SUBMISSION_COEFFICIENT_P25 = 0.00149
SUBMISSION_COEFFICIENT_P75 = 0.00048


def submission_adjusted_quartiles(p25, p75, submitted_pct):
    if not all(math.isfinite(s) and s > 0 for s in (p25, p75)):
        raise ValueError("quartiles must be finite and positive")
    if not math.isfinite(submitted_pct) or not 0 <= submitted_pct <= 100:
        raise ValueError("submitted_pct must be a percentage from 0 to 100")
    withheld = 100 - submitted_pct
    return (p25 * math.exp(-SUBMISSION_COEFFICIENT_P25 * withheld),
            p75 * math.exp(-SUBMISSION_COEFFICIENT_P75 * withheld))


def adjusted_normal_params(p25, p75, submitted_pct):
    """Fit the existing normal approximation to the adjusted quartiles."""
    if p75 <= p25 or submitted_pct <= 0:
        raise ValueError("ordered quartiles and a positive submission rate are required")
    q25, q75 = submission_adjusted_quartiles(p25, p75, submitted_pct)
    return {"mu": (q25 + q75) / 2,
            "sigma": (q75 - q25) / (2 * NormalDist().inv_cdf(0.75))}


def sat_pctl_from_params(mu, sigma, p, score_lo=400, score_hi=1600):
    score = mu + sigma * NormalDist().inv_cdf(p / 100)
    return int(math.floor(max(score_lo, min(score_hi, score)) / 10 + 0.5) * 10)


def scores_below_thresholds(p25, p75, submitted_pct,
                            thresholds=(800, 1000, 1200, 1300, 1400, 1500),
                            sat_bounds=None, return_params=False):
    """Normal-CDF band shares using exponentially adjusted p25 and p75."""
    params = adjusted_normal_params(p25, p75, submitted_pct)
    full = NormalDist(**params)

    def cdf(t):
        if sat_bounds is None:
            return full.cdf(t)
        lo, hi = sat_bounds
        return ((full.cdf(max(lo, min(hi, t))) - full.cdf(lo))
                / (full.cdf(hi) - full.cdf(lo)))

    results = {t: round(100 * cdf(t), 2) for t in thresholds}
    return (results, params) if return_params else results
