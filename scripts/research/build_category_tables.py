#!/usr/bin/env python3
"""Builds the three long-format category tables from the vendored sources.

Emits, keyed unitid x category and restricted to the institutions in
colleges_research.tsv:

    herd_2024_category.tsv    R&D expenditures ($ thousands) by funding source
    gss_2024_category.tsv     graduate students, postdocs, nonfaculty researchers
    ipeds_2024_category.tsv   graduate degrees conferred

Missing is never written as zero. A category absent from a table means the
source does not report it for that institution, which is a different statement
from the institution reporting nothing.

Run after fetch.sh; validated by validate_category_tables.py.
"""
import csv
import os
import re

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
DATA = os.path.join(ROOT, "data_sources", "research")
BASE = os.path.join(ROOT, "data", "colleges", "colleges_research.tsv")
# Hand-maintained crosswalks.
XW = os.path.join(ROOT, "data", "other")
SRC = os.path.join(ROOT, "data_sources", "research", "sources")

CATEGORIES = ["Agriculture & Food Science", "Business & Economics", "Computer Science",
              "Education", "Engineering", "Health Sciences", "Humanities & Social Sciences",
              "Life & Natural Sciences", "Physical Sciences & Math"]

# HERD's agency columns (Q09) and nonfederal source columns (Q11), mapped to
# output names. "Nonprofit organziations" is misspelt in the source file.
AGENCY = {"DOD": "dod", "DOE": "doe", "HHS": "hhs", "NASA": "nasa", "NSF": "nsf",
          "USDA": "usda", "Other agencies": "fed_other"}
SOURCE = {"Business": "business", "Nonprofit organziations": "nonprofit",
          "State and local government": "state_local", "Institution funds": "institutional",
          "All other sources": "nonfed_other"}
HERD_MEASURES = (["grand_total", "fed_total"] + list(AGENCY.values()) +
                 ["nonfed_total"] + list(SOURCE.values()))


def read_crosswalk(name):
    with open(os.path.join(XW, name)) as f:
        lines = [ln for ln in f if not ln.startswith("##")]
    return list(csv.DictReader(lines, delimiter="\t"))


def write(name, header, rows):
    path = os.path.join(DATA, name)
    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    print(f"  {name:<28} {len(rows):>6} rows")


con = duckdb.connect()
targets = [r["unitid"] for r in csv.DictReader(
    open(BASE, newline=""), delimiter="\t")]
target_set = set(targets)
rank = {u: i for i, u in enumerate(targets)}          # keep colleges_research.tsv's order


def sort_key(row):
    return (rank.get(row[0], len(rank)), CATEGORIES.index(row[1]))


# ---------------------------------------------------------------- HERD -----
field_xw = read_crosswalk("field_crosswalk.tsv")
leaf = {r["code"]: r["category"] for r in field_xw if r["source"] == "herd_standard"}
short_cat = {r["code"]: r["category"] for r in field_xw
             if r["source"] == "herd_short" and r["category"] in CATEGORIES}

map_text = open(os.path.join(XW, "herd_inst_map.tsv")).read()
inst_map = {r["herd_inst_id"]: r["unitid"] for r in csv.DictReader(
    [ln for ln in map_text.split("\n") if not ln.startswith("##")], delimiter="\t")
    if r.get("herd_inst_id")}

herd = {}   # (unitid, category) -> {measure: value}
form_of = {}


def bump(unitid, cat, measure, v):
    herd.setdefault((unitid, cat), dict.fromkeys(HERD_MEASURES, 0))[measure] += v


rows = con.execute(f"""SELECT inst_id, ipeds_unitid, questionnaire_no, "column",
    TRY_CAST(data AS BIGINT) FROM read_csv('{SRC}/herd2024.csv', all_varchar=true)
    WHERE questionnaire_no LIKE '09%' OR questionnaire_no LIKE '11%'""").fetchall()
for inst_id, u, q, col, v in rows:
    # Question 14 shares this suffix space and must stay excluded, hence the
    # WHERE clause above rather than a suffix test here.
    unitid = (u or "").strip() or inst_map.get(inst_id)
    if not unitid or unitid not in target_set or v is None:
        continue
    cat = leaf.get("09" + q[2:])
    if cat not in CATEGORIES:
        continue                                  # unclassified / rollup rows
    form_of[unitid] = "standard"
    federal = q.startswith("09")
    if col == "Total":
        bump(unitid, cat, "fed_total" if federal else "nonfed_total", v)
        bump(unitid, cat, "grand_total", v)
    elif federal and col in AGENCY:
        bump(unitid, cat, AGENCY[col], v)
    elif not federal and col in SOURCE:
        bump(unitid, cat, SOURCE[col], v)

short_rows = con.execute(f"""SELECT inst_id, ipeds_unitid, questionnaire_no, "column",
    TRY_CAST(data AS BIGINT) FROM read_csv('{SRC}/short2024.csv', all_varchar=true)
    WHERE questionnaire_no LIKE '02%'""").fetchall()
for inst_id, u, q, col, v in short_rows:
    unitid = (u or "").strip() or inst_map.get(inst_id)
    cat = short_cat.get(q)
    if not unitid or unitid not in target_set or v is None or not cat:
        continue
    form_of[unitid] = "short"
    if col == "Total":
        bump(unitid, cat, "grand_total", v)
    elif col == "Federal":
        bump(unitid, cat, "fed_total", v)
    elif col == "Nonfederal":
        bump(unitid, cat, "nonfed_total", v)

herd_rows = []
for (unitid, cat), m in herd.items():
    form = form_of[unitid]
    # Short-form institutions report no agency or source detail. Those measures
    # are unknown, not zero, so they are written as empty cells.
    vals = [("" if form == "short" and k not in ("grand_total", "fed_total", "nonfed_total")
             else m[k]) for k in HERD_MEASURES]
    herd_rows.append([unitid, cat, form] + vals)
herd_rows.sort(key=sort_key)
print("building:")
write("herd_2024_category.tsv", ["unitid", "category", "herd_form"] + HERD_MEASURES, herd_rows)

# ----------------------------------------------------------------- GSS -----
gss_xw = read_crosswalk("gss_crosswalk.tsv")
gss_cat = {r["gss_code"]: r["category"] for r in gss_xw}
# Coverage is declared in the crosswalk header; parse it rather than restate it.
coverage = {c: m.lower() for c, m in re.findall(
    r"^##\s+([A-Za-z &]+?)\s{2,}(full|PARTIAL|NONE)",
    open(os.path.join(XW, "gss_crosswalk.tsv")).read(), re.M)}

GSS_COLS = {"grad_students": ["pt_tot_all_races_v", "ft_tot_all_races_v"],
            "masters_students": ["ma_pt_tot_all_races_v", "ma_ft_tot_all_races_v"],
            "doctoral_students": ["dr_pt_tot_all_races_v", "dr_ft_tot_all_races_v"],
            "ft_students": ["ft_tot_all_races_v"], "pt_students": ["pt_tot_all_races_v"]}
sel = ", ".join(f"sum(TRY_CAST({c} AS INT))" for cols in GSS_COLS.values() for c in cols)
gss = {}
for r in con.execute(f"""SELECT UNITID, gss_code, {sel}
        FROM read_csv('{SRC}/gss2024_Race.csv', all_varchar=true)
        GROUP BY 1, 2""").fetchall():
    unitid, code = r[0], r[1]
    cat = gss_cat.get(code)
    if unitid not in target_set or cat not in CATEGORIES:
        continue
    d = gss.setdefault((unitid, cat), dict.fromkeys(GSS_COLS, 0))
    i = 2
    for k, cols in GSS_COLS.items():
        d[k] += sum(v or 0 for v in r[i:i + len(cols)])
        i += len(cols)

for r in con.execute(f"""SELECT UNITID, gss_code, sum(TRY_CAST(pd_tot_all_races_v AS INT)),
        sum(TRY_CAST(nfr_tot_all_v AS INT))
        FROM read_csv('{SRC}/gss2024_PD_NFR.csv', all_varchar=true) GROUP BY 1, 2""").fetchall():
    cat = gss_cat.get(r[1])
    if r[0] not in target_set or cat not in CATEGORIES:
        continue
    d = gss.setdefault((r[0], cat), dict.fromkeys(GSS_COLS, 0))
    d["postdocs"] = d.get("postdocs", 0) + (r[2] or 0)
    d["nonfaculty_researchers"] = d.get("nonfaculty_researchers", 0) + (r[3] or 0)

GSS_OUT = list(GSS_COLS) + ["postdocs", "nonfaculty_researchers"]
gss_rows = sorted(([u, c] + [d.get(k, 0) for k in GSS_OUT] + [coverage.get(c, "full")]
                   for (u, c), d in gss.items()), key=sort_key)
write("gss_2024_category.tsv", ["unitid", "category"] + GSS_OUT + ["gss_coverage"], gss_rows)

# --------------------------------------------------------------- IPEDS -----
cip_xw = read_crosswalk("cip_crosswalk.tsv")
rules = {r["cip_prefix"]: r["category"] for r in cip_xw}


def classify(cip):
    return rules.get(cip) or rules.get(cip[:5]) or rules.get(cip[:2])


AWLEVEL = {"7": "masters_degrees", "17": "doctoral_research_degrees",
           "18": "doctoral_professional_degrees"}
ipeds = {}
for u, cip, aw, n in con.execute(f"""SELECT UNITID, CIPCODE, AWLEVEL, sum(TRY_CAST(CTOTALT AS INT))
        FROM read_csv('{SRC}/C2024_a.csv', all_varchar=true)
        WHERE CIPCODE <> '99' AND MAJORNUM = '1' AND AWLEVEL IN ('7','17','18')
        GROUP BY 1, 2, 3""").fetchall():
    cat = classify(cip)
    if u not in target_set or cat not in CATEGORIES:
        continue
    d = ipeds.setdefault((u, cat), dict.fromkeys(AWLEVEL.values(), 0))
    d[AWLEVEL[aw]] += n or 0

IPEDS_OUT = list(AWLEVEL.values())
ipeds_rows = sorted(([u, c] + [d[k] for k in IPEDS_OUT] for (u, c), d in ipeds.items()),
                    key=sort_key)
write("ipeds_2024_category.tsv", ["unitid", "category"] + IPEDS_OUT, ipeds_rows)
