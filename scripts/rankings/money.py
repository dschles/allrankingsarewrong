"""The money rankings: list price, net price, free-tuition limits, tuition
growth, administrative staff, professor pay, endowment, closure risk and the
parental-income rankings built on Opportunity Insights' data."""
import math

from .common import by_unitid, colleges, full_names, num, read_tsv, write_ranking

# CPI-U, all items, U.S. city average, not seasonally adjusted (BLS series
# CUUR0000SA0). June values bracket academic years 2016-17 to 2026-27 for
# tuition and fiscal years 2014 to 2024 for instruction spending.
CPI_JUN_2014 = 238.343
CPI_JUN_2016 = 241.018
CPI_JUN_2024 = 314.175
CPI_JUN_2026 = 333.952

TOP_10_BELOW_1 = ["90-95", "95-96", "96-97", "97-98", "98-99"]
TOP_1 = ["99-99.9", "Top 0.1"]


def integer(value):
    """A cell as an int, or None when it is blank or not a whole number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def half_up(x):
    """x rounded to a whole number, halves away from zero."""
    return int(math.copysign(math.floor(abs(x) + 0.5), x))


def fixed(x, decimals):
    """x with a fixed number of decimals, or None."""
    return None if x is None else f"{x:.{decimals}f}"


def listed(relpath):
    """The rows of a unitid-keyed TSV that belong to a known college, as (unitid, row)."""
    return [(u, r) for u, r in by_unitid(relpath).items() if u in colleges()]


def descending(value):
    """Sort key for a number that ranks highest first, None last."""
    return (value is None, -(value or 0))


def sticker(out_dir):
    """We Marked It Up: every college with published in-state and out-of-state
    tuition. Totals add first-year on-campus food and housing. Highest
    out-of-state total first, colleges without a total last, then highest
    out-of-state tuition, then name."""
    names = full_names()
    rows = []
    for unitid, r in listed("colleges/colleges_tuitions.tsv"):
        tuition_in, tuition_out = integer(r["tuition_in_state"]), integer(r["tuition_out_of_state"])
        if tuition_in is None or tuition_out is None:
            continue
        room_board = integer(r["food_and_housing_on_campus_first_year"])
        rows.append({
            "unitid": unitid,
            "tuitionin": tuition_in,
            "tuitionout": tuition_out,
            "roomboard": room_board,
            "totalin": None if room_board is None else tuition_in + room_board,
            "stickertotal": None if room_board is None else tuition_out + room_board,
        })
    rows.sort(key=lambda r: (descending(r["stickertotal"]), -r["tuitionout"], names[r["unitid"]]))
    write_ranking(out_dir, "money/list-price",
                  ["tuitionin", "tuitionout", "roomboard", "totalin", "stickertotal"], rows)


def net_price(out_dir):
    """We Checked Your FAFSA: every college with list-price totals, a Scorecard
    in-state net price, a books or personal-expense allowance and the share of
    first-years with grant aid. An aided student pays the net price less the
    allowances; the real cost weights that and the in-state list total by the
    aided share. Highest real cost first, then name."""
    names = full_names()
    rows = []
    for unitid, r in listed("colleges/colleges_tuitions.tsv"):
        tuition_in, tuition_out = integer(r["tuition_in_state"]), integer(r["tuition_out_of_state"])
        room_board = integer(r["food_and_housing_on_campus_first_year"])
        net = integer(r["scorecard_net_price_in_state"])
        aid_share = num(r["ipeds_grant_aid_pct"])
        if None in (tuition_in, tuition_out, room_board, net, aid_share):
            continue
        total_in, total_out = tuition_in + room_board, tuition_out + room_board
        allowance = (integer(r["ipeds_books_supplies"]) or 0) + (integer(r["ipeds_other_expenses"]) or 0)
        if total_in <= 0 or total_out <= 0 or allowance <= 0:
            continue
        aid_share /= 100
        real_cost = half_up(total_in * (1 - aid_share) + (net - allowance) * aid_share)
        rows.append({
            "unitid": unitid,
            "totalin": total_in,
            "totalout": total_out,
            "realcost": real_cost,
            "discount": fixed((total_in - real_cost) / total_in * 100, 1),
        })
    rows.sort(key=lambda r: (-r["realcost"], names[r["unitid"]]))
    write_ranking(out_dir, "money/net-price", ["totalin", "totalout", "realcost", "discount"], rows)


def tuition_free(out_dir):
    """Your Parents Make Too Much: every college with a free-tuition income
    limit. Highest limit first, then the highest full-cost limit (none last),
    then name."""
    names = full_names()
    rows = []
    for unitid, r in listed("colleges/colleges_tuition_free.tsv"):
        limit = integer(r["tuition_free_income_limit"])
        if limit is None:
            continue
        residency = r["residency"].strip()
        rows.append({
            "unitid": unitid,
            "freetuition": limit,
            "freeeverything": integer(r["full_cost_free_income_limit"]),
            "freeresidency": "Anyone" if residency == "all" else residency,
        })
    rows.sort(key=lambda r: (-r["freetuition"], descending(r["freeeverything"]), names[r["unitid"]]))
    write_ranking(out_dir, "money/free-tuition-income-limits",
                  ["freetuition", "freeeverything", "freeresidency"], rows)


def real_growth_pct(then, now, cpi_then, cpi_now):
    """Growth of `now` over `then`, net of the price level's growth, in percent."""
    return ((now / then) / (cpi_now / cpi_then) - 1) * 100


def inflation(out_dir):
    """Inflation Hedge, for Them: every college with out-of-state tuition and
    fees above zero for 2016-17 and 2026-27. Real growth removes the rise in
    CPI-U from June 2016 to June 2026; instruction growth removes June 2014 to
    June 2024. Fastest real tuition growth first, then name."""
    names = full_names()
    tuitions = by_unitid("colleges/colleges_tuitions.tsv")
    rows = []
    for unitid, r in listed("colleges/colleges_inflation_hedge.tsv"):
        tuition_2016 = integer(r["tuition_fees_out_of_state_2016_17"])
        tuition_2026 = integer(tuitions.get(unitid, {}).get("tuition_out_of_state"))
        if not (tuition_2016 and tuition_2016 > 0 and tuition_2026 and tuition_2026 > 0):
            continue
        instruction_2014 = integer(r["instruction_per_fte_fy2014"])
        instruction = integer(r["instruction_per_fte_fy2024"])
        tuition_revenue = integer(r["tuition_revenue_per_fte_fy2024"])
        real = real_growth_pct(tuition_2016, tuition_2026, CPI_JUN_2016, CPI_JUN_2026)
        rows.append({
            "unitid": unitid,
            "real": real,
            "tuition2016": tuition_2016,
            "tuition2026": tuition_2026,
            "growth": fixed((tuition_2026 / tuition_2016 - 1) * 100, 0),
            "realgrowth": fixed(real, 1),
            "instruction": instruction,
            "instshare": fixed(instruction / tuition_revenue * 100, 0)
            if instruction is not None and tuition_revenue and tuition_revenue > 0 else None,
            "instgrowth": fixed(real_growth_pct(instruction_2014, instruction, CPI_JUN_2014, CPI_JUN_2024), 0)
            if instruction is not None and instruction_2014 and instruction_2014 > 0 else None,
        })
    rows.sort(key=lambda r: (-r["real"], names[r["unitid"]]))
    write_ranking(out_dir, "money/tuition-growth",
                  ["tuition2016", "tuition2026", "growth", "realgrowth", "instruction", "instshare", "instgrowth"], rows)


def admin(out_dir):
    """Assistant Vice Provost for Student Success: every college with FTE
    students and administrative FTE staff above zero. Most administrative
    staff per 100 FTE students first, then name."""
    names = full_names()
    rows = []
    for unitid, r in listed("colleges/colleges_admin_bloat.tsv"):
        students = integer(r["fte_students_2024"])
        staff = num(r["admin_staff_fte_2024"])
        if not (students and students > 0 and staff and staff > 0):
            continue
        spending = num(r["admin_spending_fy2024"])

        def share(of):
            return fixed(spending / of * 100, 0) if spending is not None and of and of > 0 else None

        rows.append({
            "unitid": unitid,
            "per_100": staff / students * 100,
            "staff100": fixed(staff / students * 100, 1),
            "stafffte": fixed(staff, 0),
            "studentfte": students,
            "payrolltuition": share(num(r["tuition_revenue_fy2024"])),
            "payrollbudget": share(num(r["core_expenses_fy2024"])),
        })
    rows.sort(key=lambda r: (-r["per_100"], names[r["unitid"]]))
    write_ranking(out_dir, "money/administrative-staffing",
                  ["staff100", "stafffte", "studentfte", "payrolltuition", "payrollbudget"], rows)


def pay(out_dir):
    """Your Professors Drive a Honda: every college with at least ten full
    professors and a cost-of-living-adjusted salary. Highest adjusted salary
    first, then name."""
    names = full_names()
    rows = []
    for unitid, r in listed("colleges/colleges_faculty_pay.tsv"):
        professors, salary = num(r["professors"]), num(r["adjusted_professor_salary"])
        if professors is None or int(professors) < 10 or salary is None:
            continue
        rows.append({"unitid": unitid, "salary": salary, "adjpay": fixed(salary, 0), "profs": int(professors)})
    rows.sort(key=lambda r: (-r["salary"], names[r["unitid"]]))
    write_ranking(out_dir, "money/professor-pay", ["adjpay", "profs"], rows)


def endowment(out_dir):
    """Old Money: every college with an endowment per FTE student above zero.
    Highest endowment per student first, then name."""
    names = full_names()
    rows = []
    for unitid, r in listed("colleges/colleges_financial.tsv"):
        def dollars(column):
            v = num(r[column])
            return None if v is None else half_up(v)

        per_student, total = dollars("endowment_per_fte"), dollars("endowment_total")
        if per_student is None or per_student <= 0:
            continue
        rows.append({
            "unitid": unitid,
            "endowment": per_student,
            "endowtotal": total if total and total > 0 else None,
            "endowyear": dollars("latest_endowment_year"),
            "endowlatest": dollars("latest_endowment_total"),
            "endowlatestfte": dollars("latest_endowment_per_fte"),
        })
    rows.sort(key=lambda r: (-r["endowment"], names[r["unitid"]]))
    write_ranking(out_dir, "money/endowment-per-student",
                  ["endowment", "endowtotal", "endowyear", "endowlatest", "endowlatestfte"], rows)


def warnings(risk):
    """The flags on a closure-risk row: cash monitoring, accreditor action and
    announced distress, joined by "; "."""
    out = []
    monitoring = (risk.get("cash_monitoring") or "").strip()
    if monitoring == "HCM2":
        out.append("Cash monitoring (HCM2)")
    elif monitoring == "HCM1, financial":
        out.append("Cash monitoring (HCM1)")
    action = (risk.get("accreditor_action") or "").strip()
    if action and action != "none":
        out.append("Accreditor: " + action)
    events = (risk.get("distress_events") or "").strip()
    if events:
        out.append(events)
    return "; ".join(out) or None


def financial_health(out_dir):
    """Financial Health: every college in colleges_financial.tsv or
    colleges_fragility.tsv. The wealth and fragility scores are stretched so
    the lowest college is 0 and the highest 100. Lowest closure probability
    first, colleges without one last, then highest wealth score, then name."""
    names = full_names()
    fin = by_unitid("colleges/colleges_financial.tsv")
    fra = by_unitid("colleges/colleges_fragility.tsv")
    clo = by_unitid("colleges/colleges_closure_risk.tsv")
    unitids = list(fin.keys() | fra.keys())

    def stretched(table, column):
        scores = {u: num(table.get(u, {}).get(column)) for u in unitids}
        present = [v for v in scores.values() if v is not None]
        low, high = min(present), max(present)
        return {u: None if v is None else (v - low) / (high - low) * 100 for u, v in scores.items()}

    health = stretched(fin, "financial_score")
    fragility = stretched(fra, "fragility_score")

    def scaled(value, scale, decimals):
        """A fraction as a percent, or a log change as a percent change."""
        if value is None:
            return None
        return fixed((math.exp(value) - 1) * 100 if scale == "log" else value * 100, decimals)

    def score(value, decimals):
        """A score with fixed decimals; a whole number is written without them."""
        text = fixed(value, decimals)
        return text if text is None or float(text) != int(float(text)) else int(float(text))

    rows = []
    for u in unitids:
        if u not in colleges():
            continue
        f, g, k = fin.get(u, {}), fra.get(u, {}), clo.get(u, {})
        endowment_per_fte, deficits = num(f.get("endowment_per_fte")), num(g.get("deficit_years"))
        probability = num(k.get("closure_probability"))
        rows.append({
            "unitid": u,
            "probability": math.inf if probability is None else probability,
            "wealth": -1 if health[u] is None else health[u],
            "risk": score(None if probability is None else probability * 100, 2),
            "health": score(health[u], 1),
            "healthgrade": (f.get("financial_grade") or "").strip() or None,
            "fragility": score(fragility[u], 1),
            "fragilitygrade": (g.get("fragility_grade") or "").strip() or None,
            "policy": fixed(num(g.get("policy_exposure_score")), 0),
            "warnings": warnings(k),
            "endowfte": None if endowment_per_fte is None else half_up(endowment_per_fte),
            "reserve": fixed(num(f.get("primary_reserve_ratio")), 2),
            "margin": scaled(num(f.get("core_operating_margin")), "share", 1),
            "tuitionrev": scaled(num(k.get("tuition_share")), "share", 0),
            "nettuition": scaled(num(k.get("net_tuition_change")), "log", 0),
            "fedscore": fixed(num(k.get("composite_score")), 1),
            "intlrev": scaled(num(g.get("intl_tuition_share_est")), "share", 0),
            "deficits": None if deficits is None else half_up(deficits),
            "applicants": scaled(num(g.get("applicants_change")), "log", 0),
        })
    rows.sort(key=lambda r: (r["probability"], -r["wealth"], names[r["unitid"]]))
    write_ranking(out_dir, "money/financial-health",
                  ["risk", "health", "healthgrade", "fragility", "fragilitygrade", "policy", "warnings", "endowfte",
                   "reserve", "margin", "tuitionrev", "nettuition", "fedscore", "intlrev", "deficits", "applicants"],
                  rows)


def income_bins():
    """({unitid: income bins in percentile order}, {unitid: top-1% share of
    out-of-state students}) from colleges_socioeconomic.tsv. The pooled
    "Top 1" row is kept out of the bins, since its two halves are bins."""
    bins, top1_oostate = {}, {}
    rows = [r for r in read_tsv("colleges/colleges_socioeconomic.tsv") if num(r["par_income_bin"]) is not None]
    for r in sorted(rows, key=lambda r: num(r["par_income_bin"])):
        unitid = int(r["unitid"])
        if r["par_income_lab"].strip() == "Top 1":
            if num(r["share_enrolled_oostate"]) is not None:
                top1_oostate[unitid] = num(r["share_enrolled_oostate"])
        else:
            bins.setdefault(unitid, []).append(r)
    return bins, top1_oostate


def share_sum(bins, labels, column="share_enrolled"):
    """The sum of `column` over the bins named in `labels`, or None when one is missing."""
    by_label = {}
    for b in bins:
        by_label.setdefault(b["par_income_lab"].strip(), num(b[column]))
    values = [by_label.get(label) for label in labels]
    return None if None in values else sum(values)


def richy_rich(out_dir, bins):
    """Richy Rich: every college whose 13 income bins all have an estimated
    share of students. Highest top-10% share first, then name."""
    names = full_names()
    groups = {
        "inc040": ["0-20", "20-40"],
        "inc4070": ["40-60", "60-70"],
        "inc7090": ["70-80", "80-90"],
        "inctop10": TOP_10_BELOW_1 + TOP_1,
        "inctop1": TOP_1,
        "inctop01": ["Top 0.1"],
    }
    rows = []
    for unitid, college_bins in bins.items():
        shares = {key: share_sum(college_bins, labels) for key, labels in groups.items()}
        if unitid not in colleges() or None in shares.values():
            continue
        rows.append({"unitid": unitid, "top10": shares["inctop10"],
                     **{key: fixed(v * 100, 1) for key, v in shares.items()}})
    rows.sort(key=lambda r: (-r["top10"], names[r["unitid"]]))
    write_ranking(out_dir, "money/student-wealth", list(groups), rows)


def weighted_median(bins):
    """The income percentile where (midpoint, weight) bins balance: the point
    where cumulative weight crosses half, interpolated within the bin that
    crosses it. A bin spans the halfway points to its neighbours' midpoints."""
    total = sum(w for _, w in bins)
    if total <= 0:
        return None
    cum = 0.0
    for i, (mid, w) in enumerate(bins):
        if cum + w >= total / 2:
            lo = 0.0 if i == 0 else (bins[i - 1][0] + mid) / 2
            hi = 100.0 if i + 1 == len(bins) else (mid + bins[i + 1][0]) / 2
            frac = (total / 2 - cum) / w if w > 0 else 0.5
            return lo + frac * (hi - lo)
        cum += w
    return None


def income_balance(college_bins):
    """(enrollees, applicants): the weighted median income percentile of
    enrollees (bins weighted by share of students) and of applicants (share
    divided by the attendance rate among applicants). Either is None when no
    bin carries its weight."""
    enrolled, applied = [], []
    for b in college_bins:
        mid, share, attend = num(b["par_income_bin"]), num(b["share_enrolled"]), num(b["rel_att_cond_app"])
        if share is None:
            continue
        enrolled.append((mid, share))
        if attend is not None and attend > 0:
            applied.append((mid, share / attend))
    return weighted_median(enrolled), weighted_median(applied)


def center_of_gravy(out_dir, bins):
    """Center of Gravy: the `income_balance` of each college that has both
    figures. Highest applicant figure first, then name."""
    names = full_names()
    rows = []
    for unitid, college_bins in bins.items():
        enrollees, applicants = income_balance(college_bins)
        if unitid not in colleges() or enrollees is None or applicants is None:
            continue
        rows.append({"unitid": unitid, "applicants": applicants,
                     "balapp": fixed(applicants, 1), "balenr": fixed(enrollees, 1)})
    rows.sort(key=lambda r: (-r["applicants"], names[r["unitid"]]))
    write_ranking(out_dir, "money/median-parental-income", ["balapp", "balenr"], rows)


def country_club(out_dir, bins, top1_oostate):
    """Out-of-state Country Club: every college with a top-1% share of
    out-of-state students (public colleges). The out-of-state top-10% share
    adds that to the out-of-state shares of the five bins from the 90th to the
    99th percentile. Highest out-of-state top-10% share first, then name."""
    names = full_names()
    rows = []
    for unitid, oos_top_1 in top1_oostate.items():
        college_bins = bins.get(unitid, [])
        all_top_1 = share_sum(college_bins, TOP_1)
        oos_below_1 = share_sum(college_bins, TOP_10_BELOW_1, "share_enrolled_oostate")
        all_below_1 = share_sum(college_bins, TOP_10_BELOW_1)
        if unitid not in colleges() or None in (all_top_1, oos_below_1, all_below_1):
            continue
        rows.append({
            "unitid": unitid,
            "oos_top_10": oos_below_1 + oos_top_1,
            "oostop10": fixed((oos_below_1 + oos_top_1) * 100, 1),
            "alltop10": fixed((all_below_1 + all_top_1) * 100, 1),
            "oostop1": fixed(oos_top_1 * 100, 1),
            "alltop1": fixed(all_top_1 * 100, 1),
        })
    rows.sort(key=lambda r: (-r["oos_top_10"], names[r["unitid"]]))
    write_ranking(out_dir, "money/out-of-state-student-wealth", ["oostop10", "alltop10", "oostop1", "alltop1"], rows)


def build(out_dir):
    sticker(out_dir)
    net_price(out_dir)
    tuition_free(out_dir)
    inflation(out_dir)
    admin(out_dir)
    pay(out_dir)
    endowment(out_dir)
    financial_health(out_dir)
    bins, top1_oostate = income_bins()
    richy_rich(out_dir, bins)
    center_of_gravy(out_dir, bins)
    country_club(out_dir, bins, top1_oostate)
