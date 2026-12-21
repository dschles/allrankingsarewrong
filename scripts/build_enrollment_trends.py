#!/usr/bin/env python3
"""Build full-time degree-seeking enrollment and entering-class trends, 2011–2025.

EF2011A–EF2019A provide fall headcounts (EFALEVEL 23 and 24).
EFFY2020–EFFY2025 provide 12-month headcounts (EFFYALEV 23 and 24).
The charts mark the change in reporting period at 2020. Before 2020 EFFY
does not distinguish full-time/degree-seeking students, so it cannot supply
this population. Level 24 is first-time; level 23 includes all years of study.

Uses the existing college universe and does not rebuild reference.duckdb.
Downloads official IPEDS archives into the existing data_sources cache.

    uv run scripts/build_enrollment_trends.py
"""
# /// script
# requires-python = ">=3.11"
# dependencies = ["polars"]
# ///
import os

import polars as pl

try:
    from .build_demographics_2025 import ROOT, TRENDS_PARQUET, TREND_COUNTS, count, read_source
    from .build_financial import ipeds_rows
except ImportError:
    from build_demographics_2025 import ROOT, TRENDS_PARQUET, TREND_COUNTS, count, read_source
    from build_financial import ipeds_rows

YEARS = range(2011, 2026)


def year_counts(rows, year):
    """Key by college and population; never replace missing counts with zero."""
    level_column = "EFALEVEL" if year < 2020 else "EFFYALEV"
    counts = {}
    for row in rows:
        level = row[level_column].strip()
        if level not in ("23", "24"):
            continue
        key = (int(row["UNITID"]), level)
        if key in counts:
            raise ValueError(f"Duplicate enrollment row: {year}, {key}")
        counts[key] = {
            measure: count(row, [c.replace("EFY", "EF") for c in columns] if year < 2020 else columns)
            for measure, columns in TREND_COUNTS.items()
        }
    return counts


def build(previous, sources):
    columns = {"unitid": previous["unitid"]}
    for year in YEARS:
        counts = year_counts(sources[year], year)
        for prefix, level in [("", "23"), ("entering_", "24")]:
            for measure in TREND_COUNTS:
                key = f"{prefix}{measure}_{year}"
                columns[key] = pl.Series(key, [counts.get((uid, level), {}).get(measure)
                                              for uid in previous["unitid"]], dtype=pl.Int32)
    return pl.DataFrame(columns)


def main():
    os.chdir(ROOT)
    sources = {}
    for year in YEARS:
        name = f"EF{year}A" if year < 2020 else f"EFFY{year}"
        if year == 2025:
            # Prefer the user-supplied CSV when present, otherwise its archive.
            sources[year] = [*read_source(level="23").values(), *read_source(level="24").values()]
        else:
            sources[year] = ipeds_rows(name)
        print(f"Read {name}", flush=True)
    previous = pl.read_parquet(TRENDS_PARQUET)
    result = build(previous, sources)
    result.write_parquet(TRENDS_PARQUET)
    print(f"Wrote {TRENDS_PARQUET.name}: {result.height} colleges, 2011–2025, total/men/women and entering class")


if __name__ == "__main__":
    main()
