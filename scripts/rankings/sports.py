"""Sports rankings, from the EADA survey in colleges_sports.tsv."""
import math
import re

from .common import by_unitid, colleges, num, read_tsv, write_ranking

# EADA sport code (the suffix of the TSV column names) and display name.
# "Other Sports" (OthSpts) gets no ranking.
SPORTS = [
    ("Archery", "Archery"), ("Badminton", "Badminton"), ("Baseball", "Baseball"),
    ("Bskball", "Basketball"), ("BchVoll", "Beach Volleyball"), ("Bowling", "Bowling"),
    ("XCountry", "Cross Country"), ("Diving", "Diving"), ("Eqstrian", "Equestrian"),
    ("Fencing", "Fencing"), ("FldHcky", "Field Hockey"), ("Football", "Football"),
    ("Golf", "Golf"), ("Gymn", "Gymnastics"), ("IceHcky", "Ice Hockey"),
    ("Lacrsse", "Lacrosse"), ("Rifle", "Rifle"), ("Rodeo", "Rodeo"), ("Rowing", "Rowing"),
    ("Sailing", "Sailing"), ("Skiing", "Skiing"), ("Soccer", "Soccer"),
    ("Softball", "Softball"), ("Squash", "Squash"), ("Swimming", "Swimming"),
    ("SwimDivng", "Swimming & Diving"), ("SynSwim", "Synchronized Swimming"),
    ("TblTennis", "Table Tennis"), ("Tennis", "Tennis"),
    ("Trckcomb", "Track & Field (combined)"), ("TrkFldIn", "Track & Field (indoor)"),
    ("TrkFldOut", "Track & Field (outdoor)"), ("Vollball", "Volleyball"),
    ("WaterPolo", "Water Polo"), ("WgtLift", "Weightlifting"), ("Wrestling", "Wrestling"),
]


def slug(name):
    """File name for a sport: "Track & Field (indoor)" -> "track-field-indoor"."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def whole(cell):
    """An EADA cell rounded to a whole number (halves away from zero); blank is 0."""
    v = num(cell) or 0.0
    return int(math.copysign(math.floor(abs(v) + 0.5), v))


def write(out_dir, key, columns, rows):
    """Add `net`, sort by athletes (most first) then name, and write."""
    names = {int(r["unitid"]): r["university_name"]
             for r in read_tsv("colleges/colleges_applications.tsv")}
    for r in rows:
        r["net"] = r["revenue"] - r["expenses"]
    rows.sort(key=lambda r: (-r["athletes"], names[r["unitid"]]))
    write_ranking(out_dir, key, columns, rows)


def build(out_dir):
    """Write the sports rankings for the colleges in colleges_sports.tsv.

    overall/all, overall/men, overall/women: colleges ranked by unduplicated
    athletes. In `all`, revenue and expenses are the athletics department's
    grand totals; in `men` and `women` they are summed over that gender's
    teams, "Other Sports" included. `athletepct` is athletes over
    undergraduates (times the college's male or female enrollment share in
    `men` and `women`), from colleges_demographics.tsv. A college with no
    athletes, revenue or expenses in the view is left out.

    men/<sport>, women/<sport>: colleges with participants, revenue or
    expenses on that team, ranked by participants. A sport no college has
    gets no file.

    Every file is sorted by athletes, most first, then name."""
    sports = {u: r for u, r in by_unitid("colleges/colleges_sports.tsv").items() if u in colleges()}
    demographics = by_unitid("colleges/colleges_demographics.tsv")

    def team(r, gender, code):
        return {"unitid": int(r["unitid"]),
                "athletes": whole(r[f"SUM_PARTIC_{gender}_{code}"]),
                "revenue": whole(r[f"REVENUE_{gender}ALL_{code}"]),
                "expenses": whole(r[f"EXPENSE_{gender}ALL_{code}"])}

    def active(row):
        return row["athletes"] or row["revenue"] or row["expenses"]

    for gender, folder in (("MEN", "men"), ("WOMEN", "women")):
        for code, name in SPORTS:
            rows = [t for t in (team(r, gender, code) for r in sports.values()) if active(t)]
            if rows:
                write(out_dir, f"sports/{folder}/{slug(name)}", ["athletes", "revenue", "expenses", "net"], rows)

    for gender, share_col in (("all", None), ("men", "pct_men"), ("women", "pct_women")):
        rows = []
        for unitid, r in sports.items():
            if gender == "all":
                row = {"unitid": unitid,
                       "athletes": whole(r["UNDUP_CT_PARTIC_MEN"]) + whole(r["UNDUP_CT_PARTIC_WOMEN"]),
                       "revenue": whole(r["GRND_TOTAL_REVENUE"]),
                       "expenses": whole(r["GRND_TOTAL_EXPENSE"])}
            else:
                teams = [team(r, gender.upper(), code) for code, _ in SPORTS + [("OthSpts", "Other Sports")]]
                row = {"unitid": unitid,
                       "athletes": whole(r[f"UNDUP_CT_PARTIC_{gender.upper()}"]),
                       "revenue": sum(t["revenue"] for t in teams),
                       "expenses": sum(t["expenses"] for t in teams)}
            if not active(row):
                continue
            d = demographics.get(unitid, {})
            undergrads = num(d.get("undergrads"))
            share = num(d.get(share_col)) if share_col else 1.0
            if undergrads and undergrads > 0 and share and 0 < share <= 1:
                row["athletepct"] = round(100 * row["athletes"] / (undergrads * share), 1)
            rows.append(row)
        write(out_dir, f"sports/overall/{gender}", ["athletes", "athletepct", "revenue", "expenses", "net"], rows)
