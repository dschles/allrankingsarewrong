#!/usr/bin/env python3
"""Build the data files of the table explorer in browse.

Writes browse/catalog.js (the list of tables and the college filters)
and one browse/tables/<path>.js per TSV in data and rankings. The page
loads them with script tags, so it works when opened from disk.

The college filters are read from browse/build_your_ranking/data.js, so run
build_ranking_builder.py first when the data changed.
"""
import json
import re
import shutil
from pathlib import Path

from explorer_labels import label

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "browse"
SOURCES = [("rankings", "Ranking"), ("data", "Data")]
MACROS = {
    "agriculture": "Agriculture & Food Science", "art": "Arts", "business_finance": "Business & Economics",
    "cs_and_math": "Computer Science", "education": "Education", "engineering": "Engineering",
    "health": "Health Sciences", "humanities": "Humanities", "life_natural_sci": "Life & Natural Sciences",
    "physical_math": "Physical Sciences & Math", "pro": "Professional", "social_sciences": "Social Sciences",
}
# Rankings marked with a star and listed first in the index. Add table ids here.
STARRED = ["rankings/admissions/selectivity", "rankings/money/financial-health", "rankings/outcomes/earnings-global"]
# Folders of data left out of the explorer.
SKIPPED = {"data/other"}
FILTERS = [("selrank", "Selectivity", "selectivity_tiers"), ("tier", "Acceptance rate", "acceptance_tiers"),
           ("category", "College category", "categories")]


def words(slug):
    text = re.sub(r"[-_]+", " ", slug).strip()
    return text[:1].upper() + text[1:]


def title(source, rel):
    """Display title of the table at `rel`, a path inside `source` without its extension."""
    stem = rel.name
    if source == "data":
        return words(stem.removeprefix("colleges_") if rel.parent.name == "colleges" else stem)
    if stem in MACROS:
        return MACROS[stem]
    head, _, macro = stem.partition("-")
    return f"Earnings: {MACROS[macro]}" if head == "earnings" and macro in MACROS else words(stem)


def plain(markdown):
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    return text.replace("`", "").replace("**", "").strip()


def pattern(token):
    """Regex for a file name as a README writes it, where * and <word> stand for any name."""
    return re.compile(re.sub(r"\\\*|<[^>]*>", "[^/]*", re.escape(token)))


class Section:
    def __init__(self, heading, parent):
        self.heading, self.parent, self.lines = heading, parent, []

    def blocks(self):
        """The section's paragraphs and tables, each a list of lines."""
        out, current = [], []
        for line in self.lines + [""]:
            if line.strip():
                current.append(line)
            elif current:
                out.append(current)
                current = []
        return out

    def tokens(self, own):
        """File names in the heading and any "Files:" line, or in the whole body."""
        text = self.heading + " " + " ".join(
            line for line in self.lines if not own or line.startswith(("Files:", "File:")))
        return re.findall(r"`([^`\s]*\.tsv)`", text)

    def matches(self, rel, own):
        return any(pattern(t).fullmatch(rel if "/" in t else rel.rsplit("/", 1)[-1]) for t in self.tokens(own))


def is_prose(block):
    return not block[0].startswith(("|", "Files:", "File:", "```", "#", "- ", "* ")) and not block[0][0].isspace()


def columns_of(blocks):
    out = {}
    for block in blocks:
        for line in block:
            cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
            if len(cells) >= 2:
                for name in re.findall(r"`([^`]+)`", cells[0]):
                    out[name] = plain(" | ".join(cells[1:]))
    return out


def read_sections(readme):
    sections, parent, current = [], None, None
    for line in readme.read_text(encoding="utf-8").split("\n"):
        if line.startswith("## "):
            parent = current = Section(line[3:], None)
            sections.append(current)
        elif line.startswith("### "):
            current = Section(line[4:], parent)
            sections.append(current)
        elif current:
            current.lines.append(line)
    return sections


def document(sections, rel):
    """(description, {column: meaning}) of the table at `rel`, from its README section."""
    columns = {}
    for s in sections:
        if s.heading == "Conventions":
            columns.update(columns_of(s.blocks()))
    section = next((s for own in (True, False) for s in sections if s.parent and s.matches(rel, own)), None)
    if not section:
        return "", columns
    columns.update(columns_of(section.parent.blocks()))
    blocks = section.blocks()
    # A section covering several files may give each a paragraph that opens with its name.
    mine = next((i for i, b in enumerate(blocks) if b[0].startswith(f"`{rel}`")), None)
    if mine is None:
        columns.update(columns_of(blocks))
        prose = next((b for b in blocks if is_prose(b)), None)
    else:
        prose = blocks[mine]
        columns.update(columns_of(next(([b] for b in blocks[mine + 1:] if b[0].startswith("|")), [])))
    prose = prose or next((b for b in section.parent.blocks() if is_prose(b)), None)
    description = plain(" ".join(prose)) if prose else ""
    description = re.sub(r"^Algorithm: (.)", lambda m: m.group(1).upper(), description)
    return description, columns


def first_sentence(text):
    return re.split(r"(?<=[a-z0-9)]\.)\s+(?=[A-Z])", text, maxsplit=1)[0]


def read_table(path):
    """(header, rows) of a TSV, without its ## comment lines and with short rows padded."""
    lines = [line for line in path.read_text(encoding="utf-8").split("\n") if not line.startswith("#")]
    while lines and not lines[-1]:
        lines.pop()
    rows = [line.split("\t") for line in lines]
    width = max(len(r) for r in rows)
    return rows[0], [r + [""] * (width - len(r)) for r in rows[1:]]


def by_unitid(path):
    header, rows = read_table(ROOT / path)
    return {row[header.index("unitid")]: dict(zip(header, row)) for row in rows}


def colleges():
    """({unitid: [selectivity tier, acceptance tier, category, name, short name, degrees, website,
    city, state, acceptance rate, [rank in each starred ranking],
    selectivity rank, selectivity score]}, the filter groups)."""
    text = (OUT / "build_your_ranking" / "data.js").read_text(encoding="utf-8")
    data = json.loads(text[text.index("{"):].rstrip().rstrip(";"))
    urls, places = by_unitid("data/colleges/colleges_urls.tsv"), by_unitid("data/colleges/colleges_geographic.tsv")
    starred = [by_unitid(f"{table_id}.tsv") for table_id in STARRED]
    selectivity = by_unitid("rankings/admissions/selectivity.tsv")

    def extras(unitid):
        place = places.get(unitid, {})
        return [urls.get(unitid, {}).get("url", ""), place.get("city", ""), place.get("state", ""),
                selectivity.get(unitid, {}).get("accept", ""), [r.get(unitid, {}).get("rank", "") for r in starred],
                selectivity.get(unitid, {}).get("rank", ""), selectivity.get(unitid, {}).get("selscore", "")]

    return ({str(c["unitid"]): [c.get(key) or "" for key, _, _ in FILTERS] + [c["name"], c["short_name"], c["degrees"]]
             + extras(str(c["unitid"])) for c in data["colleges"]},
            [[label, data[options]] for _, label, options in FILTERS])


def slug(text):
    """A major category as it appears in an address. The page builds the same slug from the name."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# The columns of a major's page: (file, column, heading). Meanings come from data/README.md.
MAJOR_COLUMNS = [
    ("awarded", "unitid", "ID"), ("awarded", "university_name", "College"), ("awarded", "major_name", "Major"),
    ("awarded", "cip_code", "CIP"), ("awarded", "ipeds_2025_degrees_awarded", "Degrees 2025"),
    ("awarded", "ipeds_2025_degrees_awarded_female", "Women"),
    ("awarded", "ipeds_2025_degrees_awarded_international", "International"),
    ("awarded", "ipeds_2025_degrees_awarded_secondary", "Second majors"),
    ("earnings", "inferred_earnings_5yr_msa", "Earnings, adjusted"), ("earnings", "ipeds_2024_earn_5_year_p50", "Earnings, reported"),
    ("earnings", "ipeds_2024_employment", "Employed"), ("earnings", "roi_10_year_minus_opp_cost_in_state", "ROI in state"),
    ("earnings", "roi_10_year_minus_opp_cost_out_of_state", "ROI out of state"), ("debt", "debt", "Debt"),
    ("selectivity", "major_acceptance_rate", "Acceptance rate"), ("admissions", "admits_by", "Admits by"),
]
PROGRAM_KEY = ("unitid", "cip_code", "major_name", "major_category")


def build_majors(sections):
    """Write tables/majors/index.js, the degrees and earnings of each major category at each college,
    and one tables/majors/<slug>.js per category with its programs. Returns the number of categories."""
    yaml = (ROOT / "data" / "degrees" / "majors.yaml").read_text(encoding="utf-8")
    areas = {name.strip().strip("'\""): MACROS.get(macro.strip(), words(macro.strip()))
             for name, macro in re.findall(r"^- category: (.*)\n  macro_category: (.*)$", yaml, re.M)}
    files, meanings = {}, {}
    for name in sorted({f for f, _, _ in MAJOR_COLUMNS}):
        header, rows = read_table(ROOT / "data" / "degrees" / f"degrees_{name}.tsv")
        key = [header.index(k) for k in PROGRAM_KEY]
        files[name] = (header, rows if name == "awarded" else {tuple(r[i] for i in key): r for r in rows})
        meanings.update(document(sections, f"degrees/degrees_{name}.tsv")[1])
    header, programs = files["awarded"]
    key = [header.index(k) for k in PROGRAM_KEY]
    by_category = {}
    for row in programs:
        by_category.setdefault(row[key[3]], []).append(row)
    out = OUT / "tables" / "majors"
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for category in sorted(by_category):
        rows, totals = [], {}
        for row in by_category[category]:
            program = tuple(row[i] for i in key)
            joined = []
            for name, column, _ in MAJOR_COLUMNS:
                head, table = files[name]
                source = row if name == "awarded" else table.get(program)
                joined.append(source[head.index(column)] if source else "")
            rows.append(joined)
            degrees, earnings = joined[4], joined[8]
            if degrees.isdigit() and int(degrees):
                total = totals.setdefault(joined[0], [0, 0, 0])
                total[0] += int(degrees)
                if earnings:
                    total[1] += int(degrees)
                    total[2] += round(int(degrees) * float(earnings))
        rows.sort(key=lambda r: -int(r[4] or 0))
        table_id, area = f"majors/{slug(category)}", areas.get(category, "")
        (out / f"{slug(category)}.js").write_text("window.EXPLORER.add(" + dump({
            "id": table_id, "name": category, "area": area,
            "columns": {column: meanings[column] for _, column, _ in MAJOR_COLUMNS if column in meanings},
            "header": [column for _, column, _ in MAJOR_COLUMNS], "labels": [heading for _, _, heading in MAJOR_COLUMNS],
            "rows": "\n".join("\t".join(r) for r in rows),
        }) + ");\n", encoding="utf-8")
        # Per college: unit ID, degrees, degrees with an earnings figure, and the sum of degrees x earnings.
        index.append([slug(category), category, area, ";".join(f"{u},{t[0]},{t[1]},{t[2]}" for u, t in totals.items())])
    (out / "index.js").write_text("window.EXPLORER.add(" + dump({"id": "majors/index", "majors": index}) + ");\n", encoding="utf-8")
    return len(index)


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def build():
    shutil.rmtree(OUT / "tables", ignore_errors=True)
    catalog = []
    for source, kind in SOURCES:
        sections = read_sections(ROOT / source / "README.md")
        for path in sorted((ROOT / source).rglob("*.tsv")):
            rel = path.relative_to(ROOT / source).with_suffix("")
            table_id = f"{source}/{rel.as_posix()}"
            if f"{source}/{rel.parts[0]}" in SKIPPED:
                continue
            header, rows = read_table(path)
            description, columns = document(sections, rel.as_posix() + ".tsv")
            folder = words(" / ".join(rel.parent.parts))
            target = OUT / "tables" / f"{table_id}.js"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("window.EXPLORER.add(" + dump({
                "id": table_id, "description": description,
                "columns": {name: columns[name] for name in header if name in columns},
                "header": header, "labels": [label(table_id, name) for name in header], "rows": "\n".join("\t".join(r) for r in rows),
            }) + ");\n", encoding="utf-8")
            catalog.append([table_id, title(source, rel), kind, folder, len(rows), len(header),
                            first_sentence(description), table_id in STARRED])
    majors = build_majors(read_sections(ROOT / "data" / "README.md"))
    missing = set(STARRED) - {t[0] for t in catalog}
    if missing:
        raise SystemExit(f"STARRED names tables that do not exist: {sorted(missing)}")
    college_rows, filters = colleges()
    (OUT / "catalog.js").write_text("window.EXPLORER_CATALOG = " + dump(
        {"tables": catalog, "colleges": college_rows, "filters": filters, "starred": STARRED}) + ";\n", encoding="utf-8")
    print(f"{len(catalog)} tables and {majors} majors written to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
