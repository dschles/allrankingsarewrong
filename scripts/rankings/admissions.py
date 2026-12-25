"""Admissions rankings: selectivity, yield, early decision, acceptance by sex,
waiting lists, inferred SAT, other publishers' rankings and the need-blind lists."""
import bisect
import functools
import math

from .common import by_unitid, num, read_tsv, write_ranking

# Common Data Set years of the per-year selectivity files, newest first.
SELECTIVITY_YEARS = ["2026-27", "2025-26", "2024-25"]


# ---------------------------------------------------------------- helpers

def integer(cell):
    """A cell as an int, or None when it is blank or not a whole number."""
    try:
        return int(cell)
    except (TypeError, ValueError):
        return None


def half_up(x):
    """x rounded to the nearest integer, halves away from zero."""
    return int(math.copysign(math.floor(abs(x) + 0.5), x))


def total(values):
    """Left-to-right float sum. The builtin sum() compensates for rounding
    error, which moves the bin where a cumulative share reaches 50%."""
    s = 0.0
    for v in values:
        s += v
    return s


def pct_label(pct):
    """A percent as the site shows it: one decimal under 10, whole above."""
    return round(pct, 1) if pct < 10 else round(pct)


def ratio_pct(denominator, numerator):
    """numerator / denominator in percent, None unless the denominator is positive."""
    return numerator / denominator * 100 if denominator > 0 else None


def label(pct):
    return None if pct is None else pct_label(pct)


@functools.cache
def selectivity_years():
    return [by_unitid(f"colleges/colleges_selectivity_{y}.tsv") for y in SELECTIVITY_YEARS]


def selectivity_columns(cols, required):
    """{unitid: [float or None per column]} from the per-year selectivity
    files. A college's cells all come from one year: its newest year in which
    every `required` column is published (not blank or NA), else its newest year."""
    out = {}
    for unitid in set().union(*selectivity_years()):
        rows = [year[unitid] for year in selectivity_years() if unitid in year]
        row = next((r for r in rows if all(r[c].strip() not in ("", "NA") for c in required)), rows[0])
        out[unitid] = [num(row[c]) for c in cols]
    return out


@functools.cache
def college_rows():
    """One dict per college, in colleges_applications.tsv order, holding the
    fields the rankings share. `acceptance` is a fraction and comes with the
    admitted and enrolled totals of the same year. `profile` is false for a
    college with no undergraduate count, climate figures, tuition or admitted
    total; `grad6` and `enrolled` are blank for it, as on the site."""
    totals = selectivity_columns(["acceptance_rate", "admitted_total", "enrolled_total"], ["acceptance_rate"])
    sat = by_unitid("colleges/colleges_sat.tsv")
    testing = by_unitid("colleges/colleges_testing.tsv")
    categories = by_unitid("colleges/colleges_rankings.tsv")
    retention = by_unitid("colleges/colleges_retention.tsv")
    demographics = by_unitid("colleges/colleges_demographics.tsv")
    geographic = by_unitid("colleges/colleges_geographic.tsv")
    tuitions = by_unitid("colleges/colleges_tuitions.tsv")
    rows = []
    for r in read_tsv("colleges/colleges_applications.tsv"):
        unitid = int(r["unitid"])
        acceptance, admitted, enrolled = totals.get(unitid, [None] * 3)
        admitted = None if admitted is None or admitted != int(admitted) else int(admitted)
        enrolled = None if enrolled is None or enrolled != int(enrolled) else int(enrolled)
        s = sat.get(unitid, {})
        has_profile = (integer(demographics[unitid]["undergrads"]) is not None
                       or integer(geographic[unitid]["comfortable_days"]) is not None
                       or integer(tuitions[unitid]["tuition_in_state"]) is not None
                       or admitted is not None)
        rows.append({
            "unitid": unitid,
            "full_name": r["university_name"],
            "acceptance": acceptance,
            "acceptance_whole": None if acceptance is None else half_up(acceptance * 100),
            "profile": has_profile,
            "enrolled": enrolled if has_profile else None,
            "grad6": num(retention[unitid]["completion_rate_6yr"]) if has_profile else None,
            "public": categories[unitid]["institution_category"] == "public_university",
            "policy": testing[unitid]["test_policy"],
            "submit": integer(s.get("test_submit")),
            "sat_p25": integer(s.get("sat_p25")),
            "sat_p75": integer(s.get("sat_p75")),
            "sections": [integer(s.get(c)) for c in ("sat_math_p25", "sat_math_p75", "sat_rw_p25", "sat_rw_p75")],
        })
    return rows


def acceptance_order():
    """The colleges by acceptance rate ascending, unknown last, then full name."""
    return sorted(college_rows(), key=lambda r: (r["acceptance"] is None, r["acceptance"] or 0, r["full_name"]))


@functools.cache
def rd_yields():
    """{unitid: RD yield, whole percent}: (enrolled - ED admits) / (admitted -
    ED admits), every ED admit taken to enroll, from the newest year publishing
    all three counts (else the newest year, a missing ED count being 0)."""
    cols = ["admitted_total", "enrolled_total", "early_decision_admitted"]
    out = {}
    for unitid, (admitted, enrolled, ed) in selectivity_columns(cols, cols).items():
        if admitted is None or enrolled is None:
            continue
        ed = ed or 0.0
        if admitted - ed > 0:
            out[unitid] = half_up((enrolled - ed) / (admitted - ed) * 100)
    return out


def rd_yield(row):
    """A college's RD yield; none for a college that admits everyone."""
    return None if row["acceptance_whole"] == 100 else rd_yields().get(row["unitid"])


# ---------------------------------------------------------------- SAT distributions

SECTION_GRID = (200.0, 800.0, 10.0, 61)      # lo, hi, step, bins
COMPOSITE_GRID = (400.0, 1600.0, 10.0, 121)
Z75 = 0.6744897501960817                      # 75th percentile of the standard normal


def norm_cdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2))


def fit_truncated_normal(p25, p75, lo, hi):
    """(mu, sigma) of the normal truncated to [lo, hi] whose 25th and 75th
    percentiles are p25 and p75, by Newton iteration from the untruncated fit;
    the untruncated fit itself when the iteration does not converge."""
    def eqs(mu, sigma):
        sigma = max(abs(sigma), 1e-6)
        za, zb = (lo - mu) / sigma, (hi - mu) / sigma
        denom = norm_cdf(zb) - norm_cdf(za)
        if denom < 1e-12:
            return 1e6, 1e6
        return ((norm_cdf((p25 - mu) / sigma) - norm_cdf(za)) / denom - 0.25,
                (norm_cdf((p75 - mu) / sigma) - norm_cdf(za)) / denom - 0.75)

    mu0 = (p25 + p75) / 2
    sigma0 = max((p75 - p25) / (2 * Z75), 5.0)
    mu, sigma, h = mu0, sigma0, 1e-6
    for _ in range(100):
        f = eqs(mu, sigma)
        if abs(f[0]) < 1e-13 and abs(f[1]) < 1e-13:
            break
        fmu, fsig = eqs(mu + h, sigma), eqs(mu, sigma + h)
        j00, j10 = (fmu[0] - f[0]) / h, (fmu[1] - f[1]) / h
        j01, j11 = (fsig[0] - f[0]) / h, (fsig[1] - f[1]) / h
        det = j00 * j11 - j01 * j10
        if abs(det) < 1e-20:
            break
        mu -= (j11 * f[0] - j01 * f[1]) / det
        sigma -= (-j10 * f[0] + j00 * f[1]) / det
    f = eqs(mu, sigma)
    if abs(f[0]) < 1e-8 and abs(f[1]) < 1e-8:
        return mu, max(abs(sigma), 1e-6)
    return mu0, sigma0


def enforce_quartiles(raw, p25, p75, grid):
    """`raw` rescaled to hold exactly 25% at scores <= p25, 50% between and
    25% at scores >= p75, keeping its shape inside each region."""
    lo, _, step, _ = grid
    scores = [lo + i * step for i in range(len(raw))]
    region = [0 if s <= p25 else 1 if s < p75 else 2 for s in scores]
    out = [0.0] * len(raw)
    for k, target in ((0, 0.25), (1, 0.50), (2, 0.25)):
        idxs = [i for i in range(len(raw)) if region[i] == k]
        if not idxs:
            continue
        m = total(raw[i] for i in idxs)
        for i in idxs:
            out[i] = raw[i] * (target / m) if m > 1e-12 else target / len(idxs)
    if 1 not in region:
        # No grid point strictly between the quartiles: the middle half goes
        # on the grid points nearest them.
        i25 = min(range(len(raw)), key=lambda i: abs(scores[i] - p25))
        i75 = min(range(len(raw)), key=lambda i: abs(scores[i] - p75))
        if i25 == i75:
            out[i25] += 0.50
        else:
            out[i25] += 0.25
            out[i75] += 0.25
    s = total(out)
    return [v / s for v in out] if s > 0 else out


def smooth(pmf, max_passes):
    """Average away three-point peaks and valleys, leaving the median bin alone."""
    pmf = list(pmf)
    n = len(pmf)
    half, cum, median = 0.5 * total(pmf), 0.0, n - 1
    for i, v in enumerate(pmf):
        cum += v
        if cum >= half:
            median = i
            break
    for _ in range(max_passes):
        new, changed = list(pmf), False
        for i in range(1, n - 1):
            a, b, c = pmf[i - 1], pmf[i], pmf[i + 1]
            if i != median and ((a > b and c > b) or (a < b and c < b)):
                new[i] = (a + b + c) / 3
                changed = True
        if not changed:
            break
        pmf = new
    return pmf


def quartile_pmf(p25, p75, grid):
    """Score distribution on `grid` fitted to two quartiles: a normal
    (truncated to the score range when a quartile sits near its end) binned to
    the grid, then smoothed while holding the 25/50/25 split exactly."""
    lo, hi, step, bins = grid
    p25_fit = min(max(p25, lo + step / 2), hi - step)
    p75_fit = min(max(p75, lo + step), hi - step / 2)
    if p75_fit <= p25_fit:
        p75_fit = p25_fit + step
    iqr = p75_fit - p25_fit
    edges = [lo - step / 2 + i * step for i in range(bins + 1)]
    mu, sigma = (p25_fit + p75_fit) / 2, iqr / (2 * Z75)
    plain = True
    if hi - p75_fit < iqr / 2 or p25_fit - lo < iqr / 2:
        tmu, tsigma = fit_truncated_normal(p25_fit, p75_fit, lo, hi)
        za = (lo - tmu) / tsigma
        denom = norm_cdf((hi - tmu) / tsigma) - norm_cdf(za)
        if denom >= 1e-12:
            plain = False
            cdf = [(norm_cdf((min(max(e, lo), hi) - tmu) / tsigma) - norm_cdf(za)) / denom for e in edges]
    if plain:
        cdf = [norm_cdf((e - mu) / sigma) for e in edges]
    raw = [max(b - a, 0.0) for a, b in zip(cdf, cdf[1:])]
    s = total(raw)
    raw = [v / s for v in raw] if s > 0 else [1 / bins] * bins
    pmf = enforce_quartiles(raw, p25, p75, grid)
    for _ in range(100):
        prev = pmf
        pmf = enforce_quartiles(smooth(pmf, 3), p25, p75, grid)
        if max(abs(a - b) for a, b in zip(pmf, prev)) < 1e-14:
            break
    return pmf


def section_composite(math_p25, math_p75, rw_p25, rw_p75):
    """Composite distribution as the convolution of the two section
    distributions, bins under 0.1% dropped."""
    m = quartile_pmf(math_p25, math_p75, SECTION_GRID)
    v = quartile_pmf(rw_p25, rw_p75, SECTION_GRID)
    comp = [0.0] * (len(m) + len(v) - 1)
    for i, a in enumerate(m):
        for j, b in enumerate(v):
            comp[i + j] += a * b
    s = total(comp)
    comp = [x / s for x in comp] if s > 0 else comp
    comp = [0.0 if x < 0.001 else x for x in comp]
    s = total(comp)
    comp = [x / s for x in comp] if s > 0 else comp
    return smooth(comp, 6)


def median_from_bins(percentages):
    """The first composite score (400, 410, ...) at which the cumulative
    share reaches 50%; the top score when it never does."""
    cum = 0.0
    for i, v in enumerate(percentages):
        cum += v
        if cum >= 50.0:
            return 400 + 10 * i
    return 400 + 10 * (len(percentages) - 1)


@functools.cache
def published_medians():
    """{unitid: median of the published (submitters') SAT distribution}. The
    distribution is fitted to the composite quartiles, or built from the
    section quartiles where no composite range is published; bin shares are
    rounded to 0.1% and those under 0.1% dropped."""
    out = {}
    for r in college_rows():
        p25, p75 = r["sat_p25"], r["sat_p75"]
        if p25 is not None and p75 is not None and p75 > p25:
            dist = quartile_pmf(float(p25), float(p75), COMPOSITE_GRID)
        elif None not in r["sections"]:
            dist = section_composite(*map(float, r["sections"]))
        else:
            continue
        bins = [0.0 if v * 100 < 0.1 else half_up(v * 100 * 10) / 10 for v in dist]
        if total(bins) > 0:
            out[r["unitid"]] = median_from_bins(bins)
    return out


def inferred_quartiles(p25, p75, submit):
    """Inferred whole-class SAT (p25, median, p75) from the published
    quartiles and the percent of the class that submitted scores. The 25th
    percentile is lowered by exp(-0.00149 * percent withheld) and the 75th by
    exp(-0.00048 * percent withheld); the median is read off the distribution
    fitted to the two, and the quartiles are rounded to the nearest 10. None
    when the published range is unusable."""
    if p25 < 400 or p75 > 1600 or p75 <= p25 or submit <= 0 or submit > 100:
        return None
    q25 = max(p25 * math.exp(-0.00149 * (100.0 - submit)), 400.0)
    q75 = max(p75 * math.exp(-0.00048 * (100.0 - submit)), 400.0)
    comp = [100.0 * v for v in quartile_pmf(q25, q75, COMPOSITE_GRID)]
    if total(comp) <= 0:
        return None
    return half_up(q25 / 10) * 10, median_from_bins(comp), half_up(q75 / 10) * 10


# ---------------------------------------------------------------- selectivity

def national_sat_top_share():
    """{composite score: percent of national SAT takers above it}, floored at
    the smallest positive share so the top score keeps a logarithm."""
    shares = {}
    for r in read_tsv("other/sat_2026.tsv"):
        pct = num(r["Percentile"].strip().rstrip("%"))
        if integer(r["Score"].strip()) is not None and pct is not None:
            shares[int(r["Score"])] = 100.0 - pct
    floor = min(v for v in shares.values() if v > 0)
    return {score: max(v, floor) for score, v in shares.items()}


def round_class_factor():
    """{unitid: the acceptance rate the enrolled class faced across rounds over
    the pooled rate}: the early and regular rates weighted by each round's
    share of the class, every early admit taken to enroll."""
    cols = ["applied_total", "admitted_total", "enrolled_total",
            "early_decision_applications", "early_decision_admitted"]
    out = {}
    for unitid, v in selectivity_columns(cols, cols).items():
        if None in v:
            continue
        applied, admitted, enrolled, early_applied, early_admitted = v
        rd_applied, rd_admitted = applied - early_applied, admitted - early_admitted
        if min(early_applied, early_admitted, rd_applied, rd_admitted, enrolled) <= 0:
            continue
        early_share = min(early_admitted / enrolled, 1.0)
        weighted = early_share * early_admitted / early_applied + (1.0 - early_share) * rd_admitted / rd_applied
        out[unitid] = weighted / (admitted / applied)
    return out


def residency_class_factor():
    """{unitid: the acceptance rate the enrolled class faced by residency over
    the pooled rate}: each residency's rate (in-state, out-of-state,
    international where published) weighted by its enrolled students."""
    cols = ["applied_in_state", "admitted_in_state", "enrolled_in_state",
            "applied_out_of_state", "admitted_out_of_state", "enrolled_out_of_state",
            "applied_international", "admitted_international", "enrolled_international"]
    out = {}
    for unitid, v in selectivity_columns(cols, cols[:6]).items():
        applied = admitted = enrolled = weighted = 0.0
        for g in range(3):
            a, d, e = v[3 * g:3 * g + 3]
            if a is None or d is None or e is None or a <= 0:
                continue
            applied += a
            admitted += d
            enrolled += e
            weighted += e * d / a
        if admitted > 0 and enrolled > 0:
            out[unitid] = weighted / enrolled / (admitted / applied)
    return out


def test_optional_applicant_drop(policy, submit):
    """Share of applicants a test-optional college would lose by requiring
    scores: 20% times the share of the class that withheld them, 15% for
    test-blind colleges and where the share is unknown."""
    if policy == "optional" and submit is not None:
        return 0.20 * (100 - min(max(submit, 0), 100)) / 100.0
    return 0.15 if policy in ("optional", "blind") else 0.0


def selectivity_score(acceptance, rd_yield_fraction, top_share):
    share = min(top_share, 0.999)
    weight = max(1.0 - 2.0 * share, 0.0) ** 2
    demand = min(acceptance * acceptance / rd_yield_fraction, 12.0)
    return -(math.log(share / (1.0 - share)) + weight * math.log(demand)) / math.log(10)


# The published score runs from 0 to 10. A raw score above SCORE_KNEE moves up by
# SCORE_SHIFT, which puts the knee at 6 and keeps the gaps between the most
# selective colleges as they are. The raw scores at or below the knee are spread
# over 0 to 6 in proportion, the lowest raw score of any college being 0.
SCORE_KNEE, SCORE_SHIFT = 1.09, 4.91


def scaled_score(raw):
    """The 0 to 10 score of a raw one from `selectivity_score`."""
    if raw > SCORE_KNEE:
        return raw + SCORE_SHIFT
    lowest = lowest_raw_score()
    return max((SCORE_KNEE + SCORE_SHIFT) * (raw - lowest) / (SCORE_KNEE - lowest), 0.0)


@functools.cache
def lowest_raw_score():
    return min(s[3] for s in raw_selectivity_scores(acceptance_order()).values())


def selectivity_scores(rows):
    """{unitid: (adjusted acceptance %, SAT top share %, imputed, score)} for
    every college with an acceptance rate and an RD yield, the score on the
    0 to 10 scale. See `selectivity`."""
    return {unitid: (*s[:3], scaled_score(s[3])) for unitid, s in raw_selectivity_scores(rows).items()}


def raw_selectivity_scores(rows):
    """`selectivity_scores` with the raw score, before `scaled_score`."""
    top_share = national_sat_top_share()
    round_factor, residency_factor = round_class_factor(), residency_class_factor()
    medians = published_medians()
    inputs = []
    for r in rows:
        y = rd_yield(r)
        if y is None or y <= 0 or r["acceptance"] is None or r["acceptance"] * 100 <= 0:
            continue
        acceptance = r["acceptance"] * 100 / 100.0
        acceptance *= round_factor.get(r["unitid"], 1.0)
        if r["public"]:
            acceptance *= residency_factor.get(r["unitid"], 1.0)
        acceptance = min(acceptance / (1.0 - test_optional_applicant_drop(r["policy"], r["submit"])), 1.0)
        sat = medians.get(r["unitid"])
        if r["sat_p25"] is not None and r["sat_p75"] is not None and r["submit"] is not None and r["submit"] < 100:
            inferred = inferred_quartiles(r["sat_p25"], r["sat_p75"], float(r["submit"]))
            if inferred:
                sat = inferred[1]
        inputs.append((r, acceptance, y / 100.0, top_share.get(sat)))
    reporting = [(r["grad6"], share) for r, _, _, share in inputs if r["grad6"] is not None and share is not None]
    grads = sorted(g for g, _ in reporting)
    shares = sorted((s for _, s in reporting), reverse=True)

    def impute(grad):
        i, n = bisect.bisect_right(grads, grad), len(grads)
        if i == 0:
            return shares[0]
        if i == n:
            return shares[n - 1]
        return shares[i - 1] + (grad - grads[i - 1]) / (grads[i] - grads[i - 1]) * (shares[i] - shares[i - 1])

    out = {}
    for r, acceptance, y, share in inputs:
        imputed = share is None
        if imputed:
            if r["grad6"] is None or not grads:
                continue
            share = impute(r["grad6"])
        out[r["unitid"]] = (acceptance * 100.0, share, imputed, selectivity_score(acceptance, y, share / 100.0))
    return out


def residency_acceptance():
    """{unitid: (domestic, international, in-state, out-of-state) acceptance
    rates in percent}. Each residency's applied and admitted counts come from
    the newest year publishing both. A residency without counts takes the
    published regular-decision rate, but only when those rates differ by
    residency: one rate repeated is the overall rate, not a breakdown."""
    groups = [("applied_in_state", "admitted_in_state", "regular_decision_in_state_acceptance_rate"),
              ("applied_out_of_state", "admitted_out_of_state", "regular_decision_out_of_state_acceptance_rate"),
              ("applied_international", "admitted_international", "regular_decision_intl_acceptance_rate")]
    counts, rd_rates = {}, {}
    for g, (applied, admitted, rd_rate) in enumerate(groups):
        for unitid, (a, d) in selectivity_columns([applied, admitted], [applied, admitted]).items():
            if a is not None and d is not None:
                counts.setdefault(unitid, [None] * 3)[g] = (a, d)
        for unitid, (rate,) in selectivity_columns([rd_rate], [rd_rate]).items():
            if rate is not None:
                rd_rates.setdefault(unitid, [None] * 3)[g] = rate
    out = {}
    for unitid in counts.keys() | rd_rates.keys():
        c, rates = counts.get(unitid, [None] * 3), rd_rates.get(unitid, [None] * 3)
        published = [r for r in rates if r is not None]
        discriminated = any(r != published[0] for r in published[1:])

        def group(i):
            pct = ratio_pct(*c[i]) if c[i] else None
            if pct is None and rates[i] is not None and discriminated:
                pct = rates[i] * 100.0
            return pct

        domestic = ratio_pct(c[0][0] + c[1][0], c[0][1] + c[1][1]) if c[0] and c[1] else None
        out[unitid] = (domestic, group(2), group(0), group(1))
    return out


def selectivity(out_dir):
    """Every college, most selective first.

    Score = `scaled_score` of the raw score, which is -log10(SAT odds * (adjusted acceptance^2 / RD yield)^weight), with
    acceptance and yield as fractions and the bracket capped at 12. SAT odds
    are s / (1 - s), s being the share of national SAT takers above the
    college's inferred whole-class SAT median (the published median where
    every enrolled student submitted or the submit share is unknown); the
    weight is (1 - 2s)^2, floored at 0.

    The adjusted acceptance rate is the published rate times the round factor,
    at public universities times the residency factor, divided by 1 minus the
    test-optional applicant drop, capped at 100%. A college with no SAT median
    takes the SAT share found at the same position among the SAT-reporting
    colleges as its six-year graduation rate holds among theirs.

    Colleges with a score come first, highest first. The rest (no acceptance
    rate, no RD yield, or neither SAT figures nor a graduation rate) follow by
    acceptance rate ascending, blanks last, then full name; ties in score keep
    that order too."""
    rows = acceptance_order()
    scores = selectivity_scores(rows)
    residency = residency_acceptance()
    out = []
    for r in rows:
        pct = None if r["acceptance"] is None else r["acceptance"] * 100
        y = rd_yield(r)
        row = {"unitid": r["unitid"], "accept": label(pct), "yield": y,
               "acceptyield": round(pct * pct / y, 2) if pct is not None and y is not None and y > 0 else None}
        row.update(zip(("accdom", "accintl", "accin", "accout"), map(label, residency.get(r["unitid"], [None] * 4))))
        if r["unitid"] in scores:
            adjusted, share, imputed, score = scores[r["unitid"]]
            row.update(adjaccept=round(adjusted, 1), sattop=round(share, 1), sattopimputed=int(imputed),
                       selscore=round(score, 2), score=score)
        out.append(row)
    out.sort(key=lambda row: -row.get("score", -math.inf))
    write_ranking(out_dir, "admissions/selectivity",
                  ["accept", "accdom", "accintl", "accin", "accout", "yield", "acceptyield", "adjaccept",
                   "sattop", "sattopimputed", "selscore"], out)


# ---------------------------------------------------------------- yield

def yield_shares():
    """{unitid: (non-ED, in-state, out-of-state, international) yields in
    percent}, from the newest year publishing total and regular-decision
    admits and enrollees. Zero and negative yields are blank."""
    cols = ["admitted_total", "enrolled_total", "regular_decision_admitted", "regular_decision_enrolled",
            "early_decision_applications",
            "applied_in_state", "applied_out_of_state", "applied_international",
            "admitted_in_state", "admitted_out_of_state", "admitted_international",
            "enrolled_in_state", "enrolled_out_of_state", "enrolled_international",
            "early_decision_in_state_acceptance_rate", "early_decision_out_of_state_acceptance_rate",
            "early_decision_intl_acceptance_rate"]

    def yield_rate(admitted, enrolled):
        pct = ratio_pct(admitted, enrolled)
        return pct if pct is not None and pct > 0 else None

    out = {}
    for unitid, p in selectivity_columns(cols, cols[:4]).items():
        admitted, enrolled, rd_admitted, rd_enrolled = p[:4]
        non_ed = yield_rate(rd_admitted, rd_enrolled) if rd_admitted is not None and rd_enrolled is not None else None
        # ED admits and enrollees: the totals less the regular-decision counts.
        ed = admitted - rd_admitted if admitted is not None and rd_admitted is not None else None
        ed_enrolled = enrolled - rd_enrolled if enrolled is not None and rd_enrolled is not None else None
        ed_by_residency = None
        if ed is not None and ed <= 0:
            ed_by_residency = [(0.0, 0.0)] * 3
        elif ed is not None and ed_enrolled is not None and None not in (p[4], *p[5:8], *p[14:17]):
            applied = p[5] + p[6] + p[7]
            estimates = [p[4] * p[5 + i] / applied * p[14 + i] for i in range(3)]
            estimated = estimates[0] + estimates[1] + estimates[2]
            if estimated > 0:
                ed_by_residency = [(v * ed / estimated, v * ed / estimated * ed_enrolled / ed) for v in estimates]
        by_residency = [None] * 3
        if ed_by_residency:
            for i, (ed_admits, ed_enrollees) in enumerate(ed_by_residency):
                if p[8 + i] is not None and p[11 + i] is not None:
                    by_residency[i] = yield_rate(p[8 + i] - ed_admits, p[11 + i] - ed_enrollees)
        out[unitid] = (non_ed, *by_residency)
    return out


def yield_ranking(out_dir):
    """Every college that does not admit everyone (acceptance rate rounding
    to 100%), by yield among regular-decision admits (RD enrolled / RD
    admitted), highest first, colleges without one last; ties by full name.

    The residency yields remove early-decision admits, which are not published
    by residency: ED applications are split by the applicant residency mix,
    multiplied by each residency's ED acceptance rate and scaled to the actual
    ED admit count (total admits less RD admits); ED enrollees are those
    admits times the ED yield. `yield` is the RD yield of the other rankings."""
    yields = yield_shares()
    out = []
    for r in college_rows():
        if r["acceptance_whole"] == 100:
            continue
        shares = yields.get(r["unitid"], [None] * 4)
        row = dict(zip(("ynoned", "yin", "yout", "yintl"), map(label, shares)))
        out.append({**row, "unitid": r["unitid"], "yield": rd_yield(r), "sort": shares[0], "full_name": r["full_name"]})
    out.sort(key=lambda row: (row["sort"] is None, -(row["sort"] or 0), row["full_name"]))
    write_ranking(out_dir, "admissions/yield", ["ynoned", "yin", "yout", "yintl", "yield"], out)


# ---------------------------------------------------------------- early decision

@functools.cache
def ed_rates():
    """{unitid: (ED rate, RD rate, RD enrollees, ED admits, total enrollees)}
    for every college publishing an ED rate and a positive RD rate; the three
    counts may be None.

    Figures come from the newest year publishing the ED and RD acceptance
    rates, RD enrollees, ED admits and total enrollees. Where that year
    estimates unhooked ED rates (legacy, recruited-athlete, faculty-related
    and Questbridge applicants removed) for in-state and out-of-state
    applicants, the ED rate is scaled by the unhooked over the published
    residency-weighted ED rate, international applicants staying at their
    published rate. The weights are applicant counts by residency, or the
    residency shares where counts are missing."""
    cols = ["early_decision_acceptance_rate", "regular_decision_acceptance_rate",
            "early_decision_in_state_acceptance_rate", "early_decision_out_of_state_acceptance_rate",
            "early_decision_intl_acceptance_rate",
            "estimated_unhooked_in_state_ed_acceptance_rate", "estimated_unhooked_out_of_state_ed_acceptance_rate",
            "applied_in_state", "applied_out_of_state", "applied_international",
            "in_state_pct", "out_of_state_pct", "intl_pct",
            "regular_decision_enrolled", "early_decision_admitted", "enrolled_total"]
    out = {}
    for unitid, p in selectivity_columns(cols, [cols[0], cols[1], cols[13], cols[14], cols[15]]).items():
        ed_rate, rd_rate = p[0], p[1]
        if ed_rate is None or rd_rate is None or rd_rate <= 0:
            continue
        weights = p[7:10] if None not in p[7:10] else p[10:13]
        if None not in p[2:7] and None not in weights:
            hooked = weights[0] * p[2] + weights[1] * p[3] + weights[2] * p[4]
            unhooked = weights[0] * p[5] + weights[1] * p[6] + weights[2] * p[4]
            if hooked > 0:
                ed_rate = ed_rate * unhooked / hooked
        out[unitid] = (ed_rate, rd_rate, p[13], p[14], p[15])
    return out


def too_late_decision(out_dir):
    """Every college with early-decision admits (restrictive early action
    rounds are recorded in the same columns), by ED advantage: the ED/RD
    acceptance-rate ratio times ED admits over RD enrollees, every ED admit
    taken to enroll. Highest first, ties by full name. The rates are those of
    `ed_rates`."""
    rates = ed_rates()
    out = []
    for r in college_rows():
        p = rates.get(r["unitid"])
        if p is None or None in p:
            continue
        ed_rate, rd_rate, rd_enrolled, ed_admitted, enrolled = p
        if ed_admitted <= 0 or enrolled <= 0 or rd_enrolled <= 0:
            continue
        ratio, enrol_ratio = ed_rate / rd_rate, ed_admitted / rd_enrolled
        out.append({"unitid": r["unitid"], "full_name": r["full_name"], "advantage": ratio * enrol_ratio,
                    "edshare": round(ed_admitted / enrolled * 100, 1), "edrate": round(ed_rate * 100, 1),
                    "rdrate": round(rd_rate * 100, 1), "edrd": round(ratio, 2), "edenrol": round(enrol_ratio, 2),
                    "edadv": round(ratio * enrol_ratio, 2)})
    out.sort(key=lambda row: (-row["advantage"], row["full_name"]))
    write_ranking(out_dir, "admissions/early-decision-advantage",
                  ["edshare", "edrate", "rdrate", "edrd", "edenrol", "edadv"], out)


# ---------------------------------------------------------------- sex advantage, waiting list

def sex_advantage(out_dir):
    """Every college reporting at least 100 applicants and at least one admit
    of each sex, by the favored sex's acceptance rate over the other's,
    largest first, ties by full name."""
    data = by_unitid("colleges/colleges_sex_admissions.tsv")
    out = []
    for r in college_rows():
        d = data.get(r["unitid"])
        if d is None:
            continue
        applied_men, applied_women = num(d["applied_men"]), num(d["applied_women"])
        admitted_men, admitted_women = num(d["admitted_men"]), num(d["admitted_women"])
        if None in (applied_men, applied_women, admitted_men, admitted_women):
            continue
        if applied_men < 100 or applied_women < 100 or admitted_men <= 0 or admitted_women <= 0:
            continue
        accept_men, accept_women = admitted_men / applied_men * 100, admitted_women / applied_women * 100
        men_over_women = accept_men / accept_women
        advantage = max(men_over_women, 1 / men_over_women)
        enrolled_men, enrolled_women = num(d["enrolled_men"]), num(d["enrolled_women"])
        out.append({
            "unitid": r["unitid"], "full_name": r["full_name"], "advantage": advantage,
            "appmen": int(applied_men), "appwomen": int(applied_women),
            "womenapp": round(applied_women / (applied_men + applied_women) * 100, 1),
            "accmen": round(accept_men, 1), "accwomen": round(accept_women, 1),
            "yieldmen": None if enrolled_men is None else round(enrolled_men / admitted_men * 100, 1),
            "yieldwomen": None if enrolled_women is None else round(enrolled_women / admitted_women * 100, 1),
            "menwomen": round(men_over_women, 2), "favored": "Men" if men_over_women >= 1 else "Women",
            "sexadv": round(advantage, 2)})
    out.sort(key=lambda row: (-row["advantage"], row["full_name"]))
    write_ranking(out_dir, "admissions/acceptance-gap-by-sex",
                  ["appmen", "appwomen", "womenapp", "accmen", "accwomen", "yieldmen", "yieldwomen",
                   "menwomen", "favored", "sexadv"], out)


def waitlist(out_dir):
    """Every college whose latest waiting-list year (the newest of Fall 2025
    to Fall 2021 reporting offered, accepting and admitted counts) has a
    positive offered count and at least 50 students accepting a place.
    Smallest share of those students admitted first, then most left waiting,
    then full name."""
    data = by_unitid("colleges/colleges_waitlist.tsv")
    out = []
    for r in college_rows():
        d = data.get(r["unitid"])
        if d is None:
            continue
        years = [[num(d[f"waitlist_{k}_{y}"]) for k in ("offered", "accepted", "admitted")]
                 for y in (2025, 2024, 2023, 2022, 2021)]
        counts = next((c for c in years if None not in c), None)
        if counts is None or counts[0] <= 0 or counts[1] < 50:
            continue
        offered, accepted, admitted = counts
        out.append({
            "unitid": r["unitid"], "full_name": r["full_name"], "sort": admitted / accepted * 100,
            "wloffered": int(offered), "wlaccepted": int(accepted),
            "wlpctacc": round(accepted / offered * 100, 1), "wladmitted": int(admitted),
            "wlpctadm": round(admitted / accepted * 100, 1), "wlleft": int(max(accepted - admitted, 0.0)),
            "wlclass": round(offered / r["enrolled"] * 100, 1) if r["enrolled"] and r["enrolled"] > 0 else None})
    out.sort(key=lambda row: (row["sort"], -row["wlleft"], row["full_name"]))
    write_ranking(out_dir, "admissions/waitlist-admission",
                  ["wloffered", "wlaccepted", "wlpctacc", "wladmitted", "wlpctadm", "wlleft", "wlclass"], out)


# ---------------------------------------------------------------- inferred SAT

def inferred_sat(out_dir):
    """Every college with published SAT quartiles, a submit share and a
    published-distribution median, by inferred whole-class median, highest
    first, then inferred 25th percentile, then full name. Where every enrolled
    student submitted, the inferred figures are the published ones (quartiles
    rounded to the nearest 10); otherwise see `inferred_quartiles`, and a
    college whose range it cannot use is left out."""
    medians = published_medians()
    policies = {"required": "Required", "optional": "Optional", "blind": "Blind"}
    out = []
    for r in college_rows():
        p25, p75, submit, median = r["sat_p25"], r["sat_p75"], r["submit"], medians.get(r["unitid"])
        if p25 is None or p75 is None or submit is None or median is None:
            continue
        if submit >= 100:
            inferred = (half_up(p25 / 10) * 10, median, half_up(p75 / 10) * 10)
        else:
            inferred = inferred_quartiles(p25, p75, float(submit))
            if inferred is None:
                continue
        out.append({"unitid": r["unitid"], "full_name": r["full_name"],
                    "psat25": p25, "psat50": median, "psat75": p75, "psubmit": submit,
                    "policy": policies.get(r["policy"], "—"),
                    "inf25": inferred[0], "inf50": inferred[1], "inf75": inferred[2], "gap": median - inferred[1]})
    out.sort(key=lambda row: (-row["inf50"], -row["inf25"], row["full_name"]))
    write_ranking(out_dir, "admissions/inferred-sat-median",
                  ["psat25", "psat50", "psat75", "psubmit", "policy", "inf25", "inf50", "inf75", "gap"], out)


# ---------------------------------------------------------------- other rankings

def usnews_history():
    """{unitid: US News position and top-N columns}. A period's position is
    the college's place (1 is best, ties share a place) when colleges are
    ordered by average published rank over the period; 2020-2027 orders by
    median rank, then average. Unranked editions are ignored. The top-N
    columns count editions of the last 30 years at or inside the cutoff."""
    rows = read_tsv("colleges/colleges_usnews.tsv")
    years = [c for c in rows[0] if integer(c) is not None]
    last_year = max(map(int, years))
    ranks = {int(r["unitid"]): [(int(y), integer(r[y])) for y in years if integer(r[y]) is not None] for r in rows}
    out = {unitid: {} for unitid in ranks}
    for column, lo, hi in (("usn80", 1980, 1999), ("usn00", 2000, 2009), ("usn10", 2010, 2019), ("usn20", 2020, 2027)):
        scores = []
        for unitid, ranked in ranks.items():
            period = sorted(v for y, v in ranked if lo <= y <= hi)
            if period:
                n = len(period)
                average = sum(period) / n
                median = (period[(n - 1) // 2] + period[n // 2]) / 2
                scores.append(((median if lo == 2020 else average, average), unitid))
        scores.sort(key=lambda s: s[0])
        for i, (score, unitid) in enumerate(scores):
            position = i + 1 if i == 0 or score != scores[i - 1][0] else position
            out[unitid][column] = position
    for unitid, ranked in ranks.items():
        for column, cut in (("top25", 25), ("top50", 50), ("top75", 75)):
            out[unitid][column] = sum(1 for y, v in ranked if y > last_year - 30 and v <= cut)
    return out


def everyone_else(out_dir):
    """Not a ranking: every college in the US News history or in
    colleges_other_rankings.tsv, in full-name order with no rank. The US News
    columns come from `usnews_history`; the other columns are the publishers'
    ranks and the composite position as colleges_other_rankings.tsv holds them."""
    history = usnews_history()
    other = by_unitid("colleges/colleges_other_rankings.tsv")
    columns = {"altcomposite": "composite", "altusnews": "usnews_2027", "altforbes": "forbes_2027",
               "altqs": "qs_2027", "altniche": "niche_2027", "alttime": "time_2026_2027",
               "altlinkedin": "linkedin_2026", "altthe": "times_higher_ed_2027", "altwsj": "wsj_college_pulse_2026"}
    out = []
    for r in sorted(college_rows(), key=lambda r: r["full_name"]):
        if r["unitid"] in history or r["unitid"] in other:
            row = {"unitid": r["unitid"], **history.get(r["unitid"], {})}
            if r["unitid"] in other:
                row.update((k, integer(other[r["unitid"]][c].strip())) for k, c in columns.items())
            out.append(row)
    write_ranking(out_dir, "admissions/other-publishers-rankings",
                  ["usn80", "usn00", "usn10", "usn20", "top25", "top50", "top75", *columns], out, ranked=False)


# ---------------------------------------------------------------- need-blind lists

def need_blind(out_dir, key, relpath):
    """A curated list: the colleges of `relpath` in its `rank` order."""
    names = {r["unitid"] for r in college_rows()}
    rows = sorted(read_tsv(relpath), key=lambda r: int(r["rank"]))
    write_ranking(out_dir, key, [], [{"unitid": int(r["unitid"])} for r in rows if int(r["unitid"]) in names])


def build(out_dir):
    selectivity(out_dir)
    yield_ranking(out_dir)
    too_late_decision(out_dir)
    sex_advantage(out_dir)
    waitlist(out_dir)
    inferred_sat(out_dir)
    everyone_else(out_dir)
    need_blind(out_dir, "admissions/need-blind-domestic", "colleges/colleges_need_blind_domestic.tsv")
    need_blind(out_dir, "admissions/need-blind-international",
               "colleges/colleges_need_blind_intl.tsv")
