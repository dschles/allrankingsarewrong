#!/usr/bin/env python3
"""Build data/colleges/colleges_passport.tsv: study-abroad participation
and the big international scholarships per college, for "Passport Padding".

Study abroad comes from IIE Open Doors, which publishes only its leaders: the top
40 institutions by undergraduate participation and by total study-abroad students
in each Carnegie type (doctoral, master's, baccalaureate, associate's, special
focus), with every year since 2002/03 in two workbooks. The three latest years are
kept. Participation is IIE's estimate, study-abroad students divided by the
undergraduate degrees conferred that year, in percent (it can exceed 100 where
many students go abroad before their final year). A college that appears only on
the by-total list gets a derived rate, students divided by the IPEDS 2024-25
bachelor's degrees in degrees_awarded.tsv, and abroad_rate_source says so.

  fulbright_grants      Fulbright U.S. Student grants, 2021-22 through 2025-26, from the
                        Fulbright Program's top-producing-institutions table (the roughly 100
                        institutions with the most grants each year); fulbright_top_years counts
                        the years the college carried the Top Producer mark
  rhodes_scholars       American Rhodes Scholars, classes of 2021-2026, from the Rhodes Trust's
                        winners lists (PDF, read with poppler's pdftotext)
  marshall_scholars     Marshall Scholars, classes of 2021-2026, from data_sources/scholars/

Each scholarship also gets a yearly rate per 1,000 bachelor's degrees:
count / years / degrees_2025 * 1000. Names are matched to the app's colleges by a
normalised form plus MANUAL. Downloads cache in the gitignored data_sources/abroad/.

Run:  uv run --with openpyxl scripts/build_passport.py   (needs pdftotext on PATH)
"""
import csv
import html
import os
import re
import subprocess
import urllib.request
from collections import Counter, defaultdict

import openpyxl

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_passport.tsv"
CACHE = "data_sources/abroad"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
OD_YEARS = ["2021/22", "2022/23", "2023/24"]
OD_FILES = {
    "rate": ("od_participation.xlsx", "https://opendoorsdata.org/wp-content/uploads/2025/11/StudyAbroad_Leading-Institutions-by-Undergrad-Part_OD25.xlsx"),
    "total": ("od_by_type.xlsx", "https://opendoorsdata.org/wp-content/uploads/2025/11/StudyAbroad_Leading-Institutions-by-Institutional-Type_OD25_Website.xlsx"),
}
FULBRIGHT_YEARS = ["2021-2022", "2022-2023", "2023-2024", "2024-2025", "2025-2026"]
FULBRIGHT_URL = "https://fulbrightprogram.org/tpi/?_filter_tpi_type=student&_filter_tpi_year="
RHODES = {  # class year -> the Rhodes Trust's winners list
    2021: "https://www.rhodeshouse.ox.ac.uk/media/zisdannp/winners_list_2020.pdf",
    2022: "https://www.rhodeshouse.ox.ac.uk/media/o3tp1of3/winners_list_2021.pdf",
    2023: "https://www.rhodeshouse.ox.ac.uk/media/kalgwbio/winners_list_2022.pdf",
    2024: "https://www.rhodeshouse.ox.ac.uk/media/i2qjjb1d/winners_list_2023.pdf",
    2025: "https://www.rhodeshouse.ox.ac.uk/media/jdgb2wtk/winners_list_2024-final.pdf",
    2026: "https://www.rhodeshouse.ox.ac.uk/media/qnnlau5q/winners_list_2025-final.pdf",
}
MARSHALL = "data_sources/scholars/marshall_scholars.tsv"
SCHOLAR_YEARS = 6
STATES = ["Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware", "Florida", "Georgia", "Hawaii", "Idaho",
          "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland/DC", "Maryland", "Massachusetts", "Michigan", "Minnesota",
          "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina",
          "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Puerto Rico", "Rhode Island", "South Carolina", "South Dakota", "Tennessee",
          "Texas", "Utah", "Vermont", "Virginia", "Washington, D.C.", "Washington", "West Virginia", "Wisconsin", "Wyoming", "District of Columbia"]
# Source spellings -> app university_name, where normalising is not enough. The
# joint College of Saint Benedict / Saint John's entry is credited to Saint Benedict.
MANUAL = {
    "Arizona State University - Campus Immersion": "Arizona State University",
    "College of Saint Benedict/Saint John's University": "College of Saint Benedict",
    "College of William and Mary": "William & Mary",
    "College of William & Mary": "William & Mary",
    "Duke University and Medical Center": "Duke University",
    "Emory and Henry College": "Emory & Henry University",
    "Franklin W Olin College of Engineering": "Olin College of Engineering",
    "Indiana University - Bloomington": "Indiana University",
    "Marist College": "Marist University",
    "Miami University - Oxford": "Miami University - Ohio",
    "Northeastern University - Boston": "Northeastern University",
    "Ohio State University - Columbus": "Ohio State University",
    "Pennsylvania State University - University Park": "Pennsylvania State University",
    "Penn State University": "Pennsylvania State University",
    "Purdue University - West Lafayette": "Purdue University",
    "SUNY Fashion Institute of Technology": "Fashion Institute of Technology",
    "SUNY - Buffalo": "University at Buffalo",
    "University of Alabama - Tuscaloosa": "University of Alabama",
    "University of Pittsburgh - Pittsburgh": "University of Pittsburgh",
    "University of South Carolina - Columbia": "University of South Carolina",
    "University of South Florida - Tampa": "University of South Florida",
    "University of Virginia - Charlottesville": "University of Virginia",
    "Virginia Polytechnic Institute and State University": "Virginia Tech",
    "Westminster College of Salt Lake City": "Westminster University",
    "Bethany College, West Virginia": "Bethany College",
    "Linfield University-McMinnville Campus": "Linfield University",
    "Saint Johns University": "Saint John's University (MN)",
    "Sewanee: The University of the South": "University of the South",
    "St. John's College, Maryland": "St. John's College",
    "Union College, New York": "Union College",
    "United States Military Academy at West Point": "United States Military Academy",
    "Hunter College": "CUNY Hunter College",
    "Rutgers University": "Rutgers University - New Brunswick",
    "University of Michigan": "University of Michigan - Ann Arbor",
    "Colorado State University": "Colorado State University - Fort Collins",
    "University of Missouri - Columbia": "University of Missouri",
    "University of Montana - Missoula": "University of Montana",
    "University of Tennessee": "University of Tennessee, Knoxville",
    "University of Washington - Seattle": "University of Washington",
}


def fetch(url, name):
    path = f"{CACHE}/{name}"
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        with open(path, "wb") as f:
            f.write(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read())
    return path


def open_doors(kind):
    """{year: {institution: (students, degrees, rate)}} across every sheet of one workbook."""
    out = defaultdict(dict)
    for ws in openpyxl.load_workbook(fetch(OD_FILES[kind][1], OD_FILES[kind][0]), read_only=True).worksheets:
        rows = list(ws.iter_rows(values_only=True))
        starts = [(i, y) for i, y in enumerate(rows[1]) if y]
        for (start, year), (end, _) in zip(starts, starts[1:] + [(len(rows[2]), None)]):
            if year not in OD_YEARS:
                continue
            for r in rows[3:]:
                seg = r[start:end]
                if len(seg) < 5 or not seg[1]:
                    continue
                students = seg[4] if isinstance(seg[4], (int, float)) else seg[3]
                degrees, rate = (seg[5], seg[6]) if kind == "rate" else (None, None)
                name = re.sub(r"\s+", " ", str(seg[1])).strip()
                if isinstance(students, (int, float)):
                    out[year][name] = (int(students), degrees, rate)
    return out


def fulbright():
    """{institution: (grants, top-producer years)} summed over FULBRIGHT_YEARS."""
    grants, top = Counter(), Counter()
    for year in FULBRIGHT_YEARS:
        text = open(fetch(FULBRIGHT_URL + year, f"fulbright_{year}.html"), encoding="utf-8", errors="replace").read()
        table = re.search(r'<div class="facetwp-template"[^>]*>(.*?)</div>', text, re.S).group(1)
        for row in re.findall(r"<tr data-id=\"\d+\">(.*?)</tr>", table, re.S):
            cells = dict(re.findall(r'<td class="(\w+)\s*">(.*?)</td>', row, re.S))
            name = html.unescape(cells["institution"]).strip()
            grants[name] += int(cells["grants"])
            top[name] += "10004" in cells.get("performer", "")
    return {n: (grants[n], top[n]) for n in grants}


def rhodes():
    """{institution: scholars} over the classes in RHODES, from the winners lists."""
    alt = "|".join(re.escape(s) for s in sorted(STATES, key=len, reverse=True))
    entry = re.compile(r"(?:(?<=^)|(?<=\s))(%s)(?:-[A-Za-z]+)?\s+(.+?)(?=\s{2,}(?:%s)(?:-[A-Za-z]+)?\s|$)" % (alt, alt))
    counts = Counter()
    for year, url in RHODES.items():
        text = subprocess.run(["pdftotext", "-layout", fetch(url, f"rhodes_{year}.pdf"), "-"], check=True, capture_output=True, text=True).stdout
        found = 0
        for line in text.splitlines():
            if "ratification" in line or not re.search(r"\b(University|College|Institute|Academy|School)\b", line):
                continue
            for m in entry.finditer(line.strip()):
                counts[re.sub(r"\s+", " ", m.group(2)).strip()] += 1
                found += 1
        if found != 32:
            raise SystemExit(f"Rhodes {year}: parsed {found} scholars, expected 32")
    return counts


def marshall():
    counts = Counter()
    with open(MARSHALL, newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            counts[r["institution"]] += 1
    return counts


def norm(name):
    name = name.lower().replace("&", "and").replace("saint ", "st. ")
    name = re.sub(r"\(.*?\)", " ", name)
    name = re.sub(r"[^a-z0-9 ]", " ", name)
    return " ".join(w for w in name.split() if w not in ("the", "of", "at", "in", "and", "main", "campus"))


def main():
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    names = dict(base)
    by_name = {norm(n): u for u, n in base}
    with open(f"{COLLEGES_DIR}/colleges_urls.tsv", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            for n in (r["university_name"], r["alias"]):
                if n:
                    by_name.setdefault(norm(n), int(r["unitid"]))
    degrees = Counter()
    with open("data/degrees/degrees_awarded.tsv", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            degrees[int(r["unitid"])] += int(r["ipeds_2025_degrees_awarded"] or 0)

    unmatched = defaultdict(set)

    def unitid(source, name):
        uid = by_name.get(norm(MANUAL.get(name, name)))
        if uid is None:
            unmatched[source].add(name)
        return uid

    data = defaultdict(dict)  # unitid -> fields
    rate, total = open_doors("rate"), open_doors("total")
    for year in OD_YEARS:
        tag = year[2:4] + year[5:]
        for name, (students, deg, pct) in {**total[year], **rate[year]}.items():
            uid = unitid("Open Doors", name)
            if uid is None:
                continue
            d = data[uid]
            d[f"abroad_students_{tag}"] = students
            if pct is not None:
                d[f"abroad_rate_{tag}"] = round(float(pct), 1)
                d["abroad_rate_source"] = "IIE"
            elif degrees[uid]:
                d[f"abroad_rate_{tag}"] = round(students / degrees[uid] * 100, 1)
                d.setdefault("abroad_rate_source", "derived from IPEDS degrees")
    for name, (grants, top) in fulbright().items():
        uid = unitid("Fulbright", name)
        if uid is not None:
            data[uid]["fulbright_grants"] = grants
            data[uid]["fulbright_top_years"] = top
    for source, counts, key in (("Rhodes", rhodes(), "rhodes_scholars"), ("Marshall", marshall(), "marshall_scholars")):
        for name, n in counts.items():
            uid = unitid(source, name)
            if uid is not None:
                data[uid][key] = data[uid].get(key, 0) + n

    tags = [y[2:4] + y[5:] for y in OD_YEARS]
    header = ["unitid", "university_name", "degrees_2025"] + [f"abroad_students_{t}" for t in tags] + [f"abroad_rate_{t}" for t in tags] + [
        "abroad_rate_source", "fulbright_grants", "fulbright_top_years", "fulbright_per_1000", "rhodes_scholars", "rhodes_per_1000",
        "marshall_scholars", "marshall_per_1000"]
    rows = []
    for uid, d in data.items():
        deg = degrees[uid]
        per = lambda key, years: f"{d.get(key, 0) / years / deg * 1000:.2f}" if deg else ""  # noqa: E731
        rows.append([uid, names[uid], deg or ""] + [d.get(f"abroad_students_{t}", "") for t in tags] + [d.get(f"abroad_rate_{t}", "") for t in tags] + [
            d.get("abroad_rate_source", ""), d.get("fulbright_grants", 0), d.get("fulbright_top_years", 0), per("fulbright_grants", len(FULBRIGHT_YEARS)),
            d.get("rhodes_scholars", 0), per("rhodes_scholars", SCHOLAR_YEARS), d.get("marshall_scholars", 0), per("marshall_scholars", SCHOLAR_YEARS)])
    rows.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    ranked = sum(1 for r in rows if any(r[3 + len(tags) + i] != "" for i in range(len(tags))))
    print(f"Wrote {OUT}: {len(rows)} colleges, {ranked} with a study-abroad rate")
    for source, missing in unmatched.items():
        print(f"Unmatched {source} ({len(missing)}): " + " | ".join(sorted(missing)))


if __name__ == "__main__":
    main()
