#!/usr/bin/env python3
"""Build data/colleges/colleges_admin_bloat.tsv: the IPEDS inputs for
the "Assistant Vice Provost for Student Success" ranking.

  fte_students_2024          EFIA2024 FTEUG + FTEGD: 2023-24 12-month FTE enrollment, the denominator
                             IPEDS uses for its own per-FTE finance figures
  admin_staff_fte_2024       EAP2024 EAPFTTYP + EAPPTTYP/3 (full-time + part-time/3, medical school
                             excluded), summed over the administrative occupations: Management (EAPCAT
                             30000), Business and Financial Operations (31000), Office and Administrative
                             Support (37000), and Student and Academic Affairs and Other Education
                             Services (27000). Fall 2024.
  admin_spending_fy2024      institutional support plus student services expenses, fiscal 2024:
                             F2324_F1A F1C071 + F1C061 (GASB) or F2324_F2 F2E061 + F2E051 (FASB)
  tuition_revenue_fy2024     F2324_F1A F1B01 / F2324_F2 F2D01: tuition and fees, net of discounts
  core_expenses_fy2024       DRVF2024 F1COREXP / F2COREXP: core expenses (hospitals, auxiliaries and
                             independent operations excluded)

Occupations rather than "everyone who does not teach" because research staff are
classified inconsistently (MIT reports 5,000 research FTE, Princeton and Michigan
none) and would otherwise dominate; the four occupations above never include lab,
IT, library, health or facilities staff. Medical-school employees are excluded via
EAP's "typical" columns, as in the faculty file. Institutional support and student
services are the finance functions closest to those occupations; both still include
medical-school administration where a university has one, though not hospitals.

GASB (F1) figures are used where present, FASB (F2) otherwise.

Raw IPEDS zips are cached in the gitignored data_sources/ipeds/ and downloaded on demand.
"""
import csv
import io
import os
import urllib.error
import urllib.request
import zipfile

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_admin_bloat.tsv"
IPEDS_DIR = "data_sources/ipeds"
IPEDS_URLS = ["https://nces.ed.gov/ipeds/complete-data-files/",
              "https://nces.ed.gov/ipeds/datacenter/data/"]
ADMIN_OCCUPATIONS = ["30000", "31000", "37000", "27000"]
HEADER = ["unitid", "university_name", "fte_students_2024", "admin_staff_fte_2024",
          "admin_spending_fy2024", "tuition_revenue_fy2024", "core_expenses_fy2024"]


def download(name):
    """Fetch IPEDS zip `name` into data_sources/ipeds/ unless it is already there; returns its path."""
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


def ipeds_rows(name):
    """Every row of the IPEDS file `name`, preferring the revised (_rv) member."""
    with zipfile.ZipFile(download(name)) as z:
        names = z.namelist()
        member = next((n for n in names if n.lower().endswith("_rv.csv")), names[0])
        text = z.read(member).decode("utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def ipeds(name):
    """The IPEDS file `name` as {unitid: row} (one row per institution)."""
    return {int(r["UNITID"]): r for r in ipeds_rows(name)}


def staff_fte(name, categories):
    """Non-medical FTE staff summed over the EAP occupational `categories`, by unitid;
    an institution appears once any of those categories has a full-time count."""
    out = {}
    for r in ipeds_rows(name):
        if r["EAPCAT"].strip() in categories and num(r, "EAPFTTYP") is not None:
            uid = int(r["UNITID"])
            out[uid] = out.get(uid, 0) + num(r, "EAPFTTYP") + (num(r, "EAPPTTYP") or 0) / 3
    return out


def num(row, col):
    v = (row or {}).get(col, "").strip()
    return float(v) if v not in ("", ".") else None


def fmt(v, decimals=0):
    return "" if v is None else (str(int(round(v))) if decimals == 0 else f"{v:.{decimals}f}")


def main():
    efia, drv = ipeds("EFIA2024"), ipeds("DRVF2024")
    admin_staff = staff_fte("EAP2024", ADMIN_OCCUPATIONS)
    f1, f2 = ipeds("F2324_F1A"), ipeds("F2324_F2")

    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]

    rows = []
    for uid, name in base:
        e = efia.get(uid)
        fte = num(e, "FTEUG") + (num(e, "FTEGD") or 0) if num(e, "FTEUG") is not None else None
        d = drv.get(uid)
        if num(d, "F1COREXP") is not None:
            prefix, fin, support, services, tuition_col = "F1", f1.get(uid), "F1C071", "F1C061", "F1B01"
        else:
            prefix, fin, support, services, tuition_col = "F2", f2.get(uid), "F2E061", "F2E051", "F2D01"
        spending = None
        if num(fin, support) is not None or num(fin, services) is not None:
            spending = (num(fin, support) or 0) + (num(fin, services) or 0)
        rows.append([uid, name, fmt(fte), fmt(admin_staff.get(uid), 2), fmt(spending),
                     fmt(num(fin, tuition_col)), fmt(num(d, prefix + "COREXP"))])

    rows.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)
    filled = [sum(1 for r in rows if r[i] != "") for i in range(2, len(HEADER))]
    print(f"Wrote {OUT}: {len(rows)} colleges; filled per column {dict(zip(HEADER[2:], filled))}")


if __name__ == "__main__":
    main()
