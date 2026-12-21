"""Fill rolling_admissions in data/colleges/colleges_applications.tsv
from the Common App "First-year deadlines, fees and requirements" grid
(https://content.commonapp.org/Files/ReqGrid.pdf, saved as
data_sources/commonapp/ReqGrid_2026-27.pdf).

true   the grid's RD/Rolling column says "Rolling"
false  the grid gives a regular-decision date
blank  the college is not in the grid

Grid names are matched to unitids on a normalised spelling of university_name,
the colleges_urls.tsv alias and the IPEDS HD2024 name; ALIASES covers the rest.
A grid name that matches nothing is a member outside the college set.

Usage:  python3 scripts/build_rolling_admissions.py
"""
import collections
import csv
import io
import re
import subprocess
import unicodedata
import zipfile

GRID_PDF = "data_sources/commonapp/ReqGrid_2026-27.pdf"
HD_ZIP = "data_sources/ipeds/HD2024.zip"
APPLICATIONS = "data/colleges/colleges_applications.tsv"
URLS = "data/colleges/colleges_urls.tsv"
COLUMN = "rolling_admissions"
AFTER = "ea_allowed_with_rea"

# Grid spelling -> unitid(s). One grid row covers every campus listed.
ALIASES = {
 "California Institute of Technology (Caltech)": "110404", "Westminster University (Utah)": "230807",
 "Indiana Tech": "151290", "New York Institute of Technology (NYIT)": "194091",
 "Manhattanville University": "192749", "Fairleigh Dickinson University": "184603,184694",
 "Massachusetts College of Pharmacy and Health Sciences": "166656", "Robert Morris University (PA)": "215655",
 "University of Michigan": "170976", "Florida Agricultural & Mechanical University (FAMU)": "133650",
 "SUNY Binghamton University": "196079", "UMBC: University of Maryland, Baltimore County": "163268",
 "University of Maryland": "163286", "SUNY New Paltz": "196176", "SUNY Stony Brook University": "196097",
 "Texas A&M University": "228723", "University of South Carolina Columbia": "218663",
 "SUNY Cortland": "196149", "Lincoln University of Pennsylvania": "213598",
 "Rutgers University": "186380,186399,186371", "SUNY, University at Albany": "196060",
 "Louisiana State University A&M-Baton Rouge": "159391", "SUNY Farmingdale State College": "196042",
 "Indiana University Bloomington - Flagship Campus": "151351", "SUNY College at Brockport": "196121",
 "SUNY College at Old Westbury": "196237", "The University of Oklahoma": "207500",
 "Southern University at New Orleans (SUNO)": "160630",
 "Metropolitan State University of Denver (MSU Denver)": "127565", "SUNY Oswego": "196194",
 "SUNY University at Buffalo": "196088", "SUNY Potsdam": "196200", "Kent State University": "203517",
 "William Paterson University of NJ": "187444", "University of Nevada, Las Vegas (UNLV)": "182281",
 "SUNY Buffalo State": "196130", "Colorado State University": "126818",
 "University of Wisconsin- Stout Polytechnic": "240417", "Millersville University": "214041",
 "Missouri State University": "179566", "University of Alabama at Birmingham (UAB)": "100663",
 "Ole Miss - The University of Mississippi": "176017",
 "Franciscan Missionaries of Our Lady University (FranU)": "160074", "Cairn University": "215114",
 "Elms College": "167394", "University of St. Francis (IL)": "148584",
 "Marian University - Wisconsin": "239080", "Emmanuel College (MA)": "165671",
 "The Master's University": "117751", "St. Joseph's University, New York - Brooklyn Campus": "195544",
 "Grace College": "150677", "Siena University": "195474", "St. John's University (NY)": "195809",
 "Dominican University (IL)": "148496", "Indiana Wesleyan University (Marion)": "151801",
 "University of St. Thomas - Houston": "227863",
 "University of Saint Francis-Fort Wayne Indiana": "152336", "Trinity College": "130590",
 "Oberlin College of Arts and Sciences": "204501", "St. John's College (NM)": "245652",
 "Sewanee: The University of the South": "221519", "Carroll College (Montana)": "180106",
 "Monmouth College (IL)": "147341", "Augustana College (Illinois)": "143084",
 "Graceland University": "153366", "Augustana University (South Dakota)": "219000",
 "Hamline University (MN)": "173665", "Willamette University": "210401",
 "Saint Mary's College, Notre Dame, Indiana": "152390", "Bethel University-TN": "219718",
 "Pacific University Oregon": "209612", "Edgewood University": "238661",
 "Westminster College (Pennsylvania)": "216807", "Franklin W. Olin College of Engineering": "441982",
 "Air Force Academy": "128328", "Oregon Tech": "209506",
 "Woodbury University – now University of Redlands, Los Angeles": "125897", "SUNY Purchase": "196219",
 "Anderson University (SC)": "217633",
}


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ").replace("saint ", "st ").replace("st. ", "st ")
    s = re.sub(r"\bthe\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\b(main campus|campus|at|in|of|and)\b", " ", s)
    return " ".join(s.split())


def grid_rows():
    """(member name, RD/Rolling cell) per grid row. Each row is anchored on its
    school-type word; a word belongs to the row whose anchor is nearest
    vertically, which reassembles names wrapped over several lines."""
    tsv = subprocess.run(["pdftotext", "-tsv", GRID_PDF, "-"],
                         capture_output=True, text=True, check=True).stdout
    pages = collections.defaultdict(list)
    for r in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if r["level"] == "5":
            pages[int(r["page_num"])].append(
                (float(r["left"]), float(r["top"]), float(r["width"]), r["text"]))
    out = []
    for p in sorted(pages):
        words = pages[p]
        header = [w for w in words if w[3] == "Rolling" and w[1] < 95]
        if not header:
            continue  # the notes page
        rd_x = header[0][0] + header[0][2] / 2
        ys = sorted(w[1] for w in words
                    if w[3] in ("Coed", "Women", "Men", "Coordinate")
                    and 75 < w[0] < 100 and w[1] > 95)
        names, rd = collections.defaultdict(list), collections.defaultdict(list)
        for x, y, w, t in words:
            if y <= 95 or not ys:
                continue
            i = min(range(len(ys)), key=lambda k: abs(ys[k] - y))
            if abs(ys[i] - y) > 14:
                continue
            if x + w < 80:
                names[i].append((round(y), x, t))
            elif abs(x + w / 2 - rd_x) < 14:
                rd[i].append(t)
        for i in range(len(ys)):
            out.append((" ".join(t for _, _, t in sorted(names[i])), " ".join(rd[i])))
    return out


def main():
    with open(APPLICATIONS, newline="") as f:
        rows = [line.split("\t") for line in f.read()[:-1].split("\n")]
    header, body = rows[0], rows[1:]
    if COLUMN not in header:
        at = header.index(AFTER) + 1
        header.insert(at, COLUMN)
        for r in body:
            r.insert(at, "")
    ci = header.index(COLUMN)
    ours = {r[0] for r in body}

    by_name = collections.defaultdict(set)
    for r in body:
        by_name[norm(r[1])].add(r[0])
    for r in csv.DictReader(open(URLS), delimiter="\t"):
        if r["unitid"] in ours and r["alias"]:
            by_name[norm(r["alias"])].add(r["unitid"])
    with zipfile.ZipFile(HD_ZIP) as z:
        hd = io.TextIOWrapper(z.open(z.namelist()[0]), encoding="latin-1")
        for r in csv.reader(hd):
            if r[0] in ours:
                by_name[norm(r[1])].add(r[0])

    # The first row wins where the grid lists a member more than once.
    rolling = {}
    for name, cell in grid_rows():
        ids = ALIASES[name].split(",") if name in ALIASES else by_name.get(norm(name), ())
        if len(ids) == 1 or name in ALIASES:
            for u in ids:
                rolling.setdefault(u, "true" if cell == "Rolling" else "false")
    assert set(rolling) <= ours, sorted(set(rolling) - ours)

    for r in body:
        r[ci] = rolling.get(r[0], "")
    with open(APPLICATIONS, "w", newline="") as f:
        f.write("\n".join("\t".join(r) for r in [header] + body) + "\n")
    counts = collections.Counter(r[ci] or "blank" for r in body)
    print(f"{COLUMN}: {counts['true']} true, {counts['false']} false, {counts['blank']} blank")


if __name__ == "__main__":
    main()
