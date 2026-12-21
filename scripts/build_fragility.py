#!/usr/bin/env python3
"""Build a fragility index and a policy-exposure index for the site's colleges,
as data/colleges/colleges_fragility.tsv.

The Forbes-style grades in colleges_financial.tsv measure the cushion a college
has today: endowment, reserves, margin. The fragility index measures where it is
heading: demand, operating trajectory, reputation and program mix, in the spirit
of Scott Galloway's 2020 thrive/survive/struggle/perish analysis. The
policy-exposure index measures how much of its revenue hangs on decisions made
elsewhere: visas, federal grants, donors, and the market for computer science
graduates. Those are the exposures of well-funded research universities, not of
colleges about to close, which is why they are scored apart. Neither index was
fitted to closures; colleges_closure_risk.tsv (build_closure_risk.py) is.

Features (raw column -> what higher means), grouped by mechanism. Trends compare
2018-19 with 2023-24 (or fall 2018/19 with 2023/24 as two-year averages) and
skip 2020-2022, so the pandemic collapse and rebound do not read as trends.

  Revenue concentration
    intl_share_undergrad         international share of 12-month undergraduate headcount (EFFY 2024-25)
    intl_share_grad              the same for graduate students, the visa-sensitive segment
    intl_tuition_share_est       (international undergrads + grads) x out-of-state sticker tuition / core revenues,
                                 capped at 1: an upper-bound share of revenue that stops arriving if visas do
                                 (12-month headcounts, graduates priced at the undergraduate sticker)
    government_grants_share      government grants and contracts as a share of core revenues (DRVF)
    interest_expense_share       interest expense / total expenses, a fixed-cost proxy for debt load
    gifts_share                  private gifts and contributions from affiliated entities / core revenues (fiscal 2024):
                                 donor dependence, the same concentration risk as tuition or visas
  Operating trajectory
    deficit_years                fiscal years 2020-2024 in which core expenses exceeded core revenues (DRVF; the
                                 2020 figures are rebuilt from the raw finance file with the same definitions), 0-5.
                                 Core revenues include investment return, so a market loss year counts too; five
                                 years span the pandemic relief, the 2021 gains and the 2022 losses.
    net_assets_change            ln(total net assets fiscal 2024 / fiscal 2019), unscored
  Demand deterioration
    applicants_change            ln(applicants fall 2023-24 avg / fall 2018-19 avg)
    yield_change                 admission yield, 2023-24 avg minus 2018-19 avg
    freshmen_change              ln(first-year enrolment 2023-24 avg / 2018-19 avg)
    undergrad_enrollment_change  ln(12-month undergraduate headcount 2024-25 / 2018-19)
    discount_change              change in institutional grants to first-time full-time freshmen as a share of sticker tuition,
                                 (IGRNT_P x IGRNT_A / TUITION2), 2023-24 minus 2018-19; blank when a sticker is under $1,000
    retention_change             full-time first-year retention rate, fall 2024 minus fall 2019, in points
    hs_grads_change              the demographic cliff as this college's students will feel it: ln(projected high
                                 school graduates, class of 2031 / class of 2026), from WICHE's Knocking at the
                                 College Door (2024), weighted by where the students come from: pct_in_state on
                                 the home state, pct_in_region on the adjacent states combined, the rest on the US
    hs_grads_change_state        the home state's change alone, unscored
  Reputation
    usnews_rank_change           ln((mean US News rank 2024-2026 + 10) / (mean rank 2019-2021 + 10)); blank unless
                                 ranked in both windows. The log ratio makes 40 -> 55 count more than 150 -> 165;
                                 the +10 keeps a move from 2nd to 3rd from counting as a collapse.
    niche_student_life_rank      rank in colleges_niche_student_life.tsv, 1 = best: Niche's 2027 Best Student
                                 Life order with its unranked colleges slotted in by grade
  Program mix (2025 completions, degrees_awarded.tsv)
    program_hhi                  Herfindahl index of completions by two-digit CIP
    cs_share                     share of completions in CIP 11, computer and information sciences
    cs_share_no_absorber         cs_share when engineering plus mathematics and statistics (CIP 14 and 27) are under
                                 5% of completions, else 0: CS majors with no adjacent program to migrate into
    health_share                 share of completions in CIP 51, health professions, a rising-demand offset

Scoring. Each scored feature is turned into a percentile within its sector
(public or private, from colleges_rankings.tsv), oriented so 1 is most fragile
(trend and offset features are reversed), then averaged with the weights in
WEIGHTS over the features a college has. fragility_score is 100 minus that
weighted mean on a 0-100 scale, so 0 is the most fragile college and 100 the
least. Missing features drop out and the others are reweighted, so a
college with no US News rank is not penalised for it; `features_scored` says
how many of the 13 went in, and fewer than MIN_FEATURES leaves the score blank.
fragility_grade is the letter for the score band.
policy_exposure_score is built the same way from the five features in POLICY
(the revenue concentrations other than interest, and cs_share_no_absorber), and
is blank with fewer than MIN_POLICY_FEATURES of them: 0 is the most exposed.

Not covered, for lack of data: sending-country concentration, bond ratings,
leadership turnover, programme cuts, accreditor actions, tenured-faculty share.

Sources: EFFY2019 and EFFY2025, SFA1819 and SFA2324, IC2018_AY and IC2023_AY,
EF2019D and EF2024D, DRVF2021-DRVF2023, F1920_F2 / F1920_F1A, F1819_F2 / F1819_F1A (all downloaded
into data_sources/ipeds/), DRVF2024 and F2324_F2 / F2324_F1A (shared with build_financial.py), data/other/trends/adm_combined.parquet,
data/degrees/degrees_awarded.tsv, WICHE's projections workbook (also in
data_sources/ipeds/), colleges_geographic.tsv and colleges_demographics.tsv for state and
student origin shares, colleges_usnews.tsv and
colleges_niche_student_life.tsv (built by scripts/build_niche.py).
Rows follow colleges_applications.tsv.

Usage:  python3 scripts/build_fragility.py
"""
import csv
import math
import sys

import duckdb

sys.path.insert(0, "scripts")
from build_financial import download, ipeds, ipeds_rows, num, div  # noqa: E402

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_fragility.tsv"

PRE_YEARS, POST_YEARS = (2018, 2019), (2023, 2024)          # fall admissions windows
USNEWS_PRE, USNEWS_POST = ("2019", "2020", "2021"), ("2024", "2025", "2026")
CS_CIP, ABSORBER_CIPS, HEALTH_CIP = "11", ("14", "27"), "51"
ABSORBER_MIN_SHARE = 0.05
USNEWS_OFFSET = 10
DEFICIT_YEARS = range(2020, 2025)
WICHE_URL = ("https://www.wiche.edu/wp-content/uploads/2024/12/"
             "Knocking-at-the-College-Door-11th-Edition-Projections-Dataset-12-11-2024.xlsx")
WICHE_FILE = "wiche_knocking_2024.xlsx"
HS_CLASS_NOW, HS_CLASS_AHEAD = "Class of 2026", "Class of 2031"
ADJACENT = {
    "AL": "FL GA MS TN", "AK": "", "AZ": "CA CO NM NV UT", "AR": "LA MO MS OK TN TX",
    "CA": "AZ NV OR", "CO": "AZ KS NE NM OK UT WY", "CT": "MA NY RI", "DE": "MD NJ PA",
    "DC": "MD VA", "FL": "AL GA", "GA": "AL FL NC SC TN", "HI": "", "ID": "MT NV OR UT WA WY",
    "IL": "IA IN KY MO WI", "IN": "IL KY MI OH", "IA": "IL MN MO NE SD WI", "KS": "CO MO NE OK",
    "KY": "IL IN MO OH TN VA WV", "LA": "AR MS TX", "ME": "NH", "MD": "DC DE PA VA WV",
    "MA": "CT NH NY RI VT", "MI": "IN OH WI", "MN": "IA ND SD WI", "MS": "AL AR LA TN",
    "MO": "AR IA IL KS KY NE OK TN", "MT": "ID ND SD WY", "NE": "CO IA KS MO SD WY",
    "NV": "AZ CA ID OR UT", "NH": "MA ME VT", "NJ": "DE NY PA", "NM": "AZ CO OK TX UT",
    "NY": "CT MA NJ PA VT", "NC": "GA SC TN VA", "ND": "MN MT SD", "OH": "IN KY MI PA WV",
    "OK": "AR CO KS MO NM TX", "OR": "CA ID NV WA", "PA": "DE MD NJ NY OH WV", "RI": "CT MA",
    "SC": "GA NC", "SD": "IA MN MT ND NE WY", "TN": "AL AR GA KY MO MS NC VA", "TX": "AR LA NM OK",
    "UT": "AZ CO ID NV NM WY", "VT": "MA NH NY", "VA": "DC KY MD NC TN WV", "WA": "ID OR",
    "WV": "KY MD OH PA VA", "WI": "IA IL MI MN", "WY": "CO ID MT NE SD UT",
}
MIN_STICKER = 1000

# feature -> (weight, higher raw value is safer)
POLICY = {
    "intl_tuition_share_est": (7.5, False),
    "intl_share_grad": (7.5, False),
    "government_grants_share": (5, False),
    "gifts_share": (5, False),
    "cs_share_no_absorber": (7.5, False),
}
WEIGHTS = {
    "interest_expense_share": (5, False),
    "deficit_years": (7.5, False),
    "applicants_change": (5, True),
    "yield_change": (5, True),
    "freshmen_change": (5, True),
    "undergrad_enrollment_change": (5, True),
    "discount_change": (7.5, False),
    "retention_change": (5, True),
    "hs_grads_change": (5, True),
    "usnews_rank_change": (7.5, False),
    "niche_student_life_rank": (5, False),
    "program_hhi": (2.5, False),
    "health_share": (2.5, True),
}
UNSCORED = ["intl_share_undergrad", "cs_share", "net_assets_change", "hs_grads_change_state"]
MIN_FEATURES = 7   # fewer scored features than this leaves the score blank
MIN_POLICY_FEATURES = 3
GRADES = [(65, "A"), (50, "B"), (35, "C"), (20, "D"), (0, "F")]   # lowest score for each letter



def read_tsv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def by_level(effy):
    """{(unitid, EFFYLEV): row} from a 12-month enrolment file."""
    return {(int(r["UNITID"]), r["EFFYLEV"]): r for r in effy}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def log_ratio(post, pre):
    return None if post is None or pre is None or post <= 0 or pre <= 0 else math.log(post / pre)


# The Department of Education's core revenue and core expense definitions, for the
# one fiscal year (2020) that has no derived DRVF file. Checked against DRVF2024:
# they reproduce F2CORREV/F2COREXP for 1726 of 1750 FASB filers and
# F1CORREV/F1COREXP for 1898 of 1910 GASB filers (the rest are imputed rows).
CORE = {
    "F2": (["F2D01", "F2D02", "F2D03", "F2D04", "F2D05", "F2D06", "F2D07", "F2D08", "F2D09", "F2D10", "F2D11", "F2D15"],
           ["F2E011", "F2E021", "F2E031", "F2E041", "F2E051", "F2E061", "F2E081", "F2E121"]),
    "F1": (["F1B01", "F1B02", "F1B03", "F1B04", "F1B26", "F1B08", "F1B10", "F1B11", "F1B12", "F1B13", "F1B14",
            "F1B15", "F1B16", "F1B17", "F1B18", "F1B20", "F1B21", "F1B22", "F1B23"],
           ["F1C011", "F1C021", "F1C031", "F1C051", "F1C061", "F1C071", "F1C101", "F1C141"]),
}


def core_finances(year):
    """{unitid: (core revenues, core expenses)} for a fiscal year, from DRVF when it exists."""
    out = {}
    try:
        for uid, r in ipeds(f"DRVF{year}").items():
            for p in ("F2", "F1"):
                rev, exp = num(r, f"{p}CORREV"), num(r, f"{p}COREXP")
                if rev is not None and exp is not None:
                    out[uid] = (rev, exp)
        return out
    except SystemExit:
        pass
    for p, form in (("F2", "F2"), ("F1", "F1A")):
        for uid, r in ipeds(f"F{year - 1 - 2000}{year - 2000}_{form}").items():
            if any(num(r, c) is not None for c in CORE[p][0]):
                out[uid] = (sum(num(r, c) or 0 for c in CORE[p][0]), sum(num(r, c) or 0 for c in CORE[p][1]))
    return out


def hs_graduates():
    """{state: (graduates now, graduates five classes ahead)} from WICHE, "_U" for the nation."""
    path = download(WICHE_FILE, WICHE_URL)
    rows = duckdb.sql(f"""
        select Stabbr, ClassOf, max(Students) from read_xlsx('{path}', sheet='Data', all_varchar=false)
        where Grade = 'High school graduates' and SchoolSector = 'Grand Total (public+private)'
          and RaceEthnicity = 'Total/any' and ClassOf in ('{HS_CLASS_NOW}', '{HS_CLASS_AHEAD}')
        group by 1, 2""").fetchall()
    by = {}
    for st, cls, n in rows:
        by.setdefault(st, {})[cls] = n
    return {st: (v[HS_CLASS_NOW], v[HS_CLASS_AHEAD]) for st, v in by.items() if len(v) == 2}


def hs_grads_exposure(hs_grads, st, origin):
    """(home-state change, student-weighted change) in projected high school graduates."""
    if st not in hs_grads:
        return None, None
    state_change = log_ratio(hs_grads[st][1], hs_grads[st][0])
    if origin is None or None in origin:
        return state_change, None
    in_state, in_region = origin
    adjacent = [hs_grads[a] for a in ADJACENT[st].split() if a in hs_grads]
    region_change = (log_ratio(sum(b for _, b in adjacent), sum(a for a, _ in adjacent)) if adjacent
                     else log_ratio(*reversed(hs_grads["_U"])))
    us_change = log_ratio(*reversed(hs_grads["_U"]))
    rest = max(1.0 - in_state - in_region, 0.0)
    return state_change, in_state * state_change + in_region * region_change + rest * us_change


def percentile(values):
    """Average-rank percentiles in [0, 1] for a list with None entries (None stays None)."""
    idx = [i for i, v in enumerate(values) if v is not None]
    out = [None] * len(values)
    if len(idx) < 2:
        return out
    order = sorted(idx, key=lambda i: values[i])
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        rank = (i + j) / 2
        for k in order[i:j + 1]:
            out[k] = rank / (len(order) - 1)
        i = j + 1
    return out


def main():
    base = [(int(r["unitid"]), r["university_name"]) for r in read_tsv(f"{COLLEGES_DIR}/colleges_applications.tsv")]
    sector = {int(r["unitid"]): r["college_type"] for r in read_tsv(f"{COLLEGES_DIR}/colleges_rankings.tsv")}
    tuition_now = {int(r["unitid"]): num(r, "tuition_out_of_state") for r in read_tsv(f"{COLLEGES_DIR}/colleges_tuitions.tsv")}
    state = {int(r["unitid"]): r["state"] for r in read_tsv(f"{COLLEGES_DIR}/colleges_geographic.tsv")}
    origin = {int(r["unitid"]): (num(r, "pct_in_state"), num(r, "pct_in_region"))
              for r in read_tsv(f"{COLLEGES_DIR}/colleges_demographics.tsv")}
    hs_grads = hs_graduates()
    usnews = {int(r["unitid"]): r for r in read_tsv(f"{COLLEGES_DIR}/colleges_usnews.tsv")}

    effy_pre, effy_post = by_level(ipeds_rows("EFFY2019")), by_level(ipeds_rows("EFFY2025"))
    sfa_pre, sfa_post = ipeds("SFA1819"), ipeds("SFA2324")
    ic_pre, ic_post = ipeds("IC2018_AY"), ipeds("IC2023_AY")
    ret_pre, ret_post = ipeds("EF2019D"), ipeds("EF2024D")
    drv, f2, f1 = ipeds("DRVF2024"), ipeds("F2324_F2"), ipeds("F2324_F1A")
    core_years = [core_finances(y) for y in DEFICIT_YEARS]
    f2_2019, f1_2019 = ipeds("F1819_F2"), ipeds("F1819_F1A")

    adm_cols = [f"{v}_{y}" for v in ("APPLCN", "ADMSSN", "ENRLT") for y in PRE_YEARS + POST_YEARS]
    adm = {r[0]: dict(zip(adm_cols, r[1:])) for r in duckdb.sql(
        f"select UNITID, {', '.join(adm_cols)} from 'data/other/trends/adm_combined.parquet'").fetchall()}

    completions = {}
    for r in read_tsv("data/degrees/degrees_awarded.tsv"):
        n = int(r["ipeds_2025_degrees_awarded"] or 0)
        if n:
            c = completions.setdefault(int(r["unitid"]), {})
            c[r["cip_code"][:2]] = c.get(r["cip_code"][:2], 0) + n

    niche = {int(r["unitid"]): int(r["niche_student_life_rank"])
             for r in read_tsv(f"{COLLEGES_DIR}/colleges_niche_student_life.tsv")}

    rows = []
    for uid, name in base:
        m = {}
        ug_pre, ug_post = effy_pre.get((uid, "2")), effy_post.get((uid, "2"))
        gr_post = effy_post.get((uid, "4"))
        m["intl_share_undergrad"] = div(num(ug_post, "EFYNRALT"), num(ug_post, "EFYTOTLT"))
        m["intl_share_grad"] = div(num(gr_post, "EFYNRALT"), num(gr_post, "EFYTOTLT"))
        p = "F2" if uid in f2 else "F1" if uid in f1 else None
        core_rev = num(drv.get(uid), f"{p}CORREV") if p else None
        intl = (num(ug_post, "EFYNRALT") or 0) + (num(gr_post, "EFYNRALT") or 0)
        share = div(intl * tuition_now[uid], core_rev) if tuition_now.get(uid) and ug_post else None
        m["intl_tuition_share_est"] = None if share is None else min(share, 1.0)
        g = num(drv.get(uid), f"{p}GVGCPC") if p else None
        m["government_grants_share"] = None if g is None else g / 100
        if p == "F2":
            m["interest_expense_share"] = div(num(f2[uid], "F2E136"), num(f2[uid], "F2B02"))
            gifts = div((num(f2[uid], "F2D08A") or 0) + (num(f2[uid], "F2D09") or 0), core_rev)
            m["net_assets_change"] = log_ratio(num(f2[uid], "F2A06"), num(f2_2019.get(uid), "F2A06"))
        elif p == "F1":
            m["interest_expense_share"] = div(num(f1[uid], "F1C19IN"), num(f1[uid], "F1C191"))
            gifts = div(num(f1[uid], "F1B16"), core_rev)
            m["net_assets_change"] = log_ratio(num(f1[uid], "F1A18"), num(f1_2019.get(uid), "F1A18"))
        else:
            m["interest_expense_share"] = m["net_assets_change"] = gifts = None
        m["gifts_share"] = None if gifts is None else max(gifts, 0.0)   # a few filers report net negative gifts
        core = [c[uid] for c in core_years if uid in c]
        m["deficit_years"] = sum(exp > rev for rev, exp in core) if len(core) == len(core_years) else None

        a = adm.get(uid, {})
        app_pre, app_post = (mean([a.get(f"APPLCN_{y}") for y in ys]) for ys in (PRE_YEARS, POST_YEARS))
        m["applicants_change"] = log_ratio(app_post, app_pre)
        yld = lambda ys: mean([div(a.get(f"ENRLT_{y}"), a.get(f"ADMSSN_{y}")) for y in ys])
        y_pre, y_post = yld(PRE_YEARS), yld(POST_YEARS)
        m["yield_change"] = None if y_pre is None or y_post is None else y_post - y_pre
        m["freshmen_change"] = log_ratio(*(mean([a.get(f"ENRLT_{y}") for y in ys]) for ys in (POST_YEARS, PRE_YEARS)))
        m["undergrad_enrollment_change"] = log_ratio(num(ug_post, "EFYTOTLT"), num(ug_pre, "EFYTOTLT"))

        def discount(sfa, ic):
            s, t = sfa.get(uid), num(ic.get(uid), "TUITION2")
            share, avg = num(s, "IGRNT_P"), num(s, "IGRNT_A")
            return None if None in (share, avg) or not t or t < MIN_STICKER else share / 100 * avg / t
        d_pre, d_post = discount(sfa_pre, ic_pre), discount(sfa_post, ic_post)
        m["discount_change"] = None if d_pre is None or d_post is None else d_post - d_pre
        r_pre, r_post = num(ret_pre.get(uid), "RET_PCF"), num(ret_post.get(uid), "RET_PCF")
        m["retention_change"] = None if r_pre is None or r_post is None else r_post - r_pre
        m["hs_grads_change_state"], m["hs_grads_change"] = hs_grads_exposure(hs_grads, state[uid], origin.get(uid))

        u = usnews.get(uid, {})
        rank = lambda ys: mean([float(u[y]) for y in ys if u.get(y, "NR") not in ("NR", "")])
        post, pre = rank(USNEWS_POST), rank(USNEWS_PRE)
        m["usnews_rank_change"] = None if post is None or pre is None else math.log((post + USNEWS_OFFSET) / (pre + USNEWS_OFFSET))
        m["niche_student_life_rank"] = niche.get(uid)

        c = completions.get(uid, {})
        total = sum(c.values())
        if total:
            shares = {k: v / total for k, v in c.items()}
            m["program_hhi"] = sum(s * s for s in shares.values())
            m["cs_share"] = shares.get(CS_CIP, 0.0)
            absorber = sum(shares.get(k, 0.0) for k in ABSORBER_CIPS)
            m["cs_share_no_absorber"] = m["cs_share"] if absorber < ABSORBER_MIN_SHARE else 0.0
            m["health_share"] = shares.get(HEALTH_CIP, 0.0)
        else:
            m["program_hhi"] = m["cs_share"] = m["cs_share_no_absorber"] = m["health_share"] = None
        rows.append((uid, name, m))

    # Percentiles within sector, oriented so 1 is most fragile.
    pct = {}
    for feat, (_, safer) in {**POLICY, **WEIGHTS}.items():
        for sec in {sector[u] for u, _, _ in rows}:
            members = [i for i, (u, _, _) in enumerate(rows) if sector[u] == sec]
            ps = percentile([rows[i][2][feat] for i in members])
            for i, p_ in zip(members, ps):
                pct[(i, feat)] = None if p_ is None else (1 - p_ if safer else p_)

    header = ["unitid", "university_name", "sector", *POLICY, *WEIGHTS, *UNSCORED,
              "features_scored", "fragility_score", "fragility_grade", "policy_exposure_score"]
    out = []
    for i, (uid, name, m) in enumerate(rows):
        def index(weights, least):
            scored = [(pct[(i, f)], w) for f, (w, _) in weights.items() if pct[(i, f)] is not None]
            if len(scored) < least:
                return len(scored), None
            return len(scored), 100 * (1 - sum(p_ * w for p_, w in scored) / sum(w for _, w in scored))
        n_scored, score = index(WEIGHTS, MIN_FEATURES)
        _, policy = index(POLICY, MIN_POLICY_FEATURES)
        grade = next(letter for floor, letter in GRADES if score >= floor) if score is not None else None
        out.append([uid, name, sector[uid],
                    *(fmt(m[f]) for f in [*POLICY, *WEIGHTS, *UNSCORED]),
                    n_scored, "" if score is None else f"{score:.1f}", grade or "",
                    "" if policy is None else f"{policy:.1f}"])

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(header)
        w.writerows(out)
    print(f"Wrote {OUT}: {len(out)} colleges, {sum(1 for r in out if r[-3])} scored")


def fmt(v):
    if v is None:
        return ""
    return str(v) if isinstance(v, int) else f"{v:.4f}"


if __name__ == "__main__":
    main()
