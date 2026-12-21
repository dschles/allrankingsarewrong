#!/usr/bin/env python3
"""Build data/colleges/colleges_recreation.tsv: each college's nearest
downhill ski area and nearest surf break, for the "Ski Bums" and "Surf Bros"
rankings.

Ski areas come from OpenSkiMap's ski_areas.geojson (OpenStreetMap plus
Skimap.org), keeping US areas whose status is "operating" and whose activities
include downhill. An area's point is its viewport centre (polygon areas) or its
node; its vertical is the highest minus the lowest run elevation, where mapped.

Surf breaks come from Surf-Forecast's United States break list
(https://www.surf-forecast.com/countries/United-States/breaks). Each break's
coordinates and region are read from its forecast page, the part of the site its
robots.txt opens to crawlers; pages are fetched once, a second apart, and cached.

Distances are great-circle miles from colleges_geographic.tsv latitude/longitude.
Downloads cache in the gitignored data_sources/recreation/.
"""
import csv
import html
import json
import math
import os
import re
import time
import urllib.request

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_recreation.tsv"
CACHE = "data_sources/recreation"
SKI_URL = "https://tiles.openskimap.org/geojson/ski_areas.geojson"
SURF_SITE = "https://www.surf-forecast.com"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
HEADER = ["unitid", "university_name", "ski_area", "ski_state", "ski_miles", "ski_vertical_ft", "ski_areas_100mi",
          "surf_break", "surf_region", "surf_miles", "surf_breaks_100mi"]


def fetch(url, path, delay=0.0):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        time.sleep(delay)
        data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read()
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "rb") as f:
        return f.read()


def ski_areas():
    """(name, state, lat, lon, vertical_m) for every operating US downhill area."""
    out = []
    for feat in json.loads(fetch(SKI_URL, f"{CACHE}/ski_areas.geojson"))["features"]:
        p = feat["properties"]
        places = [q for q in p.get("places") or [] if q.get("iso3166_1Alpha2") == "US"]
        if not places or p.get("status") != "operating" or "downhill" not in (p.get("activities") or []):
            continue
        centre = (p.get("viewportHint") or {}).get("center")
        if centre is None and feat["geometry"]["type"] == "Point":
            centre = feat["geometry"]["coordinates"]
        if centre is None:
            continue
        stats = p.get("statistics") or {}
        vertical = (stats.get("maxElevation") or 0) - (stats.get("minElevation") or 0)
        out.append((p["name"], (places[0].get("iso3166_2") or "")[3:], centre[1], centre[0], vertical))
    return out


def surf_breaks():
    """(name, region, lat, lon) for every break on Surf-Forecast's US list."""
    page = fetch(f"{SURF_SITE}/countries/United-States/breaks", f"{CACHE}/surf/_united_states.html").decode("utf-8", "replace")
    links = dict(re.findall(r'<a href="/breaks/([^"/]+)/forecasts/latest/six_day">([^<]*)</a>', page))
    out, failed = [], []
    for i, (slug, name) in enumerate(sorted(links.items())):
        if i and i % 100 == 0:
            print(f"  surf breaks: {i}/{len(links)}", flush=True)
        try:
            text = fetch(f"{SURF_SITE}/breaks/{slug}/forecasts/latest/six_day", f"{CACHE}/surf/{slug}.html", delay=1.0).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001 - one bad page should not stop the build
            failed.append(f"{slug} ({e})")
            continue
        lat, lng = re.search(r'"lat":(-?[\d.]+)', text), re.search(r'"lng":(-?[\d.]+)', text)
        region = re.search(r'breadcrumbs__item--region"><a[^>]*>(.*?)</a>', text)
        if not (lat and lng):
            failed.append(f"{slug} (no coordinates)")
            continue
        # The breadcrumb is "CAL – San Mateo<span …>(count)</span>"; keep the name.
        region = html.unescape(re.sub(r"<.*", "", region.group(1))).replace("\u2009", " ").strip() if region else ""
        out.append((html.unescape(name), region, float(lat.group(1)), float(lng.group(1))))
    if failed:
        print(f"  skipped {len(failed)} breaks: {', '.join(failed[:10])}{'...' if len(failed) > 10 else ''}")
    return out


def miles(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(h))


def nearest(lat, lon, places):
    """The closest place and how many lie within 100 miles."""
    dists = [(miles(lat, lon, p[2], p[3]), p) for p in places]
    best = min(dists, key=lambda d: d[0])
    return best[1], best[0], sum(1 for d, _ in dists if d <= 100)


def main():
    areas = ski_areas()
    print(f"{len(areas)} operating US downhill ski areas", flush=True)
    breaks = surf_breaks()
    print(f"{len(breaks)} US surf breaks", flush=True)
    rows = []
    with open(f"{COLLEGES_DIR}/colleges_geographic.tsv", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if not r["latitude"] or not r["longitude"]:
                continue
            lat, lon = float(r["latitude"]), float(r["longitude"])
            ski, ski_mi, ski_n = nearest(lat, lon, areas)
            surf, surf_mi, surf_n = nearest(lat, lon, breaks)
            rows.append([int(r["unitid"]), r["university_name"], ski[0], ski[1], f"{ski_mi:.1f}", round(ski[4] * 3.28084) if ski[4] else "", ski_n,
                         surf[0], surf[1], f"{surf_mi:.1f}", surf_n])
    rows.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"Wrote {OUT}: {len(rows)} colleges")


if __name__ == "__main__":
    main()
