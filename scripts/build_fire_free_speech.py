#!/usr/bin/env python3
"""Write data/colleges/colleges_free_speech.tsv from FIRE's College Free Speech Rankings.

Source: data/fire_rankings.json, the payload of
https://rankings.fire.org/api/rankings?year=2026&limit=-1 (FIRE keys the API by
survey year; this payload is the 2027 College Free Speech Rankings, published
September 2026, 261 campuses). Each entry's `school_id` is the IPEDS unitid.

Per college:
  fire_score                overall score, 0-100 (higher = freer speech climate)
  fire_rank                 FIRE's overall rank among the ranked campuses
  self_censorship_rank      FIRE's component ranks (1 = best): how often students
  political_tolerance_rank  hold back opinions; tolerance for controversial
  disruptive_conduct_rank   speakers from both sides; acceptability of shouting
                            down, blocking or using violence against speakers

Component ranks are written rather than component scores because the scores
sit on narrow, incomparable scales (e.g. openness spans 6.0-8.5), while FIRE
itself reports the components as rankings.

Usage:  python3 scripts/build_fire_free_speech.py
"""
import csv
import json

FIRE_JSON = "data/fire_rankings.json"
COLLEGES_TSV = "data/colleges/colleges_applications.tsv"
OUT_TSV = "data/colleges/colleges_free_speech.tsv"

# FIRE ranks Wheaton College in Norton, MA (IPEDS 168281). The masters' row for
# unitid 168281 is labelled "Wheaton College (IL)" and located in Wheaton, IL,
# so the score cannot be attached to it without mislabelling.
SKIP = {"168281"}

COMPONENTS = {
    "self_censorship": "self_censorship_rank",
    "political_tolerance": "political_tolerance_rank",
    "disruptive_conduct": "disruptive_conduct_rank",
}


def main():
    with open(COLLEGES_TSV, newline="") as f:
        colleges = [(r["unitid"], r["university_name"])
                    for r in csv.DictReader(f, delimiter="\t")]

    with open(FIRE_JSON) as f:
        fire = {str(e["school_id"]): e for e in json.load(f)["data"]
                if str(e["school_id"]) not in SKIP}
    unknown = set(fire) - {uid for uid, _ in colleges}
    assert not unknown, f"FIRE school_ids not in {COLLEGES_TSV}: {sorted(unknown)}"

    header = ["unitid", "university_name", "fire_year", "fire_score", "fire_rank",
              *COMPONENTS.values()]
    rows = []
    for uid, name in colleges:
        e = fire.get(uid)
        if not e:
            continue
        rows.append([uid, name, e["year"], f"{e['score']:.1f}", str(e["ranking"]),
                     *(str(e["score_components"][c]["ranking"]) for c in COMPONENTS)])

    with open(OUT_TSV, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote {len(rows)} colleges to {OUT_TSV}")


if __name__ == "__main__":
    main()
