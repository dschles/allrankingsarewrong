"""The academics rankings: majority-degree lists, feeders, faculty, class
sizes, double majors, libraries, research, core curriculum, honors colleges
and the banking feeders list."""
import functools
import os
from collections import defaultdict

from .common import by_unitid, full_names, num, read_tsv, write_ranking, PRIMARY

# Macro categories counted by each majority-degree list.
MAJORITY = {
    "stem-majority": ["engineering", "cs_and_math", "physical_math"],
    "humanities-majority": ["social_sciences", "education", "humanities"],
    "bio-majority": ["life_natural_sci", "health", "agriculture"],
    "business-majority": ["business_finance"],
    "art-majority": ["art"],
}

# Research areas of colleges_research_categories.tsv, in rarea0..rarea8 order.
RESEARCH_AREAS = ["engineering", "cs_and_math", "physical_math", "life_natural_sci", "health",
                  "agriculture", "business_finance", "humanities_social", "education"]


def integer(cell):
    """A cell as an int, or None when it is not a whole number."""
    try:
        return int(cell.strip())
    except ValueError:
        return None


@functools.cache
def degrees_by_category():
    """{unitid: {major category: bachelor's degrees awarded in 2024-25}}.
    Rows of degrees_awarded.tsv that share a college, school and CIP code are
    one major, filed under the category of the first such row. The school is
    on the same line of degrees_applications.tsv."""
    awarded = read_tsv("degrees/degrees_awarded.tsv")
    schools = read_tsv("degrees/degrees_applications.tsv")
    category = {}
    out = defaultdict(lambda: defaultdict(int))
    for row, school in zip(awarded, schools):
        unitid = int(row["unitid"])
        major = (unitid, school["school_name"], row["cip_code"])
        category.setdefault(major, row["major_category"])
        out[unitid][category[major]] += integer(row["ipeds_2025_degrees_awarded"]) or 0
    return out


@functools.cache
def yearly_degrees():
    """{unitid: bachelor's degrees awarded in 2024-25, all majors}: the
    "yearly bachelor's degrees" the feeder rankings divide by."""
    return {u: sum(cats.values()) for u, cats in degrees_by_category().items()}


def category_macros():
    """{major category: macro category} from majors.yaml."""
    out = {}
    with open(os.path.join(PRIMARY, "degrees", "majors.yaml")) as f:
        for line in f:
            if line.startswith("- category:"):
                category = line.split(":", 1)[1].strip().strip("'\"")
            elif line.startswith("  macro_category:"):
                out[category] = line.split(":", 1)[1].strip()
    return out


def by_name(rows, key):
    """Sort rows by `key`, then by full college name."""
    names = full_names()
    return sorted(rows, key=lambda r: (key(r), names[r["unitid"]]))


def majority(out_dir):
    """Majority-degree lists: for each college, bachelor's degrees in the
    list's macro categories divided by all its degrees. Colleges above 50%,
    highest share first, then name."""
    macros = category_macros()
    for key, wanted in MAJORITY.items():
        rows = []
        for unitid, cats in degrees_by_category().items():
            total = sum(cats.values())
            if unitid not in full_names() or total == 0:
                continue
            share = sum(n for cat, n in cats.items() if macros.get(cat) in wanted) / total
            if share > 0.5:
                rows.append({"unitid": unitid, "share": share, "interest": round(share * 100)})
        write_ranking(out_dir, "academics/" + key, ["interest"], by_name(rows, lambda r: -r["share"]))


def per_100(count, unitid, years=1):
    """Yearly `count` per 100 yearly bachelor's degrees, to one decimal."""
    degrees = yearly_degrees().get(unitid, 0)
    return f"{count / years / degrees * 100:.1f}" if degrees > 0 else None


def feeders(out_dir, key, relpath, column, years):
    """PhD and medical school feeders: every college with a count in
    `column`, most first, then name. per100 is the yearly count (the count
    over `years` years) per 100 yearly bachelor's degrees."""
    rows = []
    for unitid, r in by_unitid(relpath).items():
        count = integer(r[column])
        if unitid in full_names() and count is not None:
            rows.append({"unitid": unitid, "feeder": count, "per100": per_100(count, unitid, years)})
    write_ranking(out_dir, key, ["feeder", "per100"], by_name(rows, lambda r: -r["feeder"]))


def law_feeders(out_dir):
    """Law school feeders: every college in LSAC's Top 240 with all figures
    present, most 2017 applicants first, then name."""
    rows = []
    for unitid, r in by_unitid("colleges/colleges_law_applicants.tsv").items():
        row = {
            "unitid": unitid,
            "app2015": integer(r["law_applicants_2015"]),
            "app2016": integer(r["law_applicants_2016"]),
            "feeder": integer(r["law_applicants_2017"]),
            "lsat": num(r["lsat_mean_2017"]),
            "gpa": num(r["gpa_median_2017"]),
        }
        if unitid in full_names() and None not in row.values():
            row["per100"] = per_100(row["feeder"], unitid)
            row["lsat"] = f"{row['lsat']:.1f}"
            row["gpa"] = f"{row['gpa']:.2f}"
            rows.append(row)
    write_ranking(out_dir, "academics/law-school-feeders",
                  ["app2015", "app2016", "feeder", "per100", "lsat", "gpa"],
                  by_name(rows, lambda r: -r["feeder"]))


def faculty(out_dir):
    """Students per faculty: every college with an IPEDS student-to-faculty
    ratio, highest ratio first, then largest part-time share of the
    instructional headcount (unknown shares last), then name."""
    rows = []
    for unitid, r in by_unitid("colleges/colleges_faculty.tsv").items():
        ratio = integer(r["student_to_faculty_ratio"])
        if unitid not in full_names() or ratio is None:
            continue
        part_time, total = integer(r["faculty_part_time"]), integer(r["faculty_total"])
        share = part_time / total * 100 if part_time is not None and total else None
        rows.append({"unitid": unitid, "ratio": ratio, "ftfac": integer(r["faculty_full_time"]),
                     "ptfac": part_time, "share": share, "ptshare": None if share is None else round(share)})
    rows = by_name(rows, lambda r: (-r["ratio"], r["share"] is None, -(r["share"] or 0)))
    write_ranking(out_dir, "academics/student-faculty-ratio", ["ratio", "ftfac", "ptfac", "ptshare"], rows)


def class_sizes(out_dir):
    """Class sizes: sections in each CDS size band are weighted by estimated
    enrollment (the band's midpoint, 150 for 100+). The median is
    interpolated within the band holding half the enrollment, or 150 when
    that band is 100+. Largest median first, then 100+ share, then name."""
    bands = ["2_9", "10_19", "20_29", "30_39", "40_49", "50_99", "100_plus"]
    sizes = [5.5, 14.5, 24.5, 34.5, 44.5, 74.5, 150.0]
    lower = [1.5, 9.5, 19.5, 29.5, 39.5, 49.5]
    widths = [8.0, 10.0, 10.0, 10.0, 10.0, 50.0]
    rows = []
    for unitid, r in by_unitid("colleges/colleges_classes.tsv").items():
        counts = [num(r["class_sections_" + b]) for b in bands]
        if unitid not in full_names() or any(c is None or c < 0 for c in counts):
            continue
        seats = [c * s for c, s in zip(counts, sizes)]
        total = sum(seats)
        if total <= 0:
            continue
        median, below = 150.0, 0.0
        for i, band in enumerate(seats):
            if band > 0 and below + band >= total / 2:
                if i < 6:
                    median = lower[i] + widths[i] * (total / 2 - below) / band
                break
            below += band
        share = lambda part: part / total * 100
        rows.append({"unitid": unitid, "median": median, "plus": share(seats[6]),
                     "classmedian": f"{median:.1f}",
                     "classunder20": f"{share(seats[0] + seats[1]):.1f}",
                     "class20to49": f"{share(seats[2] + seats[3] + seats[4]):.1f}",
                     "class50to99": f"{share(seats[5]):.1f}",
                     "class100plus": f"{share(seats[6]):.1f}"})
    write_ranking(out_dir, "academics/class-size",
                  ["classmedian", "classunder20", "class20to49", "class50to99", "class100plus"],
                  by_name(rows, lambda r: (-r["median"], -r["plus"])))


def double_majors(out_dir):
    """Double majors: every college awarding bachelor's degrees in 2024-25.
    Second majors per 100 degrees, highest first, then most second majors,
    then name."""
    totals = defaultdict(lambda: [0, 0])
    for r in read_tsv("degrees/degrees_awarded.tsv"):
        totals[int(r["unitid"])][0] += integer(r["ipeds_2025_degrees_awarded"]) or 0
        totals[int(r["unitid"])][1] += integer(r["ipeds_2025_degrees_awarded_secondary"]) or 0
    rows = [{"unitid": u, "dmdegrees": d, "secondmaj": s, "rate": s / d * 100, "dmrate": f"{s / d * 100:.1f}"}
            for u, (d, s) in totals.items() if u in full_names() and d > 0]
    write_ranking(out_dir, "academics/double-majors", ["dmdegrees", "secondmaj", "dmrate"],
                  by_name(rows, lambda r: (-r["rate"], -r["secondmaj"])))


def library(out_dir):
    """Library use: every college reporting physical loans and FTE
    enrollment. Each figure is divided by FTE students (staff is per 1,000).
    Most physical loans per student first, then name."""
    rows = []
    for unitid, r in by_unitid("colleges/colleges_library.tsv").items():
        students, loans = num(r["fte_students_2024"]), num(r["physical_loans_2024"])
        if unitid not in full_names() or not students or students < 0 or loans is None:
            continue

        def per(column, scale=1, digits=0):
            v = num(r[column])
            return None if v is None else f"{v / students * scale:.{digits}f}"

        rows.append({"unitid": unitid, "key": loans / students,
                     "loans": per("physical_loans_2024", digits=1),
                     "retrievals": per("library_retrievals_2024"),
                     "books": per("physical_books_2024"),
                     "libspend": per("library_expenses_2024"),
                     "libstaff": per("library_staff_fte_2024", 1000, 1)})
    write_ranking(out_dir, "academics/library-use",
                  ["loans", "retrievals", "books", "libspend", "libstaff"], by_name(rows, lambda r: -r["key"]))


def millions(k):
    """Thousands of dollars as millions, to one decimal."""
    return None if k is None else f"{k / 1000:.1f}"


def research(out_dir):
    """Research spending: R&D expenditure summed across the nine research
    areas; colleges with a positive total, highest first, then name.
    Federal and business shares are of that total. Doctorates, doctoral
    students and postdocs are summed over the areas, blank when zero."""
    measures = ["federal_k", "business_k", "phds", "doctoral_students", "postdocs"]
    areas = defaultdict(lambda: [None] * 9)
    sums = defaultdict(lambda: [None] * 5)
    for r in read_tsv("colleges/colleges_research_categories.tsv"):
        if r["macro_key"] not in RESEARCH_AREAS:
            continue
        unitid = int(r["unitid"])
        areas[unitid][RESEARCH_AREAS.index(r["macro_key"])] = integer(r["expenditure_k"])
        for i, m in enumerate(measures):
            v = integer(r[m])
            if v is not None:
                sums[unitid][i] = (sums[unitid][i] or 0) + v
    rows = []
    for unitid, spent in areas.items():
        total = sum(v for v in spent if v is not None)
        if unitid not in full_names() or total <= 0:
            continue
        fed, biz, phds, students, postdocs = sums[unitid]
        row = {"unitid": unitid, "total": total, "rtotal": millions(total),
               "rfed": None if fed is None else round(100 * fed / total),
               "rbiz": None if biz is None else round(100 * biz / total),
               "rphds": phds or None, "rdocstu": students or None, "rpostdocs": postdocs or None}
        row.update({f"rarea{i}": millions(v) for i, v in enumerate(spent)})
        rows.append(row)
    write_ranking(out_dir, "academics/research-spending",
                  ["rtotal", "rfed", "rbiz", "rphds", "rdocstu", "rpostdocs"] + [f"rarea{i}" for i in range(9)],
                  by_name(rows, lambda r: -r["total"]))


def no_core(out_dir):
    """Core curriculum: one row per rated school in
    colleges_core_curriculum.tsv. Fewest credits first, then name, then
    school."""
    columns = {"corecredits": "core_credits", "corestem": "credit_stem", "coreenglish": "credit_english",
               "corehum": "credit_hum", "coreforeign": "credit_foreign", "coreart": "credit_art"}
    rows = []
    for r in read_tsv("colleges/colleges_core_curriculum.tsv"):
        unitid = int(r["unitid"])
        values = {out: num(r[src]) for out, src in columns.items()}
        if unitid not in full_names() or None in values.values():
            continue
        rows.append({"unitid": unitid, "school": r["school"].strip(), "credits": values["corecredits"],
                     **{c: f"{v:.1f}" for c, v in values.items()}})
    write_ranking(out_dir, "academics/smallest-core-curriculum", ["school"] + list(columns),
                  sorted(rows, key=lambda r: (r["credits"], full_names()[r["unitid"]], r["school"])))


def honors(out_dir):
    """Honors colleges: every college in colleges_honors.tsv, plus those
    only in colleges_honors_list.tsv (with blank figures). Honors students
    as a share of undergraduates, smallest first; unknown shares last; then
    name."""
    undergrads = by_unitid("colleges/colleges_demographics.tsv")
    named = {u: r for u, r in by_unitid("colleges/colleges_honors.tsv").items() if r["honors_college_name"]}
    rows = []
    for unitid in list(named) + [u for u in by_unitid("colleges/colleges_honors_list.tsv") if u not in named]:
        if unitid not in full_names():
            continue
        row = {"unitid": unitid, "pct": None}
        if unitid in named:
            students = integer(named[unitid]["honors_college_students"])
            total = integer(undergrads[unitid]["undergrads"]) if unitid in undergrads else None
            if students is not None and total:
                row["pct"] = students / total * 100
            row.update(honors=named[unitid]["honors_college_name"], honorsn=students, undergrads=total,
                       honorspct=None if row["pct"] is None else f"{row['pct']:.1f}")
        rows.append(row)
    write_ranking(out_dir, "academics/honors-colleges", ["honors", "honorsn", "undergrads", "honorspct"],
                  by_name(rows, lambda r: (r["pct"] is None, r["pct"] or 0)))


def banking_feeders(out_dir):
    """Investment banking feeders: the curated list in
    colleges_banking_feeders.tsv, in file order."""
    rows = [{"unitid": int(r["unitid"])} for r in read_tsv("colleges/colleges_banking_feeders.tsv")]
    write_ranking(out_dir, "academics/investment-banking-feeders", [], rows)


def build(out_dir):
    majority(out_dir)
    feeders(out_dir, "academics/phd-feeders", "colleges/colleges_phd.tsv", "phd_recipients_2015_2024", 10)
    feeders(out_dir, "academics/medical-school-feeders", "colleges/colleges_med_applicants.tsv", "med_applicants", 1)
    law_feeders(out_dir)
    faculty(out_dir)
    class_sizes(out_dir)
    double_majors(out_dir)
    library(out_dir)
    research(out_dir)
    no_core(out_dir)
    honors(out_dir)
    banking_feeders(out_dir)
