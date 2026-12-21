#!/usr/bin/env python3
"""Build data/colleges/colleges_wikidata.tsv: how many people Wikidata
says were educated at each college, per 1,000 yearly graduates, for the
"Future Wikipedia Pages" ranking and its occupation spin-offs.

Colleges map to Wikidata items through P1771, the IPEDS unitid; MANUAL covers
the few without one, and a unitid may own several items (a campus renamed, a
merger's predecessors), whose people are counted once. One SPARQL query, run in
batches of colleges, then counts every human (P31 Q5) with an "educated at"
(P69) claim on the college, and among them:

  politicians    occupation (P106) politician
  actors         occupation actor, film / television / stage / voice actor
  billionaires   net worth (P2218) of at least US$1 billion
  convicted      any "convicted of" (P1399) claim

Yearly graduates are the 2024-25 bachelor's degrees in degrees_awarded.tsv.
Wikidata's coverage follows Wikipedia's, so the counts measure fame on the
internet, not quality; a college with a name change or a shared campus item
can be under- or over-counted.
"""
import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_wikidata.tsv"
DEGREES = "data/degrees/degrees_awarded.tsv"
SPARQL = "https://query.wikidata.org/sparql"
UA = {"User-Agent": "collegelist-data-build/1.0 (david@mendelics.com.br)", "Content-Type": "application/x-www-form-urlencoded"}
BATCH = 40
# Colleges with no P1771 item: Saint John's (MN) shares the College of Saint
# Benedict's item, so both carry their joint alumni; PennWest keeps its three
# merged campuses' alumni. Ottawa University - Surprise has no item of its own.
MANUAL = {
    "174792": ["Q5146820"],
    "214698": ["Q15265893"],
    "498571": ["Q109297499", "Q5021159", "Q5338120", "Q5127034"],
    "217235": ["Q1798494"],
}
COUNTS = ["people", "politicians", "actors", "billionaires", "convicted"]
QUERY = """SELECT ?unitid (COUNT(DISTINCT ?p) AS ?people) (COUNT(DISTINCT ?pol) AS ?politicians)
  (COUNT(DISTINCT ?act) AS ?actors) (COUNT(DISTINCT ?bil) AS ?billionaires) (COUNT(DISTINCT ?con) AS ?convicted) WHERE {
  VALUES (?uni ?unitid) { %s }
  ?p wdt:P69 ?uni ; wdt:P31 wd:Q5 .
  OPTIONAL { ?p wdt:P106 wd:Q82955 . BIND(?p AS ?pol) }
  OPTIONAL { VALUES ?acting { wd:Q33999 wd:Q10800557 wd:Q10798782 wd:Q2259451 wd:Q2405480 } ?p wdt:P106 ?acting . BIND(?p AS ?act) }
  OPTIONAL { ?p p:P2218/psv:P2218 [ wikibase:quantityAmount ?worth ; wikibase:quantityUnit wd:Q4917 ] . FILTER(?worth >= 1000000000) BIND(?p AS ?bil) }
  OPTIONAL { ?p wdt:P1399 ?crime . BIND(?p AS ?con) }
} GROUP BY ?unitid"""


def sparql(query):
    for attempt in range(3):
        req = urllib.request.Request(SPARQL, data=urllib.parse.urlencode({"query": query, "format": "json"}).encode(), headers=UA)
        try:
            return json.load(urllib.request.urlopen(req, timeout=300))["results"]["bindings"]
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503, 504) or attempt == 2:
                raise
            time.sleep(10 * (attempt + 1))


def items_by_unitid(unitids):
    values = " ".join(f'"{u}"' for u in unitids)
    found = defaultdict(list)
    for r in sparql(f"SELECT ?unitid ?uni WHERE {{ VALUES ?unitid {{ {values} }} ?uni wdt:P1771 ?unitid . }}"):
        found[r["unitid"]["value"]].append(r["uni"]["value"].rsplit("/", 1)[1])
    for unitid, qids in MANUAL.items():
        found.setdefault(unitid, qids)
    return found


def counts(items):
    """unitid -> {count: n} for every unitid in `items`, batch by batch."""
    out = {u: dict.fromkeys(COUNTS, 0) for u in items}  # colleges nobody is "educated at" return no row
    unitids = sorted(items)
    for i in range(0, len(unitids), BATCH):
        batch = unitids[i:i + BATCH]
        values = " ".join(f'(wd:{q} "{u}")' for u in batch for q in items[u])
        for r in sparql(QUERY % values):
            out[r["unitid"]["value"]] = {c: int(r[c]["value"]) for c in COUNTS}
        print(f"  {min(i + BATCH, len(unitids))}/{len(unitids)} colleges", file=sys.stderr, flush=True)
    return out


def main():
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(r["unitid"], r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    degrees = Counter()
    with open(DEGREES, newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            degrees[r["unitid"]] += int(r["ipeds_2025_degrees_awarded"] or 0)
    items = items_by_unitid([u for u, _ in base])
    found = counts(items)
    rows = []
    for unitid, name in base:
        c = found.get(unitid)
        per_1000 = f"{c['people'] / degrees[unitid] * 1000:.1f}" if c and degrees[unitid] else ""
        rows.append([int(unitid), name, "|".join(items.get(unitid, []))] + ([c[k] for k in COUNTS] if c else [""] * len(COUNTS)) + [degrees[unitid] or "", per_1000])
    rows.sort()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["unitid", "university_name", "wikidata_ids", "notable_people", "politicians", "actors", "billionaires", "convicted", "degrees_2025", "notable_per_1000_grads"])
        w.writerows(rows)
    unmatched = [name for unitid, name in base if unitid not in items]
    print(f"Wrote {OUT}: {len(rows)} colleges, {len(rows) - len(unmatched)} with Wikidata items; unmatched: {', '.join(unmatched) or 'none'}")


if __name__ == "__main__":
    main()
