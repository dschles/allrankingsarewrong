#!/usr/bin/env python3
"""Emits data/colleges/colleges_research_categories.tsv, the flat file the reference DB loads.

One row per unitid x research area, carrying only what the college page's
Research tab renders. The nine categories map 1:1 onto the macro-category keys
the site already uses for its colours and labels, so the file stores the key and
lets macro_category_label() supply the display name.

This unpivots colleges_research_enriched_2024.tsv rather than re-reading the three
category tables, so the empty-versus-zero distinction validated there carries
through unchanged: empty means the source does not report it and loads as NULL,
zero means the institution reported and the figure was nil.

Run after build_enriched.py.
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
DATA = os.path.join(ROOT, "data", "colleges")
OUT = os.path.join(DATA, "colleges_research_categories.tsv")

# macro-category key -> the slug build_enriched.py used in its column names.
AREAS = [("agriculture", "agriculture_food_science"), ("business_finance", "business_economics"),
         ("cs_and_math", "computer_science"), ("education", "education"),
         ("engineering", "engineering"), ("health", "health_sciences"),
         ("humanities_social", "humanities_social_sciences"),
         ("life_natural_sci", "life_natural_sciences"),
         ("physical_math", "physical_sciences_math")]

# output column -> source column, as "<prefix>_<slug>_<measure>"
MEASURES = [("expenditure_k", "herd2024", "grand_total"), ("federal_k", "herd2024", "fed_total"),
            ("business_k", "herd2024", "business"),
            ("phds", "ipeds2024", "doctoral_research_degrees"),
            ("masters", "ipeds2024", "masters_degrees"),
            ("doctoral_students", "gss2024", "doctoral_students"),
            ("postdocs", "gss2024", "postdocs")]

with open(os.path.join(DATA, "colleges_research_enriched_2024.tsv"), newline="") as f:
    enriched = list(csv.DictReader(f, delimiter="\t"))

rows = []
for r in enriched:
    for key, slug in AREAS:
        # GSS has no Education columns at all, so those measures are absent
        # rather than empty; .get keeps them NULL instead of raising.
        vals = [r.get(f"{prefix}_{slug}_{m}", "") for _, prefix, m in MEASURES]
        if any(v != "" for v in vals):
            rows.append([r["unitid"], key] + vals)

with open(OUT, "w", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(["unitid", "macro_key"] + [c for c, _, _ in MEASURES])
    w.writerows(rows)
print(f"  data/colleges/colleges_research_categories.tsv   {len(rows)} rows "
      f"({len({r[0] for r in rows})} institutions)")
