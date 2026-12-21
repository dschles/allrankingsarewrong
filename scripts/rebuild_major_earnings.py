#!/usr/bin/env python3
"""Regenerate the adjusted earnings prediction in
data/degrees/degrees_earnings.tsv.

This is separate from scripts/build_rankings.py and is not run by it. Run it
when the College Scorecard, Census PSEO or BEA publish a new release, or when
the method changes; then run scripts/build_rankings.py to carry the new
earnings into rankings.

It needs three source files that are too large for the repo. They are fetched
into data_sources/major_earnings/ (gitignored) under these names:

    Most-Recent-Cohorts-Field-of-Study.csv   College Scorecard, field of study
        The zip linked from https://collegescorecard.ed.gov/data/ as
        "Most-Recent-Cohorts-Field-of-Study_<date>.zip". The link carries the
        release date, so the script reads the page to find it.
    pseof_all.csv.gz                         Census PSEO graduate flows
        https://lehd.ces.census.gov/data/pseo/latest_release/all/pseof_all.csv.gz
        Kept compressed (about 200 MB; 3.4 GB unpacked).
    MARPP_MSA.csv                            BEA metro Regional Price Parities
        MARPP_MSA_<years>.csv inside https://apps.bea.gov/regional/zip/MARPP.zip

A file already in that folder is used as it is. Delete it to fetch the current
release, or put a file there by hand under the name above if a download fails.

Steps:
    1. build_major_earnings_new.py  Scorecard earnings, metro price levels and
                                    PSEO flows -> adj_earn_5yr
    2. generate_all_data.py         the model's feature table, written to a
                                    temporary folder
    3. impute_adj_earnings.py       random forest fills the blank adj_earn_5yr
    4. rebuild_roi.py               ROI columns from the filled earnings

Requires duckdb, numpy and scikit-learn:  pip install duckdb numpy scikit-learn

Usage:  python3 scripts/rebuild_major_earnings.py
"""
import os
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile

import build_major_earnings_new as build
import generate_all_data
import impute_adj_earnings
import rebuild_roi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCORECARD_PAGE = "https://collegescorecard.ed.gov/data/"
SCORECARD_LINK = r'https://[^"\']+/Most-Recent-Cohorts-Field-of-Study_\d+\.zip'
SCORECARD_MEMBER = r"Most-Recent-Cohorts-Field-of-Study\.csv$"
PSEO_URL = "https://lehd.ces.census.gov/data/pseo/latest_release/all/pseof_all.csv.gz"
MARPP_URL = "https://apps.bea.gov/regional/zip/MARPP.zip"
MARPP_MEMBER = r"MARPP_MSA_[\d_]+\.csv$"


def open_url(url):
    # BEA refuses the default urllib user agent.
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(request, timeout=120)


def download(url, dest):
    print(f"Downloading {url}")
    with open_url(url) as response, open(dest + ".part", "wb") as f:
        shutil.copyfileobj(response, f)
    os.replace(dest + ".part", dest)


def download_member(url, member, dest):
    """Download a zip and keep the one member whose name matches `member`."""
    download(url, dest + ".zip")
    with zipfile.ZipFile(dest + ".zip") as z:
        name = next(n for n in z.namelist() if re.search(member, n))
        with z.open(name) as src, open(dest, "wb") as f:
            shutil.copyfileobj(src, f)
    os.remove(dest + ".zip")


def scorecard_url():
    with open_url(SCORECARD_PAGE) as response:
        page = response.read().decode("utf-8", "replace")
    return re.search(SCORECARD_LINK, page).group(0)


def fetch_inputs():
    os.makedirs(os.path.dirname(build.SCORECARD_CSV), exist_ok=True)
    fetchers = [
        (build.SCORECARD_CSV, SCORECARD_PAGE,
         lambda dest: download_member(scorecard_url(), SCORECARD_MEMBER, dest)),
        (build.FLOWS_CSV, PSEO_URL, lambda dest: download(PSEO_URL, dest)),
        (build.MARPP_CSV, MARPP_URL,
         lambda dest: download_member(MARPP_URL, MARPP_MEMBER, dest)),
    ]
    for dest, source, fetch in fetchers:
        if os.path.exists(dest):
            print(f"Using {dest}")
            continue
        try:
            fetch(dest)
        except (OSError, AttributeError, StopIteration, zipfile.BadZipFile) as e:
            sys.exit(f"Could not fetch {dest} ({e!r}).\n"
                     f"Get it from {source} and save it as {dest}; "
                     f"the docstring of this script says which file.")


def main():
    os.chdir(ROOT)
    fetch_inputs()

    build.main()

    # The model trains on every column of the joined degrees table, not the
    # short projection generate_all_data.py writes by default.
    with tempfile.TemporaryDirectory() as tmp:
        generate_all_data.OUT_COLLEGES = os.path.join(tmp, "all_data_colleges.tsv")
        generate_all_data.OUT_DEGREES = os.path.join(tmp, "all_data_degrees.tsv")
        generate_all_data.DEGREES_OUT_COLS = None
        generate_all_data.main()
        impute_adj_earnings.ALL_DATA = generate_all_data.OUT_DEGREES
        impute_adj_earnings.main()

    rebuild_roi.main()


if __name__ == "__main__":
    main()
