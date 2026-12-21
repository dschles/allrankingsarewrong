#!/usr/bin/env python3
"""Pivots the three category tables into one wide file alongside colleges_research.tsv.

Writes data/colleges/colleges_research_enriched_2024.tsv: colleges_research.tsv's 16 columns copied verbatim,
followed by HERD, GSS and IPEDS columns per category, plus a presence flag for
each source.

Empty means unknown, and zero means measured zero. The two are never conflated:

  * source absent for the institution        -> every column of that source empty
  * source present, category not reported    -> 0, because the institution did
                                                report and this field was nil
  * HERD short form, category not derivable  -> empty, since the form fuses it
                                                into a broader field
  * GSS Education                            -> no columns at all; GSS does not
                                                survey it

Run after build_category_tables.py; validated by validate_enriched.py.
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
DATA = os.path.join(ROOT, "data_sources", "research")
BASE = os.path.join(ROOT, "data", "colleges", "colleges_research.tsv")
PRIMARY = os.path.join(ROOT, "data", "colleges")

CATEGORIES = ["Agriculture & Food Science", "Business & Economics", "Computer Science",
              "Education", "Engineering", "Health Sciences", "Humanities & Social Sciences",
              "Life & Natural Sciences", "Physical Sciences & Math"]
SLUG = {"Agriculture & Food Science": "agriculture_food_science",
        "Business & Economics": "business_economics", "Computer Science": "computer_science",
        "Education": "education", "Engineering": "engineering",
        "Health Sciences": "health_sciences",
        "Humanities & Social Sciences": "humanities_social_sciences",
        "Life & Natural Sciences": "life_natural_sciences",
        "Physical Sciences & Math": "physical_sciences_math"}

# Categories the HERD short form can express on its own; the rest are fused into
# "Life sciences, all", "Social sciences, all" and "Non-S&E, all".
SHORT_OK = {"Computer Science", "Engineering", "Physical Sciences & Math"}
# GSS surveys science, engineering and selected health fields only.
GSS_CATEGORIES = [c for c in CATEGORIES if c != "Education"]


def load(name):
    with open(os.path.join(DATA, name), newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


with open(BASE, newline="") as f:
    base = list(csv.DictReader(f, delimiter="\t"))
base_cols = list(base[0])
herd = {(r["unitid"], r["category"]): r for r in load("herd_2024_category.tsv")}
gss = {(r["unitid"], r["category"]): r for r in load("gss_2024_category.tsv")}
ipeds = {(r["unitid"], r["category"]): r for r in load("ipeds_2024_category.tsv")}

HERD_M = [c for c in load("herd_2024_category.tsv")[0]
          if c not in ("unitid", "category", "herd_form")]
GSS_M = [c for c in load("gss_2024_category.tsv")[0]
         if c not in ("unitid", "category", "gss_coverage")]
IPEDS_M = [c for c in load("ipeds_2024_category.tsv")[0] if c not in ("unitid", "category")]

herd_form = {u: r["herd_form"] for (u, _), r in herd.items()}
herd_present = {u for u, _ in herd}
gss_present = {u for u, _ in gss}
ipeds_present = {u for u, _ in ipeds}

header = list(base_cols)
header += ["herd2024_present", "herd2024_form"]
for c in CATEGORIES:
    header += [f"herd2024_{SLUG[c]}_{m}" for m in HERD_M]
header += ["gss2024_present"]
for c in GSS_CATEGORIES:
    header += [f"gss2024_{SLUG[c]}_{m}" for m in GSS_M]
header += ["ipeds2024_present"]
for c in CATEGORIES:
    header += [f"ipeds2024_{SLUG[c]}_{m}" for m in IPEDS_M]

rows = []
for b in base:
    u = b["unitid"]
    out = [b[c] for c in base_cols]

    has_herd = u in herd_present
    form = herd_form.get(u, "")
    out += ["1" if has_herd else "0", form]
    for c in CATEGORIES:
        r = herd.get((u, c))
        for m in HERD_M:
            if r is not None:
                out.append(r[m])                      # already blank where short form omits detail
            elif not has_herd:
                out.append("")                        # institution not in HERD at all
            elif form == "short" and c not in SHORT_OK:
                out.append("")                        # fused into a broader field, not zero
            elif form == "short" and m not in ("grand_total", "fed_total", "nonfed_total"):
                out.append("")                        # short form reports no agency detail
            else:
                out.append("0")                       # reported, and nil in this category

    out += ["1" if u in gss_present else "0"]
    for c in GSS_CATEGORIES:
        r = gss.get((u, c))
        for m in GSS_M:
            out.append(r[m] if r is not None else ("0" if u in gss_present else ""))

    out += ["1" if u in ipeds_present else "0"]
    for c in CATEGORIES:
        r = ipeds.get((u, c))
        for m in IPEDS_M:
            out.append(r[m] if r is not None else ("0" if u in ipeds_present else ""))
    rows.append(out)

path = os.path.join(PRIMARY, "colleges_research_enriched_2024.tsv")
with open(path, "w", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
print(f"  colleges_research_enriched_2024.tsv   {len(rows)} rows x {len(header)} columns")
print(f"    {len(base_cols)} carried over from colleges_research.tsv")
print(f"    {len(CATEGORIES) * len(HERD_M)} HERD + {len(GSS_CATEGORIES) * len(GSS_M)} GSS "
      f"+ {len(CATEGORIES) * len(IPEDS_M)} IPEDS + 3 presence flags + 1 form")
