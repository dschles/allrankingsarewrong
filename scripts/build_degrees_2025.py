#!/usr/bin/env python3
"""Add the IPEDS 2025 award columns to data/degrees/degrees_awarded.tsv, and report the
gaps between the file's degree list and what IPEDS reported for 2025.

Source: data/c2025_a.csv (IPEDS Completions, awards by CIP). Only AWLEVEL=5 --
bachelor's degree -- is read, so no associate's, certificate or graduate award
is counted. MAJORNUM=1 (first major) feeds every column except
`ipeds_2025_degrees_awarded_secondary`, which is the MAJORNUM=2 total, matching
how the 2024 columns are laid out.

The nine new columns are inserted immediately to the left of the 2024 block. A
degree with no 2025 bachelor's row gets 0, the same convention the 2024 columns
use (they carry no blanks).

Note: the completions file has no distance-education dimension -- IPEDS does not
break awards into in-person vs online -- so no such filter is applied here.

Two reports are written to reports/:
  degrees_missing_in_2025.tsv    in major_degrees.tsv with >= MIN_2024 awards in
                                 2024, but no bachelor's row in 2025
  cip_codes_absent_from_file.tsv awarded in 2025 at a university that is in
                                 major_degrees.tsv, under a cip_code that
                                 university does not list. Written with
                                 major_degrees.tsv's own columns so the rows can
                                 be reviewed (or appended) in the master's shape:
                                 school_name is the school of that college's
                                 existing degree with the closest cip_code,
                                 major_name / major_category are what the cip is
                                 called elsewhere in the file, and every pre-2025
                                 year is zero. Rows with no 2025 awards are
                                 excluded.

Usage:  python3 scripts/build_degrees_2025.py
"""
import csv
import os
import re
from collections import Counter, defaultdict

COMPLETIONS_CSV = "data/c2025_a.csv"
DEGREES_TSV = "data/degrees/degrees_awarded.tsv"
# Official NCES CIP 2020 titles, plus the closest category in this project's
# vocabulary, for codes IPEDS awards but major_degrees.tsv has never listed --
# so those rows are not left nameless. Extend it as new codes turn up.
CIP_TITLES_TSV = "data/cip_titles.tsv"
REPORT_DIR = "reports"

# Bachelor's degree. The other AWLEVEL codes are certificates (1, 2, 4, 20, 21),
# associate's (3), post-bachelor's certificates (6, 8), master's (7) and
# doctorates (17, 18, 19).
BACHELORS = "5"
# CIPCODE 99 is the institution grand-total row, not a program.
GRAND_TOTAL_CIP = "99"
# A degree needs at least this many 2024 awards to be worth reporting as missing.
MIN_2024 = 3

# New column -> the completions column it comes from. `_secondary` is handled
# separately: it is the same total taken from the MAJORNUM=2 row.
NEW_COLUMNS = {
    "ipeds_2025_degrees_awarded": "CTOTALT",
    "ipeds_2025_degrees_awarded_male": "CTOTALM",
    "ipeds_2025_degrees_awarded_female": "CTOTALW",
    "ipeds_2025_degrees_awarded_international": "CNRALT",
    "ipeds_2025_degrees_awarded_secondary": None,
    "ipeds_2025_asian": "CASIAT",
    "ipeds_2025_black": "CBKAAT",
    "ipeds_2025_hispanic": "CHISPT",
    "ipeds_2025_white": "CWHITT",
}
ANCHOR = "ipeds_2024_degrees_awarded"


def read_completions():
    """(first major, second major) bachelor's rows, keyed by (unitid, cip)."""
    first, second = {}, {}
    with open(COMPLETIONS_CSV, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["AWLEVEL"] != BACHELORS or r["CIPCODE"] == GRAND_TOTAL_CIP:
                continue
            key = (r["UNITID"], r["CIPCODE"])
            (first if r["MAJORNUM"] == "1" else second)[key] = r
    return first, second


def num(s):
    s = (s or "").strip()
    return int(s) if s else 0


def digits(cip):
    """A cip_code as comparable digits. A few codes carry a letter suffix
    (45.0601b) that IPEDS does not use; it is dropped for distance purposes."""
    return "".join(c for c in cip if c.isdigit())


def shared_digits(a, b):
    n = 0
    for x, y in zip(digits(a), digits(b)):
        if x != y:
            break
        n += 1
    return n


def cip_distance(a, b):
    """Sort key ranking `b` by closeness to `a`. CIP codes are hierarchical
    (family.detail), so shared leading digits are the real measure of
    relatedness; the numeric gap only breaks ties within a family."""
    da, db = digits(a), digits(b)
    return (-shared_digits(a, b), abs(int(da or 0) - int(db or 0)), b)


# Words carrying no signal about what a school teaches.
NAME_STOPWORDS = {
    "school", "college", "of", "the", "and", "division", "department", "faculty",
    "institute", "studies", "undergraduate", "program", "programs", "university",
    "graduate", "professional",
}
# A name token needs this many schools behind it before its association with a
# category is trusted; below it, one-off proper nouns dominate.
MIN_TOKEN_SUPPORT = 15
# CIP family 30 is "Interdisciplinary Studies" -- a grab-bag spanning 45 of
# this file's categories, from Gerontology to Data Science. Two codes sharing it
# say nothing about belonging together, so the same-family shortcut is skipped
# there: on held-out rows it scores 69% inside family 30 against 75% for the
# affinity score, while everywhere else the shortcut leads 93% to 86%.
UNINFORMATIVE_FAMILY = "30"


def name_tokens(school):
    return {w for w in re.findall(r"[a-z]+", school.lower())
            if w not in NAME_STOPWORDS and len(w) > 2}


class SchoolAllocator:
    """Guess which of a college's schools a degree belongs to.

    Where the college already offers a degree in the same 2-digit CIP family,
    that degree's school is the answer -- measured on held-out rows of
    major_degrees.tsv, the nearest-cip rule is right 92% of the time there.

    Where it does not, nearest-cip collapses to 52%, because adjacent CIP
    numbers are unrelated across families (42 Psychology sits beside 43 Security).
    Those fall back to an affinity score combining two signals, each measured as
    lift over the category's base rate so that ubiquitous categories such as
    Psychology do not simply win everywhere:

      * category affinity -- how often a school teaching what this school
        teaches also teaches this category, across every college in the file;
      * name affinity -- how often a school whose name shares a word with this
        one teaches this category ("behavioral", "nursing", "engineering").

    Their geometric mean scores 80% on the same held-out rows.
    """

    def __init__(self, rows, idx):
        self.hosts = defaultdict(set)       # category -> {(unitid, school)}
        self.school_cats = defaultdict(Counter)
        self.token_hosts = defaultdict(set)  # name token -> {(unitid, school)}
        self.by_uni = defaultdict(list)      # unitid -> [(cip_code, school)]
        for row in rows:
            uid, school = row[idx["unitid"]], row[idx["school_name"]]
            self.hosts[row[idx["major_category"]]].add((uid, school))
            self.school_cats[(uid, school)][row[idx["major_category"]]] += 1
            self.by_uni[uid].append((row[idx["cip_code"]], school))
        self.total = len(self.school_cats)
        for uid, school in self.school_cats:
            for t in name_tokens(school):
                self.token_hosts[t].add((uid, school))

    def _lift(self, category, group):
        """How much more often `group`'s schools teach `category` than schools
        at large do. 1.0 means no association."""
        if category not in self.hosts or not group:
            return 0.0
        both = len(self.hosts[category] & group)
        return (both / len(group)) / (len(self.hosts[category]) / self.total) if both else 0.0

    def _affinity(self, uid, school, category):
        cats = self.school_cats[(uid, school)]
        by_cat = (sum(self._lift(category, self.hosts.get(c, set())) * n
                      for c, n in cats.items()) / sum(cats.values())) if cats else 0.0
        tokens = [self._lift(category, self.token_hosts[t])
                  for t in name_tokens(school)
                  if len(self.token_hosts[t]) >= MIN_TOKEN_SUPPORT]
        by_name = max(tokens) if tokens else 0.0
        # Geometric mean, floored so one silent signal cannot zero the other out.
        return (max(by_cat, 0.01) * max(by_name, 0.01)) ** 0.5

    def allocate(self, uid, cip, category):
        nearest = min(self.by_uni[uid], key=lambda t: cip_distance(cip, t[0]))
        informative = digits(cip)[:2] != UNINFORMATIVE_FAMILY
        if not category or (informative and shared_digits(cip, nearest[0]) >= 2):
            return nearest[1]
        schools = sorted({s for _, s in self.by_uni[uid]})
        # This college already teaching the same category is the best evidence
        # there is; the blended score only decides when it does not.
        same = {s: self.school_cats[(uid, s)][category] for s in schools}
        if any(same.values()):
            return max(schools, key=lambda s: same[s])
        return max(schools,
                   key=lambda s: (self._affinity(uid, s, category),
                                  sum(self.school_cats[(uid, s)].values())))


def main():
    first, second = read_completions()

    with open(DEGREES_TSV, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        header = next(r)
        rows = list(r)
    # Drop a previous run's columns so this rewrites rather than duplicates.
    keep = [i for i, c in enumerate(header) if c not in NEW_COLUMNS]
    if len(keep) != len(header):
        header = [header[i] for i in keep]
        rows = [[row[i] for i in keep] for row in rows]
    idx = {c: i for i, c in enumerate(header)}
    at = header.index(ANCHOR)

    new_header = header[:at] + list(NEW_COLUMNS) + header[at:]
    new_rows, present = [], 0
    for row in rows:
        key = (row[idx["unitid"]], row[idx["cip_code"]])
        f1, f2 = first.get(key), second.get(key)
        present += f1 is not None
        values = [str(num(f2["CTOTALT"]) if f2 else 0) if src is None
                  else str(num(f1[src]) if f1 else 0)
                  for src in NEW_COLUMNS.values()]
        new_rows.append(row[:at] + values + row[at:])

    with open(DEGREES_TSV, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n",
                       quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(new_header)
        w.writerows(new_rows)
    print(f"Wrote {DEGREES_TSV}: {len(NEW_COLUMNS)} columns added before {ANCHOR}; "
          f"{present} of {len(rows)} degrees have 2025 bachelor's awards")

    write_reports(header, idx, rows, first, second, new_header)


def write_reports(header, idx, rows, first, second, full_header):
    os.makedirs(REPORT_DIR, exist_ok=True)
    key_cols = ["unitid", "university_name", "cip_code",
                "major_name", "major_category"]

    # --- degrees with real 2024 volume that IPEDS did not report for 2025 ------
    missing = [row for row in rows
               if num(row[idx["ipeds_2024_degrees_awarded"]]) >= MIN_2024
               and (row[idx["unitid"]], row[idx["cip_code"]]) not in first]
    missing.sort(key=lambda r: (-num(r[idx["ipeds_2024_degrees_awarded"]]),
                                r[idx["university_name"]], r[idx["cip_code"]]))
    path = f"{REPORT_DIR}/degrees_missing_in_2025.tsv"
    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n",
                       quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(key_cols + ["ipeds_2024_degrees_awarded"])
        for row in missing:
            w.writerow([row[idx[c]] for c in key_cols]
                       + [row[idx["ipeds_2024_degrees_awarded"]]])
    print(f"Wrote {path}: {len(missing)} degrees with >= {MIN_2024} awards in 2024, none in 2025")

    # --- cip_codes IPEDS awarded in 2025 that the file does not list -----------
    names, listed = {}, defaultdict(set)
    cip_name = defaultdict(Counter)      # cip_code -> major_name votes
    cip_category = defaultdict(Counter)  # cip_code -> major_category votes
    for row in rows:
        uid, cip = row[idx["unitid"]], row[idx["cip_code"]]
        names[uid] = row[idx["university_name"]]
        listed[uid].add(cip)
        cip_name[cip][row[idx["major_name"]]] += 1
        cip_category[cip][row[idx["major_category"]]] += 1
    with open("data/degrees/degrees_applications.tsv", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        application_header = next(reader)
        allocator = SchoolAllocator(list(reader), {c: i for i, c in enumerate(application_header)})
    # The merge report also carries the school for new application rows.
    full_header = list(full_header) + ["school_name"]
    with open(CIP_TITLES_TSV, newline="") as f:
        fallback = {t["cip_code"]: (t["major_name"], t["major_category"])
                    for t in csv.DictReader(f, delimiter="\t")}

    absent, unnamed = [], 0
    for (unitid, cip), rec in first.items():
        awarded = num(rec["CTOTALT"])
        if unitid not in names or cip in listed[unitid] or not awarded:
            continue
        sec = second.get((unitid, cip))
        # What the file calls this cip elsewhere; failing that, its NCES title.
        name, category = fallback.get(cip, ("", ""))
        if cip in cip_name:
            name = cip_name[cip].most_common(1)[0][0]
            category = cip_category[cip].most_common(1)[0][0]
        unnamed += not name
        values = {
            "unitid": unitid,
            "university_name": names[unitid],
            "school_name": allocator.allocate(unitid, cip, category),
            "cip_code": cip,
            "major_name": name,
            "major_category": category,
        }
        for col, src in NEW_COLUMNS.items():
            values[col] = str(num(sec["CTOTALT"]) if sec else 0) if src is None \
                else str(num(rec[src]))
        # Every pre-2025 year is zero: these degrees are not in the file at all.
        absent.append((awarded, [values.get(c, "0") for c in full_header]))
    absent.sort(key=lambda t: (-t[0], t[1][full_header.index("university_name")],
                               t[1][full_header.index("cip_code")]))
    path = f"{REPORT_DIR}/cip_codes_absent_from_file.tsv"
    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n",
                       quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(full_header)
        w.writerows(row for _, row in absent)
    print(f"Wrote {path}: {len(absent)} cip_codes awarded in 2025 but not listed "
          f"for that university, in {len(full_header)} columns")
    if unnamed:
        print(f"  {unnamed} row(s) have a blank major_name/major_category "
              f"(cip_code appears nowhere in {DEGREES_TSV})")


if __name__ == "__main__":
    main()
