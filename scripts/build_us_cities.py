"""Build browse/build_your_ranking/cities.js, the hometown search list of the ranking builder.

Every place in the Census Bureau's national places gazetteer (incorporated
places and census-designated places, all states plus DC and Puerto Rico) with
its interior-point coordinates, joined to the latest population estimate where
one exists (CDPs have none and get 0). Rows are [name, state, latitude,
longitude, population], most populous first, so a search shows the biggest
match on top. Both source files download to data_sources/census/ on first run.
"""

import csv
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data_sources" / "census"
GAZETTEER = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_place_national.zip"
ESTIMATES = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024.csv"
OUTPUT = ROOT / "browse" / "build_your_ranking" / "cities.js"

# The legal/statistical area description the gazetteer appends to every name.
LSAD = re.compile(r" (city and borough|city|town|village|borough|CDP|municipality|comunidad|zona urbana"
                  r"|urban county|corporation|plantation)$")


def fetch(url):
    path = CACHE / url.rsplit("/", 1)[1]
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(urllib.request.urlopen(url).read())
    return path.read_bytes()


def clean_name(name):
    name = name.replace(" (balance)", "")
    if " government" in name:
        # "Louisville/Jefferson County metro government", "Lynchburg, Moore County metropolitan government".
        name = re.split(r"[-/,]", name)[0]
        name = re.sub(r" (consolidated|unified|metro|metropolitan) government$", "", name)
    return LSAD.sub("", name).strip()


def main():
    population = {}
    for row in csv.DictReader(io.StringIO(fetch(ESTIMATES).decode("latin-1"))):
        if row["SUMLEV"] == "162":
            population[row["STATE"] + row["PLACE"]] = int(row["POPESTIMATE2024"])
    with zipfile.ZipFile(io.BytesIO(fetch(GAZETTEER))) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    cities = []
    for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
        row = {k.strip(): v.strip() for k, v in row.items()}
        cities.append([clean_name(row["NAME"]), row["USPS"], round(float(row["INTPTLAT"]), 3),
                       round(float(row["INTPTLONG"]), 3), population.get(row["GEOID"], 0)])
    cities.sort(key=lambda c: (-c[4], c[0], c[1]))
    OUTPUT.write_text("window.RANKING_CITIES = " + json.dumps(cities, separators=(",", ":"), ensure_ascii=False) + ";\n")
    print(f"{len(cities)} places written to {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
