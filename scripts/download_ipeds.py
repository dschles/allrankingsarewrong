#!/usr/bin/env python3
"""Download every IPEDS file that scripts/build_financial.py and
scripts/build_fragility.py read, plus WICHE's high-school graduate projections,
into data_sources/ipeds/ (gitignored, about 35 MB).

Both build scripts fetch what they need on first run, so this is only a way to
pull everything up front, or to refill the cache after clearing it. Files
already present are kept; delete a zip to re-download it. NCES serves 2023 and
later files from /ipeds/complete-data-files/ and older ones from
/ipeds/datacenter/data/; `download` tries both.

Usage:  python3 scripts/download_ipeds.py
"""
import os
import sys

sys.path.insert(0, "scripts")
from build_financial import IPEDS_DIR, download  # noqa: E402
from build_fragility import WICHE_FILE, WICHE_URL  # noqa: E402

FILES = [
    # build_financial.py: fiscal 2024 finance and derived finance, fiscal 2023 for prior-year assets,
    # 2023-24 student aid, fall 2022-2024 admissions
    "F2324_F2", "F2324_F1A", "F2223_F2", "F2223_F1A", "DRVF2024", "SFA2324", "ADM2022", "ADM2023", "ADM2024",
    # build_fragility.py: 12-month enrolment, aid and tuition for the 2018-19 baseline, fall retention,
    # derived finance 2021-2023, raw finance for fiscal 2019 and 2020
    "EFFY2019", "EFFY2025", "SFA1819", "IC2018_AY", "IC2023_AY", "EF2019D", "EF2024D",
    "DRVF2021", "DRVF2022", "DRVF2023", "F1920_F2", "F1920_F1A", "F1819_F2", "F1819_F1A",
]


def main():
    for name, url in [(n, None) for n in FILES] + [(WICHE_FILE, WICHE_URL)]:
        had = os.path.exists(f"{IPEDS_DIR}/{name}" if url else f"{IPEDS_DIR}/{name}.zip")
        path = download(name, url)
        print(f"{'kept' if had else 'downloaded'}  {path}  {os.path.getsize(path) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
