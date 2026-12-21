#!/usr/bin/env python3
"""Build data/colleges/colleges_pitchbook.tsv: each college's place on
PitchBook's annual top-100 list of universities by venture-backed undergraduate
founders, for the editions whose full list is public.

PitchBook publishes the list every September at
https://pitchbook.com/news/articles/pitchbook-university-rankings, counting
alumni whose companies raised a first venture round in the previous ten years
(a founder can count for several schools). The site blocks scripted access, so:

  2022  PitchBook's own CSV, from the Wayback Machine (brotli-compressed as served)
  2024  PitchBook's own XLSX, from the Wayback Machine
  2025  Poets&Quants' reproduction, page 4 of its undergraduate article
  2026  Poets&Quants' reproduction, page 2 of its undergraduate article

The 2023 global list was never archived, so that edition is left out. Only the
undergraduate list is kept; graduate and MBA lists are ignored. Capital raised
is in billions of dollars (PitchBook's files give millions; Poets&Quants rounds
to a tenth of a billion). Non-US universities and US ones outside the app are
dropped, and names are matched by a normalised form plus the MANUAL table.

Run:  uv run --with brotli --with openpyxl scripts/build_pitchbook.py
Downloads cache in the gitignored data_sources/pitchbook/.
"""
import csv
import html
import io
import os
import re
import urllib.request

import brotli
import openpyxl

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_pitchbook.tsv"
CACHE = "data_sources/pitchbook"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
SOURCES = {
    2022: ("universities_2022.csv.br", "http://web.archive.org/web/20240726063427id_/https://editorial.pitchbook.com/20221025-universities-2022/resources/data/universities_lists_dataviz.csv"),
    2024: ("universities_2024.xlsx", "http://web.archive.org/web/20240927152251id_/https://editorial.pitchbook.com/20240826-universities-2024/global/resources/data/universities_lists_dataviz.xlsx"),
    2025: ("poetsandquants_2025.html", "https://poetsandquantsforundergrads.com/news/pitchbooks-2025-top-universities-ranked-by-number-of-undergrad-startup-founders/4/"),
    2026: ("poetsandquants_2026.html", "https://poetsandquantsforundergrads.com/first-jobs/pitchbooks-2026-top-universities-ranked-by-number-of-undergrad-startup-founders/2/"),
}
YEARS = sorted(SOURCES)
# PitchBook / Poets&Quants spelling -> app university_name, where normalising is not enough.
MANUAL = {
    "University of Florida, Gainesville": "University of Florida",
    "Indiana University, Bloomington": "Indiana University",
    "Washington University": "Washington University in St Louis",
    "Texas A&M University": "Texas A&M University - College Station",
    "Rutgers University": "Rutgers University - New Brunswick",
    "California Polytechnic University": "California Polytechnic State University, San Luis Obispo",
    "Rensselaer Polytechnic": "Rensselaer Polytechnic Institute",
    "University of Michigan": "University of Michigan - Ann Arbor",
    "University of Texas": "University of Texas at Austin",
    "University of Illinois": "University of Illinois Urbana-Champaign",
    "University of Wisconsin": "University of Wisconsin - Madison",
    "University of Maryland": "University of Maryland, College Park",
    "University of Colorado": "University of Colorado Boulder",
    "University of North Carolina": "University of North Carolina at Chapel Hill",
    "University of Minnesota": "University of Minnesota - Twin Cities",
    "University of Massachusetts": "University of Massachusetts - Amherst",
    "University of Virginia, Charlottesville": "University of Virginia",
    "University of Washington, Seattle": "University of Washington",
    "Arizona State University, Tempe": "Arizona State University",
    "University of Arizona, Tucson": "University of Arizona",
    "University of Utah, Salt Lake City": "University of Utah",
}
# PitchBook ranks these whole systems, which no single college can claim.
SYSTEMS = {"State University of New York (SUNY)", "California State University"}
# Poets&Quants' tables carry no country column; these are the non-US entries of 2025 and 2026.
FOREIGN = {
    "Tel Aviv University", "Technion – Israel Institute of Technology", "University of Toronto", "University of Waterloo",
    "Indian Institute of Technology, Bombay", "McGill University", "Tsinghua University", "Indian Institute of Technology, Delhi",
    "Hebrew University", "University of Western Ontario", "Western University", "National University of Singapore",
    "University of British Columbia", "Indian Institute of Technology, Madras", "Reichman University",
    "Indian Institute of Technology, Kharagpur", "Indian Institute of Technology, Kanpur", "University of Oxford",
    "Ben Gurion University", "Peking University", "University of Cambridge", "Delhi University, India", "University of Mumbai",
    "University of Melbourne", "Seoul National University", "Trinity College Dublin", "Monash University", "Queen’s University",
    "London School of Economics", "University of Sydney", "Birla Institute of Technology and Science (BITS Pilani)",
    "Bar-Ilan University", "Copenhagen Business School", "University of New South Wales", "Imperial College London",
    "University College Dublin", "University of Cape Town", "University of Calgary", "Zhejiang University (Zheda)",
}


def fetch(year):
    name, url = SOURCES[year]
    path = f"{CACHE}/{name}"
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        with open(path, "wb") as f:
            f.write(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read())
    with open(path, "rb") as f:
        return f.read()


def number(text):
    return float(re.sub(r"[^\d.]", "", text)) if re.search(r"\d", text) else None


def undergrad_rows(year):
    """(rank, name, founders, companies, capital_billions, country) for one edition's undergraduate list."""
    data = fetch(year)
    rows = []
    if year == 2022:
        for r in csv.DictReader(io.StringIO(brotli.decompress(data).decode("utf-8-sig"))):
            if r["List"] == "undergrad":
                rows.append((int(r["Rank"]), r["University"], int(r["Founder Count"]), int(r["Company Count"]), float(r["Capital Raised"]) / 1000, r["Country"]))
    elif year == 2024:
        sheet = openpyxl.load_workbook(io.BytesIO(data), read_only=True)["Undergraduate"]
        for r in list(sheet.iter_rows(values_only=True))[1:]:
            rows.append((int(r[0]), r[1], int(r[2]), int(r[3]), float(r[4]) / 1000, r[7]))
    else:
        table = re.search(r"<table.*?</table>", data.decode("utf-8", "replace"), re.S).group(0)
        for tr in re.findall(r"<tr.*?</tr>", table, re.S):
            cells = [html.unescape(re.sub("<[^>]+>", "", c)).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
            if len(cells) >= 5 and re.match(r"T?\d+$", cells[0]):
                rows.append((int(cells[0].lstrip("T")), cells[1], int(number(cells[2])), int(number(cells[3])), number(cells[4]), ""))
    return rows


def norm(name):
    name = name.lower().replace("&", "and")
    name = re.sub(r"\(.*?\)", " ", name)
    name = re.sub(r"[^a-z0-9 ]", " ", name)
    words = [w for w in name.split() if w not in ("the", "of", "at", "in")]
    return " ".join(words)


def main():
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    by_name = {norm(n): u for u, n in base}
    with open(f"{COLLEGES_DIR}/colleges_urls.tsv", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            for n in (r["university_name"], r["alias"]):
                if n:
                    by_name.setdefault(norm(n), int(r["unitid"]))
    names = dict(base)
    by_unitid, unmatched = {}, []
    for year in YEARS:
        for rank, pb_name, founders, companies, capital, country in undergrad_rows(year):
            if (country and country != "United States") or pb_name in FOREIGN or pb_name in SYSTEMS:
                continue
            uid = by_name.get(norm(MANUAL.get(pb_name, pb_name)))
            if uid is None:
                unmatched.append(f"{year}: {pb_name}")
                continue
            entry = by_unitid.setdefault(uid, {"pitchbook_name": pb_name})
            entry[year] = (rank, founders, companies, capital)
    header = ["unitid", "university_name", "pitchbook_name"]
    for y in YEARS:
        header += [f"rank_{y}", f"founders_{y}", f"companies_{y}", f"capital_billions_{y}"]
    out = []
    for uid, e in by_unitid.items():
        row = [uid, names[uid], e["pitchbook_name"]]
        for y in YEARS:
            r = e.get(y)
            row += [r[0], r[1], r[2], f"{r[3]:.1f}"] if r else ["", "", "", ""]
        out.append(row)
    out.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(out)
    print(f"Wrote {OUT}: {len(out)} colleges")
    if unmatched:
        print(f"Unmatched ({len(unmatched)}):\n  " + "\n  ".join(unmatched))


if __name__ == "__main__":
    main()
