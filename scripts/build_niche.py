#!/usr/bin/env python3
"""Rekey a Niche "Best College Student Life" export onto unitid, as
data/colleges/colleges_niche_student_life.tsv.

The export has one row per Niche college (rank, college, student_life_grade),
3,500 rows with Niche's own spellings. Niche numbers only the top 851 of its
ranked list; the rest of that list and a second block of colleges it excludes
from ranking (conservatories, art schools, trade schools) carry a grade but no
rank. The output is the export filtered to the site's colleges, every one of
them ranked: the export's order, with the unranked colleges slotted in by grade
(the excluded block's A+ colleges follow the ranked A+ colleges, and so on),
renumbered 1 to N as `niche_student_life_rank`. `niche_student_life_grade` is
the letter as a number, 1 for A+ down to 12 for D-. Colleges Niche does not
list are absent.
Niche names are matched to site names through colleges_urls.tsv aliases plus
NICHE_MANUAL; a site college that matches several Niche rows (campus listings)
takes the first one.

Usage:  python3 scripts/build_niche.py path/to/niche_export.tsv
"""
import csv
import re
import sys

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_niche_student_life.tsv"
HEADER = ["unitid", "university_name", "niche_student_life_grade", "niche_student_life_rank"]
GRADES = ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-"]   # 1 .. 12

# Niche spellings that no site name or alias normalises to -> site university_name.
NICHE_MANUAL = {
    "Penn State": "Pennsylvania State University", "The Ohio State University": "Ohio State University",
    "Miami University": "Miami University - Ohio", "Indiana University - Bloomington": "Indiana University",
    "The University of Alabama": "University of Alabama",
    "University of Oklahoma": "University of Oklahoma - Norman", "Binghamton University, SUNY": "Binghamton University",
    "University at Albany, SUNY": "University at Albany", "University at Buffalo, SUNY": "University at Buffalo",
    "SUNY New Paltz": "State University of New York at New Paltz", "CUNY Baruch College": "CUNY Bernard M Baruch College",
    "Lehman College - City University of New York (CUNY)": "CUNY Lehman College", "The College of New Jersey": "College of New Jersey",
    "Maryville University of St. Louis": "Maryville University of Saint Louis", "Slippery Rock University": "Slippery Rock University of Pennsylvania",
    "Kent State University": "Kent State University at Kent", "Colorado State University": "Colorado State University - Fort Collins",
    "St. Cloud State University": "Saint Cloud State University", "The University of Akron": "University of Akron",
    "Metropolitan State University - Minnesota": "Metropolitan State University", "Commonwealth University - Bloomsburg": "Commonwealth University of Pennsylvania",
    "University of Louisiana - Monroe": "University of Louisiana at Monroe", "University of Missouri\u2014St. Louis": "University of Missouri - Saint Louis",
    "Fairleigh Dickinson University - Florham Campus": "Fairleigh Dickinson University - Florham",
    "Westminster University - Utah": "Westminster University", "Springfield College - Massachusetts": "Springfield College",
    "Anderson University - South Carolina": "Anderson University", "Robert Morris University - Pennsylvania": "Robert Morris University",
    "Lincoln University of Pennsylvania": "Lincoln University", "Penn State Erie - The Behrend College": "Pennsylvania State University - Erie-Behrend College",
    "University of Wisconsin - Stout Polytechnic": "University of Wisconsin - Stout", "The University of Virginia's College at Wise": "University of Virginia's College at Wise",
    "University of North Carolina - Greensboro": "University of North Carolina at Greensboro", "The University of Tennessee at Chattanooga": "University of Tennessee, Chattanooga",
    "University of Tennessee at Martin": "University of Tennessee, Martin", "The University of Kansas": "University of Kansas",
    "Hawai\u2018i Pacific University": "Hawaii Pacific University", "University of Texas - Austin": "University of Texas at Austin",
    "Texas A&M University": "Texas A&M University - College Station", "University of Houston - Victoria": "University of Houston - Victoria",
    "CUNY City College of New York": "CUNY City College", "SUNY Cortland": "State University of New York at Cortland",
    "University of Texas - Dallas": "University of Texas at Dallas", "Farmingdale State College - SUNY": "Farmingdale State College",
    "SUNY Geneseo": "SUNY College at Geneseo", "SUNY Oswego": "State University of New York at Oswego",
    "San Jos\u00e9 State University": "San Jose State University", "University of Texas - Arlington": "University of Texas at Arlington",
    "SUNY Potsdam": "SUNY College at Potsdam", "University of Alabama - Birmingham": "University of Alabama at Birmingham",
    "SUNY Fredonia": "SUNY at Fredonia", "Missouri State University": "Missouri State University - Springfield",
    "University of Texas - Tyler": "University of Texas at Tyler", "PennWest University": "Pennsylvania Western University",
    "CUNY College of Staten Island": "College of Staten Island CUNY", "Din\u00e9 College": "Dine College",
    "Simmons College - Kentucky": "Simmons College of Kentucky", "Wheaton College - Illinois": "Wheaton College (IL)",
    "York University - Nebraska": "York University", "Cairn University": "Cairn University - Langhorne",
    "Elms College": "College of Our Lady of the Elms", "University of St. Francis - Illinois": "University of St Francis",
    "St. Thomas University - Florida": "St. Thomas University (FL)", "Concordia College": "Concordia College at Moorhead",
    "Mount Saint Mary College - New York": "Mount Saint Mary College", "Lindsey Wilson University": "Lindsey Wilson College",
    "Marian University Indianapolis": "Marian University", "Saint Vincent College - Pennsylvania": "Saint Vincent College",
    "Emmanuel College - Massachusetts": "Emmanuel College", "The Master's University": "The Master's University and Seminary",
    "Brewton-Parker Christian University": "Brewton-Parker College",
    "St. Joseph's University, New York - Brooklyn": "St. Joseph's University - New York", "Grace College": "Grace College and Theological Seminary",
    "Siena University": "Siena College", "Saint John's University - Minnesota": "Saint John's University (MN)",
    "Indiana Wesleyan University - Marion": "Indiana Wesleyan University", "Bryan College - Tennessee": "Bryan College - Dayton",
    "University of St. Thomas - Texas": "University of Saint Thomas (TX)", "Rochester University - Michigan": "Rochester University",
    "University of Saint Francis - Indiana": "University of Saint Francis - Fort Wayne", "LeMoyne-Owen College": "Le Moyne-Owen College",
    "Trinity College - Connecticut": "Trinity College (CT)", "Union College - New York": "Union College",
    "St. John's College - Annapolis": "St. John's College", "Sewanee - The University of the South": "University of the South",
    "King University - Tennessee": "King University", "Hobart and William Smith": "Hobart William Smith Colleges",
    "Graceland University": "Graceland University - Lamoni", "Ottawa University": "Ottawa University - Ottawa",
    "Augustana College - Illinois": "Augustana College (IL)", "Bethel College - Kansas": "Bethel College - North Newton",
    "Bethany College - West Virginia": "Bethany College", "Flagler College - St. Augustine": "Flagler College",
    "Saint Mary's College - Indiana": "Saint Mary's College (IN)", "Aquinas College - Michigan": "Aquinas College",
    "Bethel University - Minnesota": "Bethel University", "Edgewood University": "Edgewood College",
    "Westminster College - Pennsylvania": "Westminster College", "United States Military Academy at West Point": "United States Military Academy",
    "Cal Poly": "Cal Poly - San Luis Obispo", "Northwood University - Midland": "Northwood University",
    "New Mexico Tech": "New Mexico Institute of Mining & Technology", "The Citadel, the Military College of South Carolina": "Citadel Military College of South Carolina",
    "New England Conservatory": "The New England Conservatory of Music", "Woodbury University (now University of Redlands, Los Angeles)": "Woodbury University",
    "SUNY Purchase College": "SUNY at Purchase College", "ArtCenter College of Design": "Art Center College of Design",
    "Manhattanville University": "Manhattanville College", "Massachusetts College of Pharmacy & Health Sciences": "MCPHS University",
    "SUNY Farmingdale State College": "Farmingdale State College", "Turtle Mountain College": "Turtle Mountain Community College",
    "PennWest California": "Pennsylvania Western University", "Willamette University": "University of the Northwest (Willamette University)",
    "Pacific University Oregon": "University of the Northwest (Pacific University)",
}


def norm(s):
    s = s.lower().replace("&", " and ").replace("—", " ").replace("–", " ")
    s = " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())
    s = re.sub(r"\bst\b", "saint", s)
    return s


def variants(name):
    n = norm(name)
    yield n
    for pat in (r"^the ", r" campus$", r" suny$"):
        n2 = re.sub(pat, "", n)
        if n2 != n:
            yield n2
    yield re.sub(r" at ", " ", n)
    if n.startswith("penn state "):
        yield "pennsylvania state university " + n[len("penn state "):]


def main(src):
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    by_name = {}
    for uid, name in base:
        by_name.setdefault(norm(name), uid)
    with open(f"{COLLEGES_DIR}/colleges_urls.tsv", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            for n in (r["university_name"], r["alias"]):
                if n:
                    by_name.setdefault(norm(n), int(r["unitid"]))
    site_uid = {norm(n): u for u, n in base}
    manual = {norm(k): site_uid[norm(v)] for k, v in NICHE_MANUAL.items()}

    with open(src, newline="") as f:
        export = list(csv.DictReader(f, delimiter="\t"))
    assert {"college", "student_life_grade"} <= set(export[0]), f"{src} is not a Niche export"
    name, rows, seen = dict(base), [], set()
    for r in export:
        uid = manual.get(norm(r["college"]))
        if uid is None:
            uid = next((by_name[v] for v in variants(r["college"]) if v in by_name), None)
        if uid is not None and uid not in seen:
            seen.add(uid)
            rows.append([uid, name[uid], GRADES.index(r["student_life_grade"]) + 1])
    unlisted = [n for uid, n in base if uid not in seen]
    rows.sort(key=lambda row: row[2])          # stable: export order within a grade
    for rank, row in enumerate(rows, 1):
        row.append(rank)

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"Wrote {OUT}: {len(rows)} colleges")
    if unlisted:
        print(f"  not listed by Niche: {', '.join(unlisted)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
