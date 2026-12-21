#!/usr/bin/env python3
"""Fill the missing adj_earn_5yr values in data/degrees/degrees_earnings.tsv with a
random-forest model trained on every other column of data_processed/all_data_degrees.tsv.

Reads  data_processed/all_data_degrees.tsv   (run scripts/generate_all_data.py first)
Writes data/degrees/degrees_earnings.tsv with three appended columns:
    adj_earn_5yr_imputed     model prediction, on every row
    adj_earn_5yr_final       observed value where there is one, else the
                             prediction -- the column to actually use
    adj_earn_5yr_is_imputed  1 when adj_earn_5yr_final came from the model

and refreshes `inferred_earnings_5yr_msa` -- the column the site serves (see
src/refbuild.rs, which seeds university_schools.inferred_earnings_5yr from it)
-- to the same values.

Run scripts/rebuild_roi.py next so the ROI columns follow the new earnings,
then scripts/generate_all_data.py to carry it all into all_data_degrees.tsv.

The out-of-bag error printed is the honest estimate for rows that look like the
training rows. Rows needing imputation are systematically harder -- their
earnings were suppressed because the program is small -- so treat the OOB
numbers as a floor on the error of the filled values, not a description of it.

Usage:  python3 scripts/impute_adj_earnings.py
"""
import csv
import math
import sys

import numpy as np
from sklearn.ensemble import RandomForestRegressor

ALL_DATA = "data_processed/all_data_degrees.tsv"
# The master the app reads. `inferred_earnings_5yr_msa` -- the column the site
# serves -- is refreshed in place; the three model columns are appended.
EARNINGS_TSV = "data/degrees/degrees_earnings.tsv"
SITE_COL = "inferred_earnings_5yr_msa"
TARGET = "adj_earn_5yr"

# Columns that exist only when the target exists (same suppressed Scorecard
# cell), or that are the target restated. Feeding these in would leak.
LEAK_COLS = {
    TARGET, "adj_earn_5yr_imputed", "adj_earn_5yr_final", "adj_earn_5yr_is_imputed",
    "sc_earn_5yr", "sc_n_5yr", "sc_earn_4yr", "sc_n_4yr", "sc_earn_1yr", "sc_n_1yr",
    "earn_basis", "earn_ratio_to_5yr", "earn_ratio_source",
    "nominal_earn_5yr", "nominal_earn_n",
    # Prior per-program earnings. These look like ideal predictors and are not:
    # on rows with an observed target, inferred_earnings_5yr IS the Scorecard
    # figure the target was computed from (identical on 77% of them), while on
    # the rows to fill it can only be an estimate. Training on that mapping
    # scores an OOB R^2 of 0.985 and measures nothing but the copy. The ROI
    # columns are functions of the same figure, and the two ipeds_2024_* columns
    # come from the very record whose suppression defines the missingness (96%
    # present on observed rows, 2% on the rest).
    "inferred_earnings_5yr", "ipeds_2024_earn_5_year_p50", "ipeds_2024_employment",
    "roi_10_year_minus_opp_cost_in_state", "roi_10_year_minus_opp_cost_out_of_state",
    # This run's own output, fed back in by an earlier run: it IS the target.
    "inferred_earnings_5yr_msa",
}
# Free-text / identifier columns with no predictive content of their own.
DROP_COLS = {"university_name", "major_name", "school_name", "msa_name",
             "honors_college_name", "alias", "web_page"}
MAX_CATEGORY_LEVELS = 3000

N_TREES = 400
MIN_LEAF = 2
SEED = 0


def read_tsv(path):
    with open(path, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        return next(r), [row for row in r]


def build_matrix(header, rows):
    """(X, feature_names): numeric columns as-is, low-cardinality string columns
    ordinal-encoded, everything else dropped. Blanks become NaN, which the
    forest splits on natively."""
    cols, names = [], []
    for j, name in enumerate(header):
        if name in LEAK_COLS or name in DROP_COLS:
            continue
        vals = [r[j] if j < len(r) else "" for r in rows]
        nonblank = [v for v in vals if v.strip()]
        if not nonblank:
            continue
        parsed, ok = [], 0
        for v in vals:
            v = v.strip()
            if not v:
                parsed.append(math.nan)
                continue
            try:
                parsed.append(float(v))
                ok += 1
            except ValueError:
                parsed.append(math.nan)
        if ok >= 0.5 * len(nonblank):
            cols.append(parsed)
            names.append(name)
            continue
        levels = {v: i for i, v in enumerate(sorted(set(nonblank)))}
        if len(levels) > MAX_CATEGORY_LEVELS:
            continue
        cols.append([levels[v.strip()] if v.strip() else math.nan for v in vals])
        names.append(name)
    return np.array(cols, dtype=np.float64).T, names


def main():
    header, rows = read_tsv(ALL_DATA)
    idx = {c: i for i, c in enumerate(header)}
    if TARGET not in idx:
        sys.exit(f"{ALL_DATA} has no `{TARGET}` column -- run "
                 f"scripts/build_major_earnings_new.py and "
                 f"scripts/generate_all_data.py first")

    y = np.array([float(r[idx[TARGET]]) if r[idx[TARGET]].strip() else math.nan
                  for r in rows])
    X, names = build_matrix(header, rows)
    known = ~np.isnan(y)
    print(f"{len(rows)} programs, {len(names)} features, "
          f"{known.sum()} with an observed {TARGET} "
          f"({known.mean():.1%}), {(~known).sum()} to fill")

    # A feature that is far more often present on observed rows than on the ones
    # being filled is a candidate leak: it tends to come from the same record
    # whose suppression created the gap. Reported, not dropped automatically.
    present = ~np.isnan(X)
    gap = present[known].mean(axis=0) - present[~known].mean(axis=0)
    worst = np.argsort(gap)[::-1][:5]
    if gap[worst[0]] > 0.3:
        print("\nWARNING -- features much better populated on observed rows:")
        for i in worst:
            if gap[i] > 0.3:
                print(f"  {names[i]:34s} observed {present[known][:, i].mean():.0%} "
                      f"vs to-fill {present[~known][:, i].mean():.0%}")

    forest = RandomForestRegressor(
        n_estimators=N_TREES, min_samples_leaf=MIN_LEAF, oob_score=True,
        n_jobs=-1, random_state=SEED,
    )
    forest.fit(X[known], y[known])

    oob = forest.oob_prediction_
    truth = y[known]
    resid = oob - truth
    rmse = math.sqrt(float(np.mean(resid ** 2)))
    mae = float(np.mean(np.abs(resid)))
    mape = float(np.mean(np.abs(resid) / truth))
    print("\nOut-of-bag error")
    print(f"  OOB R^2   {forest.oob_score_:.4f}")
    print(f"  OOB RMSE  ${rmse:,.0f}")
    print(f"  OOB MAE   ${mae:,.0f}")
    print(f"  OOB MAPE  {mape:.1%}   (mean observed ${truth.mean():,.0f})")

    print("\nTop predictors")
    for i in np.argsort(forest.feature_importances_)[::-1][:15]:
        print(f"  {names[i]:34s} {forest.feature_importances_[i]:.4f}")

    pred = forest.predict(X)
    final = np.where(known, y, pred)

    # Append the three columns to the earnings master, matched by row order.
    e_header, e_rows = read_tsv(EARNINGS_TSV)
    if len(e_rows) != len(rows):
        sys.exit(f"{EARNINGS_TSV} has {len(e_rows)} rows but {ALL_DATA} has {len(rows)}")
    # all_data_degrees.tsv is re-sorted, so map back on the key columns.
    key = lambda r, ix: (r[ix["unitid"]], r[ix["cip_code"]],
                         r[ix["major_name"]], r[ix["major_category"]])
    by_key = {key(r, idx): i for i, r in enumerate(rows)}
    e_idx = {c: i for i, c in enumerate(e_header)}
    if len(by_key) != len(rows):
        sys.exit("all_data_degrees.tsv keys are not unique")

    new = ["adj_earn_5yr_imputed", "adj_earn_5yr_final", "adj_earn_5yr_is_imputed"]
    keep = [i for i, c in enumerate(e_header) if c not in new]
    site_at = e_idx[SITE_COL]
    out = []
    for r in e_rows:
        i = by_key[key(r, e_idx)]
        row = [r[k] for k in keep]
        # The site's column and the model's own output are the same number.
        row[keep.index(site_at)] = str(round(final[i]))
        out.append(row + [str(round(pred[i])), str(round(final[i])),
                          "0" if known[i] else "1"])

    with open(EARNINGS_TSV, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow([e_header[k] for k in keep] + new)
        w.writerows(out)
    print(f"\nWrote {EARNINGS_TSV}: filled {(~known).sum()} of {len(rows)} rows, "
          f"{SITE_COL} refreshed on all {len(out)}")


if __name__ == "__main__":
    main()
