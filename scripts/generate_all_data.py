#!/usr/bin/env python3
"""Generate data_processed/all_data_colleges.tsv and data_processed/all_data_degrees.tsv.

all_data_colleges.tsv = the thirteen data/colleges/colleges_*.tsv masters (joined) + derived
    per-college columns:
    regular_decision_yield, rpp, pct_<macro> (12), earn_5yr_<macro> (12),
    earn_5yr_z_<macro> (12), inferred_sat_p10..p90 (5),
    and the 7 test-optional-adjusted SAT band shares
    -- then projected down to COLLEGES_OUT_COLS, which fixes both the column
    set and the column order (regular_decision_yield is written as `yield`).

all_data_degrees.tsv = data/degrees/degrees_awarded.tsv + data/degrees/degrees_earnings.tsv +
      data/degrees/degrees_admissions.tsv + data/degrees/degrees_selectivity.tsv (joined
      on their shared key columns, which are not repeated)
    + major_sat_p25 / major_sat_p75 from data/degrees/degrees_sat.tsv, which lists only
      the programs of colleges that publish them (blank for every other degree)
    + every data/colleges/colleges_*.tsv column (joined on unitid; the duplicate
      unitid / university_name columns are not repeated)
    + the same derived per-college columns as above, except:
        * earn_5yr_<macro> / earn_5yr_z_<macro> are recomputed per degree from
          observed adj_earn_5yr only, leaving the degree itself out, so they
          do not depend on the output of scripts/impute_adj_earnings.py.
        * acceptance_rate is overridden per degree with the first available of
          major_acceptance_rate_out_of_state, major_acceptance_rate,
          else the college acceptance_rate.
        * the inferred_sat_* / sat band columns are recomputed per degree from
          major_sat_p25 / major_sat_p75 (assuming 100% submitted) when both are
          present; otherwise the college-level SAT model is used.
    + school_earn_5yr_excl_self: degree-weighted mean of
      ipeds_2024_earn_5_year_p50 over the OTHER degrees in the same
      (unitid, school_name) -- excluding the degree itself, raw (not
      RPP-adjusted). Blank when the degree has no peers with earnings.
    + earnings distribution stats (all degree-weighted by
      ipeds_2025_degrees_awarded), for each of three grouping dimensions --
      major_category, macro group, and 2-digit CIP:
        * earn_mean_<dim> / earn_std_<dim>: national mean/std of earnings.
        * earn_mean_<dim>_satpeer / earn_std_<dim>_satpeer: same, restricted
          to degrees at colleges whose median SAT (college inferred_sat_p50)
          is within +/-50 of this row's college median SAT, the window
          widened by 50 at a time until it holds SAT_PEER_MIN degrees; the
          degree itself is left out.
        * earn_z_<dim> / earn_z_<dim>_satpeer: z-score of this college's
          degree-weighted mean earnings within the group -- excluding the
          current degree from that mean -- against the (full-population)
          national and SAT-peer distributions respectively. Blank when
          undefined (e.g. the degree is the college's only one in the group).

The major_category -> macro map comes from data/degrees/majors.yaml.

Usage:  python3 scripts/generate_all_data.py
"""
import bisect
import csv
import math
from collections import defaultdict

from colleges_tsv import college_sort_key, read_colleges
from rankings.earnings import category_macro
from sat_adjustment import sat_pctl_from_params, scores_below_thresholds

# The major masters, joined on their shared leading key columns.
MAJOR_TSVS = [
    "data/degrees/degrees_awarded.tsv",
    "data/degrees/degrees_earnings.tsv",
    "data/degrees/degrees_admissions.tsv",
    "data/degrees/degrees_selectivity.tsv",
]
# Per-major SAT quartiles, for a subset of the degrees; joined by key and school.
MAJOR_SAT_TSV = "data/degrees/degrees_sat.tsv"
MAJOR_SAT_COLS = ["major_sat_p25", "major_sat_p75"]
MAJOR_KEYS = ["unitid", "university_name", "cip_code", "major_name",
              "major_category"]
# Degree counts come from the latest completions year; earnings have no 2025
# vintage yet, so every degree-weighted mean below weights 2025 counts against
# 2024 earnings. Keep this in step with `Degrees2025` in src/college_yaml.rs,
# which is where the site's own degree counts come from.
DEGREES_COL = "ipeds_2025_degrees_awarded"
RPP_TSV = "data/other/rpp.tsv"
OUT_COLLEGES = "data_processed/all_data_colleges.tsv"
OUT_DEGREES = "data_processed/all_data_degrees.tsv"

# --- Test-optional-adjusted SAT model ----------------------------------------
ADJ_SAT_CUTS = (800, 1000, 1200, 1300, 1400, 1500)
ADJ_SAT_BANDS = [
    "sat_400_800", "sat_810_1000", "sat_1010_1200", "sat_1210_1300",
    "sat_1310_1400", "sat_1410_1500", "sat_1510_1600",
]
SAT_PCTLS = [10, 25, 50, 75, 90]
INFERRED_SAT_COLS = [f"inferred_sat_p{p}" for p in SAT_PCTLS]

MACROS = [
    "cs_and_math", "physical_math", "engineering", "business_finance",
    "humanities", "social_sciences", "life_natural_sci", "agriculture", "health",
    "art",
    "pro", "education",
]
PCT_MACRO_COLS = [f"pct_{m}" for m in MACROS]
# earn_5yr_<macro>: degree-weighted mean of inferred_earnings_5yr_msa (metro-
# area RPP-adjusted) over the university's degrees in that macro group (blank
# when it has none).
EARN_MACRO_COLS = [f"earn_5yr_{m}" for m in MACROS]
# earn_5yr_z_<macro>: z-score of earn_5yr_<macro> against the distribution of
# that same per-college average across all colleges, weighted by each
# college's degrees in the macro group.
EARN_Z_MACRO_COLS = [f"earn_5yr_z_{m}" for m in MACROS]

# Order of the derived per-college block appended to both output files.
# university_earn_5yr: degree-weighted mean of inferred_earnings_5yr over ALL
# degrees in the university (inferred: imputed where raw earnings are missing).
DERIVED_COLS = (
    ["regular_decision_yield", "rpp", "university_earn_5yr"]
    + PCT_MACRO_COLS + EARN_MACRO_COLS + EARN_Z_MACRO_COLS
    + INFERRED_SAT_COLS + ADJ_SAT_BANDS
)

# --- all_data_colleges.tsv output columns -------------------------------------
# The explicit column list and order for all_data_colleges.tsv, a hand-picked
# subset of the joined masters + DERIVED_COLS. all_data_degrees.tsv is not
# filtered: it still carries every college column.
COLLEGES_OUT_COLS = [
    "unitid", "university_name",
    "institution_category", "selectivity_subcategory",
    "admitted_total", "enrolled_total", "university_earn_5yr",
    "acceptance_rate", "regular_decision_yield",
    "regular_decision_acceptance_rate", "early_decision_acceptance_rate",
    "pct_early_decision",
    "regular_decision_in_state_acceptance_rate",
    "regular_decision_out_of_state_acceptance_rate",
    "regular_decision_intl_acceptance_rate",
    "early_decision_in_state_acceptance_rate",
    "early_decision_out_of_state_acceptance_rate",
    "early_decision_intl_acceptance_rate",
    "test_submit", "sat_p25", "sat_p75",
    *INFERRED_SAT_COLS,
    *ADJ_SAT_BANDS,
    "in_state_pct", "out_of_state_pct", "intl_pct",
    "pct_native_american", "pct_asian_american", "pct_african_american",
    "pct_hispanic", "pct_white", "pct_mixed", "pct_international",
    "pct_men", "pct_women", "pct_jewish", "pct_in_state", "pct_in_region",
    *PCT_MACRO_COLS,
    *EARN_MACRO_COLS,
    *EARN_Z_MACRO_COLS,
]

# Columns written under a different name than they carry in the joined table.
COLLEGES_OUT_RENAMES = {"regular_decision_yield": "yield"}

# --- Earnings distribution stats (all_data_degrees.tsv only) ------------------
# For each grouping dimension: DEGREES_COL-weighted mean and std of
# ipeds_2024_earn_5_year_p50, computed nationally and over the college's
# SAT-peer set (median SAT +/-SAT_PEER_STEP, widened by SAT_PEER_STEP at a time
# until it holds SAT_PEER_MIN degrees); plus per-row z-scores of the college's own
# group-mean earnings (excluding this degree) against each full-population
# distribution.
STAT_DIMS = ("major_category", "macro", "cip2")
SAT_PEER_STEP = 50
SAT_PEER_MIN = 30

EARN_STAT_COLS = (
    [c for d in STAT_DIMS for c in (f"earn_mean_{d}", f"earn_std_{d}")]
    + [c for d in STAT_DIMS for c in (f"earn_mean_{d}_satpeer", f"earn_std_{d}_satpeer")]
    + [c for d in STAT_DIMS for c in (f"earn_z_{d}", f"earn_z_{d}_satpeer")]
)


# --- all_data_degrees.tsv output columns --------------------------------------
# The explicit column list and order for all_data_degrees.tsv. Like
# COLLEGES_OUT_COLS this is a projection applied at write time: every column
# below is still computed for the full row, so restoring one is a one-line edit.
# None writes every column (scripts/rebuild_major_earnings.py sets that).
DEGREES_OUT_COLS = [
    "unitid", "university_name", "school_name", "cip_code", "major_name",
    "major_category",
    "inferred_earnings_5yr_msa",
    "roi_10_year_minus_opp_cost_in_state", "roi_10_year_minus_opp_cost_out_of_state",
    *EARN_STAT_COLS,
    "ipeds_2025_degrees_awarded", "ipeds_2024_degrees_awarded",
    "ipeds_2023_degrees_awarded", "ipeds_2022_degrees_awarded",
    "ipeds_2021_degrees_awarded", "ipeds_2020_degrees_awarded",
    "ipeds_2019_degrees_awarded", "ipeds_2018_degrees_awarded",
    "ipeds_2017_degrees_awarded", "ipeds_2016_degrees_awarded",
    "ipeds_2015_degrees_awarded",
    "ipeds_2024_earn_5_year_p50",
]


def pint(s):
    """Parse an integer TSV cell; blank or NA -> None."""
    s = (s or "").strip()
    return int(s) if s and s != "NA" else None


def sat_distribution(p25, p75, submit):
    """(inferred_sat_pctls, adj_sat_bands) as string lists for the given SAT
    p25/p75 and submitted %; blanks when the inputs can't fit the model."""
    if p25 is not None and p75 is not None and p75 > p25 and submit:
        below, params = scores_below_thresholds(p25, p75, submit, return_params=True)
        cum = [below[c] / 100 for c in ADJ_SAT_CUTS]
        shares = [cum[0]] + [cum[i] - cum[i - 1] for i in range(1, len(cum))] + [1 - cum[-1]]
        adj_sat = [f"{s:.4f}" for s in shares]
        sat_pctls = [str(sat_pctl_from_params(params["mu"], params["sigma"], p)) for p in SAT_PCTLS]
    else:
        adj_sat = ["" for _ in ADJ_SAT_BANDS]
        sat_pctls = ["" for _ in SAT_PCTLS]
    return sat_pctls, adj_sat


def pfloat(s):
    """Parse a float TSV cell; blank or NA -> None."""
    s = (s or "").strip()
    return float(s) if s and s != "NA" else None


def read_tsv(path):
    with open(path, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        header = next(r)
        return header, [row for row in r]


def read_majors():
    """The major masters joined into one wide (header, rows) pair. They
    share MAJOR_KEYS in the same row order, so the join is
    positional; tests/degrees_tsv.rs pins that invariant. A column that an
    earlier file already has (school_name) is not repeated. The SAT quartiles
    of MAJOR_SAT_TSV are then added by key and school."""
    parts = [read_tsv(p) for p in MAJOR_TSVS]
    key_indices = [[h.index(c) for c in MAJOR_KEYS] for h, _ in parts]
    seen, payload_indices = set(), []
    for h, _ in parts:
        payload_indices.append([i for i, c in enumerate(h) if c not in MAJOR_KEYS and c not in seen])
        seen.update(h)
    for path, (header, rows) in zip(MAJOR_TSVS, parts):
        assert len(rows) == len(parts[0][1]), f"{path} row count differs from {MAJOR_TSVS[0]}"
    header = parts[0][0] + [parts[j][0][k] for j in range(1, len(parts)) for k in payload_indices[j]]
    rows = []
    for i, base in enumerate(parts[0][1]):
        row = list(base)
        for j, (path, (_, rs)) in enumerate(zip(MAJOR_TSVS[1:], parts[1:]), 1):
            assert [rs[i][k] for k in key_indices[j]] == [base[k] for k in key_indices[0]], \
                f"{path} line {i + 2}: keys differ from {MAJOR_TSVS[0]}"
            row += [rs[i][k] for k in payload_indices[j]]
        rows.append(row)
    sat_header, sat_rows = read_tsv(MAJOR_SAT_TSV)
    sat_key = [sat_header.index(c) for c in MAJOR_KEYS + ["school_name"]]
    sat_cols = [sat_header.index(c) for c in MAJOR_SAT_COLS]
    sat = {tuple(r[k] for k in sat_key): [r[c] for c in sat_cols] for r in sat_rows}
    key = [header.index(c) for c in MAJOR_KEYS + ["school_name"]]
    for row in rows:
        row += sat.pop(tuple(row[k] for k in key), [""] * len(MAJOR_SAT_COLS))
    assert not sat, f"{MAJOR_SAT_TSV} has {len(sat)} rows that are not in {MAJOR_TSVS[0]}"
    return header + MAJOR_SAT_COLS, rows


def main():
    col_header, col_rows = read_colleges()
    deg_header, deg_rows = read_majors()
    ci = {c: i for i, c in enumerate(col_header)}
    di = {c: i for i, c in enumerate(deg_header)}

    col_rows.sort(key=college_sort_key(col_header, col_rows))
    # Degrees follow the same university order, then school_name, then cip_code.
    uid_order = {row[ci["unitid"]]: i for i, row in enumerate(col_rows)}
    deg_rows.sort(key=lambda r: (uid_order.get(r[di["unitid"]], len(uid_order)),
                                 r[di["school_name"]], r[di["cip_code"]]))

    # major_category -> macro
    cat_macro = category_macro()

    # state_code -> rpp
    with open(RPP_TSV, newline="") as f:
        rpp_map = {row["state_code"]: int(row["rpp"]) for row in csv.DictReader(f, delimiter="\t")}

    # --- Macro degree shares per college (mirrors the script's macro query) ---
    macro_deg = defaultdict(lambda: defaultdict(float))
    total_deg = defaultdict(float)
    unmapped = set()
    for r in deg_rows:
        da = pint(r[di[DEGREES_COL]])
        if da is None or da <= 0:
            continue
        mc = cat_macro.get(r[di["major_category"]])
        if mc is None:
            unmapped.add(r[di["major_category"]])
            continue
        uid = r[di["unitid"]]
        macro_deg[uid][mc] += da
        total_deg[uid] += da
    if unmapped:
        print(f"WARNING: {len(unmapped)} major_category values with no macro mapping "
              f"(excluded from pct_*): {sorted(unmapped)[:10]}")
    macro_pct = {
        uid: {m: v / total_deg[uid] for m, v in md.items()} for uid, md in macro_deg.items()
    }

    # --- Earnings pools: per (unitid, school_name) and per whole university ---
    grp_w = defaultdict(float)
    grp_ew = defaultdict(float)
    uni_w = defaultdict(float)
    uni_ew = defaultdict(float)
    macro_w = defaultdict(lambda: defaultdict(float))
    macro_ew = defaultdict(lambda: defaultdict(float))
    obs_w = defaultdict(lambda: defaultdict(float))
    obs_ew = defaultdict(lambda: defaultdict(float))
    for r in deg_rows:
        w = pint(r[di[DEGREES_COL]])
        if w is None or w <= 0:
            continue
        uid = r[di["unitid"]]
        # school_earn_5yr_excl_self stays on raw IPEDS earnings.
        e_raw = pint(r[di["ipeds_2024_earn_5_year_p50"]])
        if e_raw is not None:
            key = (uid, r[di["school_name"]])
            grp_w[key] += w
            grp_ew[key] += e_raw * w
        # university_earn_5yr uses inferred earnings (broader coverage).
        e_inf = pint(r[di["inferred_earnings_5yr"]])
        if e_inf is not None:
            uni_w[uid] += w
            uni_ew[uid] += e_inf * w
        # earn_5yr_<macro> uses the metro-area RPP-adjusted earnings.
        e_msa = pint(r[di["inferred_earnings_5yr_msa"]])
        mc = cat_macro.get(r[di["major_category"]])
        if e_msa is not None and mc is not None:
            macro_w[uid][mc] += w
            macro_ew[uid][mc] += e_msa * w
        # The per-degree earn_5yr_<macro> use observed adjusted earnings only.
        e_obs = pint(r[di["adj_earn_5yr"]])
        if e_obs is not None and mc is not None:
            obs_w[uid][mc] += w
            obs_ew[uid][mc] += e_obs * w

    # Between-college distribution of earn_5yr_<macro>: degree-weighted mean and
    # std of the per-college macro averages, for the earn_5yr_z_<macro> columns.
    def macro_distribution(pool_w, pool_ew):
        dist = {}
        for m in MACROS:
            W = S1 = S2 = 0.0
            for uid, mw in pool_w.items():
                w = mw.get(m, 0.0)
                if w > 0:
                    mean_c = pool_ew[uid][m] / w
                    W += w; S1 += w * mean_c; S2 += w * mean_c * mean_c
            if W > 0:
                mu = S1 / W
                dist[m] = (mu, math.sqrt(max(0.0, S2 / W - mu * mu)))
        return dist

    macro_dist = macro_distribution(macro_w, macro_ew)
    obs_dist = macro_distribution(obs_w, obs_ew)

    def obs_macro_earn(r):
        """earn_5yr_<macro> then earn_5yr_z_<macro> for one degree: the
        college's observed adj_earn_5yr averages, this degree left out."""
        uid = r[di["unitid"]]
        own = cat_macro.get(r[di["major_category"]])
        e, w = pint(r[di["adj_earn_5yr"]]), pint(r[di[DEGREES_COL]])
        earn_vals, z_vals = [], []
        for m in MACROS:
            W, EW = obs_w[uid].get(m, 0.0), obs_ew[uid].get(m, 0.0)
            if m == own and e is not None and w is not None and w > 0:
                W, EW = W - w, EW - e * w
            if W > 0:
                mu, sd = obs_dist[m]
                earn_vals.append(str(round(EW / W)))
                z_vals.append(f"{(EW / W - mu) / sd:.4f}" if sd > 0 else "")
            else:
                earn_vals.append("")
                z_vals.append("")
        return earn_vals + z_vals

    def loo_earn(r):
        key = (r[di["unitid"]], r[di["school_name"]])
        tot_w, tot_ew = grp_w.get(key, 0.0), grp_ew.get(key, 0.0)
        e = pint(r[di["ipeds_2024_earn_5_year_p50"]])
        w = pint(r[di[DEGREES_COL]])
        if e is not None and w is not None and w > 0:
            num, den = tot_ew - e * w, tot_w - w
        else:
            num, den = tot_ew, tot_w
        return str(round(num / den)) if den > 0 else ""

    # --- Derived per-college block (SAT model, yield, rpp, macro pct) ---------
    def derived_for_college(row):
        sat_p25, sat_p75 = pint(row[ci["sat_p25"]]), pint(row[ci["sat_p75"]])
        submit = pint(row[ci["test_submit"]])

        sat_pctls, adj_sat = sat_distribution(sat_p25, sat_p75, submit)

        adm, enr = pint(row[ci["admitted_total"]]), pint(row[ci["enrolled_total"]])
        ed = pint(row[ci["early_decision_admitted"]]) or 0
        if adm is None or enr is None:
            yld = ""
        else:
            denom = adm - ed
            yld = f"{(enr - ed) / denom:.4f}" if denom > 0 else ""

        rpp = rpp_map.get(row[ci["state"]].strip(), "")

        uid = row[ci["unitid"]]
        uw = uni_w.get(uid, 0.0)
        uni_earn = str(round(uni_ew[uid] / uw)) if uw > 0 else ""

        mp = macro_pct.get(uid, {})
        pct_vals = [f"{mp[m]:.4f}" if m in mp else "" for m in MACROS]

        mw, mew = macro_w.get(uid, {}), macro_ew.get(uid, {})
        earn_vals, z_vals = [], []
        for m in MACROS:
            if mw.get(m, 0.0) > 0:
                mean_c = mew[m] / mw[m]
                mu, sd = macro_dist[m]
                earn_vals.append(str(round(mean_c)))
                z_vals.append(f"{(mean_c - mu) / sd:.4f}" if sd > 0 else "")
            else:
                earn_vals.append("")
                z_vals.append("")

        return (
            [yld, str(rpp) if rpp != "" else "", uni_earn]
            + pct_vals + earn_vals + z_vals + sat_pctls + adj_sat
        )

    col_by_uid = {row[ci["unitid"]]: row for row in col_rows}
    derived_by_uid = {row[ci["unitid"]]: derived_for_college(row) for row in col_rows}

    # --- Write all_data_colleges.tsv -----------------------------------------
    # Projected down to COLLEGES_OUT_COLS, in that order.
    full_header = col_header + DERIVED_COLS
    full_pos = {c: i for i, c in enumerate(full_header)}
    absent = [c for c in COLLEGES_OUT_COLS if c not in full_pos]
    assert not absent, f"COLLEGES_OUT_COLS not in the joined table: {absent}"
    out_idx = [full_pos[c] for c in COLLEGES_OUT_COLS]
    with open(OUT_COLLEGES, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow([COLLEGES_OUT_RENAMES.get(c, c) for c in COLLEGES_OUT_COLS])
        for row in col_rows:
            full = row + derived_by_uid[row[ci["unitid"]]]
            w.writerow([full[i] for i in out_idx])

    # --- Earnings stats by major_category / macro / CIP-2 (degrees only) ------
    # college median SAT = college-level inferred_sat_p50 (not the per-degree
    # major_sat override); centers the +/-50 peer window for the *_satpeer stats.
    p50_pos = DERIVED_COLS.index("inferred_sat_p50")
    college_sat = {
        uid: int(dv[p50_pos]) if dv[p50_pos] else None
        for uid, dv in derived_by_uid.items()
    }

    def deg_group_keys(r):
        cat = r[di["major_category"]]
        return {
            "major_category": cat,
            "macro": cat_macro.get(cat),
            "cip2": r[di["cip_code"]].split(".")[0],
        }

    # nat[dim][key] = [W, sum(w*e), sum(w*e^2)] over all degrees (national)
    # cga[dim][(uid,key)] = [W, sum(w*e)] -> college's group-mean earnings
    # satraw[dim][key] = list of (college_sat, w, w*e, w*e^2) for windowing
    nat = {d: defaultdict(lambda: [0.0, 0.0, 0.0]) for d in STAT_DIMS}
    cga = {d: defaultdict(lambda: [0.0, 0.0]) for d in STAT_DIMS}
    satraw = {d: defaultdict(list) for d in STAT_DIMS}
    for r in deg_rows:
        e = pint(r[di["ipeds_2024_earn_5_year_p50"]])
        w = pint(r[di[DEGREES_COL]])
        if e is None or w is None or w <= 0:
            continue
        uid = r[di["unitid"]]
        csat = college_sat.get(uid)
        we, we2 = w * e, w * e * e
        for d, key in deg_group_keys(r).items():
            if not key:
                continue
            a = nat[d][key]
            a[0] += w; a[1] += we; a[2] += we2
            g = cga[d][(uid, key)]
            g[0] += w; g[1] += we
            if csat is not None:
                satraw[d][key].append((csat, w, we, we2))

    def wmean_std(W, S1, S2):
        if W <= 0:
            return None, None
        mean = S1 / W
        return mean, math.sqrt(max(0.0, S2 / W - mean * mean))

    nat_stats = {d: {k: wmean_std(*v) for k, v in km.items()} for d, km in nat.items()}

    # SAT-sorted prefix sums per (dim, key) for O(log n) +/-50 window queries.
    sat_prefix = {d: {} for d in STAT_DIMS}
    for d, km in satraw.items():
        for key, lst in km.items():
            lst.sort(key=lambda t: t[0])
            sats, pw, ps1, ps2 = [], [0.0], [0.0], [0.0]
            for s, w, we, we2 in lst:
                sats.append(s)
                pw.append(pw[-1] + w); ps1.append(ps1[-1] + we); ps2.append(ps2[-1] + we2)
            sat_prefix[d][key] = (sats, pw, ps1, ps2)

    sat_memo = {d: {} for d in STAT_DIMS}

    def sat_stats(d, key, M, self_w, self_we, self_we2):
        """Mean and std over the SAT-peer window around M, the row's own
        degree (self_*) left out. The window bounds are memoised per (key, M)."""
        pref = sat_prefix[d].get(key) if M is not None and key else None
        if pref is None:
            return None, None
        sats, pw, ps1, ps2 = pref
        cache = sat_memo[d]
        if (key, M) not in cache:
            half = SAT_PEER_STEP
            while True:
                lo = bisect.bisect_left(sats, M - half)
                hi = bisect.bisect_right(sats, M + half)
                if hi - lo >= SAT_PEER_MIN or hi - lo == len(sats):
                    break
                half += SAT_PEER_STEP
            cache[(key, M)] = (lo, hi)
        lo, hi = cache[(key, M)]
        return wmean_std(pw[hi] - pw[lo] - self_w, ps1[hi] - ps1[lo] - self_we,
                         ps2[hi] - ps2[lo] - self_we2)

    def fnum(x):
        return str(round(x)) if x is not None else ""

    def fz(agg, mean, std):
        if agg is None or mean is None or std is None or std <= 0:
            return ""
        return f"{(agg - mean) / std:.4f}"

    def earn_stats_row(r):
        uid = r[di["unitid"]]
        csat = college_sat.get(uid)
        keys = deg_group_keys(r)
        # This degree's own contribution, excluded from the college group-mean.
        e = pint(r[di["ipeds_2024_earn_5_year_p50"]])
        w = pint(r[di[DEGREES_COL]])
        self_w, self_we = (w, w * e) if (e is not None and w is not None and w > 0) else (0.0, 0.0)
        # The row is in the SAT-peer sums only when its college has a median SAT.
        peer_self = (self_w, self_we, self_we * (e or 0)) if csat is not None else (0.0, 0.0, 0.0)
        means, sat_means, zs = [], [], []
        for d in STAT_DIMS:
            key = keys[d]
            nm, ns = nat_stats[d].get(key, (None, None)) if key else (None, None)
            sm, ss = sat_stats(d, key, csat, *peer_self)
            # college group-mean earnings EXCLUDING this degree (refs stay full-pop)
            g = cga[d].get((uid, key)) if key else None
            agg = None
            if g:
                W2 = g[0] - self_w
                if W2 > 0:
                    agg = (g[1] - self_we) / W2
            means += [fnum(nm), fnum(ns)]
            sat_means += [fnum(sm), fnum(ss)]
            zs += [fz(agg, nm, ns), fz(agg, sm, ss)]
        return means + sat_means + zs

    # --- Write all_data_degrees.tsv ------------------------------------------
    extra_cols = [c for c in col_header if c not in ("unitid", "university_name")]
    extra_idx = [ci[c] for c in extra_cols]
    acc_pos = extra_cols.index("acceptance_rate")
    # Degree-level acceptance-rate override, in priority order.
    acc_fallbacks = ("major_acceptance_rate_out_of_state", "major_acceptance_rate")

    deg_full_header = (deg_header + extra_cols + ["school_earn_5yr_excl_self"]
                       + DERIVED_COLS + EARN_STAT_COLS)
    deg_pos = {c: i for i, c in enumerate(deg_full_header)}
    out_cols = DEGREES_OUT_COLS or deg_full_header
    deg_absent = [c for c in out_cols if c not in deg_pos]
    assert not deg_absent, f"DEGREES_OUT_COLS not in the joined table: {deg_absent}"
    deg_out_idx = [deg_pos[c] for c in out_cols]
    blank_extra = ["" for _ in extra_cols]
    blank_derived = ["" for _ in DERIVED_COLS]
    n_sat = len(INFERRED_SAT_COLS) + len(ADJ_SAT_BANDS)  # trailing SAT block of DERIVED_COLS
    earn_at = DERIVED_COLS.index(EARN_MACRO_COLS[0])
    n_earn = len(EARN_MACRO_COLS) + len(EARN_Z_MACRO_COLS)

    with open(OUT_DEGREES, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(out_cols)
        for r in deg_rows:
            uid = r[di["unitid"]]
            crow = col_by_uid.get(uid)
            extra = [crow[i] for i in extra_idx] if crow else list(blank_extra)
            # acceptance_rate: prefer major out-of-state -> major -> college.
            for c in acc_fallbacks:
                v = (r[di[c]] or "").strip()
                if v:
                    extra[acc_pos] = v
                    break

            derived = derived_by_uid.get(uid, blank_derived)
            derived = derived[:earn_at] + obs_macro_earn(r) + derived[earn_at + n_earn:]
            # Per-degree SAT distribution from major_sat_p25/p75 (100% submitted).
            msat25, msat75 = pint(r[di["major_sat_p25"]]), pint(r[di["major_sat_p75"]])
            if msat25 is not None and msat75 is not None and msat75 > msat25:
                sat_pctls, adj_sat = sat_distribution(msat25, msat75, 100)
                derived = derived[:-n_sat] + sat_pctls + adj_sat

            full = r + extra + [loo_earn(r)] + derived + earn_stats_row(r)
            w.writerow([full[i] for i in deg_out_idx])

    print(f"Wrote {OUT_COLLEGES}: {len(col_rows)} rows, {len(COLLEGES_OUT_COLS)} cols")
    print(f"Wrote {OUT_DEGREES}: {len(deg_rows)} rows, {len(out_cols)} cols")


if __name__ == "__main__":
    main()
