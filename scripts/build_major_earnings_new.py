#!/usr/bin/env python3
"""Rebuild data/degrees/degrees_earnings.tsv: its base columns plus a migration-weighted
cost-of-living adjustment of College Scorecard earnings.

Every intermediate value of the method is written as its own column, so the
final number can be recomputed (or re-derived under different assumptions)
straight from the output file:

    adj_earn_5yr = nominal_earn_5yr / (weighted_rpp / 100)

Steps, and the columns each produces
------------------------------------
0. Scorecard earnings, joined on (unitid, 4-digit CIP, CREDLEV=3 bachelor's):
   sc_cip4, sc_earn_5yr/4yr/1yr and their sc_n_* graduate counts. Cells based
   on fewer than MIN_GRADS graduates (or suppressed as PS/NA) are dropped.
1. One 5-year-equivalent nominal figure per program:
   earn_basis (5yr | repo_5yr | 4yr | 1yr), earn_ratio_to_5yr,
   earn_ratio_source, nominal_earn_5yr, nominal_earn_n. The 4yr/1yr figures are
   rescaled by the national median 5yr:4yr (or 5yr:1yr) ratio for that 4-digit
   CIP; repo_5yr is the ipeds_2024_earn_5_year_p50 already in the file, used
   where the Scorecard join finds nothing.
2. The campus's own metro price level, from the BEA MARPP table (MSA-level
   Regional Price Parities, all items, RPP_YEAR): msa_code, msa_name, msa_rpp,
   msa_match, msa_match_km; plus state_rpp (data/other/rpp.tsv) and the price level
   charged to graduates who stay in state, rpp_instate / rpp_instate_source.
3. Where the graduates actually work, from PSEO flows: flow_source,
   flow_cip_level, flow_grads_emp, flow_instate_share, flow_div1..flow_div9
   (share of employed graduates by Census Division).
4. The blended index: home_division, div_rpp1..div_rpp9 (mean MSA RPP per
   division), rpp_home_div, rpp_outflow, weighted_rpp, adj_earn_5yr.

   weighted_rpp = in-state share      x rpp_instate
                + rest of home division x div_rpp[home]
                + each other division   x div_rpp[that division]

Data limits, and how they shape the above
-----------------------------------------
The PSEO flows file has no MSA-level geography (geo_level is only N and D =
the 9 Census Divisions) and no 4-digit CIP (only 2-digit and "all"), and it
covers ~425 of the 1342 colleges. So migration is weighted over divisions at
2-digit CIP, not over MSAs at 4-digit CIP. Institutions are matched to PSEO by
OPEID (PSEO's `institution` is the 8-digit OPEID, not a unitid); colleges with
no institution-level flows fall back to their state's PSEO flow pattern for the
same CIP-2, then to no adjustment at all.

Because the finest destination the flows resolve is "in state", the price level
for that share cannot simply be the campus metro -- a rural flagship's in-state
graduates mostly work in the state's big metros, which is the very bias this
method exists to remove. LOCAL_MSA_WEIGHT sets how much of the in-state share
is charged to the campus metro rather than to the state as a whole; both inputs
are written out, so a different split is a one-line recomputation.

Pipeline -- this script rewrites data/degrees/degrees_earnings.tsv from its base columns,
so everything downstream has to be rebuilt after it. scripts/rebuild_major_earnings.py
runs the whole sequence (this file, the model's feature table, the imputation,
the ROI columns) and is the way to run it.

Inputs -- the three source files below are large and not tracked in the repo.
scripts/rebuild_major_earnings.py downloads them to data_sources/major_earnings/
and documents where each comes from:
    Most-Recent-Cohorts-Field-of-Study.csv   College Scorecard, field-of-study file
    pseof_all.csv.gz                         Census PSEO graduate flows
    MARPP_MSA.csv                            BEA MARPP metro Regional Price Parities

Usage:  python3 scripts/rebuild_major_earnings.py
"""
import csv
import math
import statistics
from collections import defaultdict

import duckdb

from colleges_tsv import read_college_dicts

EARNINGS_TSV = "data/degrees/degrees_earnings.tsv"
RPP_TSV = "data/other/rpp.tsv"
SCORECARD_CSV = "data_sources/major_earnings/Most-Recent-Cohorts-Field-of-Study.csv"
FLOWS_CSV = "data_sources/major_earnings/pseof_all.csv.gz"
MARPP_CSV = "data_sources/major_earnings/MARPP_MSA.csv"
# Rewritten in place: the master carries these columns, then this script's
# output. Anything else (the model columns from scripts/impute_adj_earnings.py)
# is dropped, since a rebuild invalidates it.
OUT_TSV = EARNINGS_TSV
BASE_COLUMNS = [
    "unitid", "university_name", "cip_code", "major_name",
    "major_category", "ipeds_2024_earn_5_year_p50", "inferred_earnings_5yr",
    "inferred_earnings_5yr_msa", "ipeds_2024_employment",
    "roi_10_year_minus_opp_cost_in_state", "roi_10_year_minus_opp_cost_out_of_state",
]

# A Scorecard earnings cell must cover at least this many graduates.
MIN_GRADS = 10
# Horizons in preference order: (column suffix, label).
HORIZONS = [("5YR", "5yr"), ("4YR", "4yr"), ("1YR", "1yr")]
# A CIP-level 4yr->5yr (or 1yr->5yr) ratio needs at least this many programs.
MIN_RATIO_PROGRAMS = 10
# BEA MARPP vintage used for every price parity.
RPP_YEAR = "2024"
# A college is placed in the nearest metro centroid within this distance —
# roughly the reach of one labor market.
MAX_MSA_KM = 80.0
# Share of in-state employed graduates assumed to work in the campus metro; the
# rest are charged the state price parity. The flows resolve no finer than the
# state, so this split is an assumption, not a measurement.
LOCAL_MSA_WEIGHT = 0.5
# PSEO: bachelor's degrees, all industries, all graduation cohorts pooled.
PSEO_DEGREE_LEVEL = "05"
PSEO_COHORT = "0000"

STATE_DIVISION = {
    "CT": 1, "ME": 1, "MA": 1, "NH": 1, "RI": 1, "VT": 1,
    "NJ": 2, "NY": 2, "PA": 2,
    "IL": 3, "IN": 3, "MI": 3, "OH": 3, "WI": 3,
    "IA": 4, "KS": 4, "MN": 4, "MO": 4, "NE": 4, "ND": 4, "SD": 4,
    "DE": 5, "DC": 5, "FL": 5, "GA": 5, "MD": 5, "NC": 5, "SC": 5, "VA": 5, "WV": 5,
    "AL": 6, "KY": 6, "MS": 6, "TN": 6,
    "AR": 7, "LA": 7, "OK": 7, "TX": 7,
    "AZ": 8, "CO": 8, "ID": 8, "MT": 8, "NV": 8, "NM": 8, "UT": 8, "WY": 8,
    "AK": 9, "CA": 9, "HI": 9, "OR": 9, "WA": 9,
}

STATE_FIPS = {
    "AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09",
    "DE": "10", "DC": "11", "FL": "12", "GA": "13", "HI": "15", "ID": "16", "IL": "17",
    "IN": "18", "IA": "19", "KS": "20", "KY": "21", "LA": "22", "ME": "23", "MD": "24",
    "MA": "25", "MI": "26", "MN": "27", "MS": "28", "MO": "29", "MT": "30", "NE": "31",
    "NV": "32", "NH": "33", "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38",
    "OH": "39", "OK": "40", "OR": "41", "PA": "42", "RI": "44", "SC": "45", "SD": "46",
    "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53", "WV": "54",
    "WI": "55", "WY": "56", "PR": "72",
}

DIVISIONS = list(range(1, 10))

NEW_COLUMNS = (
    ["sc_cip4"]
    + [c for h in ("5yr", "4yr", "1yr") for c in (f"sc_earn_{h}", f"sc_n_{h}")]
    + ["earn_basis", "earn_ratio_to_5yr", "earn_ratio_source",
       "nominal_earn_5yr", "nominal_earn_n",
       "msa_code", "msa_name", "msa_rpp", "msa_match", "msa_match_km",
       "state_rpp", "rpp_instate", "rpp_instate_source",
       "flow_source", "flow_cip_level", "flow_grads_emp", "flow_instate_share"]
    + [f"flow_div{d}" for d in DIVISIONS]
    + ["home_division"]
    + [f"div_rpp{d}" for d in DIVISIONS]
    + ["rpp_home_div", "rpp_outflow", "weighted_rpp", "adj_earn_5yr"]
)


def num(s):
    """Parse a numeric cell; blanks and Scorecard's PS/NA markers -> None."""
    s = (s or "").strip()
    if not s or s in ("PS", "NA", "PrivacySuppressed"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def read_tsv(path):
    with open(path, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        return next(r), [row for row in r]


def cip4_of(cip_code):
    """'11.0701' (or '11.0701b') -> '1107', the Scorecard/PSEO 4-digit form."""
    c = (cip_code or "").strip()
    return c[:5].replace(".", "") if len(c) >= 5 else ""


# --- step 0: Scorecard earnings ----------------------------------------------

def load_scorecard():
    """(unitid, cip4) -> {5yr/4yr/1yr: (median, n)} for bachelor's programs.

    Cells with fewer than MIN_GRADS graduates, or with no median, are omitted.
    """
    cols = ", ".join(f"EARN_MDN_{s}, EARN_COUNT_WNE_{s}" for s, _ in HORIZONS)
    rows = duckdb.connect().execute(f"""
        SELECT UNITID, CIPCODE, {cols}
        FROM read_csv('{SCORECARD_CSV}', all_varchar=true)
        WHERE CREDLEV = '3' AND try_cast(UNITID AS INTEGER) IS NOT NULL
    """).fetchall()

    out = {}
    for r in rows:
        cells = {}
        for i, (_, label) in enumerate(HORIZONS):
            med, n = num(r[2 + 2 * i]), num(r[3 + 2 * i])
            if med is not None and n is not None and n >= MIN_GRADS:
                cells[label] = (med, n)
        if cells:
            out[(str(int(r[0])), r[1].strip())] = cells
    return out


def horizon_ratios(scorecard):
    """Median 5yr:4yr and 5yr:1yr earnings ratios, per CIP-4, per CIP-2 and
    nationally. Programs contribute only where both horizons survived MIN_GRADS.
    """
    pairs = {h: defaultdict(list) for _, h in HORIZONS[1:]}
    for (_, cip4), cells in scorecard.items():
        if "5yr" not in cells:
            continue
        for _, h in HORIZONS[1:]:
            if h in cells and cells[h][0] > 0:
                pairs[h][cip4].append(cells["5yr"][0] / cells[h][0])

    ratios = {}
    for h, by_cip4 in pairs.items():
        by_cip2 = defaultdict(list)
        allr = []
        for cip4, vals in by_cip4.items():
            by_cip2[cip4[:2]] += vals
            allr += vals
        ratios[h] = {
            "cip4": {k: statistics.median(v) for k, v in by_cip4.items()
                     if len(v) >= MIN_RATIO_PROGRAMS},
            "cip2": {k: statistics.median(v) for k, v in by_cip2.items()
                     if len(v) >= MIN_RATIO_PROGRAMS},
            "global": statistics.median(allr) if allr else None,
        }
    return ratios


def five_year_equivalent(cells, cip4, ratios, repo_5yr=None):
    """(basis, ratio, ratio_source, earnings, n) for the best measurement
    available, in quality order: a Scorecard 5-year median, then the figure
    already in data/degrees/degrees_earnings.tsv, then a rescaled 4-year or 1-year median.

    The repo's own column outranks any rescaling because it is a direct 5-year
    measure, and it catches programs this join cannot: Penn's Wharton Finance is
    coded 30.7104 here but filed under 52.08 by the Scorecard, so a strict
    (unitid, CIP-4) match finds nothing for a program whose earnings are known.
    """
    if "5yr" in cells:
        med, n = cells["5yr"]
        return "5yr", 1.0, "none", med, n
    if repo_5yr is not None:
        return "repo_5yr", 1.0, "none", repo_5yr, None
    for _, h in HORIZONS[1:]:
        if h not in cells:
            continue
        r = ratios[h]
        for src, key in (("cip4", cip4), ("cip2", cip4[:2]), ("global", None)):
            ratio = r["global"] if src == "global" else r[src].get(key)
            if ratio:
                med, n = cells[h]
                return h, ratio, src, med * ratio, n
    return "", None, "", None, None


# --- step 2: MSA price parities ----------------------------------------------

def load_msas():
    """GeoFIPS -> {name, cities, states, rpp} for every metro in the BEA MARPP
    table, plus the (principal city, state) -> GeoFIPS index."""
    rows = duckdb.connect().execute(f"""
        SELECT GeoFIPS, GeoName, "{RPP_YEAR}"
        FROM read_csv('{MARPP_CSV}', all_varchar=true, delim=',', header=true,
                      quote='"', strict_mode=false, null_padding=true, ignore_errors=true)
        WHERE LineCode = '1' AND GeoFIPS NOT IN ('00000', '00999')
    """).fetchall()

    msas, by_city = {}, {}
    for fips, name, rpp in rows:
        # "Akron, OH (Metropolitan Statistical Area)" and a couple of rows that
        # spell the suffix without parentheses.
        base = name.split("(Metropolitan")[0].strip().rstrip(",").strip()
        if base.endswith("Metropolitan Statistical Area"):
            base = base[: -len("Metropolitan Statistical Area")].strip().rstrip(",").strip()
        cities, states = base.rsplit(", ", 1)
        rpp = num(rpp)
        if rpp is None:
            continue
        msas[fips] = {
            "name": base,
            "cities": [c.strip() for c in cities.split("-") if c.strip()],
            "states": [s.strip() for s in states.split("-")],
            "rpp": rpp,
        }
        for city in msas[fips]["cities"]:
            for st in msas[fips]["states"]:
                by_city.setdefault((city.lower(), st), fips)
    return msas, by_city


def haversine_km(lon1, lat1, lon2, lat2):
    """Great-circle distance in km."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def match_colleges_to_msas(colleges, msas, by_city):
    """unitid -> (geofips | None, match kind, distance_km | None).

    A college in a metro's principal city matches directly; otherwise it is
    placed in the nearest metro centroid within MAX_MSA_KM, where centroids
    come from the colleges that did match directly.
    """
    pts = defaultdict(list)
    direct = {}
    for c in colleges:
        fips = by_city.get((c["city"].strip().lower(), c["state"].strip()))
        if fips:
            direct[c["unitid"]] = fips
            if c["longitude"] and c["latitude"]:
                pts[fips].append((float(c["longitude"]), float(c["latitude"])))
    centroids = {
        f: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v))
        for f, v in pts.items()
    }

    out = {}
    for c in colleges:
        uid = c["unitid"]
        if uid in direct:
            out[uid] = (direct[uid], "city", 0.0)
            continue
        best = None
        if c["longitude"] and c["latitude"]:
            lon, lat = float(c["longitude"]), float(c["latitude"])
            for f, (clon, clat) in centroids.items():
                if c["state"].strip() not in msas[f]["states"]:
                    continue
                d = haversine_km(lon, lat, clon, clat)
                if best is None or d < best[1]:
                    best = (f, d)
        out[uid] = (best[0], "nearest", best[1]) if best and best[1] <= MAX_MSA_KM \
            else (None, "none", None)
    return out


def msa_weights(colleges, college_msa):
    """GeoFIPS -> metro population. colleges_geographic.tsv's `city_population` is really
    the metro-area population (New York 14M, Ithaca 100k), so the largest value
    among the colleges placed in a metro is that metro's size."""
    w = defaultdict(float)
    by_uid = {c["unitid"]: c for c in colleges}
    for uid, (fips, kind, _) in college_msa.items():
        pop = num(by_uid[uid]["city_population"]) if uid in by_uid else None
        if fips and pop:
            w[fips] = max(w[fips], pop)
    return w


def division_rpps(msas, weights):
    """division -> population-weighted mean RPP of its metros (a metro belongs
    to the division of the first state in its name).

    Weighting matters: an unweighted mean would put the Middle Atlantic near 97,
    burying New York City among dozens of small upstate and Pennsylvania metros,
    which is exactly the bias this whole adjustment exists to remove. Metros
    with no college in data/colleges/colleges_geographic.tsv carry no weight."""
    num_, den = defaultdict(float), defaultdict(float)
    for fips, m in msas.items():
        d = STATE_DIVISION.get(m["states"][0])
        w = weights.get(fips, 0.0)
        if d and w > 0:
            num_[d] += w * m["rpp"]
            den[d] += w
    return {d: num_[d] / den[d] for d in den}


# --- step 3: PSEO migration flows --------------------------------------------

def load_flows():
    """(scope, key, cip_level, cipcode) -> {divisions, instate, total}, where
    scope is 'institution' (key = 8-digit OPEID) or 'state' (key = state FIPS).

    Employment 5 years out; falls back to 1 year out when the 5-year cell is
    suppressed. `y*_grads_emp_instate` is reported only on the home division.
    """
    rows = duckdb.connect().execute(f"""
        SELECT inst_level, institution, cip_level, cipcode, geo_level, geography,
               y5_grads_emp, y5_grads_emp_instate, y1_grads_emp, y1_grads_emp_instate
        FROM read_csv('{FLOWS_CSV}', all_varchar=true)
        WHERE ind_level = 'A' AND grad_cohort = '{PSEO_COHORT}'
          AND degree_level = '{PSEO_DEGREE_LEVEL}'
          AND cip_level IN ('2', 'A') AND inst_level IN ('I', 'S')
          AND geo_level = 'D'
    """).fetchall()

    acc = defaultdict(lambda: {"div": defaultdict(float), "instate": 0.0, "total": 0.0,
                               "div1": defaultdict(float), "instate1": 0.0, "total1": 0.0})
    for lvl, inst, cip_level, cipcode, _, geo, y5, y5in, y1, y1in in rows:
        scope = "institution" if lvl == "I" else "state"
        a = acc[(scope, inst, cip_level, cipcode)]
        d = int(geo)
        for emp, instate, dk, ik, tk in ((y5, y5in, "div", "instate", "total"),
                                         (y1, y1in, "div1", "instate1", "total1")):
            v, vin = num(emp), num(instate)
            if v is not None:
                a[dk][d] += v
                a[tk] += v
            if vin is not None:
                a[ik] += vin

    out = {}
    for key, a in acc.items():
        if a["total"] > 0:
            out[key] = (dict(a["div"]), a["instate"], a["total"], "y5")
        elif a["total1"] > 0:
            out[key] = (dict(a["div1"]), a["instate1"], a["total1"], "y1")
    return out


def flow_for(flows, opeid, state_fips, cip4):
    """The finest flow pattern available for a program: this institution at
    CIP-2, then institution-wide, then the state at CIP-2, then state-wide."""
    cip2 = cip4[:2]
    for scope, key in (("institution", opeid), ("state", state_fips)):
        if not key:
            continue
        for cip_level, code in (("2", cip2), ("A", "00")):
            hit = flows.get((scope, key, cip_level, code))
            if hit:
                return scope, cip_level, hit
    return "none", "", None


def main():
    full_header, full_rows = read_tsv(EARNINGS_TSV)
    full_idx = {c: i for i, c in enumerate(full_header)}
    missing = [c for c in BASE_COLUMNS if c not in full_idx]
    assert not missing, f"{EARNINGS_TSV} is missing {missing}"
    base_at = [full_idx[c] for c in BASE_COLUMNS]
    header = list(BASE_COLUMNS)
    rows = [[r[i] for i in base_at] for r in full_rows]
    idx = {c: i for i, c in enumerate(header)}

    colleges = read_college_dicts()
    college_state = {c["unitid"]: c["state"].strip() for c in colleges}

    with open(RPP_TSV, newline="") as f:
        state_rpp = {r["state_code"]: float(r["rpp"]) for r in csv.DictReader(f, delimiter="\t")}

    print("reading College Scorecard…")
    scorecard = load_scorecard()
    ratios = horizon_ratios(scorecard)
    print(f"  {len(scorecard)} bachelor's programs with usable earnings")

    print("reading BEA MARPP…")
    msas, by_city = load_msas()
    college_msa = match_colleges_to_msas(colleges, msas, by_city)
    div_rpp = division_rpps(msas, msa_weights(colleges, college_msa))
    print(f"  {len(msas)} metros; "
          f"{sum(1 for v in college_msa.values() if v[1] != 'none')} colleges placed in one")

    print("reading PSEO flows…")
    flows = load_flows()
    print(f"  {len(flows)} flow patterns")

    # unitid -> 8-digit OPEID, via the Scorecard crosswalk (PSEO keys on OPEID).
    opeid = dict(duckdb.connect().execute(f"""
        SELECT DISTINCT UNITID, lpad(OPEID6, 6, '0') || '00'
        FROM read_csv('{SCORECARD_CSV}', all_varchar=true)
        WHERE try_cast(UNITID AS INTEGER) IS NOT NULL
    """).fetchall())
    # PSEO's OPEID branch suffix is not always 00; index institution flows by
    # their OPEID6 so a college matches whichever branch code PSEO used.
    flow_opeid6 = {k[1][:6]: k[1] for k in flows if k[0] == "institution"}

    div_rpp_cols = [f"{div_rpp[d]:.3f}" if d in div_rpp else "" for d in DIVISIONS]
    out_rows = []
    stats = defaultdict(int)

    for r in rows:
        uid = r[idx["unitid"]]
        cip4 = cip4_of(r[idx["cip_code"]])
        state = college_state.get(uid, "")

        # step 0/1 -- earnings
        cells = scorecard.get((uid, cip4), {})
        repo_5yr = num(r[idx["ipeds_2024_earn_5_year_p50"]])
        basis, ratio, ratio_src, nominal, n = five_year_equivalent(
            cells, cip4, ratios, repo_5yr)
        stats[f"basis_{basis or 'blank'}"] += 1

        sc_cells = []
        for h in ("5yr", "4yr", "1yr"):
            med, cnt = cells.get(h, (None, None))
            sc_cells += [str(round(med)) if med is not None else "",
                         str(round(cnt)) if cnt is not None else ""]

        # step 2 -- price level faced by graduates who stay in state
        fips, kind, dist = college_msa.get(uid, (None, "none", None))
        msa = msas.get(fips) if fips else None
        st_rpp = state_rpp.get(state)
        if msa and st_rpp is not None:
            rpp_instate = LOCAL_MSA_WEIGHT * msa["rpp"] + (1 - LOCAL_MSA_WEIGHT) * st_rpp
            rpp_instate_src = "msa+state"
        elif msa:
            rpp_instate, rpp_instate_src = msa["rpp"], "msa"
        elif st_rpp is not None:
            rpp_instate, rpp_instate_src = st_rpp, "state"
        else:
            rpp_instate, rpp_instate_src = None, ""

        # step 3 -- migration flows
        oid = flow_opeid6.get((opeid.get(uid) or "")[:6])
        scope, cip_level, hit = flow_for(flows, oid, STATE_FIPS.get(state), cip4)
        stats[f"flow_{scope}"] += 1
        home = STATE_DIVISION.get(state)
        shares = {}
        instate_share = None
        total = None
        if hit:
            div, instate, total, _ = hit
            shares = {d: div.get(d, 0.0) / total for d in DIVISIONS}
            instate_share = min(instate / total, shares.get(home, 0.0)) if home else None

        # step 4 -- weighted index
        weighted = rpp_outflow = rpp_home = None
        if home in div_rpp:
            rpp_home = div_rpp[home]
        if shares and rpp_instate is not None and home and rpp_home is not None:
            away = {d: s for d, s in shares.items() if d != home}
            away_w = sum(away.values())
            rpp_outflow = (sum(s * div_rpp[d] for d, s in away.items() if d in div_rpp)
                           / away_w) if away_w > 0 else None
            local_share = instate_share or 0.0
            rest_home = max(0.0, shares.get(home, 0.0) - local_share)
            weighted = (local_share * rpp_instate + rest_home * rpp_home
                        + sum(s * div_rpp[d] for d, s in away.items() if d in div_rpp))
        elif rpp_instate is not None:
            # No usable flow pattern: no migration adjustment, campus state only.
            weighted = rpp_instate

        adj = round(nominal / (weighted / 100)) if (nominal is not None and weighted) else None
        if adj is not None:
            stats["adjusted"] += 1

        out_rows.append(r + [cip4] + sc_cells + [
            basis,
            f"{ratio:.4f}" if ratio is not None else "",
            ratio_src,
            str(round(nominal)) if nominal is not None else "",
            str(round(n)) if n is not None else "",
            fips or "",
            msa["name"] if msa else "",
            f"{msa['rpp']:.3f}" if msa else "",
            kind,
            f"{dist:.1f}" if dist is not None else "",
            f"{st_rpp:.3f}" if st_rpp is not None else "",
            f"{rpp_instate:.3f}" if rpp_instate is not None else "",
            rpp_instate_src,
            scope,
            cip_level,
            str(round(total)) if total is not None else "",
            f"{instate_share:.4f}" if instate_share is not None else "",
        ] + [f"{shares[d]:.4f}" if shares else "" for d in DIVISIONS]
            + [str(home) if home else ""] + div_rpp_cols + [
            f"{rpp_home:.3f}" if rpp_home is not None else "",
            f"{rpp_outflow:.3f}" if rpp_outflow is not None else "",
            f"{weighted:.3f}" if weighted is not None else "",
            str(adj) if adj is not None else "",
        ])

    with open(OUT_TSV, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header + NEW_COLUMNS)
        w.writerows(out_rows)

    n = len(out_rows)
    print(f"\nWrote {OUT_TSV}: {n} rows, {len(header) + len(NEW_COLUMNS)} cols")
    for k in sorted(stats):
        print(f"  {k:24s} {stats[k]:6d}  ({stats[k] / n:.1%})")


if __name__ == "__main__":
    main()
