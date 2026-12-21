#!/usr/bin/env python3
"""Write data/colleges/colleges_gender_orientation.tsv from the FIRE survey.

Source: data/fire_survey_data_all.csv, the pooled respondent file of FIRE's
College Free Speech Rankings surveys (fielded by College Pulse), one row per
student, survey years 2020-2026.

Two demographic columns are combined per college, pooling every survey year
the college appears in and weighting each respondent by `School Weight` (the
within-campus post-stratification weight; it sums to the campus sample size):

  gender_bin      1 Male, 2 Female, 3 Gender non-conforming
  sexorientation  1 Heterosexual/Straight, 2 Gay/Lesbian, 3 Bisexual,
                  4 Queer/Questioning/Other

Code labels are FIRE's own, read from rankings.fire.org/api/survey/questions.
Respondents who left either question unanswered (code 99) are dropped.
pct_men and pct_women are the male and female shares of the remaining
respondents; pct_straight_men is the heterosexual share of the men and
pct_straight_women the heterosexual share of the women. At women's colleges
(selectivity_subcategory "female-only" in colleges_rankings.tsv) the handful of
male respondents are not a meaningful population, so pct_men and
pct_straight_men are left blank.

FIRE's `School Name` spelling differs from university_name for about a fifth of
the campuses, and a few names are ambiguous (e.g. "University of Maryland").
Those are resolved through FIRE_UNITIDS, whose values are the `school_id` FIRE
publishes for each campus at rankings.fire.org/api/rankings (they are IPEDS
unitids). Every other name matches university_name exactly.

Usage:  python3 scripts/build_fire_gender_orientation.py
"""
import csv
from collections import defaultdict

FIRE_CSV = "data/fire_survey_data_all.csv"
COLLEGES_TSV = "data/colleges/colleges_applications.tsv"
RANKINGS_TSV = "data/colleges/colleges_rankings.tsv"
OUT_TSV = "data/colleges/colleges_gender_orientation.tsv"

WEIGHT = "School Weight"

NOT_ANSWERED = "99"
MALE, FEMALE = "1", "2"
STRAIGHT = "1"
FEMALE_ONLY = "female-only"

# FIRE School Name -> unitid, for names that are not a university_name.
FIRE_UNITIDS = {
    "Brigham Young University-Provo": "230038",
    "California Polytechnic State University": "110422",
    "California State University, Fresno": "110556",
    "California State University, Long Beach": "110583",
    "California State University, Los Angeles": "110592",
    "College of William & Mary": "231624",
    "Colorado State University": "126818",
    "Dartmouth College": "182670",
    "Franklin & Marshall College": "212577",
    "Indiana University Purdue University Indianapolis": "151111",
    "Kent State University": "203517",
    "Massachusetts Institute of Technology": "166683",
    "Miami University": "204024",
    "Missouri State University": "179566",
    "Rutgers University": "186380",
    "State University of New York Geneseo": "196167",
    "Texas A&M University": "228723",
    "The California Institute of Technology": "110404",
    "The George Washington University": "131469",
    "The Georgia Institute of Technology": "139755",
    "The Ohio State University": "204796",
    "The University of Alabama Tuscaloosa": "100751",
    "The University of Alabama at Birmingham": "100663",
    "The University of Alabama in Huntsville": "100706",
    "The University of Arizona": "104179",
    "The University of Chicago": "144050",
    "The University of Iowa": "153658",
    "The University of Kansas": "155317",
    "The University of Memphis": "220862",
    "The University of New Mexico": "187985",
    "The University of North Carolina Chapel Hill": "199120",
    "The University of North Carolina Greensboro": "199148",
    "The University of Oklahoma": "207500",
    "The University of Rhode Island": "217484",
    "The University of Tennessee, Knoxville": "221759",
    "The University of Texas at Arlington": "228769",
    "The University of Texas at Austin": "228778",
    "The University of Texas at Dallas": "228787",
    "The University of Texas at El Paso": "228796",
    "The University of Texas at San Antonio": "229027",
    "The University of Tulsa": "207971",
    "The University of Utah": "230764",
    "The University of Virginia": "234076",
    "Trinity College": "130590",
    "University at Albany - State University of New York": "196060",
    "University at Buffalo - State University Of New York": "196088",
    "University of Alaska": "102553",
    "University of California, Los Angeles": "110662",
    "University of Hawaii": "141574",
    "University of Maryland": "163286",
    "University of Massachusetts": "166629",
    "University of Michigan": "170976",
    "University of Minnesota": "174066",
    "University of Missouri - Columbia": "178396",
    "University of Missouri - St. Louis": "178420",
    "University of Nebraska - Lincoln": "181464",
    "University of North Carolina Charlotte": "199139",
    "Virginia Tech University": "233921",
    "Washington University in St. Louis": "179867",
    "Washington and Lee University": "234207",
}

# FIRE surveys Wheaton College in Norton, MA (IPEDS 168281). The masters' row
# for unitid 168281 is labelled "Wheaton College (IL)" and located in Wheaton,
# IL, so the survey data cannot be attached to it without mislabelling.
SKIP = {"Wheaton College"}


def main():
    with open(COLLEGES_TSV, newline="") as f:
        colleges = [(r["unitid"], r["university_name"])
                    for r in csv.DictReader(f, delimiter="\t")]
    by_name = {name: uid for uid, name in colleges}
    with open(RANKINGS_TSV, newline="") as f:
        female_only = {r["unitid"] for r in csv.DictReader(f, delimiter="\t")
                       if r["selectivity_subcategory"] == FEMALE_ONLY}

    # unitid -> (gender_bin, sexorientation) -> summed weight
    cells = defaultdict(lambda: defaultdict(float))
    n = defaultdict(int)
    years = defaultdict(set)
    resolved = {}
    with open(FIRE_CSV, newline="") as f:
        for r in csv.DictReader(f):
            name = r["School Name"]
            if name in SKIP:
                continue
            uid = FIRE_UNITIDS.get(name) or by_name.get(name)
            assert uid, f"no unitid for FIRE school {name!r}"
            assert resolved.setdefault(uid, name) == name, \
                f"{uid} claimed by both {resolved[uid]!r} and {name!r}"
            n[uid] += 1
            years[uid].add(int(r["Survey Year"]))
            g, o = r["gender_bin"], r["sexorientation"]
            if NOT_ANSWERED not in (g, o):
                cells[uid][g, o] += float(r[WEIGHT])

    unknown = set(resolved) - {uid for uid, _ in colleges}
    assert not unknown, f"unitids not in {COLLEGES_TSV}: {sorted(unknown)}"

    header = ["unitid", "university_name", "survey_years", "n_respondents",
              "pct_men", "pct_straight_men", "pct_women", "pct_straight_women"]
    rows = []
    for uid, name in colleges:
        if uid not in n:
            continue
        c = cells[uid]
        total = sum(c.values())
        men = sum(w for (g, _), w in c.items() if g == MALE)
        women = sum(w for (g, _), w in c.items() if g == FEMALE)
        men_shares = ("", "") if uid in female_only else \
            (f"{men / total:.4f}", f"{c[MALE, STRAIGHT] / men:.4f}")
        ys = sorted(years[uid])
        rows.append([uid, name, f"{ys[0]}-{ys[-1]}" if len(ys) > 1 else str(ys[0]),
                     str(n[uid]), *men_shares,
                     f"{women / total:.4f}", f"{c[FEMALE, STRAIGHT] / women:.4f}"])

    with open(OUT_TSV, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote {len(rows)} colleges to {OUT_TSV}")


if __name__ == "__main__":
    main()
