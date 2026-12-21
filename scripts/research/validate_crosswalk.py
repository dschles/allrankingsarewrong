#!/usr/bin/env python3
"""Validates field_crosswalk.tsv and cip_crosswalk.tsv against the raw sources.

The load-bearing test is the HERD partition check: for every standard-form
institution, the 40 leaf codes summed by category must reproduce the reported
grand total (09K federal, 11K nonfederal) to the dollar. If that holds, no
expenditure is dropped or double-counted by the crosswalk.

Run after scripts/research/fetch.sh. Exits nonzero if any check fails.
"""
import csv
import os
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
DATA = os.path.join(ROOT, "data_sources", "research")
BASE = os.path.join(ROOT, "data", "colleges", "colleges_research.tsv")
# Hand-maintained crosswalks.
XW = os.path.join(ROOT, "data", "other")
SRC = os.path.join(ROOT, "data_sources", "research", "sources")

CATEGORIES = [
    "Agriculture & Food Science",
    "Business & Economics",
    "Computer Science",
    "Education",
    "Engineering",
    "Health Sciences",
    "Humanities & Social Sciences",
    "Life & Natural Sciences",
    "Physical Sciences & Math",
]
failures = []


def check(ok, msg):
    print(f"  {'PASS' if ok else 'FAIL'}  {msg}")
    if not ok:
        failures.append(msg)


def read_crosswalk(name):
    with open(os.path.join(XW, name)) as f:
        lines = [ln for ln in f if not ln.startswith("##")]
    return list(csv.DictReader(lines, delimiter="\t"))


field_xw = read_crosswalk("field_crosswalk.tsv")
cip_xw = read_crosswalk("cip_crosswalk.tsv")

con = duckdb.connect()
con.execute(
    f"""CREATE VIEW herd AS SELECT inst_id, ipeds_unitid,
          questionnaire_no AS q, "column" AS col, TRY_CAST(data AS BIGINT) AS v
        FROM read_csv('{SRC}/herd2024.csv', all_varchar=true)"""
)

print("== field_crosswalk.tsv ==")

leaves = {r["code"]: r["category"] for r in field_xw if r["source"] == "herd_standard"}
check(len(leaves) == 40, f"40 standard-form leaf codes defined (got {len(leaves)})")

bad = sorted(c for c in set(leaves.values()) if c not in CATEGORIES + ["unclassified"])
check(not bad, f"every category name is one of the 9 or 'unclassified'{': ' + str(bad) if bad else ''}")

# Codes in the crosswalk must be exactly the codes HERD actually uses, minus the
# rollups. A code added to HERD in a future year shows up here as a failure
# rather than silently vanishing from the totals.
ROLLUPS = {"09B10", "09C05", "09D06", "09F06", "09H06", "09J09", "09K"}
actual = {r[0] for r in con.execute("SELECT DISTINCT q FROM herd WHERE q LIKE '09%'").fetchall()}
check(set(leaves) == actual - ROLLUPS, "leaf codes match HERD's field codes exactly")

short = {r["code"]: r["category"] for r in field_xw if r["source"] == "herd_short"}
con.execute(
    f"""CREATE VIEW shrt AS SELECT inst_id, ipeds_unitid,
          questionnaire_no AS q, "column" AS col, TRY_CAST(data AS BIGINT) AS v
        FROM read_csv('{SRC}/short2024.csv', all_varchar=true)"""
)
actual_short = {r[0] for r in con.execute("SELECT DISTINCT q FROM shrt WHERE q LIKE '02%'").fetchall()}
check(set(short) == actual_short, "short-form codes match questionnaire 02 exactly")

# The whole point of the short-form rows: only these three survive intact.
complete_short = sorted(v for v in short.values() if v in CATEGORIES)
check(
    complete_short == ["Computer Science", "Engineering", "Physical Sciences & Math", "Physical Sciences & Math", "Physical Sciences & Math"],
    f"short form yields exactly 3 complete categories (got {sorted(set(complete_short))})",
)

print()
print("== HERD partition check (the load-bearing one) ==")

codes = ",".join(f"'{c}'" for c in leaves)
cases = " ".join(f"WHEN '{c}' THEN '{cat}'" for c, cat in leaves.items())

for qprefix, rollup, label in [("09", "09K", "federal (Q09)"), ("11", "11K", "nonfederal (Q11)")]:
    # Q09 and Q11 share a suffix space, so '09'||suffix normalises both.
    row = con.execute(
        f"""
        WITH norm AS (
            SELECT inst_id, '09' || substr(q, 3) AS code, v
            FROM herd WHERE q LIKE '{qprefix}%' AND col = 'Total'
        ), agg AS (
            SELECT inst_id,
                   SUM(v) FILTER (WHERE code IN ({codes})) AS by_category,
                   SUM(v) FILTER (WHERE code = '09{rollup[2:]}') AS reported
            FROM norm GROUP BY 1
        )
        SELECT count(*) FILTER (WHERE reported IS NOT NULL),
               count(*) FILTER (WHERE coalesce(by_category,0) <> coalesce(reported,0)),
               coalesce(sum(reported), 0)
        FROM agg"""
    ).fetchone()
    check(row[1] == 0, f"{label}: 9 categories + unclassified == {rollup} for all {row[0]} institutions "
                       f"({row[1]} mismatches, ${row[2]:,}k covered)")

# Same test restricted to the colleges in colleges_research.tsv, which is what actually ships.
mine = {r["unitid"] for r in csv.DictReader(open(BASE, newline=""), delimiter="\t")}
ids = ",".join(f"'{u}'" for u in mine)
row = con.execute(
    f"""
    WITH norm AS (
        SELECT ipeds_unitid u, '09' || substr(q, 3) AS code, v
        FROM herd WHERE (q LIKE '09%' OR q LIKE '11%') AND col = 'Total' AND ipeds_unitid IN ({ids})
    ), agg AS (
        SELECT u, SUM(v) FILTER (WHERE code IN ({codes})) AS by_category,
                  SUM(v) FILTER (WHERE code = '09K') AS reported
        FROM norm GROUP BY 1
    )
    SELECT count(*), count(*) FILTER (WHERE coalesce(by_category,0) <> coalesce(reported,0)) FROM agg"""
).fetchone()
check(row[1] == 0, f"same holds for the {row[0]} colleges_research.tsv institutions in standard-form HERD")

print()
print("== cip_crosswalk.tsv ==")

rules = {r["cip_prefix"]: r["category"] for r in cip_xw}
bad = sorted(c for c in set(rules.values()) if c not in CATEGORIES + ["unclassified"])
check(not bad, f"every category name is one of the 9 or 'unclassified'{': ' + str(bad) if bad else ''}")

fams = {p for p in rules if len(p) == 2}
check(len(fams) >= 38, f"all 2-digit CIP families have a default rule ({len(fams)} defined)")


def classify(cip):
    """Longest prefix wins: full 6-digit code, then 4-digit family, then 2-digit."""
    return rules.get(cip) or rules.get(cip[:5]) or rules.get(cip[:2])


con.execute(
    f"""CREATE VIEW comp AS SELECT UNITID, CIPCODE cip, TRY_CAST(CTOTALT AS INT) n
        FROM read_csv('{SRC}/C2024_a.csv', all_varchar=true)
        WHERE CIPCODE <> '99' AND MAJORNUM = '1' AND AWLEVEL IN ('7','17','18')"""
)
grad = con.execute("SELECT cip, sum(n) FROM comp GROUP BY 1").fetchall()
unmatched = [(c, n) for c, n in grad if classify(c) is None]
check(not unmatched, f"every graduate CIP resolves to a rule ({len(unmatched)} unmatched)")
for c, n in sorted(unmatched, key=lambda x: -x[1])[:10]:
    print(f"         unmatched: {c}  {n:,} degrees")

total = sum(n for _, n in grad)
uncl = sum(n for c, n in grad if classify(c) == "unclassified")
print(f"         {total:,} graduate degrees classified; "
      f"{uncl:,} unclassified ({100*uncl/total:.1f}%)")

print()
print("== advisory: cip_crosswalk vs the repo's existing major taxonomy ==")

MACRO = {
    "agriculture": "Agriculture & Food Science", "business_finance": "Business & Economics",
    "cs_and_math": "Computer Science", "education": "Education", "engineering": "Engineering",
    "health": "Health Sciences", "humanities_social": "Humanities & Social Sciences",
    "art": "Humanities & Social Sciences", "life_natural_sci": "Life & Natural Sciences",
    "physical_math": "Physical Sciences & Math",
}
import glob
import re

cat_to_macro = {}
for p in glob.glob(os.path.join(ROOT, "data", "majors", "*.yaml")):
    t = open(p).read()
    c = re.search(r"^- category: (.+)$", t, re.M)
    m = re.search(r"^  macro_category: (.+)$", t, re.M)
    if c and m:
        cat_to_macro[c.group(1).strip()] = m.group(1).strip()

repo = {}
with open(os.path.join(ROOT, "data", "degrees", "degrees_awarded.tsv"), newline="") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        macro = cat_to_macro.get(r["major_category"])
        if macro in MACRO:
            repo[r["cip_code"]] = MACRO[macro]

degs = dict(grad)
disagree = [(c, repo[c], classify(c), degs.get(c, 0))
            for c in repo if c in degs and repo[c] != classify(c)]
agree = sum(degs.get(c, 0) for c in repo if c in degs and repo[c] == classify(c))
comparable = agree + sum(d for *_, d in disagree)
print(f"  {len(repo)} CIPs comparable; agreement on {100*agree/comparable:.1f}% of graduate degrees")
print("  largest disagreements (repo taxonomy -> this crosswalk):")
for c, a, b, n in sorted(disagree, key=lambda x: -x[3])[:12]:
    print(f"    {c}  {n:>7,}  {a} -> {b}")

print()
if failures:
    print(f"FAILED: {len(failures)} check(s)")
    sys.exit(1)
print("All checks passed.")
