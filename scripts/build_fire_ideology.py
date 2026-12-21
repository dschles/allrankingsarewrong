#!/usr/bin/env python3
"""Build one row per school with weighted student ideology columns for each year.

Run: python3 scripts/build_fire_ideology.py

FIRE shares use School Weight and all valid ideology responses (codes 1-11)
as the denominator; they are proportions from 0 to 1. Unsurveyed years are blank.
Princeton labels come from the user's supplied 2027 lists, retained verbatim
as records in data/princeton_2027_ideology.tsv. Labels are independent of FIRE
shares. Only schools in colleges_applications.tsv are added, with blank FIRE
cells when not surveyed. A blank Princeton label means not listed.

Niche scores filter data/niche-most-liberal-colleges-2027.tsv to app institutions
first, sort by List order, then renumber the matches from 1 to N:
-100 + 200 * (filtered_position - 1) / (N - 1), rounded to one decimal.
Negative values mean earlier in this most-liberal list; positive values mean
later, not a separately measured degree of conservatism. Only the first 100
entries have an explicit Niche rank, so that sparse field is not used.

List links supplied by the user:
https://www.princetonreview.com/college-rankings/?rankings=most-politically-liberal-students
https://www.princetonreview.com/college-rankings/?rankings=most-politically-moderate-students
https://www.princetonreview.com/college-rankings/?rankings=most-politically-conservative-students
"""

import csv
import math
from collections import Counter, defaultdict
from pathlib import Path

from build_fire_gender_orientation import FIRE_UNITIDS
from build_niche import NICHE_MANUAL, norm, variants


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/fire_survey_data_all2.csv"
COLLEGES = ROOT / "data/colleges/colleges_applications.tsv"
GEOGRAPHIC = ROOT / "data/colleges/colleges_geographic.tsv"
PRINCETON = ROOT / "data/princeton_2027_ideology.tsv"
NICHE = ROOT / "data/niche-most-liberal-colleges-2027.tsv"
URLS = ROOT / "data/colleges/colleges_urls.tsv"
OUTPUT = ROOT / "data/colleges/colleges_ideology.tsv"

# FIRE response labels: https://rankings.fire.org/api/survey/questions
# Retrieved 2026-09-19. Preserve all valid responses in the denominator.
VALID_IDEO = {str(code) for code in range(1, 12)}
MISSING = {"", "98", "99"}
GROUPS = {
    "liberal": {"1", "2", "3"},
    "moderate": {"4"},
    "conservative": {"5", "6", "7"},
}

# school_urls.tsv associates Eugene Lang with The New School (193654).
# Its Princeton label describes the listed undergraduate college specifically.
PRINCETON_ALIASES = {
    "Eugene Lang College of Liberal Arts at The New School": "The New School",
    "Ohio State University–Columbus": "Ohio State University",
}
PRINCETON_OUTSIDE_APP = {"College of the Atlantic", "Saint Joseph’s University"}

# Correct two mismatched state labels only for matching this table. Their UNITIDs
# and coordinates identify MA and PA, respectively. See the NCES source records:
# https://nces.ed.gov/ipeds/reported-data/html/168281?surveyNumber=1&viewmode=print&year=2022
# https://nces.ed.gov/ipeds/DataCenter/DfrFiles/IPEDSDFR2009_216807.pdf
NICHE_STATE_OVERRIDES = {"168281": "MA", "216807": "PA"}
NICHE_ID_OVERRIDES = {
    "Wheaton College - Massachusetts": "168281",
    # This source entry describes NYIT's Manhattan campus specifically.
    "New York Institute of Technology - Manhattan Campus": "194091",
}


def read_niche(colleges):
    """Match reviewed names/aliases and states; never use fuzzy name matching."""
    app_ids = {r["unitid"] for r in colleges}
    index = defaultdict(set)
    for r in colleges:
        index[norm(r["university_name"])].add(r["unitid"])
    with URLS.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["unitid"] in app_ids:
                for name in (r["university_name"], r["alias"]):
                    if name:
                        index[norm(name)].add(r["unitid"])
    manual = {norm(name): index[norm(target)]
              for name, target in NICHE_MANUAL.items()}
    overrides = {norm(name): {uid} for name, uid in NICHE_ID_OVERRIDES.items()}
    with GEOGRAPHIC.open(newline="", encoding="utf-8") as f:
        states = {r["unitid"]: r["state"] for r in csv.DictReader(f, delimiter="\t")}
    states.update(NICHE_STATE_OVERRIDES)
    with NICHE.open(newline="", encoding="utf-8-sig") as f:
        source = list(csv.DictReader(f, delimiter="\t"))
    positions = [int(r["List order"]) for r in source]
    if len(source) < 2 or sorted(positions) != list(range(1, len(source) + 1)):
        raise ValueError("Niche List order must be unique and contiguous from 1 to N")

    matched, unmatched = {}, []
    for r in source:
        name = r["College"]
        candidates = overrides.get(norm(name)) or manual.get(norm(name))
        if not candidates:
            candidates = set().union(*(index[v] for v in variants(name)))
        state = r["Location"].rsplit(",", 1)[-1].strip()
        candidates = {uid for uid in candidates
                      if uid in app_ids and states[uid] == state}
        if len(candidates) > 1:
            raise ValueError(f"Ambiguous Niche institution: {name!r}")
        if not candidates:
            unmatched.append(r)
            continue
        uid = next(iter(candidates))
        if uid in matched:
            raise ValueError(f"Multiple Niche entries for UNITID {uid}")
        matched[uid] = r
    if len(matched) < 2:
        raise ValueError("Niche scaling requires at least two matched app colleges")
    ordered = sorted(matched, key=lambda uid: int(matched[uid]["List order"]))
    scores = {uid: f"{-100 + 200 * index / (len(ordered) - 1):.1f}"
              for index, uid in enumerate(ordered)}
    return scores, matched, unmatched


def read_princeton(by_name):
    with GEOGRAPHIC.open(newline="", encoding="utf-8") as f:
        states = {r["unitid"]: r["state"] for r in csv.DictReader(f, delimiter="\t")}
    labels = {}
    excluded = []
    with PRINCETON.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            name = r["school_name"]
            uid = by_name.get(PRINCETON_ALIASES.get(name, name))
            if uid is None:
                if name not in PRINCETON_OUTSIDE_APP:
                    raise ValueError(f"Unresolved Princeton school: {name!r}")
                excluded.append(name)
                continue
            if states[uid] != r["state"]:
                raise ValueError(f"Princeton state mismatch for {name!r}")
            label = r["ideology"]
            if label not in GROUPS:
                raise ValueError(f"Invalid Princeton ideology: {label!r}")
            if uid in labels:
                raise ValueError(f"Duplicate Princeton institution: {name!r}")
            labels[uid] = label
    return labels, excluded


def main():
    with COLLEGES.open(newline="", encoding="utf-8") as f:
        colleges = list(csv.DictReader(f, delimiter="\t"))
    by_name = {r["university_name"]: r["unitid"] for r in colleges}
    names = {r["unitid"]: r["university_name"] for r in colleges}
    princeton, excluded = read_princeton(by_name)
    niche, _, niche_unmatched = read_niche(colleges)
    unitids = {**by_name, **FIRE_UNITIDS, "Wheaton College": "168281"}
    # The source campus is in MA. Do not propagate the master's erroneous IL label.
    names["168281"] = "Wheaton College (MA)"

    counts = defaultdict(Counter)
    weights = defaultdict(lambda: defaultdict(float))
    fire_names = {}
    seen_responses = set()
    with SOURCE.open(newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            name, year = r["School Name"], int(r["Survey Year"])
            uid = unitids.get(name)
            if uid is None or uid not in names:
                raise ValueError(f"No university mapping for {name!r}")
            if name == "Wheaton College" and r["School State"] != "Massachusetts":
                raise ValueError("Wheaton mapping requires the Massachusetts campus")
            if fire_names.setdefault(uid, name) != name:
                raise ValueError(f"Multiple source school names map to {uid}")
            response = (year, r["Response ID"])
            if response in seen_responses:
                raise ValueError(f"Duplicate response: {response}")
            seen_responses.add(response)
            code = r["ideo"]
            if code not in VALID_IDEO and code not in MISSING:
                raise ValueError(f"Unexpected ideology code {code!r} in {year}")
            weight = float(r["School Weight"])
            if not math.isfinite(weight) or weight <= 0:
                raise ValueError(f"Invalid School Weight: {weight}")
            key = (uid, year)
            counts[key][code] += 1
            weights[key][code] += weight

    years = sorted({year for _, year in counts})
    header = [
        "unitid", "university_name",
        *(f"pct_{label}_{year}" for year in years for label in GROUPS),
        "princeton_2027",
        "niche_2027",
    ]
    by_school = {}
    for uid, year in sorted(counts, key=lambda k: (int(k[0]), k[1])):
        w = weights[(uid, year)]
        valid_weight = sum(w[code] for code in sorted(VALID_IDEO, key=int))

        def share(codes):
            if not valid_weight:
                return ""
            return f"{sum(w[code] for code in codes) / valid_weight:.6f}"

        row = by_school.setdefault(uid, {
            "unitid": uid,
            "university_name": names[uid],
        })
        row.update({f"pct_{label}_{year}": share(codes)
                    for label, codes in GROUPS.items()})
        # Other identifications remain in the denominator.
        if valid_weight:
            shares = [float(row[f"pct_{label}_{year}"]) for label in GROUPS]
            assert all(0 <= value <= 1 for value in shares)
            assert sum(shares) <= 1.000002

    for uid, label in princeton.items():
        row = by_school.setdefault(uid, {
            "unitid": uid,
            "university_name": names[uid],
        })
        row["princeton_2027"] = label

    for uid, score in niche.items():
        row = by_school.setdefault(uid, {
            "unitid": uid,
            "university_name": names[uid],
        })
        row["niche_2027"] = score

    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=header, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(by_school[uid] for uid in sorted(by_school, key=int))
    print(f"Wrote {len(by_school)} university rows, {len(counts)} school-years, "
          f"{len(seen_responses)} respondents to {OUTPUT.relative_to(ROOT)}")
    print("Schools by survey year:", dict(sorted(Counter(year for _, year in counts).items())))
    print("Princeton labels:", dict(Counter(princeton.values())))
    print("Outside the app college list:", ", ".join(excluded))
    print(f"Niche: {len(niche)} matched app colleges; "
          f"{len(niche_unmatched)} source entries without an app institution match")


if __name__ == "__main__":
    main()
