"""Earnings and ROI figures per program, shared by the outcomes and majors
rankings. Everything is derived from data/degrees."""
import bisect
import functools
import math
import os
import re
from collections import defaultdict

from .common import PRIMARY, num, read_tsv

MACROS = ["agriculture", "art", "business_finance", "cs_and_math", "education", "engineering",
          "health", "humanities", "life_natural_sci", "physical_math", "pro", "social_sciences"]


@functools.cache
def programs():
    """One program per (college, school, CIP code), merging the rows of the
    degrees files that share that key. Each has `unitid`, `school`, `cip`, `major`
    and `category` (from the first row), `degrees` (2025 degrees, summed),
    `earnings` (the 5-year earnings of its rows averaged by degrees and
    truncated to a whole dollar; the cost-of-living adjusted column, else the
    unadjusted one) and `roi` (out-of-state 10-year ROI net of opportunity
    cost, averaged by degrees; when no row with ROI has degrees, the last
    such row's ROI)."""
    awarded = read_tsv("degrees/degrees_awarded.tsv")
    earned = read_tsv("degrees/degrees_earnings.tsv")
    applied = read_tsv("degrees/degrees_admissions.tsv")
    merged = {}
    for a, e, s in zip(awarded, earned, applied):
        unitid = int(a["unitid"])
        p = merged.setdefault((unitid, s["school_name"], a["cip_code"]), {
            "unitid": unitid, "school": s["school_name"], "cip": a["cip_code"], "major": a["major_name"], "category": a["major_category"],
            "degrees": 0, "earn_sum": 0, "earn_deg": 0, "roi_sum": 0.0, "roi_deg": 0, "roi": None})
        degrees = int(a["ipeds_2025_degrees_awarded"] or 0)
        p["degrees"] += degrees
        earnings = e["inferred_earnings_5yr_msa"] or e["inferred_earnings_5yr"]
        if earnings:
            p["earn_sum"] += int(earnings) * degrees
            p["earn_deg"] += degrees
        roi = num(e["roi_10_year_minus_opp_cost_out_of_state"])
        if roi is not None:
            p["roi_sum"] += roi * degrees
            p["roi_deg"] += degrees
            if not degrees:
                p["roi"] = roi
    for p in merged.values():
        p["earnings"] = p["earn_sum"] // p["earn_deg"] if p["earn_deg"] else None
        if p["roi_deg"]:
            p["roi"] = p["roi_sum"] / p["roi_deg"]
    return list(merged.values())


@functools.cache
def roi_percentiles():
    """{id(program): ROI percentile}: 1 + 99 * (programs with a lower ROI) /
    (programs with an ROI - 1), so the lowest ROI is 1 and the highest 100."""
    with_roi = [p for p in programs() if p["roi"] is not None]
    pool = sorted(p["roi"] for p in with_roi)
    return {id(p): 1 + 99 * bisect.bisect_left(pool, p["roi"]) / (len(pool) - 1) for p in with_roi}


@functools.cache
def category_macro():
    """{major category: macro category key} from majors.yaml."""
    with open(os.path.join(PRIMARY, "degrees/majors.yaml")) as f:
        text = f.read()
    pairs = re.findall(r"^- category: (.+)\n  macro_category: (.+)$", text, re.M)
    return {category.strip(): macro.strip() if macro.strip() in MACROS else "other"
            for category, macro in pairs}


def _paid():
    """Programs that have earnings and at least one degree."""
    return [p for p in programs() if p["earnings"] is not None and p["degrees"] > 0]


@functools.cache
def category_stats():
    """{major category: (mean, standard deviation)} of program earnings
    across all colleges, weighted by degrees."""
    sums = defaultdict(lambda: [0.0, 0.0, 0])
    for p in _paid():
        if p["category"]:
            s = sums[p["category"]]
            s[0] += p["earnings"] * p["degrees"]
            s[1] += p["earnings"] ** 2 * p["degrees"]
            s[2] += p["degrees"]
    return {c: (x / n, math.sqrt(max(xx / n - (x / n) ** 2, 0))) for c, (x, xx, n) in sums.items()}


def group_earnings(key_of):
    """{(unitid, key): (earnings, degrees)}: each college's degree-weighted
    average program earnings, rounded to a dollar, within each group of
    programs. `key_of(program)` names the group, or is None to leave the
    program out."""
    sums = defaultdict(lambda: [0.0, 0])
    for p in _paid():
        key = key_of(p)
        if key is not None:
            s = sums[p["unitid"], key]
            s[0] += float(p["earnings"]) * p["degrees"]
            s[1] += p["degrees"]
    return {k: (round(x / n), n) for k, (x, n) in sums.items()}


def percentile_in(group, key):
    """A function giving the earnings percentile (0-100) of a dollar value
    among the colleges of `group` (a `group_earnings` result) under `key`,
    weighted by degrees: the weight below the value plus half the weight tied
    with it. The function returns None when no college has that key."""
    pairs = sorted(v for (_, k), v in group.items() if k == key)
    values = [v for v, _ in pairs]
    cumulative = [0]
    for _, weight in pairs:
        cumulative.append(cumulative[-1] + weight)

    def percentile(value):
        if not pairs:
            return None
        lo, hi = bisect.bisect_left(values, value), bisect.bisect_right(values, value)
        return 50 * (cumulative[lo] + cumulative[hi]) / cumulative[-1]
    return percentile


@functools.cache
def college_zscores():
    """{(unitid, macro): (z, degrees)}, with macro "__all__" for the whole
    college. Within each major category the college's degree-weighted earnings
    are z-scored against `category_stats`; z is the degree-weighted average of
    those z-scores over the categories of the macro. Categories whose
    national standard deviation is zero are left out."""
    stats = category_stats()
    by_category = defaultdict(lambda: [0.0, 0])
    for p in _paid():
        if p["category"] and stats[p["category"]][1] > 0:
            s = by_category[p["unitid"], p["category"]]
            s[0] += float(p["earnings"]) * p["degrees"]
            s[1] += p["degrees"]
    sums = defaultdict(lambda: [0.0, 0])
    for (unitid, category), (x, n) in by_category.items():
        mean, std = stats[category]
        for macro in ("__all__", category_macro().get(category)):
            if macro:
                sums[unitid, macro][0] += (x / n - mean) / std * n
                sums[unitid, macro][1] += n
    return {k: (zn / n, n) for k, (zn, n) in sums.items()}
