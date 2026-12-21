#!/usr/bin/env python3
"""Build data/colleges/colleges_clery.tsv: on-campus Clery Act counts
for the "Lock Your Bike", "Party til You Drop (Out)" and "No Means No" rankings.

The Department of Education publishes every college's Campus Safety and
Security Survey at https://ope.ed.gov/campussafety/#/datafile/list. The latest
bundle, Crime2025EXCEL.zip, covers calendar years 2022-24 and keys each campus by
UNITID_P: the IPEDS unitid followed by a three-digit campus number (the OPEID is a
separate column and agrees with IPEDS HD2024 for every college here). A college's
campuses are summed; its enrollment ("Total", repeated on every campus row) is the
institution's.

Each count is the total over the years the college reported (FILTERyy = 1), so a
yearly rate per 1,000 students is count / years_reported / clery_students * 1000
(clery_women, the institution's female enrollment, is the denominator for "No Means No").

  burglary, motor_vehicle_theft, robbery, aggravated_assault, murder   Oncampuscrime
  rape, fondling, incest, statutory_rape                         Oncampuscrime
  dating_violence, domestic_violence, stalking                   Oncampusvawa
  liquor_arrests, drug_arrests                                   Oncampusarrest
  liquor_referrals, drug_referrals                               Oncampusdiscipline (referrals for disciplinary action)

The workbooks are legacy .xls, so run with  uv run --with xlrd scripts/build_clery.py
The zip is cached in the gitignored data_sources/clery/.
"""
import csv
import os
import urllib.request
import zipfile

import xlrd

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_clery.tsv"
CLERY_DIR = "data_sources/clery"
BUNDLE = "Crime2025EXCEL.zip"
URL = f"https://ope.ed.gov/campussafety/api/dataFiles/file?fileName={BUNDLE}"
YEARS = ["22", "23", "24"]
# (output column, workbook inside the bundle, variable prefix)
MEASURES = [
    ("burglary", "Oncampuscrime222324.xls", "BURGLA"),
    ("motor_vehicle_theft", "Oncampuscrime222324.xls", "VEHIC"),
    ("robbery", "Oncampuscrime222324.xls", "ROBBE"),
    ("aggravated_assault", "Oncampuscrime222324.xls", "AGG_A"),
    ("rape", "Oncampuscrime222324.xls", "RAPE"),
    ("fondling", "Oncampuscrime222324.xls", "FONDL"),
    ("incest", "Oncampuscrime222324.xls", "INCES"),
    ("statutory_rape", "Oncampuscrime222324.xls", "STATR"),
    ("dating_violence", "Oncampusvawa222324.xls", "DATING"),
    ("domestic_violence", "Oncampusvawa222324.xls", "DOMEST"),
    ("stalking", "Oncampusvawa222324.xls", "STALK"),
    ("liquor_arrests", "Oncampusarrest222324.xls", "LIQUOR"),
    ("drug_arrests", "Oncampusarrest222324.xls", "DRUG"),
    ("liquor_referrals", "Oncampusdiscipline222324.xls", "LIQUOR"),
    ("drug_referrals", "Oncampusdiscipline222324.xls", "DRUG"),
    ("murder", "Oncampuscrime222324.xls", "MURD"),
]
HEADER = ["unitid", "university_name", "clery_students", "clery_women", "years_reported"] + [m[0] for m in MEASURES]


def bundle():
    path = f"{CLERY_DIR}/{BUNDLE}"
    if not os.path.exists(path):
        os.makedirs(CLERY_DIR, exist_ok=True)
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
        with open(path, "wb") as f:
            f.write(urllib.request.urlopen(req, timeout=600).read())
    return zipfile.ZipFile(path)


def campuses(z, name):
    """Campus rows of one workbook, grouped by IPEDS unitid."""
    sheet = xlrd.open_workbook(file_contents=z.read(name)).sheet_by_index(0)
    header = [str(c.value) for c in sheet.row(0)]
    by_unitid = {}
    for i in range(1, sheet.nrows):
        row = dict(zip(header, (c.value for c in sheet.row(i))))
        by_unitid.setdefault(int(row["UNITID_P"]) // 1000, []).append(row)
    return by_unitid


def main():
    z = bundle()
    books = {name: campuses(z, name) for name in sorted({m[1] for m in MEASURES})}
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    rows, missing = [], []
    for uid, name in base:
        first = books[MEASURES[0][1]].get(uid)
        years = [y for y in YEARS if first and first[0]["FILTER" + y] == 1]
        if not years or not first[0]["Total"]:
            missing.append(name)
            continue
        counts = [sum(int(r[prefix + y] or 0) for r in books[book][uid] for y in years) for _, book, prefix in MEASURES]
        rows.append([uid, name, int(first[0]["Total"]), int(first[0]["women_total"] or 0), len(years)] + counts)
    rows.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"Wrote {OUT}: {len(rows)} colleges; not in Clery: {', '.join(missing)}")


if __name__ == "__main__":
    main()
