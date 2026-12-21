"""Majors rankings: the 50 highest- or lowest-paying and highest- or
lowest-ROI college-major pairs, overall and per macro category."""
import functools
from collections import Counter, defaultdict

from .common import read_tsv, write_ranking
from .earnings import MACROS, category_macro, category_stats, group_earnings, percentile_in, programs, roi_percentiles


@functools.cache
def major_categories():
    """({(unitid, major name): category}, {major name: its most common
    category}) from degrees_awarded.tsv, skipping rows with no category.
    When a college lists a major twice the last row wins; a tie for most
    common goes to the category first in alphabetical order."""
    by_college, counts = {}, defaultdict(Counter)
    for r in read_tsv("degrees/degrees_awarded.tsv"):
        if r["major_category"]:
            by_college[int(r["unitid"]), r["major_name"]] = r["major_category"]
            counts[r["major_name"]][r["major_category"]] += 1
    majority = {name: min(cats, key=lambda c: (-cats[c], c)) for name, cats in counts.items()}
    return by_college, majority


@functools.cache
def category_pools():
    """Each college's degree-weighted earnings per major category."""
    return group_earnings(lambda p: p["category"])


def pairs(macro):
    """Programs with at least 10 degrees, within `macro` when it is given."""
    return [p for p in programs() if p["degrees"] >= 10
            and (macro is None or category_macro().get(p["category"]) == macro)]


def paying(out_dir, key, macro=None, lowest=False):
    """The 50 programs with the highest (or lowest) 5-year earnings among
    those with at least 10 degrees; programs with equal earnings keep the
    order of the degrees files. The percentile ranks the program's
    earnings among colleges' earnings in the same major category, weighted by
    degrees; the z-score is against that category's national mean and
    standard deviation."""
    by_college, majority = major_categories()
    picked = [p for p in pairs(macro) if p["earnings"] is not None]
    picked.sort(key=lambda p: p["earnings"], reverse=not lowest)
    rows = []
    for p in picked[:50]:
        category = by_college.get((p["unitid"], p["major"])) or majority.get(p["major"])
        percentile = percentile_in(category_pools(), category)(p["earnings"])
        mean, std = category_stats().get(category, (0, 0))
        rows.append({"unitid": p["unitid"], "major": p["major"], "earnings": p["earnings"],
                     "earnpctl": None if percentile is None else round(percentile),
                     "earnz": round((p["earnings"] - mean) / std, 2) if std > 0 else None})
    write_ranking(out_dir, key, ["major", "earnings", "earnpctl", "earnz"], rows)


def roi(out_dir, key, macro=None, lowest=False):
    """The 50 programs with the highest (or lowest) out-of-state ROI
    percentile among those with at least 10 degrees, ties broken by most
    degrees, then by the order of the degrees files."""
    pctl = roi_percentiles()
    picked = [p for p in pairs(macro) if id(p) in pctl]
    picked.sort(key=lambda p: (pctl[id(p)] if lowest else -pctl[id(p)], -p["degrees"]))
    rows = [{"unitid": p["unitid"], "major": p["major"], "roi": round(pctl[id(p)])} for p in picked[:50]]
    write_ranking(out_dir, key, ["major", "roi"], rows)


def build(out_dir):
    paying(out_dir, "majors/earnings/top-paying-majors")
    paying(out_dir, "majors/earnings/lowest-paying-majors", lowest=True)
    roi(out_dir, "majors/roi/top-roi-majors")
    roi(out_dir, "majors/roi/lowest-roi-majors", lowest=True)
    for macro in MACROS:
        paying(out_dir, f"majors/earnings/{macro}", macro)
        roi(out_dir, f"majors/roi/{macro}", macro)
