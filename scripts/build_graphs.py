#!/usr/bin/env python3
"""Draw the graphs in graphs/ from data and rankings, in the FiveThirtyEight style.

    uv run scripts/build_graphs.py              # writes graphs/*.png
    uv run scripts/build_graphs.py --out /tmp/x # write somewhere else

Each graph is a line per selectivity band, 2011 to 2024. A college's band is
its rank in rankings/admissions/selectivity.tsv, the same in every year, so
rebuild the rankings first. A band's average is the unweighted mean over its
colleges that have a figure in every year: it moves when colleges change, not
when a different set of colleges reports. The lines show the percent change
in that average since 2011, so every line starts at 0.
"""
# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib", "polars"]
# ///
import argparse
import csv
import os
import sys
from statistics import fmean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import polars as pl
from matplotlib import font_manager

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rankings.common import ROOT, by_unitid, num

YEARS = range(2011, 2025)

# (label, first rank, last rank, color). The colors are matplotlib's
# "fivethirtyeight" cycle plus a brown, nudged so that neighbors stay apart for
# color-blind readers on the gray background.
BANDS = [
    ("Top 1–20", 1, 20, "#fc4f30"),
    ("21–50", 21, 50, "#a0522d"),
    ("51–75", 51, 75, "#dfa62f"),
    ("76–100", 76, 100, "#5f9a38"),
    ("101–200", 101, 200, "#2a93cc"),
    ("201+", 201, None, "#8d3b8a"),
]

BACKGROUND, GRID, INK, MUTED = "#f0f0f0", "#cbcbcb", "#3c3c3c", "#6e6e6e"
FONTS = ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"]


# ---------------------------------------------------------------- data

def ipeds_totals():
    """{unitid: {year: (applied, admitted, enrolled)}} from IPEDS, leaving out
    the years without applicants or admits. `enrolled` may be None."""
    frame = pl.read_parquet(os.path.join(ROOT, "data/other/trends/adm_combined.parquet"))
    out = {}
    for row in frame.iter_rows(named=True):
        years = {y: tuple(row[f"{v}_{y}"] for v in ("APPLCN", "ADMSSN", "ENRLT")) for y in YEARS}
        out[row["UNITID"]] = {y: t for y, t in years.items() if t[0] and t[1]}
    return out


def acceptance_rates(totals):
    """{unitid: {year: admitted / applied, percent}}."""
    return {u: {y: admitted / applied * 100 for y, (applied, admitted, _) in years.items()}
            for u, years in totals.items()}


def regular_decision_yields(totals):
    """{unitid: {year: RD yield, percent}}: (enrolled - ED admits) / (admitted -
    ED admits), every ED admit taken to enroll, as in the rankings.

    A year whose ED count is not known is left out, never read as zero. That
    includes every year of a college that has early decision or restrictive
    early action today but no row in colleges_ed_historic.tsv. Other colleges
    without a row are taken to have had no early round. A result outside
    0-100% means the two sources disagree and is left out too."""
    history = by_unitid("colleges/colleges_ed_historic.tsv")
    rounds = by_unitid("colleges/colleges_applications.tsv")
    early = ["has_restrictive_early_action", "has_early_decision_0", "has_early_decision_1", "has_early_decision_2"]
    out = {}
    for u, years in totals.items():
        if u not in history and (u not in rounds or any(rounds[u][c] == "true" for c in early)):
            continue
        out[u] = {}
        for y, (_, admitted, enrolled) in years.items():
            ed = num(history[u][f"ed_admitted_{y}"]) if u in history else 0
            if ed is None or enrolled is None or admitted <= ed:
                continue
            rate = (enrolled - ed) / (admitted - ed) * 100
            if 0 < rate <= 100:
                out[u][y] = rate
    return out


def band_means(rates):
    """[(label, color, colleges in the mean, [mean per year])] for each band."""
    with open(os.path.join(ROOT, "rankings/admissions/selectivity.tsv"), newline="") as f:
        ranks = {int(r["unitid"]): int(r["rank"]) for r in csv.DictReader(f, delimiter="\t")}
    out = []
    for label, first, last, color in BANDS:
        panel = [rates[u] for u, rank in ranks.items()
                 if first <= rank <= (last or rank) and len(rates.get(u, ())) == len(YEARS)]
        out.append((label, color, len(panel), [fmean(r[y] for r in panel) for y in YEARS]))
    return out


# ---------------------------------------------------------------- drawing

def spread(values, gap):
    """The values moved as little as needed to sit at least `gap` apart."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    groups = []     # [center, members], each group laid out evenly around its center
    for i in order:
        groups.append([values[i], [i]])
        while len(groups) > 1 and (groups[-1][0] - groups[-2][0]
                                   < gap * (len(groups[-1][1]) + len(groups[-2][1])) / 2):
            _, members = groups.pop()
            members = groups[-1][1] + members
            groups[-1] = [fmean(values[m] for m in members), members]
    out = list(values)
    for center, members in groups:
        for k, m in enumerate(members):
            out[m] = center + (k - (len(members) - 1) / 2) * gap
    return out


def signed(value):
    """A whole number with its sign, and a true minus: +17, −50, 0."""
    return f"{value:+.0f}".replace("-", "−") if round(value) else "0"


def line_graph(path, title, subtitle, note, source, lines, bottom, top, step):
    """One line per band showing the percent change from its first value, named
    at its right end, on a y axis from `bottom` to `top` percent."""
    fig = plt.figure(figsize=(10, 7.4), facecolor=BACKGROUND)
    ax = fig.add_axes([0.082, 0.19, 0.738, 0.62], facecolor=BACKGROUND)
    first, last = YEARS[0], YEARS[-1]
    ticks = range(bottom, top + 1, step)

    ax.set_xlim(first - 0.3, last + 0.15)
    ax.set_ylim(bottom, top)
    ax.set_yticks(ticks, [signed(v) + ("%" if v == top else "") for v in ticks])
    ax.set_xticks(list(YEARS), [str(y) if y == first else f"’{y % 100}" for y in YEARS])
    ax.tick_params(length=0, labelsize=13, labelcolor=MUTED, pad=8)
    ax.grid(axis="y", color=GRID, linewidth=1, clip_on=False)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    # The heavy line marks no change since 2011.
    ax.axhline(0, color=INK, linewidth=2.5, clip_on=False, zorder=1.5)

    changes = [[(v / values[0] - 1) * 100 for v in values] for *_, values in lines]
    label_ys = spread([values[-1] for values in changes], (top - bottom) * 0.052)
    text = {"color": INK, "fontsize": 13, "va": "center_baseline"}
    for (label, color, *_), values, label_y in zip(lines, changes, label_ys):
        ax.plot(list(YEARS), values, color=color, linewidth=3.5, solid_capstyle="round", solid_joinstyle="round")
        ax.plot(last, values[-1], "o", color=color, markersize=9, markeredgecolor=BACKGROUND, markeredgewidth=1.5,
                clip_on=False, zorder=5)
        ax.plot([last + 0.17, last + 0.5], [values[-1], label_y], color=color, linewidth=1.5, clip_on=False)
        ax.text(last + 0.6, label_y, label, fontweight="bold", **text)
        ax.text(last + 2.95, label_y, signed(values[-1]) + "%", ha="right", **text)
    ax.plot(first, 0, "o", color=INK, markersize=9, markeredgecolor=BACKGROUND, markeredgewidth=1.5, zorder=5)

    fig.text(0.025, 0.945, title, color=INK, fontsize=22, fontweight="bold", va="center")
    fig.text(0.025, 0.9, subtitle, color=INK, fontsize=14, va="top", linespacing=1.35)
    fig.text(0.025, 0.12, note, color=MUTED, fontsize=9.5, va="top", linespacing=1.4)
    fig.add_artist(plt.Line2D([0.025, 0.975], [0.043, 0.043], color=GRID, linewidth=1))
    fig.text(0.025, 0.022, "ALLRANKINGSAREWRONG", color=MUTED, fontsize=9, va="center")
    fig.text(0.975, 0.022, source, color=MUTED, fontsize=9, va="center", ha="right")

    fig.savefig(path, dpi=200, facecolor=BACKGROUND)
    plt.close(fig)
    print(f"wrote {path}")
    for (label, _, count, values), change in zip(lines, changes):
        print(f"  {label:9} {count:4} colleges  {values[0]:.1f}% to {values[-1]:.1f}%  "
              + " ".join(f"{v:+5.1f}" for v in change))


def bases(lines):
    """Each band's 2011 average and number of colleges, for the note."""
    *head, tail = [f"{values[0]:.0f}% for {label.lower()} ({count} colleges)" if i == 0
                   else f"{values[0]:.0f}% for {label} ({count})"
                   for i, (label, _, count, values) in enumerate(lines)]
    return ", ".join(head) + " and " + tail


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=os.path.join(ROOT, "graphs"))
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    installed = set(font_manager.get_font_names())
    plt.rcParams["font.family"] = [f for f in FONTS if f in installed]

    # The titles and notes state what the lines show; reread them when the data changes.
    totals = ipeds_totals()
    lines = band_means(acceptance_rates(totals))
    line_graph(
        os.path.join(args.out, "acceptance-rate-by-selectivity.png"),
        "Top colleges got harder to get into. Most got easier.",
        "Percent change in average acceptance rate since fall 2011, by the college’s\n"
        "current selectivity rank",
        f"Fall 2011 averages: {bases(lines)}.\n"
        "Colleges keep their current rank group in every year. Averages count each college equally and include only colleges "
        "reporting every year.",
        "SOURCE: IPEDS", lines, bottom=-60, top=20, step=20)

    lines = band_means(regular_decision_yields(totals))
    line_graph(
        os.path.join(args.out, "regular-decision-yield-by-selectivity.png"),
        "Admitted students say yes less often, except at the top 50",
        "Percent change since fall 2011 in average regular decision yield (share of students admitted\n"
        "outside early decision who enroll), by the college’s current selectivity rank",
        f"Fall 2011 averages: {bases(lines)}.\n"
        "Colleges keep their current rank group in every year. Averages count each college equally. Left out for lack of complete early-round\n"
        f"history: {20 - lines[0][2]} of the top 20, including Harvard, Stanford, Yale and Princeton. Early decision admits are assumed to enroll.",
        "SOURCE: IPEDS; EARLY DECISION COUNTS COMPILED BY ALLRANKINGSAREWRONG",
        lines, bottom=-60, top=20, step=20)


if __name__ == "__main__":
    main()
