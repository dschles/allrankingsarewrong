#!/usr/bin/env python3
"""Refresh college demographics and enrollment trends from IPEDS EFFY2025.

Source: data/effy2025.csv (IPEDS 12-month enrollment, 2024-25).
Only EFFYALEV=23 is read: full-time, undergraduate, degree/certificate-seeking,
one row per institution. This is NOT a distance-education filter.

IPEDS pools bachelor's, associate's and certificate students under
"undergraduate" here; it does not provide a bachelor's-only enrollment count.

Each pct is that group's count over EFYTOTLT, matching the convention the file
already used: the "unknown race" share is simply not emitted, so the race plus
international columns sum to 1 minus it. `pct_native_american` merges American
Indian / Alaska Native (EFYAIANT) with Native Hawaiian / Pacific Islander
(EFYNHPIT).

Note that EFFY is a 12-month unduplicated headcount, not fall enrollment, so
`undergrads` counts anyone enrolled at any point in the year rather than a
census-date snapshot.

Values are written over the columns in place; the columns this script does not
compute (pct_jewish, pct_muslim, pct_in_state, pct_in_region) are left untouched, as is any
college absent from the 2025 file. Missing source counts are not treated as zero.
The trends parquet retains its historical values and refreshes 2025 enrolled
and first-time counts. Use build_enrollment_trends.py to rebuild 2011–2025.
Re-running is a no-op. The reference database is not rebuilt.

Usage:  uv run scripts/build_demographics_2025.py
"""
# /// script
# requires-python = ">=3.11"
# dependencies = ["polars"]
# ///
import csv
import io
import zipfile
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
EFFY_CSV = ROOT / "data/effy2025.csv"
DEMOGRAPHICS_TSV = ROOT / "data/colleges/colleges_demographics.tsv"
TRENDS_PARQUET = ROOT / "data/other/trends/effy_ft_degree_seeking_ug.parquet"

# Full-time degree/certificate-seeking undergraduates. Level 43 is part-time;
# levels 23 and 43 sum to level 3, the degree-seeking undergraduate total.
EFFY_LEVEL = "23"

# Target column -> the EFFY count columns summed for its numerator; all are
# divided by EFYTOTLT, the undergraduate total.
PCT_COUNTS = {
    "pct_native_american": ["EFYAIANT", "EFYNHPIT"],
    "pct_asian_american": ["EFYASIAT"],
    "pct_african_american": ["EFYBKAAT"],
    "pct_hispanic": ["EFYHISPT"],
    "pct_white": ["EFYWHITT"],
    "pct_mixed": ["EFY2MORT"],
    "pct_international": ["EFYNRALT"],
    "pct_men": ["EFYTOTLM"],
    "pct_women": ["EFYTOTLW"],
}
COUNT_COL = "undergrads"
TREND_COUNTS = {
    "total": ["EFYTOTLT"],
    "native": PCT_COUNTS["pct_native_american"],
    "asian": PCT_COUNTS["pct_asian_american"],
    "black": PCT_COUNTS["pct_african_american"],
    "hispanic": PCT_COUNTS["pct_hispanic"],
    "white": PCT_COUNTS["pct_white"],
    "intl": PCT_COUNTS["pct_international"],
    "men": PCT_COUNTS["pct_men"],
    "women": PCT_COUNTS["pct_women"],
}


def read_source(path=EFFY_CSV, level=EFFY_LEVEL):
    undergrad = {}
    if path == EFFY_CSV and not path.exists():
        # The uploaded CSV may be removed after import; keep the refresh
        # reproducible from the cached official EFFY2025 archive.
        with zipfile.ZipFile(ROOT / "data_sources/ipeds/EFFY2025.zip") as archive:
            member = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
            text = archive.read(member).decode("utf-8-sig")
    else:
        text = Path(path).read_text(encoding="utf-8-sig")
    with io.StringIO(text) as f:
        for row in csv.DictReader(f):
            if row["EFFYALEV"].strip() != level:
                continue
            uid = row["UNITID"]
            if uid in undergrad:
                raise ValueError(f"Duplicate EFFYALEV={level} row for {uid}")
            undergrad[uid] = row
    return undergrad


def count(row, columns):
    """A combined count is missing if any component is blank or suppressed."""
    values = [row[c].strip() for c in columns]
    if any(not v or int(v) < 0 for v in values):
        return None
    return sum(map(int, values))


def update_demographics(undergrad, path=DEMOGRAPHICS_TSV):
    with open(path, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        header = next(r)
        rows = list(r)
    missing = [c for c in [COUNT_COL, *PCT_COUNTS] if c not in header]
    assert not missing, f"{path} is missing {missing}"
    idx = {c: i for i, c in enumerate(header)}

    filled, skipped = 0, []
    for row in rows:
        e = undergrad.get(row[idx["unitid"]])
        total = count(e, ["EFYTOTLT"]) if e else None
        if total is None:
            skipped.append(row[idx["unitid"]])
            continue
        row[idx[COUNT_COL]] = str(total)
        for col, counts in PCT_COUNTS.items():
            numerator = count(e, counts)
            if total > 0 and numerator is not None:
                row[idx[col]] = f"{numerator / total:.4f}"
        filled += 1

    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n",
                       quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(header)
        w.writerows(rows)
    print(f"Wrote {path.name}: refreshed {filled} of {len(rows)} colleges")
    if skipped:
        print(f"  left unchanged (no 2025 data): {', '.join(skipped)}")


def update_trends(undergrad, path=TRENDS_PARQUET, entering=None):
    previous = pl.read_parquet(path)
    updates = []
    for prefix, population in [("", undergrad), ("entering_", entering)]:
        if population is None:
            continue
        for measure, columns in TREND_COUNTS.items():
            key = f"{prefix}{measure}_2025"
            old = previous[key].to_list() if key in previous.columns else [None] * previous.height
            values = []
            for uid, fallback in zip(previous["unitid"], old):
                source = population.get(str(uid))
                value = count(source, columns) if source else None
                values.append(value if value is not None else fallback)
            updates.append(pl.Series(key, values, dtype=pl.Int32))
    result = previous.with_columns(updates)
    result.write_parquet(path)
    print(f"Wrote {path.name}: refreshed 2025 counts for {result.height} colleges; history preserved")


def main():
    undergrad = read_source()
    update_demographics(undergrad)
    update_trends(undergrad, entering=read_source(level="24"))


if __name__ == "__main__":
    main()
