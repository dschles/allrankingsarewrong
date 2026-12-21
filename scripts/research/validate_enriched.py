#!/usr/bin/env python3
"""Validates colleges_research_enriched_2024.tsv against colleges_research.tsv and the category tables.

Two things matter most. First, the 16 original columns must survive byte for
byte -- the enriched file adds, it never edits. Second, empty and zero must keep
their distinct meanings: an institution absent from a source must not acquire
zeros, and a HERD short-form reporter must not acquire zeros in the six
categories its form cannot express.

Run after build_enriched.py. Exits nonzero if any check fails.
"""
import csv
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
DATA = os.path.join(ROOT, "data_sources", "research")
BASE = os.path.join(ROOT, "data", "colleges", "colleges_research.tsv")
PRIMARY = os.path.join(ROOT, "data", "colleges")
CATEGORIES = ["Agriculture & Food Science", "Business & Economics", "Computer Science",
              "Education", "Engineering", "Health Sciences", "Humanities & Social Sciences",
              "Life & Natural Sciences", "Physical Sciences & Math"]
SHORT_OK = {"computer_science", "engineering", "physical_sciences_math"}
failures = []


def check(ok, msg):
    print(f"  {'PASS' if ok else 'FAIL'}  {msg}")
    if not ok:
        failures.append(msg)


def raw(name):
    with open(os.path.join(DATA, name), newline="") as f:
        return [ln.rstrip("\n").split("\t") for ln in f]


def load(name):
    with open(os.path.join(DATA, name), newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


ENRICHED = os.path.join(PRIMARY, "colleges_research_enriched_2024.tsv")
enr_raw, base_raw = raw(ENRICHED), raw(BASE)
enr = load(ENRICHED)

print("== shape ==")
check(len(enr_raw) == len(base_raw), f"same row count as colleges_research.tsv ({len(base_raw) - 1} data rows)")

print()
print("== the original 16 columns are untouched ==")
n = len(base_raw[0])
check(enr_raw[0][:n] == base_raw[0], "header of the first 16 columns is identical")
diff = [i for i in range(1, len(base_raw)) if enr_raw[i][:n] != base_raw[i]]
check(not diff, f"all data rows identical across the first 16 columns ({len(diff)} differ)")
check([r[0] for r in enr_raw[1:]] == [r[0] for r in base_raw[1:]],
      "row order preserved")

print()
print("== empty vs zero ==")
hcols = [c for c in enr[0] if c.startswith("herd2024_") and c not in ("herd2024_present", "herd2024_form")]
gcols = [c for c in enr[0] if c.startswith("gss2024_") and c != "gss2024_present"]
icols = [c for c in enr[0] if c.startswith("ipeds2024_") and c != "ipeds2024_present"]

for label, flag, cols in [("HERD", "herd2024_present", hcols), ("GSS", "gss2024_present", gcols),
                          ("IPEDS", "ipeds2024_present", icols)]:
    absent = [r for r in enr if r[flag] == "0"]
    leaked = [r for r in absent if any(r[c] != "" for c in cols)]
    check(not leaked, f"{label}: all {len(absent)} absent institutions are empty, not zero "
                      f"({len(leaked)} leaked a value)")
    present = [r for r in enr if r[flag] == "1"]
    blank = [r for r in present if all(r[c] == "" for c in cols)]
    check(not blank, f"{label}: none of the {len(present)} present institutions are entirely empty "
                     f"({len(blank)} blank)")

shorts = [r for r in enr if r["herd2024_form"] == "short"]
bad = [r for r in shorts
       if any(r[c] != "" for c in hcols if not any(c.startswith(f"herd2024_{s}_") for s in SHORT_OK))]
check(not bad, f"HERD short form: all {len(shorts)} reporters are empty in the 6 categories "
               f"their form cannot express ({len(bad)} bad)")
bad = [r for r in shorts if any(
    r[c] != "" for c in hcols
    if any(c.startswith(f"herd2024_{s}_") for s in SHORT_OK)
    and not c.endswith(("_grand_total", "_fed_total", "_nonfed_total")))]
check(not bad, f"HERD short form: no invented agency detail ({len(bad)} bad)")

check(not [c for c in gcols if "_education_" in c],
      "GSS has no Education columns at all, since GSS does not survey it")

print()
print("== values round-trip from the category tables ==")
for name, prefix, keycol in [("herd_2024_category.tsv", "herd2024", "grand_total"),
                             ("gss_2024_category.tsv", "gss2024", "grad_students"),
                             ("ipeds_2024_category.tsv", "ipeds2024", "masters_degrees")]:
    long_tot, wide_tot = 0, 0
    slug = {c: c.lower().replace(" & ", "_").replace(" ", "_") for c in CATEGORIES}
    slug["Agriculture & Food Science"] = "agriculture_food_science"
    slug["Physical Sciences & Math"] = "physical_sciences_math"
    for r in load(name):
        long_tot += int(r[keycol]) if r[keycol] not in ("", None) else 0
    for r in enr:
        for c in CATEGORIES:
            col = f"{prefix}_{slug[c]}_{keycol}"
            if col in r and r[col] not in ("", None):
                wide_tot += int(r[col])
    check(long_tot == wide_tot,
          f"{prefix}_*_{keycol}: {wide_tot:,} in the wide file == {long_tot:,} in the long table")

jhu = [r for r in enr if r["unitid"] == "162928"][0]
tot = sum(int(jhu[c]) for c in hcols if c.endswith("_grand_total") and jhu[c] != "")
check(tot == 4078940, f"Johns Hopkins HERD grand totals sum to {tot:,} (expected 4,078,940)")

print()
print("== regenerable ==")
before = open(ENRICHED, "rb").read()
subprocess.run([sys.executable, os.path.join(HERE, "build_enriched.py")],
               capture_output=True, check=True)
after = open(ENRICHED, "rb").read()
check(before == after, "rebuilding reproduces the file byte for byte")

print()
print("== column census ==")
print(f"  {len(enr[0])} columns: 16 original + {len(hcols)} HERD + {len(gcols)} GSS "
      f"+ {len(icols)} IPEDS + 3 flags + 1 form")
for label, flag in [("HERD", "herd2024_present"), ("GSS", "gss2024_present"),
                    ("IPEDS", "ipeds2024_present")]:
    print(f"  {label:<6} present for {sum(1 for r in enr if r[flag] == '1'):>3} of {len(enr)}")

print()
if failures:
    print(f"FAILED: {len(failures)} check(s)")
    sys.exit(1)
print("All checks passed.")
