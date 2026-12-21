"""Read every QS workbook tab and emit matched non-rank data as JSON for build_qs.mjs."""
import csv
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
PRIMARY = ROOT / "data"
WORLD = "2027 QS World University Rankings 1.3 (For qs.com).xlsx"
SUBJECT = "QS World University Rankings by Subject 2026 - Public Results v1.4 (qs.com)_20.xlsx"


def read_tsv(name):
    with (PRIMARY / "colleges" / name).open(newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def norm(name):
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    name = re.sub(r"\s*\([A-Z][A-Z0-9]+\)", "", name)
    name = re.sub(r"^the\s+", "", name.lower()).replace("&", "and")
    return re.sub(r"[^a-z0-9]", "", name)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace("&", "and")).strip("_")


# Explicit spelling/campus matches, reviewed against the app's names and aliases.
MANUAL = {
    "Babson College, F.W. Olin Graduate School of Business": "Babson College",
    "Baruch College": "CUNY Bernard M Baruch College",
    "Binghamton University SUNY": "Binghamton University",
    "California Institute of Technology (Caltech)": "Caltech",
    "California Polytechnic State University": "California Polytechnic State University - San Luis Obispo",
    "Colorado State University": "Colorado State University - Fort Collins",
    "Fashion Institute of Technology (FIT), SUNY": "Fashion Institute of Technology",
    "Florida Atlantic University - Boca Raton": "Florida Atlantic University",
    "IU-Indianapolis": "Indiana University Indianapolis",
    "Indiana University Bloomington": "Indiana University",
    "Indiana University Indianapolis (IU Indianapolis)": "Indiana University Indianapolis",
    "Kent State University": "Kent State University at Kent",
    "Miami University": "Miami University - Ohio",
    "SUNY - College of Environemntal Science and Forestry": "SUNY College of Environmental Science and Forestry",
    "Stony Brook University, State University of New York": "Stony Brook University",
    "Texas A&M University": "Texas A&M University - College Station",
    "The City College of New York": "CUNY City College",
    "The New School, New York City and Paris": "The New School",
    "University at Albany SUNY": "University at Albany",
    "University at Buffalo SUNY": "University at Buffalo",
    "University of Arkansas Fayetteville": "University of Arkansas",
    "University of Colorado Denver | Anschutz Medical Campus": "University of Colorado Denver",
    "University of Missouri, Columbia": "University of Missouri",
    "University of Oklahoma": "University of Oklahoma - Norman",
    "University of Texas El Paso": "University of Texas at El Paso",
    "Virginia Polytechnic Institute and State University": "Virginia Tech",
}

AMBIGUOUS = {
    "City University of New York": "System-level entry; cannot assign to one CUNY campus.",
    "University of Minnesota (System)": "System-level entry; cannot assign to one Minnesota campus.",
}

# User-requested duplication of the same QS institution result to both campuses.
SHARED = {"Embry-Riddle Aeronautical University": (133553, 104586)}

# These distinct institutions are outside the app's 1,308-college universe.
# Do not assign a separate medical school or specialist institution to a similar name.
OUTSIDE = {
    "Baylor College of Medicine", "CUNY Graduate School and University Center",
    "Cranbrook Academy of Art", "Curtis Institute of Music",
    "Icahn School of Medicine at Mount Sinai", "Kendall College", "Mayo Medical School",
    "Medical College of Wisconsin", "Medical University of South Carolina",
    "Monterey Institute of International Studies", "Oregon Health & Science University (OHSU)",
    "Otis College of Art and Design", "Rush University", "School of Visual Arts (SVA)",
    "Scripps Research", "State University of New York Health Science Center at Brooklyn",
    "The Rockefeller University", "The University of Connecticut Health Center",
    "The University of Texas Health Science Center at Houston",
    "The University of Texas M. D. Anderson Cancer Center",
    "The University of Texas Southwestern Medical Center at Dallas",
    "University of California, San Francisco", "University of Kansas Medical Center",
    "University of Maryland, Baltimore", "University of Massachusetts Medical School - Worcester",
    "University of Texas Medical Branch - Galveston",
}

base = read_tsv("colleges_applications.tsv")
canonical = {int(r["unitid"]): r["university_name"] for r in base}
assert len(base) == len(canonical) == 1308
lookup = {}
for r in base + read_tsv("colleges_urls.tsv"):
    uid = int(r["unitid"])
    if uid not in canonical:
        continue
    for name in [r["university_name"], r.get("alias")]:
        if name:
            key = norm(name)
            assert key not in lookup or lookup[key] == uid, (name, uid)
            lookup[key] = uid
manual = {name: lookup[norm(target)] for name, target in MANUAL.items()}
matched_names = {}
excluded_names = Counter()


def match(name):
    name = name.strip()
    if name in AMBIGUOUS or name in OUTSIDE:
        excluded_names[name] += 1
        return ()
    if name in SHARED:
        uids = SHARED[name]
    else:
        uid = manual.get(name, lookup.get(norm(name)))
        assert uid is not None, f"Unreviewed US institution: {name}"
        uids = (uid,)
    assert all(uid in canonical for uid in uids)
    matched_names[name] = uids
    return uids


columns = [
    {"name": "unitid", "description": "App/IPEDS institution identifier", "source": "App college universe", "type": "integer"},
    {"name": "university_name", "description": "Canonical university name used in the app", "source": "App college universe", "type": "text"},
]
data = {}
coverage = []


def extract(sheet, specs, first_row, name_col, country_col, source):
    seen = set()
    us_rows = 0
    for row in sheet.iter_rows(min_row=first_row, values_only=True):
        if row[country_col] != "United States of America":
            continue
        us_rows += 1
        for uid in match(row[name_col]):
            assert uid not in seen, f"Duplicate college in {sheet.title}: {uid}"
            seen.add(uid)
            record = data.setdefault(uid, {})
            for spec in specs:
                value = row[spec["index"]]
                if value in (None, "", "-"):
                    value = None
                elif spec["type"] == "score":
                    assert isinstance(value, (int, float)) and 0 <= value <= 100, (sheet.title, uid, value)
                assert spec["name"] not in record
                record[spec["name"]] = value
    coverage.append({"source": source, "sheet": sheet.title, "us_rows": us_rows, "matched": len(seen)})
    columns.extend(specs)


world = openpyxl.load_workbook(PRIMARY / WORLD, read_only=True, data_only=True)
assert world.sheetnames == ["Sheet1"]
sheet = world.worksheets[0]
world_fields = [
    (4, "country", "Country/Territory", "text"),
    (5, "region", "Region", "text"),
    (6, "size_classification", "Size classification (source code)", "text"),
    (7, "focus_classification", "Focus classification (source code)", "text"),
    (8, "research_classification", "Research classification (source code)", "text"),
    (9, "status", "Institution status", "text"),
    (10, "academic_reputation_score", "Academic reputation", "score"),
    (12, "employer_reputation_score", "Employer reputation", "score"),
    (14, "faculty_student_score", "Faculty/student indicator", "score"),
    (16, "citations_per_faculty_score", "Citations per faculty", "score"),
    (18, "international_faculty_score", "International faculty", "score"),
    (20, "international_students_score", "International students", "score"),
    (22, "international_research_network_score", "International research network", "score"),
    (24, "employment_outcomes_score", "Employment outcomes", "score"),
    (26, "sustainability_score", "Sustainability", "score"),
    (28, "overall_score", "Overall composite", "score"),
]
world_headers = list(sheet.iter_rows(min_row=3, max_row=3, values_only=True))[0]
specs = [{"name": "qs_2027_world_" + key, "index": i, "description": label,
          "type": kind, "source": "World 2027", "sheet": sheet.title,
          "source_header": world_headers[i], "source_column": openpyxl.utils.get_column_letter(i + 1)}
         for i, key, label, kind in world_fields]
extract(sheet, specs, 4, 3, 4, "World 2027")

subject = openpyxl.load_workbook(PRIMARY / SUBJECT, read_only=True, data_only=True)
assert len(subject.sheetnames) == 62
assert {"Index", "methodology"} <= set(subject.sheetnames)
methodology = list(subject["methodology"].values)
methods = {norm(r[2]): r for r in methodology[1:] if r[2]}
subject_metrics = [
    (4, "academic_reputation_score", "Academic reputation"),
    (6, "employer_reputation_score", "Employer reputation"),
    (8, "citations_per_paper_score", "Citations per paper"),
    (10, "h_index_score", "H-index indicator"),
    (12, "international_research_network_score", "International research network"),
    (14, "overall_score", "Overall composite"),
]
method_rows = []
for sheet in subject:
    if sheet.title in {"Index", "methodology"}:
        continue
    header_rows = list(sheet.iter_rows(min_row=1, max_row=4, values_only=True))
    label = header_rows[1][0]
    method = methods[norm(label)]
    weights = list(method[3:8])
    assert all((a or 0) == (b or 0) for a, b in zip(weights, header_rows[1][5:10]))
    assert abs(sum(v or 0 for v in weights) - 1) < 1e-9
    method_rows.append({"subject": label, "sheet": sheet.title, "subject_id": method[0],
                        "subject_code": method[1], "weights": weights})
    specs = [{"name": f"qs_2026_{slug(label)}_{key}", "index": i,
              "description": f"{label}: {metric}", "type": "score", "source": "Subject 2026",
              "sheet": sheet.title, "source_header": header_rows[3][i],
              "source_column": openpyxl.utils.get_column_letter(i + 1),
              "weight": weights[k] if k < 5 else None}
             for k, (i, key, metric) in enumerate(subject_metrics)]
    extract(sheet, specs, 5, 2, 3, "Subject 2026")

headers = [c["name"] for c in columns]
assert len(headers) == len(set(headers)) == 378
assert all("rank" not in h for h in headers)
assert len(coverage) == 61 and len(method_rows) == len(methods) == 60
rows = [[uid, canonical[uid], *[data[uid].get(h) for h in headers[2:]]] for uid in sorted(data)]
for i, c in enumerate(columns):
    c["nonmissing"] = sum(r[i] is not None for r in rows)
assert all(any(v is not None for v in row[2:]) for row in rows)
print(json.dumps({"headers": headers, "rows": rows, "columns": columns,
                  "coverage": coverage, "methodology": method_rows,
                  "matches": [{"qs_name": n, "unitid": u, "university_name": canonical[u]}
                              for n, uids in sorted(matched_names.items()) for u in uids],
                  "exclusions": [{"qs_name": n, "rows": count, "reason": AMBIGUOUS.get(n, "Distinct institution outside the app's 1,308-college universe.")}
                                 for n, count in sorted(excluded_names.items())],
                  "world_file": WORLD, "subject_file": SUBJECT}, allow_nan=False))
