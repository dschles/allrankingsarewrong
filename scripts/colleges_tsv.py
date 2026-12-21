"""Read the thirteen data/colleges/colleges_*.tsv masters as one wide per-college table.

Every file repeats KEYS at the front, but they do not share a row order, so the
join is on unitid; tests/colleges_tsv.rs pins that invariant, and
`college_yaml::load_colleges_tsv` reads them the same way. The first file is the
base: it fixes the college set and the row order.
"""
import csv
import math
from collections import Counter

KEYS = ["unitid", "university_name"]

COLLEGE_TSVS = [
    "colleges_applications.tsv",
    "colleges_selectivity.tsv",
    "colleges_rankings.tsv",
    "colleges_dates.tsv",
    "colleges_testing.tsv",
    "colleges_sat.tsv",
    "colleges_demographics.tsv",
    "colleges_geographic.tsv",
    "colleges_tuitions.tsv",
    "colleges_retention.tsv",
    "colleges_research.tsv",
    "colleges_religious.tsv",
    "colleges_honors.tsv",
]

# Files covering only part of the college set, joined as a left join.
# colleges_sat.tsv carries only the colleges that publish SAT quartiles,
# colleges_religious.tsv / colleges_honors.tsv only those colleges that have one.
PARTIAL_TSVS = {"colleges_sat.tsv", "colleges_religious.tsv", "colleges_honors.tsv"}

# Files whose second key column is the CDS name spelling rather than
# university_name; they still join on unitid, but the name is not cross-checked.
CDS_NAME_TSVS = {"colleges_sat.tsv"}
CDS_NAME_COLUMN = "a1_name_of_college_or_university"


def read_colleges(data_dir="data/colleges"):
    """The thirteen files joined on unitid into one wide (header, rows) pair."""
    n = len(KEYS)
    parts = []
    for name in COLLEGE_TSVS:
        path = f"{data_dir}/{name}"
        with open(path, newline="") as f:
            r = csv.reader(f, delimiter="\t")
            h = next(r)
            body = [row for row in r]
        keys = [KEYS[0], CDS_NAME_COLUMN] if name in CDS_NAME_TSVS else KEYS
        assert h[:n] == keys, f"{path} does not start with {keys}"
        parts.append((name, h, body))

    # Several masters carry their own cds_year, so a bare column name would
    # collide in the wide header and silently resolve to whichever file came
    # last. Qualify every repeated name with its source file's stem.
    repeated = Counter(c for _, h, _ in parts for c in h[n:])

    def cols(name, h):
        stem = name.removeprefix("colleges_").removesuffix(".tsv")
        return [f"{stem}_{c}" if repeated[c] > 1 else c for c in h[n:]]

    header, rows = [], []
    for i, (name, h, body) in enumerate(parts):
        path = f"{data_dir}/{name}"
        if i == 0:
            header, rows = h[:n] + cols(name, h), body
            continue
        header += cols(name, h)
        by_id = {row[0]: row for row in body}
        blank = [""] * (len(h) - n)
        for row in rows:
            extra = by_id.get(row[0])
            if extra is None:
                assert name in PARTIAL_TSVS, f"{path} is missing unitid {row[0]}"
                row += blank
                continue
            assert name in CDS_NAME_TSVS or extra[1] == row[1], \
                f"{path}: unitid {row[0]} named differently"
            row += extra[n:]
    assert len(set(header)) == len(header), "joined college header has duplicate columns"
    return header, rows


def read_college_dicts(data_dir="data/colleges"):
    """The same table as one dict per college, keyed by column name."""
    header, rows = read_colleges(data_dir)
    return [dict(zip(header, row)) for row in rows]


# --- Row order ----------------------------------------------------------------
# Colleges are grouped by institution_category: these four first, then every
# remaining category as its own group, largest first (ties alphabetical).
CATEGORY_ORDER = ["university", "public_university",
                  "religious_affiliated_university", "liberal-arts"]


def college_sort_key(header, rows):
    """A key function ordering colleges the way all_data_colleges.tsv is ordered:
    by CATEGORY_ORDER group, then acceptance_rate, then university_name. The group order depends on the
    category sizes across `rows`, so the key is built from the whole table."""
    ci = {c: i for i, c in enumerate(header)}
    counts = Counter(row[ci["institution_category"]].strip() for row in rows)
    rest = sorted((c for c in counts if c not in CATEGORY_ORDER),
                  key=lambda c: (-counts[c], c))
    group_pos = {c: i for i, c in enumerate(CATEGORY_ORDER + rest)}

    def key(row):
        acc = row[ci["acceptance_rate"]].strip()
        return (group_pos[row[ci["institution_category"]].strip()],
                float(acc) if acc else math.inf,
                row[ci["university_name"]])

    return key
