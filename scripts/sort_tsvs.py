#!/usr/bin/env python3
"""Reorder the master TSVs in place, into the row order scripts/generate_all_data.py
gives its outputs: the data/colleges/colleges_*.tsv like all_data_colleges.tsv, the four
data/degrees/degrees_*.tsv like all_data_degrees.tsv.

Only row order changes. Every data line is written back byte for byte, and each
header stays on line 1 — no cell is reformatted, added or dropped.

Colleges sort by `college_sort_key` (see colleges_tsv.py); majors follow that
university order, then school_name, cip_code, then major_name. The colleges files are
permuted by unitid, so the ones covering only part of the college set
(colleges_sat.tsv, colleges_special.tsv, colleges_ivies.tsv, colleges_reputation.tsv) land in the same order with the rows
they have. Three files have their own order: colleges_rankings.tsv and
colleges_selectivity.tsv both sort by acceptance_rate ascending, then university_name;
colleges_dates.tsv sorts by its earliest date in any column ascending, then the
college order. The five major masters hold the same rows and each is sorted into the
same key order, so their rows line up positionally afterwards.

Usage:  python3 scripts/sort_tsvs.py            (colleges and majors)
        python3 scripts/sort_tsvs.py colleges   (the colleges files only)
"""
import math
import sys

from colleges_tsv import COLLEGE_TSVS, college_sort_key, read_colleges

COLLEGES_DIR = "data/colleges"
DEGREES_DIR = "data/degrees"

# Colleges files outside COLLEGE_TSVS that still key on unitid, so they can share
# the same row order. colleges_urls.tsv and school_urls.tsv are left alone —
# tests/url_tsvs.rs pins them to their own alphabetical orders.
EXTRA_COLLEGE_TSVS = ["colleges_special.tsv", "colleges_ivies.tsv", "colleges_reputation.tsv"]

# Sorted on their own rather than by category group: by rank, by
# acceptance rate, and by earliest date.
RANKINGS_TSV = "colleges_rankings.tsv"
SELECTIVITY_TSV = "colleges_selectivity.tsv"
DATES_TSV = "colleges_dates.tsv"

MAJOR_TSVS = [
    "degrees_awarded.tsv",
    "degrees_earnings.tsv",
    "degrees_admissions.tsv",
    "degrees_selectivity.tsv",
    "degrees_debt.tsv",
]
MAJOR_KEYS = ["unitid", "university_name", "cip_code", "major_name",
              "major_category"]


def read_lines(data_dir, name):
    """(header line, data lines) — raw, so they can be written back unchanged."""
    path = f"{data_dir}/{name}"
    with open(path, newline="") as f:
        text = f.read()
    assert text.endswith("\n"), f"{path} does not end with a newline"
    lines = text[:-1].split("\n")
    return lines[0], lines[1:]


def reorder(data_dir, names, order):
    """Rewrite each file with its data lines permuted by `order`."""
    for name in names:
        header, body = read_lines(data_dir, name)
        assert len(body) == len(order), \
            f"{data_dir}/{name}: {len(body)} rows, expected {len(order)}"
        with open(f"{data_dir}/{name}", "w", newline="") as f:
            f.write("\n".join([header] + [body[i] for i in order]) + "\n")


def reorder_by_unitid(data_dir, names, uid_order):
    """Rewrite each colleges file with its data lines sorted by `uid_order`
    (unitid → position). Partial files keep only the rows they have; a unitid
    outside the college set sorts to the end, holding its relative order."""
    end = len(uid_order)
    for name in names:
        header, body = read_lines(data_dir, name)
        rows = sorted(body, key=lambda line: uid_order.get(line.split("\t", 1)[0], end))
        with open(f"{data_dir}/{name}", "w", newline="") as f:
            f.write("\n".join([header] + rows) + "\n")


def major_keys():
    """Per file, the five key columns of each row. The five major masters must
    hold the same rows (the same positional join tests/degrees_tsv.rs pins),
    but may arrive in different orders — each is sorted on its own."""
    per_file = []
    for name in MAJOR_TSVS:
        header, body = read_lines(DEGREES_DIR, name)
        indices = [header.split("\t").index(c) for c in MAJOR_KEYS]
        rows = [[row[i] for i in indices] for row in (line.split("\t") for line in body)]
        if per_file:
            assert sorted(rows) == sorted(per_file[0]), \
                f"{DEGREES_DIR}/{name} key columns differ from {MAJOR_TSVS[0]}"
        per_file.append(rows)
    return per_file


def sort_colleges():
    """Reorder the colleges files; returns (unitid → position, files written)."""
    # read_colleges joins the masters on unitid into one wide table.
    col_header, col_rows = read_colleges(COLLEGES_DIR)
    key = college_sort_key(col_header, col_rows)
    col_order = sorted(range(len(col_rows)), key=lambda i: key(col_rows[i]))

    ci = {c: i for i, c in enumerate(col_header)}
    uid_order = {col_rows[i][ci["unitid"]]: pos for pos, i in enumerate(col_order)}
    own_order = {RANKINGS_TSV, SELECTIVITY_TSV, DATES_TSV}
    college_files = [n for n in COLLEGE_TSVS + EXTRA_COLLEGE_TSVS if n not in own_order]
    reorder_by_unitid(COLLEGES_DIR, college_files, uid_order)

    # Both admissions tables use acceptance rate ascending, blanks last.
    def acc_key(row):
        acc = row[ci["acceptance_rate"]].strip()
        return (float(acc) if acc else math.inf, row[ci["university_name"]])

    # ISO dates sort as text. The key is the earliest non-blank date in any
    # column of colleges_dates.tsv; ties keep the college order.
    date_cols = [ci[c] for c in read_lines(COLLEGES_DIR, DATES_TSV)[0].split("\t")[2:]]

    def deadline_key(row):
        dates = [row[i] for i in date_cols if row[i]]
        return (min(dates), uid_order[row[ci["unitid"]]])

    for name, key in ((RANKINGS_TSV, acc_key), (SELECTIVITY_TSV, acc_key),
                      (DATES_TSV, deadline_key)):
        order = sorted(range(len(col_rows)), key=lambda i: key(col_rows[i]))
        reorder_by_unitid(COLLEGES_DIR, [name],
                          {col_rows[i][ci["unitid"]]: pos for pos, i in enumerate(order)})
    return uid_order, len(college_files) + len(own_order)


def main():
    uid_order, n_files = sort_colleges()
    if sys.argv[1:] == ["colleges"]:
        print(f"Sorted {len(uid_order)} colleges across {n_files} files")
        return

    mi = {c: i for i, c in enumerate(MAJOR_KEYS)}
    header, body = read_lines(DEGREES_DIR, "degrees_admissions.tsv")
    columns = header.split("\t")
    schools = {tuple(row[columns.index(c)] for c in MAJOR_KEYS): row[columns.index("school_name")]
               for row in (line.split("\t") for line in body)}
    for name, keys in zip(MAJOR_TSVS, major_keys()):
        maj_order = sorted(
            range(len(keys)),
            key=lambda i: (uid_order.get(keys[i][mi["unitid"]], len(uid_order)),
                           schools[tuple(keys[i])], keys[i][mi["cip_code"]],
                           keys[i][mi["major_name"]]),
        )
        reorder(DEGREES_DIR, [name], maj_order)

    print(f"Sorted {len(uid_order)} colleges across {n_files} files, "
          f"{len(maj_order)} majors across {len(MAJOR_TSVS)} files")


if __name__ == "__main__":
    main()
