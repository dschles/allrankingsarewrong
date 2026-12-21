#!/usr/bin/env python3
"""Build data/colleges/colleges_library.tsv: the IPEDS Academic
Libraries inputs for the "Crying in the Library at 3 AM" ranking.

  fte_students_2024          EFIA2024 FTEUG + FTEGD: 2023-24 12-month FTE enrollment
  library_retrievals_2024    AL2024 LTCRCLT: total circulation, physical loans plus e-book,
                             e-media and e-serial retrievals, fiscal 2024
  physical_loans_2024        AL2024 LPCRCLT: physical circulation
  physical_books_2024        AL2024 LPBOOKS: physical books held
  library_expenses_2024      AL2024 LEXPTOT: total library expenses, dollars
  library_staff_fte_2024     AL2024 LSTOTAL: library staff, FTE

Libraries spending under $100,000 (LEXP100K = 2) report only collections and
circulation, so their expenses and staff stay blank. Raw IPEDS zips are cached
in the gitignored data_sources/ipeds/ and downloaded on demand.
"""
import csv
import io
import os
import urllib.error
import urllib.request
import zipfile

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_library.tsv"
IPEDS_DIR = "data_sources/ipeds"
IPEDS_URLS = ["https://nces.ed.gov/ipeds/complete-data-files/",
              "https://nces.ed.gov/ipeds/datacenter/data/"]
HEADER = ["unitid", "university_name", "fte_students_2024", "library_retrievals_2024", "physical_loans_2024",
          "physical_books_2024", "library_expenses_2024", "library_staff_fte_2024"]


def download(name):
    path = f"{IPEDS_DIR}/{name}.zip"
    if not os.path.exists(path):
        os.makedirs(IPEDS_DIR, exist_ok=True)
        for u in [base + name + ".zip" for base in IPEDS_URLS]:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            try:
                data = urllib.request.urlopen(req, timeout=300).read()
            except urllib.error.HTTPError:
                continue
            if data:
                break
        else:
            raise SystemExit(f"could not download {name}")
        with open(path, "wb") as f:
            f.write(data)
    return path


def ipeds(name):
    with zipfile.ZipFile(download(name)) as z:
        names = z.namelist()
        member = next((n for n in names if n.lower().endswith("_rv.csv")), names[0])
        text = z.read(member).decode("utf-8-sig", errors="replace")
    return {int(r["UNITID"]): r for r in csv.DictReader(io.StringIO(text))}


def num(row, col):
    v = (row or {}).get(col, "").strip()
    return float(v) if v not in ("", ".") else None


def fmt(v, decimals=0):
    return "" if v is None else (str(int(round(v))) if decimals == 0 else f"{v:.{decimals}f}")


def main():
    efia, al = ipeds("EFIA2024"), ipeds("AL2024")
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    rows = []
    for uid, name in base:
        e = efia.get(uid)
        fte = num(e, "FTEUG") + (num(e, "FTEGD") or 0) if num(e, "FTEUG") is not None else None
        a = al.get(uid)
        rows.append([uid, name, fmt(fte), fmt(num(a, "LTCRCLT")), fmt(num(a, "LPCRCLT")), fmt(num(a, "LPBOOKS")),
                     fmt(num(a, "LEXPTOT")), fmt(num(a, "LSTOTAL"), 2)])
    rows.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)
    filled = [sum(1 for r in rows if r[i] != "") for i in range(2, len(HEADER))]
    print(f"Wrote {OUT}: {len(rows)} colleges; filled per column {dict(zip(HEADER[2:], filled))}")


if __name__ == "__main__":
    main()
