"""Student experience rankings: Clery liquor and drug reports, study abroad, weather, and
distance to ski areas and surf breaks."""
from .common import by_unitid, colleges, full_names, num, write_ranking
from .safety import clery_rows, rounded


def whole(cell):
    """A cell as an int, or None when it is not a whole number."""
    try:
        return int(cell.strip())
    except ValueError:
        return None


def party(out_dir):
    """liquor-and-drug-reports: on-campus liquor-law and drug arrests plus
    disciplinary referrals a year per 1,000 students (see safety.clery_rows).
    Highest rate first, then name."""
    cols = ["party", "liquorarr", "liquorref", "drugarr", "drugref"]
    write_ranking(out_dir, "student-experience/liquor-and-drug-reports", cols + ["clerystudents"],
                  [{**rounded(r, dict.fromkeys(cols, 1)), "clerystudents": r["students"]}
                   for r in clery_rows("party", highest_first=True)])


def passport(out_dir):
    """study-abroad-and-scholarships: colleges in colleges_passport.tsv with a study-abroad
    count in 2023/24, 2022/23 or 2021/22 and a positive undergraduate count.
    The share is study-abroad students / undergraduates * 100, averaged over
    2023/24 and 2022/23 where both are listed, else the one of them listed,
    else 2021/22. Highest share first, then name."""
    names = full_names()
    undergrads = by_unitid("colleges/colleges_demographics.tsv")
    rows = []
    for unitid, p in by_unitid("colleges/colleges_passport.tsv").items():
        base = num(undergrads.get(unitid, {}).get("undergrads"))
        if unitid not in colleges() or not base or base < 0:
            continue
        recent = [num(p[c]) / base * 100 for c in ("abroad_students_2324", "abroad_students_2223")
                  if num(p[c]) is not None]
        if recent:
            rate = sum(recent) / len(recent)
        elif num(p["abroad_students_2122"]) is not None:
            rate = num(p["abroad_students_2122"]) / base * 100
        else:
            continue
        row = {"unitid": unitid, "rate": rate, "abroad": round(rate, 1)}
        for out, count, per_1000 in (("fulbright", "fulbright_grants", "fulbright_per_1000"),
                                     ("rhodes", "rhodes_scholars", "rhodes_per_1000"),
                                     ("marshall", "marshall_scholars", "marshall_per_1000")):
            row[out] = int(num(p[count]) or 0)
            row[out + "1000"] = num(p[per_1000])
        rows.append(row)
    rows.sort(key=lambda r: (-r["rate"], names[r["unitid"]]))
    write_ranking(out_dir, "student-experience/study-abroad-and-scholarships",
                  ["abroad", "fulbright", "fulbright1000", "rhodes", "rhodes1000", "marshall", "marshall1000"],
                  rows)


def weather(out_dir):
    """campus-weather: every college with a comfortable-days
    count in colleges_geographic.tsv. Most comfortable days first, then most
    sunshine hours (colleges without a figure last), then name. The seasonal
    temperatures come from colleges_climate.tsv."""
    names = full_names()
    climate = by_unitid("colleges/colleges_climate.tsv")
    rows = []
    for unitid, g in by_unitid("colleges/colleges_geographic.tsv").items():
        comfort = whole(g["comfortable_days"])
        if unitid not in colleges() or comfort is None:
            continue
        temps = climate.get(unitid, {})
        rows.append({
            "unitid": unitid,
            "comfort": comfort,
            "comfortpctl": whole(g["comfortable_days_pct"]),
            "sunshine": whole(g["sunshine_hours"]),
            "sunshinepctl": whole(g["sunshine_hours_pct"]),
            "drydays": whole(g["no_ppt_days"]),
            "winter": num(temps.get("winter_mean_temp_f")),
            "summer": num(temps.get("summer_mean_temp_f")),
            "muggy": g["muggyness"].strip() or None,
        })
    rows.sort(key=lambda r: (-r["comfort"], -(r["sunshine"] if r["sunshine"] is not None else -1),
                             names[r["unitid"]]))
    write_ranking(out_dir, "student-experience/campus-weather",
                  ["comfort", "comfortpctl", "sunshine", "sunshinepctl", "drydays", "winter", "summer", "muggy"],
                  rows)


def recreation(out_dir):
    """closest-ski-slopes and closest-surf-breaks: every college in colleges_recreation.tsv with a
    distance to both a ski area and a surf break. Ranked by the number of ski
    areas (surf breaks) within 100 miles, most first, then the distance to the
    nearest one, then name."""
    names = full_names()
    states = by_unitid("colleges/colleges_states.tsv")
    rows = []
    for unitid, r in by_unitid("colleges/colleges_recreation.tsv").items():
        if unitid not in colleges() or num(r["ski_miles"]) is None or num(r["surf_miles"]) is None:
            continue
        rows.append({
            "unitid": unitid,
            "skiarea": r["ski_area"],
            "collegestate": states.get(unitid, {}).get("state") or "—",
            "skimiles": num(r["ski_miles"]),
            "skivert": whole(r["ski_vertical_ft"]),
            "ski100": whole(r["ski_areas_100mi"]) or 0,
            "surfbreak": r["surf_break"],
            "surfregion": r["surf_region"],
            "surfmiles": num(r["surf_miles"]),
            "surf100": whole(r["surf_breaks_100mi"]) or 0,
        })
    rows.sort(key=lambda r: (-r["ski100"], r["skimiles"], names[r["unitid"]]))
    write_ranking(out_dir, "student-experience/closest-ski-slopes", ["skiarea", "collegestate", "skimiles", "skivert", "ski100"], rows)
    rows.sort(key=lambda r: (-r["surf100"], r["surfmiles"], names[r["unitid"]]))
    write_ranking(out_dir, "student-experience/closest-surf-breaks", ["surfbreak", "surfregion", "surfmiles", "surf100"], rows)


def build(out_dir):
    party(out_dir)
    passport(out_dir)
    weather(out_dir)
    recreation(out_dir)
