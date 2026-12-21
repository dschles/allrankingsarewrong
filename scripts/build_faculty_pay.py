#!/usr/bin/env python3
"""Build data/colleges/colleges_faculty_pay.tsv: average full-professor
salary against local prices, for the "Your Professors Drive a Honda" ranking.

  professors                 SAL2024_IS, ARANK 1, SAINSTT: full-time full professors, 2024-25
  professor_salary           SAL2024_IS, ARANK 1, SAEQ9AT: their average salary equated to nine months
  all_ranks_salary           SAL2024_IS, ARANK 7, SAEQ9AT: the same across all ranks
  price_area                 the BEA area whose regional price parity applies
  rpp                        BEA regional price parity, all items, 2024 (US = 100)
  adjusted_professor_salary  professor_salary * 100 / rpp

The price level is the college's metropolitan statistical area (HD2024 CBSA where
CBSATYPE is 1) from BEA table MARPP. Colleges in micropolitan areas or outside any
CBSA take their state's non-metropolitan portion, which BEA publishes only through
its API and FRED (series {ST}NMPRPPALL); where FRED cannot be reached they take the
state's overall parity from BEA table SARPP, and price_area says which.

Raw files cache in the gitignored data_sources/ipeds/ and data_sources/bea/.
"""
import csv
import io
import os
import urllib.error
import urllib.request
import zipfile

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_faculty_pay.tsv"
IPEDS_DIR, BEA_DIR = "data_sources/ipeds", "data_sources/bea"
IPEDS_URLS = ["https://nces.ed.gov/ipeds/complete-data-files/", "https://nces.ed.gov/ipeds/datacenter/data/"]
BEA_URL = "https://apps.bea.gov/regional/zip/"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
YEAR = "2024"
UA = {"User-Agent": "Mozilla/5.0"}
HEADER = ["unitid", "university_name", "professors", "professor_salary", "all_ranks_salary", "price_area", "rpp", "adjusted_professor_salary"]


def download(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read()
        with open(path, "wb") as f:
            f.write(data)
    return path


def ipeds(name):
    path = f"{IPEDS_DIR}/{name}.zip"
    if not os.path.exists(path):
        for base in IPEDS_URLS:
            try:
                download(base + name + ".zip", path)
                break
            except urllib.error.HTTPError:
                continue
        else:
            raise SystemExit(f"could not download {name}")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        member = next((n for n in names if n.lower().endswith("_rv.csv")), names[0])
        return list(csv.DictReader(io.StringIO(z.read(member).decode("utf-8-sig", errors="replace"))))


def bea(table, member_suffix):
    """GeoFIPS -> (GeoName, all-items RPP for YEAR) from a BEA regional zip."""
    with zipfile.ZipFile(download(BEA_URL + table + ".zip", f"{BEA_DIR}/{table}.zip")) as z:
        member = next(n for n in z.namelist() if n.endswith(member_suffix))
        rows = csv.DictReader(io.StringIO(z.read(member).decode("latin-1")))
        return {r["GeoFIPS"].strip().strip('"'): (r["GeoName"].strip(), float(r[YEAR])) for r in rows if r.get("LineCode") == "1"}


def fred_nonmetro(state, failed):
    """A state's non-metropolitan all-items RPP for YEAR from FRED, or None."""
    if failed:
        return None
    path = f"{BEA_DIR}/fred_{state}NMPRPPALL.csv"
    try:
        if not os.path.exists(path):
            data = urllib.request.urlopen(urllib.request.Request(FRED_URL + f"{state}NMPRPPALL", headers=UA), timeout=30).read()
            with open(path, "wb") as f:
                f.write(data)
        with open(path, newline="") as f:
            values = {r["observation_date"][:4]: r[f"{state}NMPRPPALL"] for r in csv.DictReader(f)}
        return float(values[YEAR])
    except Exception as e:  # noqa: BLE001 - FRED is optional; the state parity stands in
        print(f"  FRED unavailable for {state} ({e}); using state parities for non-metro colleges")
        failed.append(state)
        return None


def num(v):
    v = (v or "").strip()
    return float(v) if v not in ("", ".") else None


def main():
    sal = ipeds("SAL2024_IS")
    hd = {r["UNITID"]: r for r in ipeds("HD2024")}
    msa = bea("MARPP", f"_MSA_2008_{YEAR}.csv")
    # State parities keyed by the two-digit state FIPS that opens HD's county code.
    state = {fips[:2]: v for fips, v in bea("SARPP", f"_STATE_2008_{YEAR}.csv").items()}
    professors = {r["UNITID"]: r for r in sal if r["ARANK"] == "1"}
    all_ranks = {r["UNITID"]: r for r in sal if r["ARANK"] == "7"}
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(r["unitid"], r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    nonmetro, failed, rows, sources = {}, [], [], {"metro": 0, "state non-metro": 0, "state": 0}
    for uid, name in base:
        p, h = professors.get(uid), hd.get(uid)
        salary = num(p and p["SAEQ9AT"])
        if salary is None or h is None:
            continue
        if h["CBSATYPE"] == "1" and h["CBSA"] in msa:
            area, rpp = msa[h["CBSA"]]
            area = area.replace(" (Metropolitan Statistical Area)", "")
            sources["metro"] += 1
        else:
            st = h["STABBR"]
            if st not in nonmetro:
                nonmetro[st] = fred_nonmetro(st, failed)
            state_name, state_rpp = state[h["COUNTYCD"].zfill(5)[:2]]
            if nonmetro[st] is not None:
                area, rpp = f"{state_name} (non-metro)", nonmetro[st]
                sources["state non-metro"] += 1
            else:
                area, rpp = f"{state_name} (statewide)", state_rpp
                sources["state"] += 1
        rows.append([int(uid), name, int(num(p["SAINSTT"]) or 0), int(salary), int(num(all_ranks.get(uid, {}).get("SAEQ9AT")) or 0) or "",
                     area, f"{rpp:.1f}", int(round(salary * 100 / rpp))])
    rows.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"Wrote {OUT}: {len(rows)} colleges; price areas {sources}")


if __name__ == "__main__":
    main()
