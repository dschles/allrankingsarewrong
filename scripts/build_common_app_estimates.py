#!/usr/bin/env python3
"""Estimate each Common App member's applications through November 1, by plan and season.

The November 2026 deadline update publishes group totals only. This script
splits them across the returning members:

1. Deadlines for every member and season come from the archived Common App
   requirements grids (ED, EDII, EA, EAII, REA, RD/Rolling columns).
2. A small rate model turns full-cycle applicants (IPEDS ADM2023/ADM2024, then
   CDS where available), reported ED and REA counts, and the deadlines into a
   first guess per plan. Its rates are fitted to the published group totals.
3. The guesses are reconciled to every published sum (state x control,
   state x selectivity, regional residuals of unlisted states, national plan
   totals) by weighted raking. 2023-24 is the anchor season. Other seasons
   start from the neighbouring season's result, so a member's share of its
   groups persists unless its deadlines or plans changed. Members with a
   change are held loosely, so a jump in their groups goes to them first.

Outputs go to data_processed/common-app-2026/:
    college_estimates.tsv, deadline_changes.tsv, member_deadlines.tsv,
    estimate_checks.tsv, estimate_model.tsv

    uv run scripts/build_common_app_estimates.py
"""
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "pymupdf"]
# ///
import csv
import datetime
import gzip
import io
import math
import os
import re
import urllib.request
import zipfile
from collections import defaultdict

import numpy as np
from scipy import optimize, sparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data_processed", "common-app-2026")
GRIDS = os.path.join(ROOT, "data_sources", "commonapp")
COLLEGES = os.path.join(ROOT, "data", "colleges")

SEASONS = ["2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
ANCHOR = "2023-24"
DEFAULT_APPLICANTS = 1000.0
GRID_NAME_COLUMN = {
    "2022-23": "grid_name_2022",
    "2023-24": "grid_name_2023",
    "2024-25": "grid_name_2024",
    "2025-26": "grid_name_2025",
    "2026-27": "member_name",
}
# Wayback Machine captures of content.commonapp.org/Files/ReqGrid.pdf.
GRID_CAPTURES = {
    "ReqGrid_2022-23.pdf": "20230603220336",
    "ReqGrid_2023-24.pdf": "20240105054903",
    "ReqGrid_2024-25_august.pdf": "20240930225305",
    "ReqGrid_2024-25.pdf": "20250527051250",
    "ReqGrid_2025-26.pdf": "20251025095553",
    "ReqGrid_2026-27.pdf": "20261101201000",
}
GRID_COLUMNS = ["ED", "EDII", "EA", "EAII", "REA", "RD"]
PLANS = ["ED", "EA", "REA", "RD", "Rolling"]
# Figure A23 series for each plan. Restrictive early action is matched to
# "Other": the six REA members' early pools add up to roughly the 40-44
# thousand that series shows, and no other plan in the grid is unaccounted for.
PLAN_SERIES = {"ED": "Early Decision", "EA": "Early Action", "REA": "Other", "RD": "Regular Decision", "Rolling": "Rolling Admission"}
SELECTIVITY = ["Less Selective", "More Selective", "Highly Selective", "Most Selective"]

# Changes the grid does not show. Members listed here get a loose prior in
# that season, so a jump in their groups' totals goes to them first.
KNOWN_SHOCKS = {
    ("Georgia Institute of Technology", "2026-27"): "supplemental essays dropped (not confirmed from a published source)",
    ("Tulane University", "2026-27"): "early action surge (not confirmed from a published source)",
}
# Judgment calls the published sums cannot confirm or refute: the first guess
# for every plan of the member is multiplied by the factor that season.
PRIOR_ADJUSTMENTS = {
    # Negative coverage of a sexual assault case. The size is an assumption;
    # ED had already fallen 21% the season before (10,057 to 7,919).
    ("Cornell University", "2026-27"): (0.8, "first guess cut 20% for negative media coverage (assumed size)"),
}
# ED share of applicants where the grid overstates the plan's reach.
ED_SHARE_OVERRIDE = {
    # ED was open to Marshall business applicants only; all schools from 2026-27.
    ("University of Southern California", "2025-26"): 0.02,
}


def read_tsv(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path, columns, rows):
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def number(text):
    return None if text in ("", "NA", None) else float(text)


# ---------------------------------------------------------------- deadlines

def normalise_date(text):
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", text)
    if match:
        year = int(match[3]) + (2000 if int(match[3]) < 100 else 0)
        return f"{year:04d}-{int(match[1]):02d}-{int(match[2]):02d}"
    if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        return text
    if text.lower().startswith("rolling"):
        return "Rolling"
    return None


def grid_path(name):
    path = os.path.join(GRIDS, name)
    if not os.path.exists(path):
        url = f"https://web.archive.org/web/{GRID_CAPTURES[name]}id_/https://content.commonapp.org/Files/ReqGrid.pdf"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})) as response:
            data = response.read()
        os.makedirs(GRIDS, exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data)
    return path


def parse_grid(path):
    """Return {normalised member name: {column: date}} from one requirements grid."""
    import pymupdf

    rows = {}
    centers = None
    for page in pymupdf.open(path):
        words = page.get_text("words")
        header = {}
        for x0, y0, x1, _, text, *_ in words:
            if y0 < 100 and text in ("ED", "EDII", "EA", "EAII", "REA", "RD/", "US", "type"):
                header.setdefault(text, ((x0 + x1) / 2, x0))
        if all(key in header for key in ("ED", "EDII", "EA", "EAII", "REA", "RD/", "US")):
            centers = [header[key][0] for key in ("ED", "EDII", "EA", "EAII", "REA", "RD/")]
            right = header["US"][1] - 6
            type_x = header.get("type", (92, 80))[0]
        if centers is None:
            continue
        # Each member row has one school-type word; it anchors the row.
        anchors = sorted({
            round((y0 + y1) / 2, 1)
            for x0, y0, x1, y1, text, *_ in words
            if text in ("Coed", "Women", "Men", "Co-ed", "Coordinate") and abs((x0 + x1) / 2 - type_x) < 14 and y0 > 95
        })
        for index, y in enumerate(anchors):
            low = max((anchors[index - 1] + y) / 2 if index else y - 14, y - 22)
            high = min((anchors[index + 1] + y) / 2 if index + 1 < len(anchors) else y + 14, y + 22)
            name_words = sorted(
                (w for w in words if w[2] < type_x - 12 and low <= (w[1] + w[3]) / 2 < high and w[1] > 95),
                key=lambda w: (round(w[1]), w[0]),
            )
            dates = {}
            for x0, y0, x1, y1, text, *_ in words:
                center = (x0 + x1) / 2
                if abs((y0 + y1) / 2 - y) < 5 and centers[0] - 16 < center < right:
                    date = normalise_date(text)
                    if date:
                        dates[GRID_COLUMNS[min(range(6), key=lambda j: abs(centers[j] - center))]] = date
            rows[name_key(" ".join(w[4] for w in name_words))] = dates
    return rows


def name_key(name):
    name = re.sub(r"\(.*?\)", "", name.lower().replace("&", "and"))
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^the ", "", name.strip()))


def member_deadlines(members):
    """Deadlines per member and season, plus the returning-member flag.

    The 2024-25 snapshots leave out about forty continuing members, so a
    member counts as returning when the 2022-23 grid lists it and it is a
    current member. A season missing from the grid borrows the nearest season's
    dates, shifted by whole years.
    """
    grids = {season: parse_grid(grid_path(f"ReqGrid_{season}.pdf")) for season in SEASONS}
    # The January 2025 snapshot records extensions granted after the fact
    # (Fordham's November 1 became November 8), so the August 2024 snapshot
    # wins and January only supplies members that August leaves out.
    grids["2024-25"].update(parse_grid(grid_path("ReqGrid_2024-25_august.pdf")))
    result = {}
    for member in members:
        names = [member["member_name"]] + [member[column] for column in GRID_NAME_COLUMN.values()]
        keys = [name_key(name) for name in names if name not in ("", "NA")]
        found = {}
        for season in SEASONS:
            ordered = [name_key(member[GRID_NAME_COLUMN[season]])] + keys
            found[season] = next((grids[season][key] for key in ordered if key in grids[season]), None)
        returning = found["2022-23"] is not None
        filled = {}
        for index, season in enumerate(SEASONS):
            source = "grid"
            dates = found[season]
            if dates is None:
                source = "missing"
                for offset in (1, -1, 2, -2, 3, -3, 4, -4):
                    other = index + offset
                    if 0 <= other < len(SEASONS) and found[SEASONS[other]] is not None:
                        dates = {column: shift_years(date, -offset) for column, date in found[SEASONS[other]].items()}
                        source = f"copied_from_{SEASONS[other]}"
                        break
            filled[season] = (dict(dates or {}), source)
        # A row with early dates but a blank RD/Rolling cell borrows its neighbour's.
        for index, season in enumerate(SEASONS):
            if "RD" not in filled[season][0]:
                for offset in (1, -1, 2, -2):
                    other = index + offset
                    if 0 <= other < len(SEASONS) and "RD" in filled[SEASONS[other]][0]:
                        filled[season][0]["RD"] = shift_years(filled[SEASONS[other]][0]["RD"], -offset)
                        break
        result[member["common_app_member_id"]] = (returning, filled)
    return result


def shift_years(date, years):
    if date == "Rolling":
        return date
    year, month, day = (int(part) for part in date.split("-"))
    return f"{year + years:04d}-{month:02d}-{min(day, 28) if month == 2 else day:02d}"


def days_after_november_1(date, season):
    year, month, day = (int(part) for part in date.split("-"))
    return (datetime.date(year, month, day) - datetime.date(int(season[:4]), 11, 1)).days


# ------------------------------------------------------------ member inputs

def ipeds_applicants(year):
    with zipfile.ZipFile(os.path.join(ROOT, "data_sources", "ipeds", f"ADM{year}.zip")) as archive:
        name = next(n for n in archive.namelist() if "_rv" not in n.lower())
        rows = csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="latin-1"))
        return {row["UNITID"]: float(row["APPLCN"]) for row in rows if row["APPLCN"].strip()}


def full_cycle_inputs():
    """Applicants and ED applicants by UNITID and entering fall."""
    applicants = {2023: ipeds_applicants(2023), 2024: ipeds_applicants(2024), 2025: {}, 2026: {}}
    early = defaultdict(dict)
    for row in read_tsv(os.path.join(COLLEGES, "colleges_ed_historic.tsv")):
        for year in (2023, 2024, 2025):
            value = number(row.get(f"ed_applied_{year}"))
            if value:
                early[year][row["unitid"]] = value
    for file_year, entering in (("2024-25", 2024), ("2025-26", 2025), ("2026-27", 2026)):
        for row in read_tsv(os.path.join(COLLEGES, f"colleges_selectivity_{file_year}.tsv")):
            total = number(row["applied_total"])
            if total and entering in (2025, 2026):
                applicants[entering][row["unitid"]] = total
            value = number(row["early_decision_applications"])
            if value:
                early[entering].setdefault(row["unitid"], value)
    return applicants, early


def load_members():
    members = read_tsv(os.path.join(OUT, "members.tsv"))
    deadlines = member_deadlines(members)
    applicants, early = full_cycle_inputs()
    sharing = defaultdict(int)
    for member in members:
        for unitid in re.split(r"\s*\|\s*", member["unitids"]):
            sharing[unitid] += 1
    campus = {row["unitid"]: row for row in read_tsv(os.path.join(OUT, "universities.tsv"))}
    units = []
    for member in members:
        returning, filled = deadlines[member["common_app_member_id"]]
        unitids = [u for u in re.split(r"\s*\|\s*", member["unitids"]) if u != "NA"]
        if member["selectivity_group"] not in SELECTIVITY + ["NA"]:
            # Campuses fall in different bands: use the campus with the most applicants.
            largest = max(unitids, key=lambda u: number(campus[u]["ipeds_fall_2024_applicants"]) or 0)
            member["selectivity_group"] = campus[largest]["selectivity_group"]
        unit = {
            "id": member["common_app_member_id"],
            "name": member["member_name"],
            "unitids": unitids,
            "state": member["member_state"],
            "region": member["region"],
            "control": member["control"],
            "selectivity": member["selectivity_group"] if member["selectivity_group"] != "NA" else "Unknown",
            "returning": returning,
            "deadlines": filled,
            "applicants": {},
            "early": {},
        }
        last = None
        for season in SEASONS:
            entering = int(season[:4]) + 1
            total = sum(applicants.get(entering, {}).get(u, 0) / sharing[u] for u in unitids)
            last = total or last
            unit["applicants"][season] = last
            ed = sum(early.get(entering, {}).get(u, 0) for u in unitids)
            unit["early"][season] = ed or None
        # Seasons before the first known count borrow it.
        first = next((unit["applicants"][s] for s in SEASONS if unit["applicants"][s]), None)
        for season in SEASONS:
            if unit["applicants"][season] is None:
                unit["applicants"][season] = first
        units.append(unit)
    return units


# ------------------------------------------------------------------ targets

def load_constraints(units):
    """Published sums per season as (label, kind, member indexes, plan filter, value)."""
    figure3 = {row["season"]: float(row["value"]) for row in read_tsv(os.path.join(OUT, "figure_03.tsv"))}
    plan_totals = defaultdict(dict)
    for row in read_tsv(os.path.join(OUT, "figure_a23.tsv")):
        plan_totals[row["season"]][row["series"]] = float(row["value"])
    by_state = defaultdict(list)
    for index, unit in enumerate(units):
        by_state[unit["state"]].append(index)

    def group(states, key, value):
        return [i for state in states for i in by_state[state] if units[i][key] == value]

    constraints = {season: [] for season in SEASONS}
    region_total = defaultdict(float)
    region_known = defaultdict(lambda: True)
    for row in read_tsv(os.path.join(OUT, "table_b2.tsv")):
        region_total[(row["season"], row["region"], "control")] += float(row["applications"])
    for row in read_tsv(os.path.join(OUT, "table_b4.tsv")):
        value = number(row["applications"]) if row["applications"] != "NA" else number(row["region_applications_deduced"])
        if value is None:
            region_known[(row["season"], row["region"])] = False
        else:
            region_total[(row["season"], row["region"], "selectivity")] += value

    def state_table(rows, key, table):
        cells = defaultdict(list)
        for row in rows:
            cells[(row["season"], row["region"], row[key if key != "selectivity" else "selectivity_group"])].append(row)
        for (season, region, value), group_rows in cells.items():
            residual_states = []
            deduced_sum = 0.0
            for row in group_rows:
                label = f"{table}|{row['member_state']}|{value}"
                if row["source_cell"] == "reported":
                    constraints[season].append((label, "state", group([row["member_state"]], key, value), None, float(row["applications"])))
                elif row["state_applications_deduced"] != "NA":
                    deduced = float(row["state_applications_deduced"])
                    deduced_sum += deduced
                    constraints[season].append((label, "deduced", group([row["member_state"]], key, value), None, deduced))
                else:
                    residual_states.append(row["member_state"])
            residual = number(group_rows[0]["region_applications_in_unreported_states"])
            if residual is None:
                continue
            label = f"{table}|{region} unlisted states|{value}"
            constraints[season].append((label, "residual", group(residual_states, key, value), None, residual - deduced_sum))

    state_table(read_tsv(os.path.join(OUT, "table_b3.tsv")), "control", "B3")
    for name in ("table_b5a.tsv", "table_b5b.tsv"):
        state_table(read_tsv(os.path.join(OUT, name)), "selectivity", "B5")
    regions = sorted({u["region"] for u in units if u["region"] != "International"})
    for season in SEASONS:
        domestic = 0.0
        for region in regions:
            control_sum = region_total[(season, region, "control")]
            domestic += control_sum
            unknown = [i for i, u in enumerate(units) if u["region"] == region and u["selectivity"] == "Unknown"]
            if region_known[(season, region)]:
                value = control_sum - region_total[(season, region, "selectivity")]
                constraints[season].append((f"B2-B4|{region}|Unknown selectivity", "residual", unknown, None, value))
            else:
                # The suppressed band and the unknown band share one residual.
                most = [i for i, u in enumerate(units) if u["region"] == region and u["selectivity"] == "Most Selective"]
                value = control_sum - region_total[(season, region, "selectivity")]
                constraints[season].append((f"B2-B4|{region}|Most Selective plus Unknown", "residual", unknown + most, None, value))
        international = [i for i, u in enumerate(units) if u["region"] == "International"]
        constraints[season].append(("Figure 3 less Figure 21|International members", "residual", international, None, figure3[season] - domestic))
        # Digitized plan totals are rescaled to the printed platform total.
        scale = figure3[season] / sum(plan_totals[season].values())
        everyone = list(range(len(units)))
        for plan in PLANS:
            constraints[season].append((f"A23|{PLAN_SERIES[plan]}", "plan", everyone, plan, plan_totals[season][PLAN_SERIES[plan]] * scale))
    return constraints


# --------------------------------------------------------------- rate model

DEADLINE_BUCKETS = [(0, "by_nov_1"), (3, "nov_2_3"), (12, "nov_4_13"), (20, "nov_14_21"), (35, "to_dec_6"), (50, "to_dec_21")]
# Share of a plan's applications already in by November 1, by deadline. These
# are assumptions, held fixed: the published sums cannot separate them from
# the other rates. Washington University's cell fell about 14% when its ED
# deadline moved from November 1 to November 3, 2025, which sets the first.
TIMING = {"by_nov_1": 1.0, "nov_2_3": 0.8, "nov_4_13": 0.5, "nov_14_21": 0.35, "to_dec_6": 0.2, "to_dec_21": 0.12}
ED1_OF_ED = 0.7  # share of ED applicants in round one where EDII exists
ED_GROWTH = 1.04  # yearly growth applied to the last known ED count
# ED share of applicants where no count is reported: rough medians of the reported ones.
ED_SHARE = {"Most Selective": 0.10, "Highly Selective": 0.05, "More Selective": 0.02, "Less Selective": 0.01, "Unknown": 0.01}
START = {
    "ea_Private": 0.3, "ea_Public": 0.6, "rolling_Private": 0.3, "rolling_Public": 0.4,
    "rd_Less Selective": 0.3, "rd_More Selective": 0.2, "rd_Highly Selective": 0.1,
    "rd_Most Selective": 0.07, "rd_Unknown": 0.2, "rd_public": 1.0, "rd_beside_early": 0.5, "reported_early": 0.9,
    **{f"season_{s}": 1.0 for s in SEASONS if s != ANCHOR},
}
PARAMETERS = list(START)


def bucket(date, season):
    days = days_after_november_1(date, season)
    return next((name for limit, name in DEADLINE_BUCKETS if days <= limit), "later")


def plan_structure(unit, season):
    """Deadline bucket of each plan the member offers this season."""
    dates = unit["deadlines"][season][0]
    structure = {}
    if "ED" in dates and dates["ED"] != "Rolling":
        structure["ED"] = bucket(dates["ED"], season)
    early = tuple(bucket(dates[c], season) for c in ("EA", "EAII") if c in dates and dates[c] != "Rolling")
    early = tuple(b for b in early if b != "later") or early[:1]
    if early:
        structure["EA"] = early
    if "REA" in dates and dates["REA"] != "Rolling":
        structure["REA"] = (bucket(dates["REA"], season),)
    regular = dates.get("RD")
    if regular == "Rolling":
        structure["Rolling"] = "rolling"
    elif regular:
        structure["RD"] = bucket(regular, season)
    elif not structure:
        structure["Rolling"] = "rolling"
    return structure


def known_early(unit, season):
    """Reported ED (or REA) applicants, or the nearest reported season grown or shrunk to this one."""
    position = SEASONS.index(season)
    for offset in sorted(range(-4, 5), key=abs):
        other = position + offset
        if 0 <= other < len(SEASONS) and unit["early"][SEASONS[other]]:
            return unit["early"][SEASONS[other]] * ED_GROWTH ** -offset
    return None


def model(theta, unit, season):
    """First-guess applications through November 1 for each plan."""
    structure = plan_structure(unit, season)
    applicants = unit["applicants"][season]
    selectivity, control = unit["selectivity"], unit["control"]
    scale = applicants * theta.get(f"season_{season}", 1.0)
    result = {}
    left = 1.0  # share of the member's applicants not yet assigned to a plan
    binding = "ED" if "ED" in structure else "REA" if "REA" in structure else None
    if binding:
        known = known_early(unit, season)
        share = min(known / applicants, 0.6) if known else ED_SHARE[selectivity] * (0.5 if control == "Public" else 1.0)
        share = ED_SHARE_OVERRIDE.get((unit["name"], season), share)
        if binding == "ED" and "EDII" in unit["deadlines"][season][0]:
            share *= ED1_OF_ED
        left -= share
        when = structure[binding] if binding == "ED" else structure[binding][0]
        if when != "later":
            # Reported counts skip the season scale. One fitted factor covers
            # early applicants who used another application.
            result[binding] = (applicants * theta["reported_early"] if known else scale) * share * TIMING[when]
    if "EA" in structure:
        buckets = structure["EA"]
        late = theta[f"rd_{selectivity}"]
        result["EA"] = scale * left * theta[f"ea_{control}"] * sum(late if b == "later" else TIMING[b] for b in buckets) / len(buckets)
    if "Rolling" in structure:
        result["Rolling"] = scale * left * theta[f"rolling_{control}"]
    if "RD" in structure:
        fraction = theta[f"rd_{selectivity}"] * (theta["rd_public"] if control == "Public" else 1.0)
        if len(structure) > 1:
            fraction *= theta["rd_beside_early"]
        if structure["RD"] != "later":
            fraction = max(TIMING[structure["RD"]] * theta[f"ea_{control}"], fraction)
        result["RD"] = scale * left * fraction
    return result


def fit_model(units, active, constraints):
    """Fit the rate parameters to the published sums on a square-root scale."""
    def residuals(vector):
        theta = dict(zip(PARAMETERS, np.exp(vector)))
        output = []
        for season in SEASONS:
            guess = [model(theta, units[i], season) if i in active else {} for i in range(len(units))]
            for _, kind, members, plan, value in constraints[season]:
                if plan:
                    predicted = sum(guess[i].get(plan, 0.0) for i in members)
                else:
                    predicted = sum(sum(guess[i].values()) for i in members)
                weight = 5.0 if kind == "plan" else 1.0
                output.append(weight * (math.sqrt(max(predicted, 0)) - math.sqrt(max(value, 0))))
        # Weak pull toward the starting values keeps poorly identified rates sane.
        output.extend(3.0 * (vector - start))
        return np.array(output)

    start = np.log([START[name] for name in PARAMETERS])
    upper = np.array([1.0 if name.startswith(("season", "rd_public")) else 0.0 for name in PARAMETERS])
    solution = optimize.least_squares(residuals, start, bounds=(start - 3.0, np.maximum(upper, start + 1e-6)))
    return dict(zip(PARAMETERS, np.exp(solution.x)))


# ------------------------------------------------------------------- raking

def rake(prior, looseness, groups, targets):
    """Minimise sum(w * KL(x || prior)) subject to group sums, w = 1 / looseness.

    The solution is x = prior * exp(looseness * A'lambda). A small ridge on
    lambda leaves a visible residual when the constraints conflict.
    """
    rows, columns = [], []
    for row, members in enumerate(groups):
        rows.extend([row] * len(members))
        columns.extend(members)
    matrix = sparse.csr_matrix((np.ones(len(rows)), (rows, columns)), shape=(len(groups), len(prior)))
    targets = np.asarray(targets, dtype=float)
    scale = np.maximum(targets, 1.0)
    ridge = 1e-9

    def values(multipliers):
        return prior * np.exp(np.clip(looseness * (matrix.T @ multipliers), -40, 40))

    def dual(multipliers):
        x = values(multipliers)
        objective = np.sum(x / looseness) - multipliers @ targets + 0.5 * ridge * np.sum(scale * multipliers**2)
        return objective, matrix @ x - targets + ridge * scale * multipliers

    def hessian(multipliers):
        x = values(multipliers)
        return (matrix @ sparse.diags(x * looseness) @ matrix.T + sparse.diags(ridge * scale)).toarray()

    solution = optimize.minimize(dual, np.zeros(len(groups)), jac=True, hess=hessian, method="trust-exact", options={"maxiter": 500, "gtol": 1e-7})
    return values(solution.x)


def estimate(units, active, constraints, theta):
    """Rake the anchor season, then chain forwards and backwards from it."""
    estimates = {}
    structures = {s: {i: plan_structure(units[i], s) for i in active} for s in SEASONS}
    guesses = {s: {i: model(theta, units[i], s) for i in active} for s in SEASONS}
    order = [ANCHOR] + SEASONS[SEASONS.index(ANCHOR) + 1:] + SEASONS[:SEASONS.index(ANCHOR)][::-1]
    for season in order:
        position = SEASONS.index(season)
        neighbour = None if season == ANCHOR else SEASONS[position - 1 if position > SEASONS.index(ANCHOR) else position + 1]
        keys, prior, looseness = [], [], []
        for i in sorted(active):
            guess = guesses[season][i]
            changed = neighbour is not None and structures[season][i] != structures[neighbour][i]
            shock = (units[i]["name"], season) in KNOWN_SHOCKS or (neighbour and position < SEASONS.index(ANCHOR) and (units[i]["name"], neighbour) in KNOWN_SHOCKS)
            ratio = 1.0
            if neighbour:
                previous_guess = sum(guesses[neighbour][i].values())
                previous = sum(estimates[neighbour].get((i, plan), 0.0) for plan in PLANS)
                ratio = previous / previous_guess if previous_guess > 0 else 1.0
            for plan, value in guess.items():
                if value <= 0:
                    continue
                reported = plan in ("ED", "REA") and known_early(units[i], season)
                start = value if reported else value * ratio
                if neighbour and estimates[neighbour].get((i, plan), 0) > 0 and guesses[neighbour][i].get(plan, 0) > 0:
                    start = estimates[neighbour][(i, plan)] * value / guesses[neighbour][i][plan]
                keys.append((i, plan))
                prior.append(start * PRIOR_ADJUSTMENTS.get((units[i]["name"], season), (1.0,))[0])
                loose = 4.0 if (changed or shock) else 1.0
                if reported:
                    dates = units[i]["deadlines"][season][0]
                    on_time = structures[season][i][plan] in ("by_nov_1", ("by_nov_1",))
                    tier = 0.05 if on_time and "EDII" not in dates else 0.25 if on_time else 0.5
                    loose *= max(tier, 0.25) if changed else tier
                looseness.append(loose)
        index = {key: n for n, key in enumerate(keys)}
        groups, targets, fixed_zero = [], [], set()
        for _, _, members, plan, value in constraints[season]:
            cells = [index[(i, p)] for i in members for p in ([plan] if plan else PLANS) if (i, p) in index]
            if value <= 0:
                fixed_zero.update(cells)
            elif cells:
                groups.append(cells)
                targets.append(value)
        prior = np.array(prior)
        prior[list(fixed_zero)] = 0.0
        keep = prior > 0
        remap = np.cumsum(keep) - 1
        groups = [[remap[c] for c in cells if keep[c]] for cells in groups]
        usable = [n for n, cells in enumerate(groups) if cells]
        solved = rake(prior[keep], np.array(looseness)[keep], [groups[n] for n in usable], [targets[n] for n in usable])
        values = np.zeros(len(prior))
        values[keep] = solved
        estimates[season] = {key: values[n] for key, n in index.items()}
    return estimates


# ------------------------------------------------------------------ outputs

def main():
    units = load_members()
    active = {i for i, unit in enumerate(units) if unit["returning"]}
    for i in active:
        # International members and a few domestic ones have no IPEDS count.
        for season in SEASONS:
            units[i]["applicants"][season] = units[i]["applicants"][season] or DEFAULT_APPLICANTS
    constraints = load_constraints(units)
    theta = fit_model(units, active, constraints)
    estimates = estimate(units, active, constraints, theta)

    write_tsv(
        os.path.join(OUT, "member_deadlines.tsv"),
        ["common_app_member_id", "member_name", "season", "source", *GRID_COLUMNS],
        [
            [u["id"], u["name"], season, u["deadlines"][season][1], *[u["deadlines"][season][0].get(c, "") for c in GRID_COLUMNS]]
            for u in units for season in SEASONS
        ],
    )

    # How much of its tightest published sum each member accounts for in 2026-27.
    tightest = {}
    for label, kind, members, plan, value in constraints[SEASONS[-1]]:
        if plan or value <= 0:
            continue
        for i in members:
            if i in active:
                share = sum(estimates[SEASONS[-1]].get((i, p), 0.0) for p in PLANS) / value
                if share > tightest.get(i, ("", 0.0))[1]:
                    tightest[i] = (label, share)

    rows = []
    for i in sorted(active, key=lambda i: units[i]["name"]):
        unit = units[i]
        totals = [sum(estimates[s].get((i, plan), 0.0) for plan in PLANS) for s in SEASONS]
        for plan in PLANS + ["Total"]:
            if plan == "Total":
                values = totals
            else:
                values = [estimates[s].get((i, plan)) for s in SEASONS]
                if all(v is None for v in values):
                    continue
            deadlines = []
            for s in SEASONS:
                dates = unit["deadlines"][s][0]
                column = {"ED": ["ED"], "EA": ["EA", "EAII"], "REA": ["REA"], "RD": ["RD"], "Rolling": ["RD"], "Total": []}[plan]
                found = [dates[c] for c in column if c in dates and (plan == "Rolling") == (dates[c] == "Rolling")]
                deadlines.append(min(found) if found else "")
            rows.append([
                unit["id"], unit["name"], " | ".join(unit["unitids"]) or "NA", unit["state"], unit["region"], unit["control"], unit["selectivity"], plan,
                *["" if v is None else round(v) for v in values], *deadlines,
                tightest.get(i, ("", 0.0))[0], f"{tightest.get(i, ('', 0.0))[1]:.3f}",
            ])
    write_tsv(
        os.path.join(OUT, "college_estimates.tsv"),
        ["common_app_member_id", "member_name", "unitids", "member_state", "region", "control", "selectivity_group", "plan",
         *[f"applications_{s.replace('-', '_')}" for s in SEASONS], *[f"deadline_{s.replace('-', '_')}" for s in SEASONS],
         "tightest_published_sum", "share_of_tightest_sum_2026_27"],
        rows,
    )

    changes = []
    for i in sorted(active, key=lambda i: units[i]["name"]):
        unit = units[i]
        for previous, season in zip(SEASONS, SEASONS[1:]):
            before, after = plan_structure(unit, previous), plan_structure(unit, season)
            notes = []
            for plan in PLANS:
                if plan in after and plan not in before:
                    notes.append(f"{plan} added")
                elif plan in before and plan not in after:
                    notes.append(f"{plan} dropped")
                elif plan in after and after[plan] != before[plan] and plan != "RD":
                    old = [d for c, d in unit["deadlines"][previous][0].items() if c.startswith(plan)]
                    new = [d for c, d in unit["deadlines"][season][0].items() if c.startswith(plan)]
                    notes.append(f"{plan} deadline {' and '.join(old)} to {' and '.join(new)}")
            if (unit["name"], season) in KNOWN_SHOCKS:
                notes.append(KNOWN_SHOCKS[(unit["name"], season)])
            if (unit["name"], season) in PRIOR_ADJUSTMENTS:
                notes.append(PRIOR_ADJUSTMENTS[(unit["name"], season)][1])
            if (unit["name"], season) in ED_SHARE_OVERRIDE or (unit["name"], previous) in ED_SHARE_OVERRIDE:
                notes.append("ED limited to some programs in 2025-26")
            if notes:
                before_total, after_total = (round(sum(estimates[s].get((i, plan), 0.0) for plan in PLANS)) for s in (previous, season))
                changes.append([unit["id"], unit["name"], unit["state"], season, "; ".join(notes), before_total, after_total])
    write_tsv(
        os.path.join(OUT, "deadline_changes.tsv"),
        ["common_app_member_id", "member_name", "member_state", "season", "change", "estimated_total_previous_season", "estimated_total_this_season"],
        changes,
    )

    checks = []
    for season in SEASONS:
        for label, kind, members, plan, value in constraints[season]:
            total = sum(estimates[season].get((i, p), 0.0) for i in members for p in ([plan] if plan else PLANS))
            count = sum(1 for i in members if i in active)
            checks.append([season, label, kind, count, round(value), round(total), round(total - value)])
    write_tsv(os.path.join(OUT, "estimate_checks.tsv"), ["season", "published_sum", "kind", "members", "published", "estimated", "difference"], checks)
    write_tsv(os.path.join(OUT, "estimate_model.tsv"), ["parameter", "value"], [[k, f"{v:.4f}"] for k, v in theta.items()])
    worst = max(checks, key=lambda c: abs(c[6]))
    print(f"{len(active)} members estimated; largest gap to a published sum: {worst[6]} ({worst[0]} {worst[1]})")


if __name__ == "__main__":
    main()
