#!/usr/bin/env python3
"""Build a closure-risk score for the site's colleges, as
data/colleges/colleges_closure_risk.tsv.

colleges_financial.tsv grades wealth and colleges_fragility.tsv ranks demand
trends; neither was fitted to what happened to colleges. This score is: it is
the estimated chance that a college closes or is absorbed within six years,
from a scorecard trained on two past snapshots of every four-year college
(fiscal 2014 checked against the 2020 IPEDS directory, fiscal 2019 against
2025). "Closed or absorbed" is a college missing from the later directory,
inactive in it, or carrying a close date.

Method. Each measure is cut into the bands in BANDS, so a college is "under
500 undergraduates" or "reserve below zero" and small differences inside a band
do not move the score. A band's evidence is its smoothed log odds of closure
against the cohort's (weight of evidence). A ridge logistic regression on those
evidence values sets how much of each measure's evidence counts once the others
are known. Neighbouring bands are pooled until the closure rate only rises or
only falls along them. A measure is dropped when its own AUC is under MIN_AUC
(unless one band holds at least FLAG_MIN closures at FLAG_LIFT times the base
rate, which keeps rare flags such as cash monitoring), or when its weight comes
out negative. A missing measure contributes nothing. Private and public
colleges are fitted separately; the public outcome is nearly always a merger
into a sister campus, so its tier is a consolidation risk.

The run prints each measure's AUC, the closure rate in each band, the fitted
weights, and two checks of the whole score: fitted on the 2014 snapshot and
scored on 2019, and five-fold cross-validated on both.

Measures (all from the snapshot's fiscal year unless noted):
  undergrads              12-month undergraduate headcount (EFFY)
  primary_reserve         expendable net assets / total expenses
  core_margin             (core revenues - core expenses) / core revenues
  tuition_share           net tuition and fees / core revenues
  endowment_per_student   year-end endowment / 12-month headcount
  net_tuition_change      ln(net tuition revenue / the same five years before)
  undergrad_change        ln(undergraduate headcount / the same five years before);
                          degree-seeking undergraduates when both EFFY files
                          split them out (2020 on), since dual-enrolled high
                          schoolers come and go from the total
  retention               full-time first-year retention rate (EF part D)
  freshman_discount       institutional grants to first-time full-time freshmen / sticker tuition
  admit_rate, yield       fall admissions (ADM)
  pricing_power           "none" when the admit rate is over 85% and yield under 15%
  composite_score         Federal Student Aid's financial responsibility composite, -1 to 3;
                          under 1.5 fails, under 1.0 fails outright (private colleges only)
  cash_monitoring         on the Heightened Cash Monitoring list, and why
  days_cash               (cash + savings and temporary investments) / daily cash expenses,
                          from the IRS Form 990 extract (churches and publics do not file)
  accreditor_action       the worst institutional-accreditor action in the three years before:
                          monitoring, warning, or probation / show cause (DAPIP)
  hs_grads_change         ln(high school graduates seven classes ahead / two ahead), WICHE,
                          weighted by where first-time students come from (EF part C)
  state_funding_share     state appropriations / core revenues (public colleges)
  in_system               reports as part of a multi-campus system (public colleges, HD)

Every measure is written, with its band when it is scored. Dropped measures stay
as columns: on the two snapshots days of cash and the high-school-graduate
outlook did not separate colleges that closed from those that did not.

Written unscored, for lack of a history to test them on:
  endowment_draw          endowment spending distribution / beginning endowment (F2H03C, fiscal 2021 on)
  distress_events         events from colleges_distress_events.tsv (unitid, date, event, source_url):
                          announced exigency, layoffs, programme cuts, downgrades. One raises the
                          tier a step; it does not change the probability.

Tiers, by probability: see TIERS.

Needs pandas, scikit-learn and xlrd. Sources are downloaded into
data_sources/ipeds/ on first run: the IPEDS files named in snapshot(), Federal
Student Aid's composite score and cash monitoring workbooks (FSA_FILES), the
IRS exempt-organisation Form 990 extracts (IRS_FILES), the accreditation
actions from the Department of Education's DAPIP database, and WICHE's
projections workbook. Delete dapip_accreditation.zip to refresh the actions.
Rows follow colleges_applications.tsv.

Usage:  python3 scripts/build_closure_risk.py
"""
import csv
import io
import math
import os
import sys
import urllib.request
import zipfile

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

sys.path.insert(0, "scripts")
from build_financial import IPEDS_DIR, div, download  # noqa: E402

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_closure_risk.tsv"
EVENTS = f"{COLLEGES_DIR}/colleges_distress_events.tsv"

TRAIN = [(2014, 2020), (2019, 2025)]      # (snapshot fiscal year, directory year the outcome is read from)
NOW = 2024                                # the fiscal year the site's colleges are scored on
MIN_AUC = 0.58
FLAG_MIN, FLAG_LIFT = 5, 2.0              # a rare band still earns its measure a place: closures in it, times the base rate
SMOOTH = 0.5                              # pseudo-count in each band's odds
MIN_UNDERGRADS = 100

FSA = "https://studentaid.gov/sites/default/files/"
FSA_FILES = {   # snapshot -> (composite scores, cash monitoring list)
    2014: ("20132014CompositeScores.xls", "SchoolsonHCM1orHCM2060115.xls"),
    2019: ("ay-18-19-composite-scores.xls", "Schools-on-HCM-June-2019.xls"),
    2024: ("ay-22-23-composite-scores.xls", "Schools-On-HCM-March-2025.xlsx"),   # the newest I could find posted
}
IRS = "https://www.irs.gov/pub/irs-soi/"
IRS_FILES = {2014: "14eofinextract990.zip", 2019: "19eoextract990.zip", 2024: "24eoextract990.zip"}
DAPIP_URL = "https://ope.ed.gov/dapip/api/downloadFiles/accreditationDataFiles"
WICHE_URL = ("https://www.wiche.edu/wp-content/uploads/2024/12/"
             "Knocking-at-the-College-Door-11th-Edition-Projections-Dataset-12-11-2024.xlsx")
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

# The Department of Education's core revenue and core expense lines (see build_fragility.py).
CORE = {
    "F2": (["F2D01", "F2D02", "F2D03", "F2D04", "F2D05", "F2D06", "F2D07", "F2D08", "F2D09", "F2D10", "F2D11", "F2D15"],
           ["F2E011", "F2E021", "F2E031", "F2E041", "F2E051", "F2E061", "F2E081", "F2E121"]),
    "F1": (["F1B01", "F1B02", "F1B03", "F1B04", "F1B26", "F1B08", "F1B10", "F1B11", "F1B12", "F1B13", "F1B14",
            "F1B15", "F1B16", "F1B17", "F1B18", "F1B20", "F1B21", "F1B22", "F1B23"],
           ["F1C011", "F1C021", "F1C031", "F1C051", "F1C061", "F1C071", "F1C101", "F1C141"]),
}

# measure -> (upper bounds of its bands, the label of each band). A value falls in
# the first band whose bound it is under; the last band has no bound. Text
# measures list their categories instead of bounds.
BANDS = {
    "undergrads": ([500, 1000, 2000, 5000], ["under 500", "500-999", "1,000-1,999", "2,000-4,999", "5,000+"]),
    "primary_reserve": ([0, 0.15, 0.4, 1], ["negative", "under 0.15", "0.15-0.4", "0.4-1", "1+"]),
    "core_margin": ([-0.1, 0, 0.05], ["deficit over 10%", "deficit", "0-5%", "5%+"]),
    "tuition_share": ([0.6, 0.85], ["under 60%", "60-85%", "over 85%"]),
    "endowment_per_student": ([5000, 20000, 75000], ["under $5k", "$5k-20k", "$20k-75k", "$75k+"]),
    "net_tuition_change": ([-0.15, 0, 0.15], ["down 14%+", "down", "up to 16%", "up 16%+"]),
    "undergrad_change": ([-0.25, -0.1, 0.05], ["down 22%+", "down 10-22%", "flat", "up 5%+"]),
    "retention": ([60, 70, 80], ["under 60%", "60-69%", "70-79%", "80%+"]),
    "freshman_discount": ([0.3, 0.5], ["under 30%", "30-50%", "over 50%"]),
    "admit_rate": ([0.5, 0.85], ["under 50%", "50-85%", "over 85%"]),
    "yield": ([0.15, 0.3], ["under 15%", "15-30%", "over 30%"]),
    "pricing_power": (None, ["none", "some"]),
    "composite_score": ([1.0, 1.5, 2.5], ["fails (under 1.0)", "zone (1.0-1.4)", "passes", "2.5+"]),
    "cash_monitoring": (None, ["HCM2", "HCM1, financial", "HCM1, other", "no"]),
    "days_cash": ([30, 90, 180], ["under 30", "30-89", "90-179", "180+"]),
    "accreditor_action": (None, ["probation or show cause", "warning", "monitoring", "none"]),
    "hs_grads_change": ([-0.05, 0], ["down 5%+", "down", "up"]),
    "state_funding_share": ([0.15, 0.3], ["under 15%", "15-30%", "over 30%"]),
    "in_system": (None, ["yes", "no"]),
}
PRIVATE_ONLY = {"composite_score", "days_cash"}
PUBLIC_ONLY = {"state_funding_share", "in_system"}
UNSCORED = ["endowment_draw"]

# (lowest probability, tier); the last tier catches the rest.
TIERS = [(0.25, "severe"), (0.10, "high"), (0.05, "elevated"), (0.02, "guarded"), (0.0, "low")]


def table(name):
    """Every row of an IPEDS file, header names stripped (older files pad them) and upper-cased."""
    with zipfile.ZipFile(download(name)) as z:
        names = z.namelist()
        member = next((n for n in names if n.lower().endswith("_rv.csv")), names[0])
        text = z.read(member).decode("utf-8-sig", errors="replace")
    rows = csv.reader(io.StringIO(text))
    header = [h.strip().upper() for h in next(rows)]
    return [dict(zip(header, r)) for r in rows]


def by_unitid(name):
    return {int(r["UNITID"]): r for r in table(name)}


def num(row, col):
    v = (row or {}).get(col, "").strip()
    try:
        return float(v) if v not in ("", ".") else None
    except ValueError:
        return None


def log_ratio(post, pre):
    return None if post is None or pre is None or post <= 0 or pre <= 0 else math.log(post / pre)


def opeid6(v):
    """The six-digit institution part of an OPE ID, however it was typed."""
    s = "".join(ch for ch in str(v).split(".")[0] if ch.isdigit())
    return s.zfill(8)[:6] if s else None


def sheet(path, key):
    """The first sheet of a workbook as rows of dicts, headed by the row that has a `key` cell."""
    raw = pd.read_excel(path, sheet_name=0, header=None, dtype=str)
    head = next(i for i, r in raw.iterrows() if any(str(c).strip().upper().replace(" ", "") == key for c in r))
    cols = [key if str(c).strip().upper().replace(" ", "") == key else str(c).strip().upper() for c in raw.iloc[head]]
    return [dict(zip(cols, r)) for r in raw.iloc[head + 1:].itertuples(index=False)]


def composite_scores(year):
    out = {}
    for r in sheet(download(f"fsa_composite_{year}.xls", FSA + FSA_FILES[year][0]), "OPEID"):
        col = next(c for c in r if "COMPOSITE" in c and "SCORE" in c)
        try:
            out[opeid6(r["OPEID"])] = float(r[col])
        except (TypeError, ValueError):
            pass
    return out


def cash_monitoring(year):
    name = FSA_FILES[year][1]
    out = {}
    for r in sheet(download(f"fsa_hcm_{year}.{name.rsplit('.', 1)[1]}", FSA + name), "OPEID"):
        method = str(r.get("STOP PAY/MONITOR METHOD", ""))
        reason = str(next((v for c, v in r.items() if "REASON" in c), ""))
        if "Monitoring 2" in method:
            out[opeid6(r["OPEID"])] = "HCM2"
        elif "Monitoring 1" in method:
            out[opeid6(r["OPEID"])] = "HCM1, financial" if "Financial" in reason else "HCM1, other"
    return out


def days_cash(year):
    """{EIN: days of cash on hand} from the IRS Form 990 extract processed in `year`."""
    path = download(f"irs_990_extract_{year}.zip", IRS + IRS_FILES[year])
    with zipfile.ZipFile(path) as z:
        f = z.open(z.namelist()[0])
        head = f.readline().decode("utf-8-sig")
        f.seek(0)
        df = pd.read_csv(f, sep=" " if head.count(" ") > head.count(",") else ",", low_memory=False, encoding="utf-8-sig")
    df.columns = [c.lower() for c in df.columns]
    df = df.drop_duplicates("ein", keep="last")
    daily = (df.totfuncexpns - df.deprcatndepletn) / 365
    days = ((df.nonintcashend + df.svngstempinvend) / daily).where(daily > 0)
    return {int(e): d for e, d in zip(df.ein, days) if pd.notna(d)}


def accreditor_actions():
    """{unitid: [(date, level)]} of adverse institutional-accreditor actions, level as in BANDS."""
    path = f"{IPEDS_DIR}/dapip_accreditation.zip"
    if not os.path.exists(path):
        req = urllib.request.Request(DAPIP_URL, data=b'{"CSVChecked":true,"ExcelChecked":false}',
                                     headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"})
        with open(path, "wb") as f:
            f.write(urllib.request.urlopen(req, timeout=300).read())
    with zipfile.ZipFile(path) as z:
        campus = pd.read_csv(z.open("InstitutionCampus.csv"), dtype=str)
        actions = pd.read_csv(z.open("AccreditationActions.csv"), dtype=str)
    unitid = {}
    for dapip, ids in zip(campus.DapipId, campus.IpedsUnitIds):
        if isinstance(ids, str):
            unitid[dapip] = [int(float(u)) for u in ids.replace(";", ",").split(",") if u.strip()]
    actions = actions[actions.ProgramName == "Institutional Accreditation"].dropna(subset=["ActionDescription", "ActionDate"])
    out = {}
    for dapip, what, when in zip(actions.DapipId, actions.ActionDescription, actions.ActionDate):
        if "Removed" in what or "Removal" in what:
            continue
        if "Show Cause" in what or what.endswith("Probation") or "Adverse Action" in what:
            level = "probation or show cause"
        elif "Warning" in what:
            level = "warning"
        elif "Monitoring" in what:
            level = "monitoring"
        else:
            continue
        date = pd.to_datetime(when.split()[0], format="%m/%d/%Y", errors="coerce")
        if pd.notna(date):
            for u in unitid.get(dapip, []):
                out.setdefault(u, []).append((date, level))
    return out


def hs_graduates():
    """{state: {class year: graduates}} from WICHE, "_U" for the nation."""
    df = pd.read_excel(download("wiche_knocking_2024.xlsx", WICHE_URL), sheet_name="Data")
    df = df[(df.Grade == "High school graduates") & (df.SchoolSector == "Grand Total (public+private)")
            & (df.RaceEthnicity == "Total/any")]
    out = {}
    for st, cls, n in zip(df.Stabbr, df.ClassOf, df.Students):
        out.setdefault(st, {})[int(cls.split()[-1])] = max(n, out.get(st, {}).get(int(cls.split()[-1]), 0))
    return out


def origins(year, fips):
    """{unitid: (in-state share, adjacent-state share)} of first-time students, from EF part C."""
    by = {}
    for r in table(f"EF{year}C"):
        n = num(r, "EFRES01")
        if n:
            by.setdefault(int(r["UNITID"]), {})[r["EFCSTATE"].strip()] = n
    out = {}
    for uid, rows in by.items():
        st = fips.get(uid)
        total = rows.get("99") or sum(v for k, v in rows.items() if k in STATE_OF)
        if st and total:
            near = sum(v for k, v in rows.items() if STATE_OF.get(k) in ADJACENT.get(st, "").split())
            out[uid] = (rows.get(FIPS_OF.get(st), 0) / total, near / total)
    return out


STATE_OF, FIPS_OF = {}, {}   # FIPS code <-> state abbreviation, filled from the directory


def snapshot(year, enroll_year=None, actions=None, hs=None, as_of=None):
    """{unitid: (sector, measures)} for every four-year college filing fiscal `year` finances.
    Enrolment comes from `enroll_year` (default `year`), accreditor actions from the three
    years before `as_of` (default 1 July `year`)."""
    yy = lambda y: f"{(y - 1) % 100:02d}{y % 100:02d}"
    enroll_year = enroll_year or year
    hd = by_unitid(f"HD{year}")
    for r in hd.values():
        STATE_OF[str(int(r["FIPS"]))], FIPS_OF[r["STABBR"]] = r["STABBR"], str(int(r["FIPS"]))
    fin = {"F2": by_unitid(f"F{yy(year)}_F2"), "F1": by_unitid(f"F{yy(year)}_F1A")}
    prior = {"F2": by_unitid(f"F{yy(year - 5)}_F2"), "F1": by_unitid(f"F{yy(year - 5)}_F1A")}
    effy = {(int(r["UNITID"]), r["EFFYLEV"].strip()): r for r in table(f"EFFY{enroll_year}")}
    effy_prior = {(int(r["UNITID"]), r["EFFYLEV"].strip()): r for r in table(f"EFFY{enroll_year - 5}")}
    seeking, seeking_prior = ({int(r["UNITID"]): r for r in table(f"EFFY{y}") if r.get("EFFYALEV", "").strip() == "3"}
                              for y in (enroll_year, enroll_year - 5))
    ret, adm = by_unitid(f"EF{year}D"), by_unitid(f"ADM{year}")
    sfa, ic = by_unitid(f"SFA{yy(year)}"), by_unitid(f"IC{year - 1}_AY")
    composite, hcm, cash = composite_scores(year), cash_monitoring(year), days_cash(year)
    origin = origins(year - year % 2, {u: r["STABBR"] for u, r in hd.items()})
    as_of = as_of or pd.Timestamp(year, 7, 1)
    us = hs["_U"]

    out = {}
    for uid, h in hd.items():
        p = {"2": "F2", "1": "F1"}.get(h["CONTROL"])
        if not p or uid not in fin[p] or h["ICLEVEL"] != "1" or h["INSTCAT"] not in ("2", "3"):
            continue
        ug, everyone = num(effy.get((uid, "2")), "EFYTOTLT"), num(effy.get((uid, "1")), "EFYTOTLT")
        if not ug or ug < MIN_UNDERGRADS:
            continue
        r, r0 = fin[p][uid], prior[p].get(uid)
        rev = sum(num(r, c) or 0 for c in CORE[p][0])
        exp = sum(num(r, c) or 0 for c in CORE[p][1])
        if rev <= 0:
            continue
        m = {"undergrads": ug}
        if p == "F2":
            expendable = sum(num(r, c) or 0 for c in ("F2A04", "F2A05B", "F2A03A")) - (num(r, "F2A19") or 0)
            expenses, tuition, tuition0 = num(r, "F2B02"), num(r, "F2D01"), num(r0, "F2D01")
            begin, drawn = num(r, "F2H01"), num(r, "F2H03C")
        else:
            expendable = (num(r, "F1A17") or 0) + (num(r, "F1A15") or 0)
            expenses, tuition, tuition0 = num(r, "F1C191"), num(r, "F1B01"), num(r0, "F1B01")
            begin, drawn = num(r, "F1H01"), num(r, "F1H03C")
            m["state_funding_share"] = (num(r, "F1B11") or 0) / rev
            m["in_system"] = "yes" if h.get("F1SYSTYP") == "1" else "no"
        m["primary_reserve"] = div(expendable, expenses)
        m["core_margin"] = (rev - exp) / rev
        m["tuition_share"] = div(tuition, rev)
        m["endowment_per_student"] = div(num(r, f"{p}H02") or 0, everyone)
        m["endowment_draw"] = None if drawn is None or not begin else abs(drawn) / begin
        m["net_tuition_change"] = log_ratio(tuition, tuition0)
        if uid in seeking and uid in seeking_prior:
            m["undergrad_change"] = log_ratio(num(seeking[uid], "EFYTOTLT"), num(seeking_prior[uid], "EFYTOTLT"))
        else:
            m["undergrad_change"] = log_ratio(ug, num(effy_prior.get((uid, "2")), "EFYTOTLT"))
        m["retention"] = num(ret.get(uid), "RET_PCF")
        s, sticker = sfa.get(uid), num(ic.get(uid), "TUITION2")
        share, avg = num(s, "IGRNT_P"), num(s, "IGRNT_A")
        m["freshman_discount"] = (share / 100 * avg / sticker
                                  if None not in (share, avg) and sticker and sticker >= 1000 else None)
        a = adm.get(uid)
        m["admit_rate"] = div(num(a, "ADMSSN"), num(a, "APPLCN"))
        m["yield"] = div(num(a, "ENRLT"), num(a, "ADMSSN"))
        if m["admit_rate"] is not None and m["yield"] is not None:
            m["pricing_power"] = "none" if m["admit_rate"] > 0.85 and m["yield"] < 0.15 else "some"
        ope = opeid6(h["OPEID"])
        m["composite_score"] = composite.get(ope) if p == "F2" else None
        m["cash_monitoring"] = hcm.get(ope, "no")
        ein = "".join(ch for ch in h.get("EIN", "") if ch.isdigit())
        m["days_cash"] = cash.get(int(ein)) if p == "F2" and ein and int(ein) > 0 else None
        if actions is not None and as_of.year >= 2019:      # DAPIP is thin before 2016
            recent = [lvl for d, lvl in actions.get(uid, []) if as_of - pd.DateOffset(years=3) <= d <= as_of]
            m["accreditor_action"] = next((lvl for lvl in BANDS["accreditor_action"][1] if lvl in recent), "none")
        st = h["STABBR"]
        if st in hs and uid in origin and year + 7 in us:
            change = lambda rows: log_ratio(sum(x[year + 7] for x in rows), sum(x[year + 2] for x in rows))
            near = [hs[x] for x in ADJACENT.get(st, "").split() if x in hs]
            in_state, in_region = origin[uid]
            m["hs_grads_change"] = (in_state * change([hs[st]]) + in_region * change(near or [us])
                                    + max(1 - in_state - in_region, 0) * change([us]))
        out[uid] = ("private" if p == "F2" else "public", m)
    return out


def still_open(year):
    """Unitids open in the IPEDS directory of `year`."""
    return {u for u, r in by_unitid(f"HD{year}").items()
            if r["CYACTIVE"] == "1" and r["CLOSEDAT"].strip() in ("", "-2")}


def band(feat, v):
    """The index of the band `v` falls in, None when missing."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    bounds, labels = BANDS[feat]
    if bounds is None:
        return labels.index(v)
    return next((i for i, b in enumerate(bounds) if v < b), len(bounds))


def monotone(counts):
    """Pool neighbouring bands until the closure rate only rises or only falls along them
    (pool-adjacent-violators, in whichever direction pools less); returns (closed, colleges)
    for each original band, pooled bands sharing their totals."""
    def pooled(seq):
        blocks = []                                   # [closed, colleges, bands covered]
        for bad, n in seq:
            blocks.append([bad, n, 1])
            while len(blocks) > 1 and blocks[-2][0] * blocks[-1][1] > blocks[-1][0] * blocks[-2][1]:
                bad2, n2, k2 = blocks.pop()
                blocks[-1] = [blocks[-1][0] + bad2, blocks[-1][1] + n2, blocks[-1][2] + k2]
        return [(bad, n) for bad, n, k in blocks for _ in range(k)], len(blocks)
    rising, a = pooled(counts)
    falling, b = pooled(counts[::-1])
    return rising if a >= b else falling[::-1]


class Scorecard:
    """Weight-of-evidence bands and a ridge logistic regression over them."""

    def __init__(self, feats):
        self.feats = list(feats)

    def evidence(self, rows, y):
        base = math.log((sum(y) + SMOOTH) / (len(y) - sum(y) + SMOOTH))
        self.woe = {}
        for f in self.feats:
            counts = [[0, 0] for _ in BANDS[f][1]]
            for m, yy in zip(rows, y):
                if (i := band(f, m.get(f))) is not None:
                    counts[i][0] += yy
                    counts[i][1] += 1
            self.woe[f] = [math.log((bad + SMOOTH) / (n - bad + SMOOTH)) - base if n else 0.0
                           for bad, n in monotone(counts)]

    def matrix(self, rows):
        return np.array([[0.0 if (b := band(f, m.get(f))) is None else self.woe[f][b] for f in self.feats]
                         for m in rows])

    def fit(self, rows, y):
        while True:
            self.evidence(rows, y)
            self.model = LogisticRegression(C=1.0, max_iter=1000).fit(self.matrix(rows), y)
            worst = int(np.argmin(self.model.coef_[0]))
            if self.model.coef_[0][worst] >= 0:
                return self
            del self.feats[worst]

    def predict(self, rows):
        return self.model.predict_proba(self.matrix(rows))[:, 1]


def auc_of(rows, y, feat):
    """AUC of a measure's bands alone, each scored by its closure rate (None when it never varies)."""
    idx = [band(feat, m.get(feat)) for m in rows]
    have = [(i, yy) for i, yy in zip(idx, y) if i is not None]
    if len({yy for _, yy in have}) < 2:
        return None
    rate = {i: np.mean([yy for j, yy in have if j == i]) for i in {i for i, _ in have}}
    return roc_auc_score([yy for _, yy in have], [rate[i] for i, _ in have])


def train(sector, cohorts):
    """Fit and report the scorecard for one sector; returns it."""
    rows = [m for _, c in cohorts for s, m, _ in c if s == sector]
    y = [g for _, c in cohorts for s, _, g in c if s == sector]
    skip = PUBLIC_ONLY if sector == "private" else PRIVATE_ONLY
    print(f"\n{sector}: {len(rows)} college-snapshots, {sum(y)} closed or absorbed ({np.mean(y):.1%})")
    feats = []
    for f in BANDS:
        if f in skip:
            continue
        auc = auc_of(rows, y, f)
        if auc is None:
            continue
        cells, flag = [], False
        for i, label in enumerate(BANDS[f][1]):
            hit = [yy for m, yy in zip(rows, y) if band(f, m.get(f)) == i]
            cells.append(f"{label} {np.mean(hit):.1%} of {len(hit)}" if hit else f"{label} -")
            flag = flag or (sum(hit) >= FLAG_MIN and np.mean(hit) >= FLAG_LIFT * np.mean(y))
        keep = auc >= MIN_AUC or flag
        feats += [f] if keep else []
        print(f"  {f:22} AUC {auc:.3f} {'    ' if keep else 'drop'}  " + " | ".join(cells))

    (y0, c0), (y1, c1) = cohorts
    a = [(m, g) for s, m, g in c0 if s == sector]
    b = [(m, g) for s, m, g in c1 if s == sector]
    if sum(g for _, g in a) >= 10 and sum(g for _, g in b) >= 10:
        early = Scorecard(feats).fit([m for m, _ in a], [g for _, g in a])
        print(f"  fitted on {y0}, scored on {y1}: AUC "
              f"{roc_auc_score([g for _, g in b], early.predict([m for m, _ in b])):.3f}")
    ya, folds = np.array(y), np.zeros(len(y))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=0).split(rows, ya):
        folds[te] = Scorecard(feats).fit([rows[i] for i in tr], list(ya[tr])).predict([rows[i] for i in te])
    print(f"  five-fold cross-validated AUC {roc_auc_score(ya, folds):.3f}")

    card = Scorecard(feats).fit(rows, y)
    print("  weights: " + ", ".join(f"{f} {w:.2f}" for f, w in zip(card.feats, card.model.coef_[0])))
    return card


def main():
    actions, hs = accreditor_actions(), hs_graduates()
    cohorts = []
    for year, later in TRAIN:
        snap, still = snapshot(year, actions=actions, hs=hs), still_open(later)
        cohorts.append((year, [(s, m, int(u not in still)) for u, (s, m) in snap.items()]))
    cards = {s: train(s, cohorts) for s in ("private", "public")}

    today = pd.Timestamp.today().normalize()
    now = snapshot(NOW, enroll_year=NOW + 1, actions=actions, hs=hs, as_of=today)
    events = {}
    if os.path.exists(EVENTS):
        with open(EVENTS, newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                events.setdefault(int(r["unitid"]), []).append(r["event"])
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]

    feats = [f for f in BANDS if any(f in c.feats for c in cards.values())]
    header = ["unitid", "university_name", "sector", "closure_probability", "risk_tier",
              *BANDS, *UNSCORED, *(f"band_{f}" for f in feats), "measures_scored", "distress_events"]
    out, tiers = [], {}
    order = [t for _, t in TIERS]
    for uid, name in base:
        if uid not in now:
            out.append([uid, name] + [""] * (len(header) - 2))
            continue
        sector, m = now[uid]
        card = cards[sector]
        prob = float(card.predict([m])[0])
        tier = next(t for floor, t in TIERS if prob >= floor)
        if uid in events:
            tier = order[max(order.index(tier) - 1, 0)]
        tiers[tier] = tiers.get(tier, 0) + 1
        bands = {f: band(f, m.get(f)) if f in card.feats else None for f in feats}
        out.append([uid, name, sector, f"{prob:.4f}", tier,
                    *(fmt(m.get(f)) for f in [*BANDS, *UNSCORED]),
                    *("" if bands[f] is None else BANDS[f][1][bands[f]] for f in feats),
                    sum(b is not None for b in bands.values()), "; ".join(events.get(uid, []))])

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, quotechar=None)
        w.writerow(header)
        w.writerows(out)
    print(f"\nWrote {OUT}: {len(out)} colleges, {sum(tiers.values())} scored; "
          + ", ".join(f"{tiers.get(t, 0)} {t}" for t in order))


def fmt(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, str):
        return v
    return str(int(v)) if float(v).is_integer() and abs(v) >= 100 else f"{v:.4f}"


if __name__ == "__main__":
    main()
