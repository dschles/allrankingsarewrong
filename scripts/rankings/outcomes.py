"""Outcomes rankings: earnings z-scores, success score, transfers,
graduation and retention."""
from .common import by_unitid, colleges, full_names, num, read_tsv, write_ranking
from .earnings import MACROS, category_macro, college_zscores, group_earnings, percentile_in


def earnings(out_dir, key, macro, earned):
    """Colleges with at least 50 degrees behind their earnings z-score for
    `macro` ("__all__" for the whole college), highest z-score first, then
    name. `earned` is {(unitid, macro): (earnings, degrees)}; the percentile
    ranks those earnings among all colleges with earnings in the macro,
    weighted by degrees."""
    names = full_names()
    percentile = percentile_in(earned, macro)
    rows = []
    for (unitid, m), (z, degrees) in college_zscores().items():
        if m == macro and degrees >= 50:
            dollars = earned[unitid, macro][0]
            rows.append({"unitid": unitid, "z": z, "earnings": dollars,
                         "earnpctl": round(percentile(dollars)), "earnz": round(z, 2)})
    rows.sort(key=lambda r: (-r["z"], names[r["unitid"]]))
    write_ranking(out_dir, key, ["earnings", "earnpctl", "earnz"], rows)


def most_likely_to_succeed(out_dir):
    """Every college with a success score and undergraduate enrollment above
    zero. Ranked by score per 1,000 undergraduates, highest first, then name."""
    names = full_names()
    undergrads = by_unitid("colleges/colleges_demographics.tsv")
    rows = []
    for unitid, r in by_unitid("colleges/colleges_success.tsv").items():
        score = num(r["success_score"])
        enrolled = num(undergrads.get(unitid, {}).get("undergrads"))
        if unitid not in colleges() or score is None or not enrolled or enrolled <= 0:
            continue
        rows.append({"unitid": unitid, "per1000": score / enrolled * 1000,
                     "success1000": round(score / enrolled * 1000, 1), "success": round(score),
                     "wiki": int(num(r["wiki"]) or 0), "founders": int(num(r["pitchbook_founders"]) or 0),
                     "billionaires": int(num(r["self_made_billionaires"]) or 0),
                     "ceos": int(num(r["fortune_500_ceo"]) or 0), "undergrads": int(enrolled)})
    rows.sort(key=lambda r: (-r["per1000"], names[r["unitid"]]))
    write_ranking(out_dir, "outcomes/alumni-success",
                  ["success1000", "success", "wiki", "founders", "billionaires", "ceos", "undergrads"], rows)


def retention(out_dir):
    """Three rankings from colleges_retention.tsv, each holding every college
    that has the ranked rate, with ties broken by name:
    transfer-out-rate by 4-year transfer-out rate, lowest first;
    four-year-graduation-rate by 4-year graduation rate, highest first, then the 6-year
    rate, highest first (a missing 6-year rate goes last);
    first-year-retention by first-year retention rate, highest first."""
    names = full_names()
    data = {u: {k: num(v) for k, v in r.items()} for u, r in by_unitid("colleges/colleges_retention.tsv").items()
            if u in colleges()}

    def pct(v):
        return None if v is None else round(v * 100, 1)

    def rows(column, order):
        picked = sorted((u for u, r in data.items() if r[column] is not None),
                        key=lambda u: order(data[u]) + (names[u],))
        return [{"unitid": u, "transfers": pct(data[u]["transfer_rate_4yr"]),
                 "grad4": pct(data[u]["completion_rate_4yr"]), "grad6": pct(data[u]["completion_rate_6yr"]),
                 "retention": pct(data[u]["retention_rate_ft"])} for u in picked]

    write_ranking(out_dir, "outcomes/transfer-out-rate", ["transfers"],
                  rows("transfer_rate_4yr", lambda r: (r["transfer_rate_4yr"],)))
    write_ranking(out_dir, "outcomes/four-year-graduation-rate", ["grad4", "grad6"],
                  rows("completion_rate_4yr", lambda r: (
                      -r["completion_rate_4yr"], r["completion_rate_6yr"] is None, -(r["completion_rate_6yr"] or 0))))
    write_ranking(out_dir, "outcomes/first-year-retention", ["retention"],
                  rows("retention_rate_ft", lambda r: (-r["retention_rate_ft"],)))


def build(out_dir):
    earnings(out_dir, "outcomes/earnings-global", "__all__", group_earnings(lambda p: "__all__"))
    by_macro = group_earnings(lambda p: category_macro().get(p["category"]))
    for macro in MACROS:
        earnings(out_dir, f"outcomes/earnings-{macro}", macro, by_macro)
    most_likely_to_succeed(out_dir)
    retention(out_dir)
