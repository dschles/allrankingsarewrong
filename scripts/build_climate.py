#!/usr/bin/env python3
"""Build colleges_climate.tsv: NOAA 1991–2020 temperature normals per college.

Run: python3 scripts/build_climate.py

Each college takes the normals of the nearest NOAA station (great-circle
distance from colleges_geographic.tsv latitude/longitude) that reports an
annual mean temperature. Colleges with no such station within MAX_KM, or
without coordinates, keep blank cells. Values are copied as published, in °F.

Source (downloaded once into the gitignored data_sources/noaa/):
https://www.ncei.noaa.gov/data/normals-annualseasonal/1991-2020/archive/
"""

import csv
import io
import math
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = ("https://www.ncei.noaa.gov/data/normals-annualseasonal/1991-2020/archive/"
       "us-climate-normals_1991-2020_v1.0.1_annualseasonal_multivariate_by-station_c20230404.tar.gz")
ARCHIVE = ROOT / "data_sources/noaa/normals_annualseasonal_1991-2020.tar.gz"
GEOGRAPHIC = ROOT / "data/colleges/colleges_geographic.tsv"
OUT = ROOT / "data/colleges/colleges_climate.tsv"
MAX_KM = 100.0
# Output column -> NOAA field.
FIELDS = {
    "annual_mean_temp_f": "ANN-TAVG-NORMAL",
    "winter_mean_temp_f": "DJF-TAVG-NORMAL",
    "summer_mean_temp_f": "JJA-TAVG-NORMAL",
}


def number(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    # NOAA marks unavailable normals with large negative sentinels (-7777, -9999).
    return v if math.isfinite(v) and v > -1000 else None


def stations():
    if not ARCHIVE.exists():
        ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, ARCHIVE)
    out = []
    with tarfile.open(ARCHIVE) as tar:
        for member in tar:
            if not member.name.endswith(".csv"):
                continue
            rows = list(csv.DictReader(io.TextIOWrapper(tar.extractfile(member), encoding="utf-8")))
            if not rows:
                continue
            row = {k.strip(): (v or "").strip() for k, v in rows[0].items()}
            lat, lon = number(row.get("LATITUDE")), number(row.get("LONGITUDE"))
            values = {col: number(row.get(field)) for col, field in FIELDS.items()}
            if lat is None or lon is None or values["annual_mean_temp_f"] is None:
                continue
            out.append((row["STATION"], row["NAME"], lat, lon, values))
    return out


def km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def main():
    network = stations()
    with GEOGRAPHIC.open(newline="") as f:
        colleges = list(csv.DictReader(f, delimiter="\t"))
    header = ["unitid", "university_name", "noaa_station", "noaa_station_name", "station_distance_km", *FIELDS]
    rows = []
    for c in colleges:
        lat, lon = number(c.get("latitude")), number(c.get("longitude"))
        best = None
        if lat is not None and lon is not None:
            best = min(((km(lat, lon, s[2], s[3]), s) for s in network), key=lambda x: x[0])
        if best is None or best[0] > MAX_KM:
            rows.append([c["unitid"], c["university_name"], "", "", "", *([""] * len(FIELDS))])
            continue
        distance, (station, name, _, _, values) = best
        rows.append([c["unitid"], c["university_name"], station, name, f"{distance:.1f}",
                     *("" if values[col] is None else f"{values[col]:.1f}" for col in FIELDS)])
    rows.sort(key=lambda r: int(r[0]))
    with OUT.open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    matched = sum(1 for r in rows if r[2])
    print(f"{OUT.relative_to(ROOT)}: {matched}/{len(rows)} colleges matched from {len(network)} stations")


if __name__ == "__main__":
    main()
