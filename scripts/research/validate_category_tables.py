#!/usr/bin/env python3
"""Validates the three long-format category tables against their sources.

The strongest check is the HERD one: for every standard-form institution, the
nine categories' grand_total plus the unclassified residual already sitting in
colleges_research.tsv must equal that institution's total HERD expenditure to the dollar.
That ties the rebuilt tables back to a number established in step 2.

Run after build_category_tables.py. Exits nonzero if any check fails.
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
CATEGORIES = ["Agriculture & Food Science", "Business & Economics", "Computer Science",
              "Education", "Engineering", "Health Sciences", "Humanities & Social Sciences",
              "Life & Natural Sciences", "Physical Sciences & Math"]
failures = []


def check(ok, msg):
    print(f"  {'PASS' if ok else 'FAIL'}  {msg}")
    if not ok:
        failures.append(msg)


def load(name):
    with open(os.path.join(DATA, name), newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def num(v):
    return int(v) if v not in ("", None) else None


herd = load("herd_2024_category.tsv")
gss = load("gss_2024_category.tsv")
ipeds = load("ipeds_2024_category.tsv")
with open(BASE, newline="") as f:
    mine = {r["unitid"]: r for r in csv.DictReader(f, delimiter="\t")}
con = duckdb.connect()

print("== shape ==")
for name, rows in [("herd", herd), ("gss", gss), ("ipeds", ipeds)]:
    bad = sorted({r["category"] for r in rows} - set(CATEGORIES))
    check(not bad, f"{name}: every category is one of the 9{bad or ''}")
    stray = sorted({r["unitid"] for r in rows} - set(mine))
    check(not stray, f"{name}: every unitid is in colleges_research.tsv{stray[:5] if stray else ''}")
    dupes = len(rows) - len({(r["unitid"], r["category"]) for r in rows})
    check(dupes == 0, f"{name}: unitid x category is unique ({dupes} duplicates)")

print()
print("== HERD internal consistency ==")
std = [r for r in herd if r["herd_form"] == "standard"]
AG = ["dod", "doe", "hhs", "nasa", "nsf", "usda", "fed_other"]
SO = ["business", "nonprofit", "state_local", "institutional", "nonfed_other"]
bad = [r for r in std if num(r["grand_total"]) != num(r["fed_total"]) + num(r["nonfed_total"])]
check(not bad, f"grand_total == fed_total + nonfed_total for all {len(std)} standard rows ({len(bad)} bad)")
bad = [r for r in std if num(r["fed_total"]) != sum(num(r[a]) for a in AG)]
check(not bad, f"fed_total == sum of the 7 agencies ({len(bad)} bad)")
bad = [r for r in std if num(r["nonfed_total"]) != sum(num(r[s]) for s in SO)]
check(not bad, f"nonfed_total == sum of the 5 nonfederal sources ({len(bad)} bad)")

shrt = [r for r in herd if r["herd_form"] == "short"]
leaked = [r for r in shrt if any(r[c] != "" for c in AG + SO)]
check(not leaked, f"short-form rows carry no invented agency detail ({len(leaked)} leaked)")
cats = sorted({r["category"] for r in shrt})
check(cats == ["Computer Science", "Engineering", "Physical Sciences & Math"],
      f"short form yields only its 3 derivable categories: {cats}")

print()
print("== HERD ties back to colleges_research.tsv ==")
# colleges_research.tsv's columns sum to HERD's 09K. The residual the category tables
# omit is 09I + 09J08 -- NOT research_other, which is 09I + 09J09 and so also
# swallows 09J01-09J07 (business, education, humanities, law, social work,
# arts). Those seven are inside the nine categories, so the residual has to come
# from HERD itself.
COLS = [c for c in mine[next(iter(mine))] if c.startswith("expenditures_")] + ["research_other"]
inst_map = {r["herd_inst_id"]: r["unitid"] for r in csv.DictReader(
    [ln for ln in open(os.path.join(XW, "herd_inst_map.tsv")).read().split("\n")
     if not ln.startswith("##")], delimiter="\t") if r.get("herd_inst_id")}
residual = {}
for inst_id, u, q, v in con.execute(f"""SELECT inst_id, ipeds_unitid, questionnaire_no,
        TRY_CAST(data AS BIGINT) FROM read_csv('{SRC}/herd2024.csv', all_varchar=true)
        WHERE questionnaire_no IN ('09I','11I','09J08','11J08') AND "column" = 'Total'""").fetchall():
    unitid = (u or "").strip() or inst_map.get(inst_id)
    if unitid and v:
        residual[unitid] = residual.get(unitid, 0) + v

by_unitid = {}
for r in std:
    by_unitid[r["unitid"]] = by_unitid.get(r["unitid"], 0) + num(r["grand_total"])
merged = {"126562"}          # deliberately merged in herd_inst_map.tsv, so it will not tie
mismatch = []
for u, total in by_unitid.items():
    if u in merged:
        continue
    want = sum(int(mine[u][c] or 0) for c in COLS) - residual.get(u, 0)
    if total != want:
        mismatch.append((u, mine[u]["university_name"], total, want))
check(not mismatch,
      f"9 categories + unclassified residual == colleges_research.tsv total for all "
      f"{len(by_unitid) - len(merged)} standard-form institutions ({len(mismatch)} off)")
for u, n, got, want in mismatch[:5]:
    print(f"         {u} {n[:40]:<40} {got:>12,} vs {want:>12,}")

jhu = sum(num(r["grand_total"]) for r in herd if r["unitid"] == "162928")
check(jhu + residual["162928"] == 4129264,
      f"Johns Hopkins: {jhu:,} across 9 categories + {residual['162928']:,} unclassified = "
      f"{jhu + residual['162928']:,} (expected 4,129,264)")

print()
print("== GSS ==")
bad = [r for r in gss if num(r["masters_students"]) + num(r["doctoral_students"]) != num(r["grad_students"])]
check(not bad, f"masters + doctoral == grad_students ({len(bad)} bad of {len(gss)})")
bad = [r for r in gss if num(r["ft_students"]) + num(r["pt_students"]) != num(r["grad_students"])]
check(not bad, f"full-time + part-time == grad_students ({len(bad)} bad)")
check(not [r for r in gss if r["category"] == "Education"],
      "Education is absent, as GSS does not cover it")
cov = {r["category"]: r["gss_coverage"] for r in gss}
check(cov.get("Business & Economics") == "partial" and
      cov.get("Humanities & Social Sciences") == "partial",
      f"the two partial categories are marked as such "
      f"(business={cov.get('Business & Economics')}, hss={cov.get('Humanities & Social Sciences')})")

print()
print("== IPEDS ties back to the raw file ==")
ids = ",".join(f"'{u}'" for u in mine)
raw = con.execute(f"""SELECT AWLEVEL, sum(TRY_CAST(CTOTALT AS INT))
    FROM read_csv('{SRC}/C2024_a.csv', all_varchar=true)
    WHERE CIPCODE <> '99' AND MAJORNUM = '1' AND AWLEVEL IN ('7','17','18')
      AND UNITID IN ({ids}) GROUP BY 1""").fetchall()
raw = dict(raw)
built = {"7": sum(num(r["masters_degrees"]) for r in ipeds),
         "17": sum(num(r["doctoral_research_degrees"]) for r in ipeds),
         "18": sum(num(r["doctoral_professional_degrees"]) for r in ipeds)}
for aw, label in [("7", "master's"), ("17", "research doctorates"), ("18", "professional doctorates")]:
    lost = raw[aw] - built[aw]
    pct = 100 * lost / raw[aw]
    check(pct < 1.5, f"{label}: {built[aw]:,} of {raw[aw]:,} classified "
                     f"({lost:,} unclassified, {pct:.1f}%)")

print()
print(f"== coverage of the {len(mine)} ==")
for name, rows in [("HERD", herd), ("GSS", gss), ("IPEDS", ipeds)]:
    n = len({r["unitid"] for r in rows})
    print(f"  {name:<6} {n:>3} of {len(mine)} institutions ({len(mine) - n} absent)")
n_short = len({r["unitid"] for r in shrt})
print(f"  of which HERD short form: {n_short} (3 of 9 categories only)")

print()
if failures:
    print(f"FAILED: {len(failures)} check(s)")
    sys.exit(1)
print("All checks passed.")
