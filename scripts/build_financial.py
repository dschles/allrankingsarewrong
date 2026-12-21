#!/usr/bin/env python3
"""Replicate the Forbes College Financial Grades from the latest IPEDS data, as
data/colleges/colleges_financial.tsv.

Forbes grades private not-for-profit colleges on nine components, each scored
0-1 (full credit at a cutoff, linear below it) and weighted to a 0-100 score,
which becomes a GPA on a 4.5 scale and a letter grade. The components, their
weights and the IPEDS variables behind them:

  1. Endowment assets per 12-month FTE student   15%   DRVF F2ENDMFT
     (endowment_total, the year-end endowment assets behind it, F2H02 / F1H02, is written unscored)

Three more unscored columns carry the newest endowment on record: latest_endowment_year,
latest_endowment_total and latest_endowment_per_fte. They repeat the IPEDS figures unless
colleges_endowment_reported.tsv (unitid, fiscal_year, endowment_total, source_url: values the
university itself has announced since the IPEDS year) has a newer one, in which case the
per-FTE figure divides the announced total by the IPEDS-year FTE (endowment_total / endowment_per_fte).
  2. Primary reserve ratio                        15%   expendable net assets / total expenses
  3. Viability ratio                              10%   expendable net assets / plant-related debt
  4. Core operating margin                        10%   (core revenues - core expenses) / core revenues
  5. Tuition as a share of core revenues          15%   DRVF F2TUFEPC
  6. Return on assets                             10%   change in net assets / prior-year total assets
  7. Admission yield, three-year average          10%   ADM ENRLT / ADMSSN, fall 2022-2024
  8. Share of freshmen getting institutional grants 7.5% SFA IGRNT_P
  9. Instruction expenses per FTE                 7.5%  DRVF F2INSTFT

"Expendable net assets" follow Forbes' FASB definition: unrestricted net assets
(F2A04) + temporarily restricted net assets (F2A05B) + debt related to
property, plant and equipment (F2A03A) - property, plant and equipment net of
depreciation (F2A19). Core revenues and expenses are the Department of
Education's derived figures (DRVF F2CORREV / F2COREXP).

Forbes grades only private nonprofits. Public colleges are graded here too, with
the GASB analogues: expendable net assets = unrestricted (F1A17) + restricted-
expendable (F1A15) net position, plant debt = long-term debt (F1A07 + F1A10),
and the F1* derived variables. Public systems that report one balance sheet for
all campuses (the University of California, for instance) leave the two ratios
and return on assets blank for each campus. `accounting_standard` says which
form a college filed; state-related publics such as Penn State file FASB.

Full-credit cutoffs. Forbes states these: endowment per FTE $337,980 (the
lowest full-credit figure it names), primary reserve 2.5, viability 2.5 (and no
debt is full credit), tuition share <= 10%, institutional grants <= 40% (and
90% is half credit, so the score falls 0.01 per point above 40), instruction
per FTE $45,000. Forbes does not state the rest, so these are assumptions:
operating margin 45% (Forbes calls ~43% "near perfect"), return on assets 7%
(the cutoff Forbes disclosed for its 2026 edition), yield 50% (Forbes' stated
cutoffs each sit near the top decile of private colleges, and so does this one),
and tuition share reaching zero credit at 100%. Negative margins, ratios and
returns score 0. The letter grade is the standard grade-point letter nearest
the GPA, with A+ worth 4.5 (see GRADES); Forbes does not publish its mapping. A
college gets a GPA and grade only when all nine components are present; the
metrics it does have are written regardless.

Sources, downloaded into data_sources/ipeds/ on first run: F2324_F2, F2324_F1A and
DRVF2024 (fiscal 2024), F2223_F2 and F2223_F1A (prior-year total assets),
SFA2324, ADM2022-ADM2024. Revised (_rv) files are preferred when the zip has
one. Rows follow colleges_applications.tsv; every college is written.

Usage:  python3 scripts/build_financial.py
"""
import csv
import io
import os
import urllib.request
import zipfile

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_financial.tsv"
IPEDS_DIR = "data_sources/ipeds"
IPEDS_URLS = ["https://nces.ed.gov/ipeds/complete-data-files/",
              "https://nces.ed.gov/ipeds/datacenter/data/"]

FISCAL_YEAR = 2024
ADM_YEARS = [2022, 2023, 2024]

# (points, full-credit cutoff)
WEIGHTS = {
    "endowment": (15, 337_980),
    "primary_reserve": (15, 2.5),
    "viability": (10, 2.5),
    "operating_margin": (10, 0.45),
    "tuition_dependence": (15, None),   # 1 at <= 10%, 0 at 100%
    "return_on_assets": (10, 0.07),
    "yield": (10, 0.5),
    "institutional_grants": (7.5, None),  # 1 at <= 40%, 0.5 at 90%
    "instruction": (7.5, 45_000),
}
GPA_SCALE = 4.5
# Lowest GPA for each letter: the midpoints between the standard grade points
# A+ 4.5, A 4.0, A- 3.7, B+ 3.3, B 3.0, B- 2.7, C+ 2.3, C 2.0, C- 1.7, D 1.0.
GRADES = [(4.25, "A+"), (3.85, "A"), (3.5, "A-"), (3.15, "B+"), (2.85, "B"), (2.5, "B-"),
          (2.15, "C+"), (1.85, "C"), (1.35, "C-"), (0.0, "D")]

METRICS = ["endowment_per_fte", "endowment_total", "latest_endowment_year", "latest_endowment_total",
           "latest_endowment_per_fte", "primary_reserve_ratio", "viability_ratio", "plant_debt",
           "core_operating_margin", "tuition_pct_core_revenue", "return_on_assets",
           "admission_yield", "pct_freshmen_institutional_grants", "instruction_per_fte"]
HEADER = ["unitid", "university_name", "fiscal_year", "accounting_standard", *METRICS,
          *(f"points_{k}" for k in WEIGHTS), "financial_score", "financial_gpa", "financial_grade"]


def ipeds(name):
    """The IPEDS file `name` as {unitid: row}, downloading it if needed."""
    return {int(r["UNITID"]): r for r in ipeds_rows(name)}


def download(name, url=None):
    """Fetch IPEDS zip `name` into data_sources/ipeds/ unless it is already there; returns its path.
    With `url`, fetch that file instead and store it as data_sources/ipeds/`name` (extension included)."""
    path = f"{IPEDS_DIR}/{name}" if url else f"{IPEDS_DIR}/{name}.zip"
    if not os.path.exists(path):
        os.makedirs(IPEDS_DIR, exist_ok=True)
        for u in [url] if url else [base + name + ".zip" for base in IPEDS_URLS]:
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
    """Every row of the IPEDS file `name` (some files have several per institution)."""
    with zipfile.ZipFile(download(name)) as z:
        names = z.namelist()
        member = next((n for n in names if n.lower().endswith("_rv.csv")), names[0])
        text = z.read(member).decode("utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def num(row, col):
    v = (row or {}).get(col, "").strip()
    return float(v) if v not in ("", ".") else None


def add(*xs):
    return None if any(x is None for x in xs) else sum(xs)


def div(a, b):
    return None if a is None or not b else a / b


def linear(value, cutoff):
    """0 at or below zero, 1 at or above the cutoff."""
    return None if value is None else min(max(value / cutoff, 0.0), 1.0)


def score(m):
    """Component scores 0-1, None where the metric is missing."""
    debt = m["plant_debt"]
    if m["viability_ratio"] is not None:
        viability = linear(m["viability_ratio"], WEIGHTS["viability"][1])
    else:
        viability = 1.0 if debt == 0 and m["primary_reserve_ratio"] is not None else None
    t = m["tuition_pct_core_revenue"]
    g = m["pct_freshmen_institutional_grants"]
    return {
        "endowment": linear(m["endowment_per_fte"], WEIGHTS["endowment"][1]),
        "primary_reserve": linear(m["primary_reserve_ratio"], WEIGHTS["primary_reserve"][1]),
        "viability": viability,
        "operating_margin": linear(m["core_operating_margin"], WEIGHTS["operating_margin"][1]),
        "tuition_dependence": None if t is None else min(max((1.0 - t) / 0.9, 0.0), 1.0),
        "return_on_assets": linear(m["return_on_assets"], WEIGHTS["return_on_assets"][1]),
        "yield": linear(m["admission_yield"], WEIGHTS["yield"][1]),
        "institutional_grants": None if g is None else min(max(1.4 - g, 0.0), 1.0),
        "instruction": linear(m["instruction_per_fte"], WEIGHTS["instruction"][1]),
    }


def metrics(uid, f2, f1, f2_prior, f1_prior, drv, sfa, adm, reported):
    m = dict.fromkeys(METRICS)
    if uid in f2:
        std, p, r = "FASB", "F2", f2[uid]
        expendable = add(num(r, "F2A04"), num(r, "F2A05B"), num(r, "F2A03A"), -(num(r, "F2A19") or 0))
        expenses, debt, change = num(r, "F2B02"), num(r, "F2A03A"), num(r, "F2B04")
        prior_assets = num(f2_prior.get(uid), "F2A02")
    elif uid in f1:
        std, p, r = "GASB", "F1", f1[uid]
        expendable = add(num(r, "F1A17"), num(r, "F1A15"))
        expenses, debt, change = num(r, "F1C191"), add(num(r, "F1A07"), num(r, "F1A10")), num(r, "F1D03")
        prior_assets = num(f1_prior.get(uid), "F1A06")
    else:
        std = p = None
    if p:
        d = drv.get(uid, {})
        m["endowment_per_fte"] = num(d, f"{p}ENDMFT")
        m["endowment_total"] = num(r, f"{p}H02")
        if m["endowment_total"]:
            m["latest_endowment_year"], m["latest_endowment_total"] = FISCAL_YEAR, m["endowment_total"]
            m["latest_endowment_per_fte"] = m["endowment_per_fte"]
            rep = reported.get(uid)
            if rep and int(rep["fiscal_year"]) > FISCAL_YEAR:
                m["latest_endowment_year"], m["latest_endowment_total"] = int(rep["fiscal_year"]), float(rep["endowment_total"])
                fte = div(m["endowment_total"], m["endowment_per_fte"])
                m["latest_endowment_per_fte"] = div(m["latest_endowment_total"], fte)
        m["primary_reserve_ratio"] = div(expendable, expenses)
        m["plant_debt"] = debt
        m["viability_ratio"] = div(expendable, debt)
        core_rev, core_exp = num(d, f"{p}CORREV"), num(d, f"{p}COREXP")
        m["core_operating_margin"] = div(None if core_exp is None or core_rev is None else core_rev - core_exp, core_rev)
        t = num(d, f"{p}TUFEPC")
        m["tuition_pct_core_revenue"] = None if t is None else t / 100
        m["return_on_assets"] = div(change, prior_assets)
        m["instruction_per_fte"] = num(d, f"{p}INSTFT")
    yields = [div(num(a.get(uid), "ENRLT"), num(a.get(uid), "ADMSSN")) for a in adm]
    yields = [y for y in yields if y is not None]
    m["admission_yield"] = sum(yields) / len(yields) if yields else None
    g = num(sfa.get(uid), "IGRNT_P")
    m["pct_freshmen_institutional_grants"] = None if g is None else g / 100
    return std, m


def fmt(col, v):
    if v is None:
        return ""
    if col in ("endowment_per_fte", "endowment_total", "latest_endowment_year", "latest_endowment_total",
               "latest_endowment_per_fte", "plant_debt", "instruction_per_fte"):
        return str(round(v))
    if col.endswith("_ratio"):
        return f"{v:.2f}"
    if col.startswith("points_") or col == "financial_score":
        return f"{v:.1f}"
    if col == "financial_gpa":
        return f"{v:.2f}"
    return f"{v:.4f}"


def main():
    f2, f1 = ipeds(f"F{FISCAL_YEAR - 1 - 2000}{FISCAL_YEAR - 2000}_F2"), ipeds(f"F{FISCAL_YEAR - 1 - 2000}{FISCAL_YEAR - 2000}_F1A")
    f2_prior, f1_prior = ipeds(f"F{FISCAL_YEAR - 2 - 2000}{FISCAL_YEAR - 1 - 2000}_F2"), ipeds(f"F{FISCAL_YEAR - 2 - 2000}{FISCAL_YEAR - 1 - 2000}_F1A")
    drv = ipeds(f"DRVF{FISCAL_YEAR}")
    sfa = ipeds(f"SFA{FISCAL_YEAR - 1 - 2000}{FISCAL_YEAR - 2000}")
    adm = [ipeds(f"ADM{y}") for y in ADM_YEARS]

    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    with open(f"{COLLEGES_DIR}/colleges_endowment_reported.tsv", newline="") as f:
        reported = {int(r["unitid"]): r for r in csv.DictReader(f, delimiter="\t")}

    rows, graded = [], 0
    for uid, name in base:
        std, m = metrics(uid, f2, f1, f2_prior, f1_prior, drv, sfa, adm, reported)
        s = score(m)
        points = {k: None if s[k] is None else s[k] * WEIGHTS[k][0] for k in WEIGHTS}
        total = gpa = grade = None
        if all(v is not None for v in points.values()):
            total = sum(points.values())
            gpa = total / 100 * GPA_SCALE
            grade = next(letter for floor, letter in GRADES if gpa >= floor)
            graded += 1
        out = {"unitid": uid, "university_name": name, "fiscal_year": FISCAL_YEAR if std else "",
               "accounting_standard": std or "", **m,
               **{f"points_{k}": v for k, v in points.items()},
               "financial_score": total, "financial_gpa": gpa, "financial_grade": grade}
        rows.append([out[c] if c in ("unitid", "university_name", "fiscal_year", "accounting_standard", "financial_grade")
                     else fmt(c, out[c]) for c in HEADER])

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"Wrote {OUT}: {len(rows)} colleges, {graded} with all nine components graded")


if __name__ == "__main__":
    main()
