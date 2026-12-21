#!/usr/bin/env python3
"""Build data/colleges/colleges_net_price.tsv: the College Scorecard
average net price paid by families earning over $110,000.

  net_price_110k_plus  NPT45_PUB (publics) or NPT45_PRIV (privates): average net price,
                       family income $110,001 and up
  students_110k_plus   NUM45_PUB or NUM45_PRIV: the students that average covers

Net price is the full cost of attendance (tuition, fees, books, supplies, food,
housing, personal expenses) less all grant and scholarship aid. The cohort is
full-time, first-time undergraduates who received federal Title IV aid, loans
included, so families who never file the FAFSA are not in it. Publics report
in-state students only.

Reads data_sources/college_scorecard/Most-Recent-Cohorts-Institution.csv.
"""
import csv

COLLEGES_DIR = "data/colleges"
SCORECARD = "data_sources/college_scorecard/Most-Recent-Cohorts-Institution.csv"
OUT = f"{COLLEGES_DIR}/colleges_net_price.tsv"
HEADER = ["unitid", "university_name", "net_price_110k_plus", "students_110k_plus"]


def integer(row, column):
    """`column`_PUB if the college reports it, else `column`_PRIV, else ''."""
    for sector in ("PUB", "PRIV"):
        value = row[f"{column}_{sector}"]
        if value not in ("", "NA", "NULL", "PS", "PrivacySuppressed"):
            return str(int(float(value)))
    return ""


def main():
    with open(SCORECARD, newline="", encoding="utf-8-sig") as f:
        scorecard = {r["UNITID"]: r for r in csv.DictReader(f)}
    with open(f"{COLLEGES_DIR}/colleges_tuitions.tsv", newline="") as f:
        colleges = sorted(((r["unitid"], r["university_name"]) for r in csv.DictReader(f, delimiter="\t")),
                          key=lambda c: int(c[0]))
    filled = 0
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(HEADER)
        for unitid, name in colleges:
            row = scorecard.get(unitid)
            price = integer(row, "NPT45") if row else ""
            count = integer(row, "NUM45") if row else ""
            filled += bool(price)
            w.writerow([unitid, name, price, count])
    print(f"wrote {OUT}: {len(colleges)} colleges, {filled} with a net price")


if __name__ == "__main__":
    main()
