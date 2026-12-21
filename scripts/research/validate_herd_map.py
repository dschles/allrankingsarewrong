#!/usr/bin/env python3
"""Validates herd_inst_map.tsv against HERD FY2024 and colleges_research.tsv.

Every HERD reporter without an ipeds_unitid must be accounted for exactly once:
either mapped to a unitid here, or listed in the file's UNMAPPED block. The
content-verified rows are re-checked by reconstructing their nine field totals
from HERD and comparing against colleges_research.tsv to the dollar, so a wrong mapping
cannot pass quietly.

Run after scripts/research/fetch.sh. Exits nonzero if any check fails.
"""
import csv
import os
import re
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
DATA = os.path.join(ROOT, "data_sources", "research")
BASE = os.path.join(ROOT, "data", "colleges", "colleges_research.tsv")
# Hand-maintained crosswalks.
XW = os.path.join(ROOT, "data", "other")
SRC = os.path.join(ROOT, "data_sources", "research", "sources")

# colleges_research.tsv's expenditure columns, and the HERD code that produces each.
COLS = ["expenditures_computer_science", "expenditures_engineering", "expenditures_math",
        "expenditures_exact_sciences", "expenditures_earth_sciences", "expenditures_life_sciences",
        "expenditures_psychology", "expenditures_social_sciences", "research_other"]
SUFFIX = ["A", "B10", "E", "F06", "C05", "D06", "G", "H06"]  # 'other' is I + J09

failures = []


def check(ok, msg):
    print(f"  {'PASS' if ok else 'FAIL'}  {msg}")
    if not ok:
        failures.append(msg)


text = open(os.path.join(XW, "herd_inst_map.tsv")).read()
rows = list(csv.DictReader([ln for ln in text.split("\n") if not ln.startswith("##")],
                           delimiter="\t"))
rows = [r for r in rows if r.get("herd_inst_id")]
unmapped = set(re.findall(r"^##\s+(\d{6})\s+[\d,]+", text, re.M))

con = duckdb.connect()
con.execute(
    f"""CREATE VIEW herd AS SELECT inst_id, inst_name_long, ipeds_unitid,
          questionnaire_no AS q, "column" AS col, TRY_CAST(data AS BIGINT) AS v
        FROM read_csv('{SRC}/herd2024.csv', all_varchar=true)"""
)
con.execute(
    f"""CREATE VIEW shrt AS SELECT inst_id, inst_name_long, ipeds_unitid,
          questionnaire_no AS q, "column" AS col, TRY_CAST(data AS BIGINT) AS v
        FROM read_csv('{SRC}/short2024.csv', all_varchar=true)"""
)
blank = {r[0] for r in con.execute(
    """SELECT DISTINCT inst_id FROM herd WHERE ipeds_unitid IS NULL OR trim(ipeds_unitid)=''
       UNION SELECT DISTINCT inst_id FROM shrt WHERE ipeds_unitid IS NULL OR trim(ipeds_unitid)=''"""
).fetchall()}

print("== coverage ==")
mapped = {r["herd_inst_id"] for r in rows}
check(len(blank) == 36, f"HERD has 36 reporters with no unitid (found {len(blank)})")
check(not (mapped - blank), f"every mapped id is genuinely unitid-less{sorted(mapped - blank)}")
check(not (unmapped - blank), f"every unmapped id is a real reporter{sorted(unmapped - blank)}")
check(not (mapped & unmapped), f"no id is both mapped and unmapped{sorted(mapped & unmapped)}")
check(mapped | unmapped == blank,
      f"all 36 accounted for ({len(mapped)} mapped + {len(unmapped)} unmapped); "
      f"missing {sorted(blank - mapped - unmapped)}")

mine = {r["unitid"]: r for r in csv.DictReader(
    open(BASE, newline=""), delimiter="\t")}
absent = [r["unitid"] for r in rows if r["unitid"] not in mine]
check(not absent, f"every mapped unitid is in colleges_research.tsv{absent}")

print()
print("== content verification ==")


def totals(inst_id):
    """The nine colleges_research.tsv-shaped field totals for one HERD reporter."""
    src = "herd" if con.execute(
        f"SELECT count(*) FROM herd WHERE inst_id='{inst_id}'").fetchone()[0] else "shrt"
    acc = {}
    for q, col, v in con.execute(
            f"SELECT q, col, v FROM {src} WHERE inst_id='{inst_id}' AND col='Total'").fetchall():
        if v is None:
            continue
        # Questions 09 (federal by agency) and 11 (nonfederal by source) share a
        # field-code suffix space -- and so does 14 (capitalized equipment), which
        # must be excluded or it double-counts into every field.
        if src == "herd" and q[:2] not in ("09", "11"):
            continue
        key = q[2:] if src == "herd" else q
        acc[key] = acc.get(key, 0) + v
    if src == "herd":
        return [acc.get(s, 0) for s in SUFFIX] + [acc.get("I", 0) + acc.get("J09", 0)]
    order = ["02.a", "02.b", "02.e", "02.f", "02.c", "02.d", "02.g", "02.h"]
    return [acc.get(k, 0) for k in order] + [acc.get("02.i", 0) + acc.get("02.j", 0)]


# A unitid fed by two reporters is an intentional merge, not a reproduction test.
per_unitid = {}
for r in rows:
    per_unitid.setdefault(r["unitid"], []).append(r)

reproduced = merged = 0
for r in [r for r in rows if r["verified"] == "content"]:
    if len(per_unitid[r["unitid"]]) > 1:
        merged += 1
        continue
    got, want = totals(r["herd_inst_id"]), [int(mine[r["unitid"]][c] or 0) for c in COLS]
    if got == want:
        reproduced += 1
    else:
        check(False, f"{r['herd_inst_id']} {r['herd_name'][:36]}: {got} != {want}")
check(True, f"{reproduced} content-verified rows reproduce colleges_research.tsv exactly to the dollar")

jhu = totals("029977")
check(sum(jhu) == 4129264, f"Johns Hopkins reconstructs to ${sum(jhu):,}k (expected $4,129,264k)")

print()
print("== effect ==")
for u, rs in sorted(per_unitid.items(), key=lambda kv: -sum(sum(totals(r["herd_inst_id"])) for r in kv[1])):
    new = sum(sum(totals(r["herd_inst_id"])) for r in rs)
    old = sum(int(mine[u][c] or 0) for c in COLS)
    flag = "  <- merged" if len(rs) > 1 else ""
    if new != old or len(rs) > 1:
        print(f"  {u}  {mine[u]['university_name'][:44]:<44} {old:>10,} -> {new:>10,}{flag}")
recovered = sum(sum(totals(r["herd_inst_id"])) for r in rows)
print(f"  {len(rows)} mappings recover ${recovered:,}k that a unitid-only join would drop")

print()
if failures:
    print(f"FAILED: {len(failures)} check(s)")
    sys.exit(1)
print("All checks passed.")
