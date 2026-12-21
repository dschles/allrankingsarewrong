#!/usr/bin/env python3
"""Build data/colleges/colleges_pca.tsv for Most Similar Schools.

Two principal-component spaces over the ranking builder's criteria, from the
builder's own payload (/rankings/data on a running server, or a saved copy):

  academics_1..10   Majors, Research, Outcomes, Popular Rankings and Brand
                    Prestige criteria, plus selectivity, testing and the academic
                    Student Experience criteria (breadth, class size, faculty
                    ratio, study abroad, specialized colleges).
  experience_1..10  Everything else: Demographics, Location, Institutional,
                    Safety, Sports, the rest of Student Experience, and the
                    cost and admissions-policy criteria.

Each criterion is percentile-normalized (0–1, ties averaged) and a missing
value is imputed at the midpoint, 0.5. Criteria with no values are dropped.
The matrix is centered, not scaled, and the ten leading components kept.

    python3 scripts/build_pca.py [URL-or-path]   default http://127.0.0.1:8080/rankings/data
"""
import json
import sys
import urllib.request

import numpy as np
from scipy.stats import rankdata

OUT = "data/colleges/colleges_pca.tsv"
COMPONENTS = 10
ACADEMIC_GROUPS = {"Majors", "Research", "Outcomes", "Popular Rankings", "Brand Prestige"}
ACADEMIC_KEYS = {
    "selectivity", "acceptance_rate", "regular_decision_yield", "early_decision_advantage",
    "median_published_sat", "median_inferred_sat", "test_submit_pct",
    "academic_breadth", "student_to_faculty_ratio", "median_class_size", "study_abroad", "specialized_penalty",
}


def load(source):
    if source.startswith("http"):
        with urllib.request.urlopen(source) as response:
            return json.load(response)
    with open(source) as handle:
        return json.load(handle)


def scores(colleges, keys):
    matrix = np.full((len(colleges), len(keys)), np.nan)
    for i, college in enumerate(colleges):
        for j, key in enumerate(keys):
            value = college["values"].get(key)
            if value is not None:
                matrix[i, j] = value
    matrix = matrix[:, np.isfinite(matrix).any(axis=0)]
    percentiles = np.full_like(matrix, 0.5)
    for j in range(matrix.shape[1]):
        observed = np.isfinite(matrix[:, j])
        if observed.sum() > 1:
            percentiles[observed, j] = (rankdata(matrix[observed, j]) - 1) / (observed.sum() - 1)
    centered = percentiles - percentiles.mean(axis=0)
    u, s, _ = np.linalg.svd(centered, full_matrices=False)
    explained = s[:COMPONENTS] ** 2 / (s ** 2).sum() * 100
    return u[:, :COMPONENTS] * s[:COMPONENTS], matrix.shape[1], explained


def main():
    data = load(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/rankings/data")
    colleges = sorted(data["colleges"], key=lambda c: c["unitid"])
    academic = [c["key"] for c in data["criteria"] if c["group"] in ACADEMIC_GROUPS or c["key"] in ACADEMIC_KEYS]
    experience = [c["key"] for c in data["criteria"] if c["group"] not in ACADEMIC_GROUPS and c["key"] not in ACADEMIC_KEYS]
    sets = [("academics", academic), ("experience", experience)]
    results = []
    for label, keys in sets:
        pcs, used, explained = scores(colleges, keys)
        results.append(pcs)
        print(f"{label}: {used} criteria, explained % {np.round(explained, 2).tolist()}", file=sys.stderr)
    categories = dict(data["categories"])
    with open(OUT, "w") as out:
        out.write("\t".join(["unitid", "name", "category"] + [f"{label}_{i}" for label, _ in sets for i in range(1, COMPONENTS + 1)]) + "\n")
        for i, college in enumerate(colleges):
            values = [f"{v:.5f}" for pcs in results for v in pcs[i]]
            out.write("\t".join([str(college["unitid"]), college["name"], categories.get(college["category"], "")] + values) + "\n")
    print(f"wrote {OUT}: {len(colleges)} colleges", file=sys.stderr)


if __name__ == "__main__":
    main()
