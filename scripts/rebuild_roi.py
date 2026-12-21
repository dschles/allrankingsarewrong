#!/usr/bin/env python3
"""Recompute the two ROI columns in data/degrees/degrees_earnings.tsv from the earnings
column the site serves.

    roi = ROI_YEARS x earnings
          - 4 x tuition (in-state or out-of-state)
          - FORGONE_WAGES / (state RPP / 100)

That is the formula the previous values were built with -- recovered from the
data itself, since the generator never lived in this repo: d(roi)/d(earnings) is
exactly 10.3 at every college, `roi + 4 x tuition` is constant within a state,
and that constant times the state's RPP is exactly 180,000 everywhere. It
reproduces all 60,618 of the old values to the cent.

`earnings` is now inferred_earnings_5yr_msa -- migration-weighted and
cost-of-living adjusted -- which also makes the two sides of the subtraction
consistent for the first time: the forgone-wage term was always deflated by the
state price level, while the earnings term used to be nominal.

Blank where the college has no tuition figure (125 rows), matching the old
column. Written with one decimal place.

Usage:  python3 scripts/rebuild_roi.py
"""
import csv

from colleges_tsv import read_college_dicts

EARNINGS_TSV = "data/degrees/degrees_earnings.tsv"
RPP_TSV = "data/other/rpp.tsv"

EARN_COL = "inferred_earnings_5yr_msa"
ROI_COLS = {
    "roi_10_year_minus_opp_cost_in_state": "tuition_in_state",
    "roi_10_year_minus_opp_cost_out_of_state": "tuition_out_of_state",
}

# Years of post-graduation earnings counted, 10 plus the implied growth over
# the window. Exactly the multiplier the previous column used.
ROI_YEARS = 10.3
# Four years of a non-graduate's wages, given up while enrolled ($45k x 4),
# deflated to the price level of the college's state.
FORGONE_WAGES = 180_000
# Years of tuition paid.
TUITION_YEARS = 4


def num(s):
    s = (s or "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def main():
    colleges = {c["unitid"]: c for c in read_college_dicts()}
    rpp = {r["state_code"]: float(r["rpp"])
           for r in csv.DictReader(open(RPP_TSV, newline=""), delimiter="\t")}

    with open(EARNINGS_TSV, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        header = next(r)
        rows = list(r)
    idx = {c: i for i, c in enumerate(header)}

    filled = blank = 0
    for row in rows:
        earn = num(row[idx[EARN_COL]])
        college = colleges.get(row[idx["unitid"]])
        parity = rpp.get(college["state"].strip()) if college else None
        for col, tuition_col in ROI_COLS.items():
            tuition = num(college[tuition_col]) if college else None
            if earn is None or tuition is None or not parity:
                row[idx[col]] = ""
            else:
                roi = (ROI_YEARS * earn
                       - TUITION_YEARS * tuition
                       - FORGONE_WAGES / (parity / 100))
                row[idx[col]] = f"{roi:.1f}"
        if row[idx["roi_10_year_minus_opp_cost_in_state"]]:
            filled += 1
        else:
            blank += 1

    with open(EARNINGS_TSV, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    print(f"Wrote {EARNINGS_TSV}: {filled} ROI values from {EARN_COL}, {blank} blank")


if __name__ == "__main__":
    main()
