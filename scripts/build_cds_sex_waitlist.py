"""Extract CDS section C1 (applicants, admits, enrollees by sex) and C2
(waiting list) from the files in data_sources/cds.

Writes two files:

data/colleges/colleges_sex_admissions.tsv
    One row per college, from its most recent CDS file that reports C1 by
    sex. Counts, acceptance rate and yield for men and women.

data/colleges/colleges_waitlist.tsv
    One row per college with any waiting-list count in the 2021-2025 files,
    wide by year like colleges_ed_historic.tsv. The year is the filename
    year, so 2025 is the 2025-26 CDS (Fall 2025 admissions).

Every file is reduced to plain text lines (pdftotext -layout for PDF, the
cell rows of an xlsx or docx, table rows of HTML) and the same label regexes
are applied to all of them. A value is the number ending the label's line,
or the first following line that is only a number.
"""
import csv
import html
import os
import re
import subprocess
import sys
import zipfile
import xml.etree.ElementTree as ET

CDS_DIR = "data_sources/cds"
OUT_DIR = "data/colleges"
APPLICATIONS = f"{OUT_DIR}/colleges_applications.tsv"
WAITLIST_YEARS = [2021, 2022, 2023, 2024, 2025]

# Manual corrections to what the files say.
# Colleges left out of the sex-admissions file: Kent State's 2025 file is a
# Word document with a few hundred applicants (a regional campus or a draft),
# Idaho State reports more enrolled than admitted men, and Mississippi State's
# spreadsheet is laid out in a way the parser does not read.
SEX_EXCLUDE = {"203517", "142276", "176080"}
# Cincinnati's 2025 PDF prints 180508 women applicants; its own total of
# 33750 makes it 18508.
C1_FIX = {("201885", 2025): {"applied_women": 18508}}
# Montclair State, Pratt and Dayton report more students admitted off the
# waiting list than accepted a place on it; accepted is set to admitted there.
WAITLIST_ACCEPTED_IS_ADMITTED = {"185590", "194578", "202480"}

# --- File readers: each returns a list of text lines -------------------------

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def col_index(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n


def xlsx_lines(path):
    z = zipfile.ZipFile(path)
    strings = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            strings.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target")
            for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    lines = []
    for sh in wb.find("m:sheets", NS):
        target = rels[sh.get("{%s}id" % NS["r"])]
        target = target if target.startswith("xl/") else "xl/" + target.lstrip("/")
        if target not in z.namelist():
            continue
        for row in ET.fromstring(z.read(target)).iter("{%s}row" % NS["m"]):
            # The 2025 template repeats every question in an "answer sheet"
            # block from column AA on; keep it as its own line so the two
            # blocks never share a line.
            left, right = [], []
            for c in row.findall("m:c", NS):
                v = c.find("m:v", NS)
                t = c.get("t")
                if t == "s" and v is not None:
                    val = strings[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
                elif v is not None and v.text is not None:
                    val = v.text
                else:
                    continue
                val = re.sub(r"\s+", " ", val).strip()
                if val:
                    (left if col_index(c.get("r")) <= 26 else right).append(val)
            for cells in (left, right):
                if cells:
                    lines.append("  ".join(cells))
    return lines


def docx_lines(path):
    x = zipfile.ZipFile(path).read("word/document.xml").decode("utf8")
    x = re.sub(r"</w:p>", "\n", x)
    x = re.sub(r"</w:tc>", "\t", x)
    x = re.sub(r"</w:tr>", "\n", x)
    return text_lines(html.unescape(re.sub(r"<[^>]+>", "", x)))


def html_lines(path):
    t = open(path, encoding="utf-8", errors="ignore").read()
    t = re.sub(r"(?is)<(script|style).*?</\1>", "", t)
    t = re.sub(r"(?i)</(tr|p|div|li|h\d)\s*>", "\n", t)
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"(?i)</t[dh]\s*>", "\t", t)
    return text_lines(html.unescape(re.sub(r"<[^>]+>", "", t)))


def pdf_lines(path):
    out = subprocess.run(["pdftotext", "-layout", path, "-"],
                         capture_output=True, text=True, errors="ignore")
    return text_lines(out.stdout)


def text_lines(text):
    lines = []
    for l in text.splitlines():
        l = re.sub(r"\s+", " ", l).strip()
        if l:
            lines.append(l)
    return lines


READERS = {".pdf": pdf_lines, ".xlsx": xlsx_lines, ".xlsm": xlsx_lines,
           ".html": html_lines, ".docx": docx_lines}

# --- Field extraction --------------------------------------------------------

NUM_TOKEN = re.compile(r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.0+)?")


def numbers_in(text):
    """The leading run of whole-number tokens in text ("17,467 35,401 x" ->
    [17467, 35401]; "2078.0" -> [2078]; "C or t" -> [])."""
    out = []
    for tok in re.sub(r"\([^)]*\)", " ", text).split():
        tok = tok.strip("_:")
        if not tok:
            continue
        if NUM_TOKEN.fullmatch(tok):
            out.append(int(NUM_TOKEN.fullmatch(tok).group(1).replace(",", "")))
        elif out or not re.fullmatch(r"[_:]+", tok):
            break
    return out


def values_after(lines, i, pos):
    """Numbers following position pos on line i, else the numbers on the first
    of the next two lines that holds nothing but numbers."""
    nums = numbers_in(lines[i][pos:])
    if nums:
        return nums
    for j in (i + 1, i + 2):
        if j < len(lines):
            nums = numbers_in(lines[j])
            if nums and nums == numbers_in(lines[j] + " x")[: len(nums)] \
                    and len(lines[j].split()) == len(nums):
                return nums
    return []


def sex_of(label):
    if re.search(r"\b(women|females?)\b", label, re.I):
        return "women"
    if re.search(r"\b(men|males?)\b", label, re.I):
        return "men"
    return None


STAGE = re.compile(r"\b(who applied|were admitted|who were admitted|admitted|"
                   r"who enrolled|enrolled)\b", re.I)
STAGE_KEY = {"applied": "applied", "admitted": "admitted", "enrolled": "enrolled"}


def stage_of(word):
    return STAGE_KEY[word.lower().split()[-1]]


def extract_c1(lines):
    """{'applied_men': n, ...}. Rows are either labelled by sex ("Total
    first-time, first-year women who applied 27445") or laid out as a matrix
    under a "Men Women ..." header ("Total first-time, first-year who applied
    31,665 44,582 0 76,247"). Enrolled is the explicit total line when present,
    else full-time plus part-time."""
    found, parts = {}, {}
    header = None  # 'sex' or 'residency': the last column header seen

    def put(stage, sex, v, ftpt):
        if stage == "enrolled" and ftpt:
            parts.setdefault(sex, {}).setdefault(ftpt, v)
        else:
            found.setdefault(f"{stage}_{sex}", v)

    for i, l in enumerate(lines):
        l = re.sub(r"\b(in )?fall \d{4}\b", "", l, flags=re.I)
        low = l.lower()
        if not re.search(r"\d", l):
            if "in-state" in low or "residency breakdown" in low:
                header = "residency"
            elif len(l.split()) <= 8 and re.search(r"\bmen\b", low) \
                    and re.search(r"\bwomen\b", low):
                header = "sex"
        if "first-year" not in low and "freshman" not in low:
            continue
        if "provide the number" in low or "applicants should" in low:
            continue
        m = STAGE.search(l)
        if not m:
            continue
        label = l[: m.start()]
        ftpt = re.match(r"(total )?(full|part)-time", label, re.I)
        ftpt = ftpt.group(2).lower() if ftpt else None
        sex = sex_of(label)
        if sex:
            nums = values_after(lines, i, m.end())
            if nums:
                put(stage_of(m.group(1)), sex, nums[0], ftpt)
        elif header == "sex" and re.match(r"(total|full-time|part-time)\b", low):
            nums = values_after(lines, i, m.end())
            if len(nums) >= 2:
                put(stage_of(m.group(1)), "men", nums[0], ftpt)
                put(stage_of(m.group(1)), "women", nums[1], ftpt)
    for sex, p in parts.items():
        if f"enrolled_{sex}" not in found and "full" in p:
            found[f"enrolled_{sex}"] = p["full"] + p.get("part", 0)
    return found


WAITLIST_LABELS = [
    ("offered", r"offered a placed? on (the )?wait(ing|-)? ?list"),
    ("accepted", r"accepting a place on (the )?wait(ing|-)? ?list"),
    ("admitted", r"wait-?listed students admitted"),
]


def extract_c2(lines):
    found = {}
    for i, l in enumerate(lines):
        for key, pat in WAITLIST_LABELS:
            m = re.search(pat, l, re.I)
            if m and key not in found and "number" in l[: m.start()].lower():
                pos = m.end()
                if re.match(r"\d(?!\d)", l[pos:]):  # a footnote glued to the label
                    pos += 1
                nums = values_after(lines, i, pos)
                if nums:
                    found[key] = nums[0]
    return found


# --- Drive -------------------------------------------------------------------

def cds_files():
    """{unitid: {year: path}} for every readable file."""
    files = {}
    for name in sorted(os.listdir(CDS_DIR)):
        m = re.fullmatch(r"(\d+)_(\d{4})(\.\w+)", name)
        if not m or m.group(3) not in READERS:
            continue
        files.setdefault(m.group(1), {})[int(m.group(2))] = f"{CDS_DIR}/{name}"
    return files


def read_lines(path):
    try:
        return READERS[os.path.splitext(path)[1]](path)
    except Exception as e:  # a corrupt file should not stop the run
        print(f"unreadable {path}: {e}", file=sys.stderr)
        return []


def rate(num, den):
    return f"{num / den:.3f}" if num is not None and den else ""


def main():
    with open(APPLICATIONS, newline="") as f:
        colleges = [(r["unitid"], r["university_name"])
                    for r in csv.DictReader(f, delimiter="\t")]
    files = cds_files()

    sex_rows, wait_rows = [], []
    for unitid, name in colleges:
        years = files.get(unitid)
        if not years:
            continue
        cache = {}

        def lines_for(y):
            if y not in cache:
                cache[y] = read_lines(years[y])
            return cache[y]

        for y in sorted(years, reverse=True):
            if unitid in SEX_EXCLUDE:
                break
            c1 = extract_c1(lines_for(y))
            c1.update(C1_FIX.get((unitid, y), {}))
            have = [s for s in ("men", "women")
                    if f"applied_{s}" in c1 and f"admitted_{s}" in c1]
            if not have:
                continue
            if len(have) == 1:
                print(f"{unitid} {name} {y}: only {have[0]} reported", file=sys.stderr)
            g = lambda k: c1.get(k, "")
            for s in have:
                if c1[f"admitted_{s}"] > c1[f"applied_{s}"] or \
                        c1.get(f"enrolled_{s}", 0) > c1[f"admitted_{s}"]:
                    print(f"{unitid} {name} {y}: {s} counts out of order {c1}", file=sys.stderr)
            sex_rows.append([
                unitid, name, f"{y}-{(y + 1) % 100:02d}",
                g("applied_men"), g("applied_women"),
                g("admitted_men"), g("admitted_women"),
                g("enrolled_men"), g("enrolled_women"),
                rate(c1.get("admitted_men"), c1.get("applied_men")),
                rate(c1.get("admitted_women"), c1.get("applied_women")),
                rate(c1.get("enrolled_men"), c1.get("admitted_men")),
                rate(c1.get("enrolled_women"), c1.get("admitted_women")),
            ])
            break

        wl = {y: extract_c2(lines_for(y)) for y in WAITLIST_YEARS if y in years}
        if unitid in WAITLIST_ACCEPTED_IS_ADMITTED:
            for c2 in wl.values():
                if c2.get("admitted", 0) > c2.get("accepted", 0):
                    c2["accepted"] = c2["admitted"]
        if any(wl.values()):
            row = [unitid, name]
            for key, _ in WAITLIST_LABELS:
                row += [wl.get(y, {}).get(key, "") for y in WAITLIST_YEARS]
            wait_rows.append(row)

    with open(f"{OUT_DIR}/colleges_sex_admissions.tsv", "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["unitid", "university_name", "cds_year",
                    "applied_men", "applied_women", "admitted_men", "admitted_women",
                    "enrolled_men", "enrolled_women",
                    "acceptance_rate_men", "acceptance_rate_women",
                    "yield_men", "yield_women"])
        w.writerows(sex_rows)

    with open(f"{OUT_DIR}/colleges_waitlist.tsv", "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        header = ["unitid", "university_name"]
        for key, _ in WAITLIST_LABELS:
            header += [f"waitlist_{key}_{y}" for y in WAITLIST_YEARS]
        w.writerow(header)
        w.writerows(wait_rows)

    print(f"sex admissions: {len(sex_rows)} colleges; waitlist: {len(wait_rows)} colleges")


if __name__ == "__main__":
    main()
