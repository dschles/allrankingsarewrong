#!/usr/bin/env python3
"""Bring major_earnings.tsv and major_applications.tsv back into line with
data/degrees/degrees_awarded.tsv after that file has been edited by hand.

The three masters are joined positionally, row for row, on their five key columns
(tests/degrees_tsv.rs pins this), so deleting or renaming a degree in
major_degrees.tsv breaks the other two until they are given the same treatment.
This rebuilds them to match, row for row:

  * a degree still present keeps its earnings/application row unchanged;
  * a degree renamed in place -- same unitid and cip_code, new
    major_name -- keeps its row too, with the key columns restated;
  * a degree deleted, typically merged into a sibling, has its row dropped.

Nothing is blended: where a degree was merged into another, the survivor's
earnings and application figures stay exactly as they were, and the merged-away
row's figures are discarded rather than averaged in. Recomputing them is
scripts/build_major_earnings_new.py's job.

Usage:  python3 scripts/resync_major_files.py
"""
import csv
from collections import defaultdict

import sort_tsvs

DEGREES_TSV = f"data/degrees/{sort_tsvs.MAJOR_TSVS[0]}"
SIBLING_TSVS = [f"data/degrees/{name}" for name in sort_tsvs.MAJOR_TSVS[1:]]
KEYS = sort_tsvs.MAJOR_KEYS
# Identity that survives a rename: everything but major_name and major_category.
STABLE = ["unitid", "cip_code"]


def read(path):
    with open(path, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        return next(r), list(r)


def main():
    degrees_header, degrees_rows = read(DEGREES_TSV)
    assert degrees_header[:len(KEYS)] == KEYS, f"{DEGREES_TSV} does not start with {KEYS}"
    want = [row[:len(KEYS)] for row in degrees_rows]

    for path in SIBLING_TSVS:
        header, rows = read(path)
        indices = [header.index(c) for c in KEYS]
        ki = {c: header.index(c) for c in STABLE}

        # Two passes so an exact match always wins over a rename match: the
        # stable key is not unique on its own (a college can list one cip_code
        # under one school more than once).
        by_full, by_stable = defaultdict(list), defaultdict(list)
        for i, row in enumerate(rows):
            by_full[tuple(row[j] for j in indices)].append(i)
            by_stable[tuple(row[ki[c]] for c in STABLE)].append(i)

        taken, matched = set(), [None] * len(want)
        for n, key in enumerate(want):
            pool = by_full.get(tuple(key))
            while pool:
                i = pool.pop(0)
                if i not in taken:
                    taken.add(i)
                    matched[n] = i
                    break
        renamed = 0
        for n, key in enumerate(want):
            if matched[n] is not None:
                continue
            pool = by_stable.get(tuple(key[KEYS.index(c)] for c in STABLE), [])
            while pool:
                i = pool.pop(0)
                if i not in taken:
                    taken.add(i)
                    matched[n] = i
                    renamed += 1
                    break

        missing = [want[n] for n, i in enumerate(matched) if i is None]
        assert not missing, (
            f"{path}: {len(missing)} degree(s) have no row to carry over, "
            f"first {missing[:3]}")

        # Restate the key columns from major_degrees.tsv so renames propagate.
        out = []
        for key, i in zip(want, matched):
            row = list(rows[i])
            for j, value in zip(indices, key):
                row[j] = value
            out.append(row)
        with open(path, "w", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n",
                           quoting=csv.QUOTE_NONE, quotechar=None)
            w.writerow(header)
            w.writerows(out)
        print(f"Wrote {path}: {len(out)} rows "
              f"(dropped {len(rows) - len(out)}, renamed {renamed})")


if __name__ == "__main__":
    main()
