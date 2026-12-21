"""Safety rankings, from the Clery Act counts in colleges_clery.tsv."""
from .common import by_unitid, colleges, full_names, num, read_tsv, write_ranking


def clery_rows(key, highest_first=False):
    """Clery rates for every college in colleges_clery.tsv that reports a
    positive enrollment and at least one year. The file already holds each
    institution's on-campus counts summed over its campuses and over the
    years reported. A rate is count / years reported / enrollment * 1000;
    a blank count is 0. The three per-woman rates divide by female enrollment
    instead and are None where fewer than 100 women are enrolled. Colleges
    whose `key` figure is None are left out. Lowest `key` first, or highest
    with `highest_first`, then name."""
    names = full_names()
    rows = []
    for unitid, c in by_unitid("colleges/colleges_clery.tsv").items():
        students, years = num(c["clery_students"]), num(c["years_reported"])
        if unitid not in colleges() or not students or students < 0 or not years or years < 0:
            continue
        women = num(c["clery_women"]) or 0.0

        def count(*cols):
            return sum(num(c[col]) or 0.0 for col in cols)

        def rate(col):
            return count(col) / years / students * 1000

        def per_woman(n):
            return n / years / women * 1000 if women >= 100 else None

        row = {
            "unitid": unitid,
            "students": int(students),
            "women": int(women),
            "burglary": rate("burglary"),
            "vehicle": rate("motor_vehicle_theft"),
            "robbery": rate("robbery"),
            "assault": rate("aggravated_assault"),
            "murder": rate("murder"),
            "violent": rate("robbery") + rate("aggravated_assault") + rate("murder"),
            "sexoff": per_woman(count("rape", "fondling", "incest", "statutory_rape")),
            "fondling": per_woman(count("fondling")),
            "stalking": per_woman(count("stalking")),
            "liquorarr": rate("liquor_arrests"),
            "drugarr": rate("drug_arrests"),
            "liquorref": rate("liquor_referrals"),
            "drugref": rate("drug_referrals"),
        }
        row["party"] = row["liquorarr"] + row["drugarr"] + row["liquorref"] + row["drugref"]
        if row[key] is not None:
            rows.append(row)
    rows.sort(key=lambda r: (-r[key] if highest_first else r[key], names[r["unitid"]]))
    return rows


def rounded(row, decimals):
    """`row` with each column named in `decimals` rounded to that many places."""
    return {**row, **{c: round(row[c], d) for c, d in decimals.items() if row[c] is not None}}


def build(out_dir):
    """Write the three safety rankings, each with the lowest rate first.
    violent-crime: robberies, aggravated assaults and murders a year per 1,000 students.
    property-crime: burglaries a year per 1,000 students.
    sex-offenses: rape, fondling, incest and statutory rape reports a year per
    1,000 female students; colleges with fewer than 100 women are left out."""
    write_ranking(out_dir, "safety/violent-crime",
                  ["violent", "vrobbery", "vassault", "murder", "vstudents"],
                  [{**rounded(r, {"violent": 2, "murder": 3}), "vrobbery": round(r["robbery"], 2),
                    "vassault": round(r["assault"], 2), "vstudents": r["students"]}
                   for r in clery_rows("violent")])
    write_ranking(out_dir, "safety/property-crime", ["burglary", "vehicle", "clerystudents"],
                  [{**rounded(r, {"burglary": 2, "vehicle": 2}), "clerystudents": r["students"]}
                   for r in clery_rows("burglary")])
    write_ranking(out_dir, "safety/sex-offenses", ["sexoff", "fondling", "stalking", "clerywomen"],
                  [{**rounded(r, {"sexoff": 2, "fondling": 2, "stalking": 2}), "clerywomen": r["women"]}
                   for r in clery_rows("sexoff")])
