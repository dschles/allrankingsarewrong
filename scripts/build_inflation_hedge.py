#!/usr/bin/env python3
"""Build data/colleges/colleges_inflation_hedge.tsv: the IPEDS inputs
for the "Inflation Hedge, for Them" ranking.

  tuition_fees_in_state_2016_17      IC2018_AY CHG2AY1: published in-state tuition and required fees, 2016-17
  tuition_fees_out_of_state_2016_17  IC2018_AY CHG3AY1: published out-of-state tuition and required fees, 2016-17
  instruction_per_fte_fy2014    F1314_F1A F1C011 (GASB) or F1314_F2 F2E011 (FASB) instruction
                                expenses / EFIA2014 (FTEUG + FTEGD), the 2013-14 12-month FTE
  instruction_per_fte_fy2024    DRVF2024 F1INSTFT or F2INSTFT: instruction expenses per FTE
  tuition_revenue_per_fte_fy2024  DRVF2024 F1TUFEFT or F2TUFEFT: tuition and fees revenue per
                                FTE, net of discounts and allowances

The FY2014 ratio is computed the way the Department of Education derives the
FY2024 one: DRVF per-FTE figures divide by the reported 12-month FTE
(EFIA FTEUG + FTEGD), which reproduces DRVF2024 exactly. The 2026-27 tuition
the ranking compares against lives in colleges_tuitions.tsv and includes
required fees, which is why the 2016-17 baseline is tuition and fees too: many
publics book the out-of-state surcharge as a fee, so tuition alone is not
comparable across colleges or years.

Raw IPEDS zips are cached in the gitignored data_sources/ipeds/ and downloaded on demand.
"""
import csv
import io
import os
import urllib.error
import urllib.request
import zipfile

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_inflation_hedge.tsv"
IPEDS_DIR = "data_sources/ipeds"
IPEDS_URLS = ["https://nces.ed.gov/ipeds/complete-data-files/",
              "https://nces.ed.gov/ipeds/datacenter/data/"]
HEADER = ["unitid", "university_name", "tuition_fees_in_state_2016_17", "tuition_fees_out_of_state_2016_17",
          "instruction_per_fte_fy2014", "instruction_per_fte_fy2024", "tuition_revenue_per_fte_fy2024"]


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


def ipeds(name):
    """The IPEDS file `name` as {unitid: row}, preferring the revised (_rv) member."""
    with zipfile.ZipFile(download(name)) as z:
        names = z.namelist()
        member = next((n for n in names if n.lower().endswith("_rv.csv")), names[0])
        text = z.read(member).decode("utf-8-sig", errors="replace")
    return {int(r["UNITID"]): r for r in csv.DictReader(io.StringIO(text))}


def num(row, col):
    v = (row or {}).get(col, "").strip()
    return float(v) if v not in ("", ".") else None


def fmt(v):
    return "" if v is None else str(int(round(v)))


def main():
    ic = ipeds("IC2018_AY")
    f1, f2, efia = ipeds("F1314_F1A"), ipeds("F1314_F2"), ipeds("EFIA2014")
    drv = ipeds("DRVF2024")

    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]

    rows = []
    for uid, name in base:
        instruction_2014 = num(f1.get(uid), "F1C011")
        if instruction_2014 is None:
            instruction_2014 = num(f2.get(uid), "F2E011")
        fte_2014 = None
        if (e := efia.get(uid)) is not None and num(e, "FTEUG") is not None:
            fte_2014 = num(e, "FTEUG") + (num(e, "FTEGD") or 0)
        per_fte_2014 = instruction_2014 / fte_2014 if instruction_2014 is not None and fte_2014 else None
        d = drv.get(uid)
        instruction_2024 = num(d, "F1INSTFT") if num(d, "F1INSTFT") is not None else num(d, "F2INSTFT")
        tuition_rev_2024 = num(d, "F1TUFEFT") if num(d, "F1TUFEFT") is not None else num(d, "F2TUFEFT")
        rows.append([uid, name, fmt(num(ic.get(uid), "CHG2AY1")), fmt(num(ic.get(uid), "CHG3AY1")),
                     fmt(per_fte_2014), fmt(instruction_2024), fmt(tuition_rev_2024)])

    rows.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)
    filled = [sum(1 for r in rows if r[i] != "") for i in range(2, len(HEADER))]
    print(f"Wrote {OUT}: {len(rows)} colleges; filled per column {dict(zip(HEADER[2:], filled))}")


if __name__ == "__main__":
    main()
