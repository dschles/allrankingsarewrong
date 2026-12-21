#!/usr/bin/env python3
"""Merge reports/cip_codes_absent_from_file.tsv into the three major masters.

The report already carries data/degrees/degrees_awarded.tsv's columns, so its rows go into
that file as they stand. major_earnings.tsv and major_applications.tsv are joined
to it positionally, row for row, so they receive a matching row each: the shared key
columns (plus school_name for applications) filled in and every other cell blank, which is what those files already
use where a figure is unknown.

Rows whose (unitid, cip_code) is already listed are skipped, so re-running is
safe. Afterwards scripts/sort_tsvs.py runs to put all three files back into the
canonical order -- by college, then school_name, then cip_code -- which is what
puts the merged rows in their right places rather than at the end.

Note that this empties the report: once these cip_codes are in the file,
scripts/build_degrees_2025.py has nothing left to flag.

Usage:  python3 scripts/merge_absent_cips.py
"""
import csv

import sort_tsvs

REPORT_TSV = "reports/cip_codes_absent_from_file.tsv"
MAJOR_TSVS = [f"data/degrees/{name}" for name in sort_tsvs.MAJOR_TSVS]
KEYS = sort_tsvs.MAJOR_KEYS


def read(path):
    with open(path, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        return next(r), list(r)


def write(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n",
                       quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(header)
        w.writerows(rows)


def main():
    report_header, report_rows = read(REPORT_TSV)
    files = [read(p) for p in MAJOR_TSVS]
    degrees_header, degrees_rows = files[0]
    assert [c for c in report_header if c != "school_name"] == degrees_header, \
        f"{REPORT_TSV} does not have {MAJOR_TSVS[0]}'s columns"
    counts = {len(rows) for _, rows in files}
    assert len(counts) == 1, f"the major masters disagree on row count: {counts}"

    idx = {c: i for i, c in enumerate(degrees_header)}
    listed = {(r[idx["unitid"]], r[idx["cip_code"]]) for r in degrees_rows}
    report_idx = {c: i for i, c in enumerate(report_header)}
    new = [r for r in report_rows if (r[report_idx["unitid"]], r[report_idx["cip_code"]]) not in listed]
    if not new:
        print(f"nothing to merge: every row of {REPORT_TSV} is already listed")
        return

    assert "school_name" in report_idx, "Rebuild the report to include schools for new application rows"
    for path, (header, rows) in zip(MAJOR_TSVS, files):
        columns = set(degrees_header) if path == MAJOR_TSVS[0] else set(KEYS + ["school_name"])
        rows.extend([[row[report_idx[c]] if c in columns else "" for c in header] for row in new])
        write(path, header, rows)
        print(f"Wrote {path}: {len(rows)} rows (+{len(new)})")

    sort_tsvs.main()


if __name__ == "__main__":
    main()
