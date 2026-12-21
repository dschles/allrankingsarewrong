"""Shared helpers for the ranking builders: reading data, college
display names, and writing a ranking TSV to rankings."""
import csv
import functools
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PRIMARY = os.path.join(ROOT, "data")

# Names shown in full although they end in " University" or " College":
# dropping the suffix would collide with another college's short name.
KEEP_FULL = {
    "American University", "Benedictine College", "Boston College", "Boston University",
    "Carroll College", "Cornell College", "Emmanuel College", "Franklin College",
    "Georgetown College", "Kettering College", "Monmouth College", "New York University",
    "North Central College", "Regis College", "Simpson College", "Thomas College",
    "Union College", "Wayne State College", "Wesleyan College", "Westminster College",
    "Wilmington College",
}


def read_tsv(relpath):
    """Rows of a data TSV as dicts."""
    with open(os.path.join(PRIMARY, relpath), newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def by_unitid(relpath):
    """A data TSV as {unitid: row}; the last row wins on a repeat."""
    return {int(r["unitid"]): r for r in read_tsv(relpath)}


def num(value):
    """A cell as a float, or None when it is blank or not a number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def short_name(name):
    """The short display name: drop a trailing " University" / " College",
    else abbreviate a leading "University of " to "U. of "."""
    if name not in KEEP_FULL:
        for suffix in (" University", " College"):
            if name.endswith(suffix):
                return name[: -len(suffix)]
    if name.startswith("University of "):
        name = "U. of " + name[len("University of "):]
    return name.replace("Texas A&M University", "Texas A&M")


@functools.cache
def colleges():
    """{unitid: display name} for every college, from colleges_applications.tsv."""
    return {int(r["unitid"]): short_name(r["university_name"])
            for r in read_tsv("colleges/colleges_applications.tsv")}


@functools.cache
def full_names():
    """{unitid: full college name}; ties in a ranking are broken by this name."""
    return {int(r["unitid"]): r["university_name"]
            for r in read_tsv("colleges/colleges_applications.tsv")}


def write_ranking(out_dir, key, columns, rows, ranked=True):
    """Write `rows` (dicts holding `unitid` and each of `columns`, already in
    ranking order) to <out_dir>/<key>.tsv behind unitid, rank and name.
    None is written as a blank; floats that are whole numbers lose the ".0"."""
    names = colleges()
    path = os.path.join(out_dir, key + ".tsv")
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def cell(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return str(int(v)) if v == int(v) else repr(v)
        return str(v)

    with open(path, "w", newline="") as f:
        f.write("\t".join(["unitid", "rank", "name"] + columns) + "\n")
        for i, row in enumerate(rows, 1):
            f.write("\t".join([str(row["unitid"]), str(i) if ranked else "", names[row["unitid"]]]
                              + [cell(row.get(c)) for c in columns]) + "\n")
