#!/usr/bin/env python3
"""Draw the graphs in graphs/ from data and rankings, in the FiveThirtyEight style.

    uv run scripts/build_graphs.py              # writes graphs/*.png and *.html
    uv run scripts/build_graphs.py --out /tmp/x # write somewhere else

Each PNG is a line per selectivity band, 2011 to 2024. A college's band is
its rank in rankings/admissions/selectivity.tsv, the same in every year, so
rebuild the rankings first. A band's average is the unweighted mean over its
colleges that have a figure in every year: it moves when colleges change, not
when a different set of colleges reports. The lines show the percent change
in that average since 2011, so every line starts at 0.

selectivity-vs-earnings.html is a page with one dot per college, selectivity
score against estimated earnings, that names the college under the pointer.
selectivity-vs-mix-adjusted-earnings.html is the same with earnings measured
against what the college's mix of majors pays nationally.
"""
# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib", "polars"]
# ///
import argparse
import csv
import json
import math
import os
import re
import sys
from html import escape
from collections import defaultdict
from statistics import fmean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import polars as pl
from matplotlib import font_manager

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rankings import admissions
from rankings import earnings as program_earnings
from rankings.common import ROOT, by_unitid, num, read_tsv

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


# ---------------------------------------------------------------- scatter

SCATTER_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>__TITLE__</title>
<style>
body { margin: 0; background: __BACKGROUND__; color: __INK__; font: 16px/1.4 Arial, Helvetica, "Liberation Sans", sans-serif; }
main { max-width: 1100px; margin: 0 auto; padding: 1.5rem 1.25rem 1rem; }
h1 { font-size: clamp(1.3rem, 3vw, 1.85rem); line-height: 1.2; margin: 0 0 .4rem; }
.subtitle { font-size: clamp(.95rem, 2vw, 1.15rem); margin: 0 0 1rem; max-width: 75ch; }
.plot { position: relative; }
svg { display: block; width: 100%; height: auto; overflow: visible; touch-action: pan-y; }
.grid { stroke: __GRID__; stroke-width: 1; }
.base { stroke: __INK__; stroke-width: 2.5; }
.tick { fill: __MUTED__; font-size: 15px; }
.axis { fill: __INK__; font-size: 15px; font-weight: bold; }
.dot { fill: __DOT__; fill-opacity: __OPACITY__; stroke: __EDGE__; stroke-width: .5; }
.dot.business, .dot.engineering, .dot.liberal, .dot.art { fill-opacity: .9; }
.dot.business, #mark.business { fill: __BUSINESS__; }
.dot.engineering, #mark.engineering { fill: __ENGINEERING__; }
.dot.liberal, #mark.liberal { fill: __LIBERAL__; }
.dot.art, #mark.art { fill: __ART__; }
.dot.faint, #mark.faint { fill: __FAINT__; }
.legend { display: flex; flex-wrap: wrap; gap: .3rem 1.4rem; margin: 0 0 .6rem; font-size: .9rem; }
.legend span::before { content: ''; display: inline-block; width: .65rem; height: .65rem; margin-right: .4rem; border-radius: 50%; background: __DOT__; }
.legend span.business::before { background: __BUSINESS__; }
.legend span.engineering::before { background: __ENGINEERING__; }
.legend span.liberal::before { background: __LIBERAL__; }
.legend span.art::before { background: __ART__; }
.legend span.faint::before { background: __FAINT__; }
.trend { stroke: __INK__; stroke-width: 2; stroke-dasharray: 7 5; pointer-events: none; }
#mark { fill: __DOT__; stroke: __INK__; stroke-width: 2; pointer-events: none; }
#tip { position: absolute; z-index: 1; pointer-events: none; background: #ffffff; border: 1px solid __GRID__; border-radius: 6px; padding: .4rem .6rem; font-size: .85rem; line-height: 1.35; white-space: nowrap; box-shadow: 0 4px 14px rgb(0 0 0 / .15); }
#tip strong { display: block; font-size: .95rem; }
#tip span { color: __MUTED__; }
.note { color: __MUTED__; font-size: .8rem; margin: .75rem 0 1rem; max-width: 110ch; }
footer { display: flex; justify-content: space-between; gap: 1rem; border-top: 1px solid __GRID__; padding-top: .6rem; color: __MUTED__; font-size: .75rem; }
</style>
</head>
<body>
<main>
    <h1>__TITLE__</h1>
    <p class="subtitle">__SUBTITLE__</p>
    __LEGEND__<div class="plot">
        <svg id="chart" viewBox="0 0 1000 620" role="img" aria-label="__SUBTITLE__"></svg>
        <div id="tip" hidden></div>
    </div>
    <p class="note">__NOTE__</p>
    <footer><span>ALLRANKINGSAREWRONG</span><span>__SOURCE__</span></footer>
</main>
<script>
// One entry per college: name, selectivity rank, selectivity score, earnings in dollars and,
// on the graph of earnings against major mix, the national average pay of its mix of majors.
// A school within a university has no rank; it ends with what its score was worked out from
// On that graph every row ends with its kind: 1 for a business school, 2 for an engineering,
// computer science or technology school, 3 for a liberal arts one, 4 for an art or music one, 0 for any other, whether a college or a school within one.
const colleges = __DATA__;
(function () {
    'use strict';
    const svg = document.getElementById('chart'), tip = document.getElementById('tip');
    const W = 1000, H = 620, left = 70, right = 985, top = 24, bottom = 548;
    // The x axis runs from the most selective score down to the least.
    const x0 = __X0__, x1 = __X1__, y0 = __Y0__, y1 = __Y1__;
    const x = v => left + (x0 - v) / (x0 - x1) * (right - left);
    const y = v => bottom - (v - y0) / (y1 - y0) * (bottom - top);
    const el = (tag, attrs, text) => {
        const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
        for (const key in attrs) node.setAttribute(key, attrs[key]);
        if (text !== undefined) node.textContent = text;
        return svg.appendChild(node);
    };
    // With a mix to compare against, the y value is the gap between the two and the heavy line is no gap.
    const gap = colleges[0][4] != null, minus = text => String(text).replace('-', '\u2212');
    const dollars = v => '$' + v.toLocaleString('en-US');
    for (let v = y0; v <= y1; v += __YSTEP__) {
        el('line', { class: v === (gap ? 0 : y0) ? 'base' : 'grid', x1: left, x2: right, y1: y(v), y2: y(v) });
        el('text', { class: 'tick', x: left - 10, y: y(v) + 5, 'text-anchor': 'end' },
            gap ? (v ? (v > 0 ? '+' : '\u2212') + (v === y1 ? '$' : '') + Math.abs(v) / 1000 + (v === y1 ? 'k' : '') : '0') : (v === y1 ? '$' : '') + v / 1000 + 'k');
    }
    for (let v = Math.floor(x0); v >= x1; v--) {
        el('text', { class: 'tick', x: x(v), y: bottom + 24, 'text-anchor': 'middle' }, minus(v));
    }
    el('text', { class: 'axis', x: left, y: bottom + 56 }, '\u2190 More selective');
    el('text', { class: 'tick', x: (left + right) / 2, y: bottom + 56, 'text-anchor': 'middle' }, 'Selectivity score');
    el('text', { class: 'axis', x: right, y: bottom + 56, 'text-anchor': 'end' }, 'Less selective \u2192');
    const points = colleges.map(([name, rank, score, earnings, mix, basis, group]) => ({ name, rank, score, earnings, mix, basis, group, cx: x(score), cy: y(gap ? earnings - mix : earnings) }));
    // Below the score `faint`, if there is one, a dot is light grey whatever its kind. The grey dots are
    // drawn first, then the dots of no kind, then the many liberal arts ones, and the other kinds last,
    // so that the few stay on top.
    const faint = __FAINT_BELOW__;
    const kind = p => faint !== null && p.score < faint ? 'faint' : ['', 'business', 'engineering', 'liberal', 'art'][p.group || 0];
    const layer = p => kind(p) === 'faint' ? 0 : !p.group ? 1 : p.group === 3 ? 2 : 3;
    points.slice().sort((a, b) => layer(a) - layer(b)).forEach(p =>
        el('circle', { class: ('dot ' + kind(p)).trim(), cx: p.cx.toFixed(1), cy: p.cy.toFixed(1), r: 2.75 }));
    // The least-squares line through all the dots, cut off where it leaves the plot.
    const n = points.length, mx = points.reduce((s, p) => s + p.cx, 0) / n, my = points.reduce((s, p) => s + p.cy, 0) / n;
    const slope = points.reduce((s, p) => s + (p.cx - mx) * (p.cy - my), 0) / points.reduce((s, p) => s + (p.cx - mx) ** 2, 0);
    const at = cx => my + slope * (cx - mx), back = cy => mx + (cy - my) / slope;
    const within = cx => at(cx) < top ? back(top) : at(cx) > bottom ? back(bottom) : cx;
    const from = within(left), to = within(right);
    el('line', { class: 'trend', x1: from.toFixed(1), y1: at(from).toFixed(1), x2: to.toFixed(1), y2: at(to).toFixed(1) });
    const mark = el('circle', { id: 'mark', r: 5.5, visibility: 'hidden' });

    // The nearest dot within reach of the pointer is the one named.
    const hide = () => { tip.hidden = true; mark.setAttribute('visibility', 'hidden'); };
    function show(event) {
        const box = svg.getBoundingClientRect(), scale = W / box.width;
        const px = (event.clientX - box.left) * scale, py = (event.clientY - box.top) * scale;
        let best = null, nearest = 24 * 24;
        for (const p of points) {
            const d = (p.cx - px) ** 2 + (p.cy - py) ** 2;
            if (d < nearest) { nearest = d; best = p; }
        }
        if (!best) { hide(); return; }
        mark.setAttribute('cx', best.cx); mark.setAttribute('cy', best.cy); mark.setAttribute('visibility', 'visible');
        mark.setAttribute('class', kind(best));
        tip.replaceChildren();
        const name = document.createElement('strong'); name.textContent = best.name;
        const line = text => { const s = document.createElement('span'); s.textContent = text; return s; };
        tip.append(name, line(best.basis ? 'Selectivity score ' + minus(best.score.toFixed(2)) + ', from ' + best.basis
            : 'Selectivity rank ' + best.rank.toLocaleString('en-US') + ' (score ' + minus(best.score.toFixed(2)) + ')'),
            document.createElement('br'), line('Earnings ' + dollars(best.earnings)));
        if (gap) {
            const over = best.earnings - best.mix;
            tip.append(document.createElement('br'), line('Its majors nationally ' + dollars(best.mix)),
                document.createElement('br'), line(dollars(Math.abs(over)) + (over < 0 ? ' below' : ' above') + ' its majors'));
        }
        tip.hidden = false;
        const at = best.cx / scale, up = best.cy / scale, wide = tip.offsetWidth;
        tip.style.left = Math.max(0, Math.min(box.width - wide, at + 14 + wide > box.width ? at - 14 - wide : at + 14)) + 'px';
        tip.style.top = Math.max(0, up - tip.offsetHeight - 10) + 'px';
    }
    svg.addEventListener('pointermove', show);
    svg.addEventListener('pointerdown', show);
    svg.addEventListener('pointerleave', hide);
})();
</script>
</body>
</html>
"""


def correlation(xs, ys):
    mx, my = fmean(xs), fmean(ys)
    return (sum((a - mx) * (b - my) for a, b in zip(xs, ys))
            / (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5)


def college_earnings():
    """{unitid: (earnings, mix)} for the colleges of the earnings ranking, in
    dollars. `earnings` is the college's degree-weighted average over its
    programs that have earnings and a major category. `mix` is the same
    average with each program paid the national degree-weighted average of
    its major category: what the college's mix of majors pays nationally."""
    national = {category: mean for category, (mean, _) in program_earnings.category_stats().items()}
    sums = defaultdict(lambda: [0.0, 0.0, 0])
    for p in program_earnings.programs():
        if p["earnings"] is not None and p["degrees"] > 0 and p["category"]:
            s = sums[p["unitid"]]
            s[0] += p["earnings"] * p["degrees"]
            s[1] += national[p["category"]] * p["degrees"]
            s[2] += p["degrees"]
    ranked = {int(row["unitid"]) for row in read_ranking("outcomes/earnings-global.tsv")}
    return {u: (round(e / n), round(m / n)) for u, (e, m, n) in sums.items() if u in ranked}


BUSINESS_SCHOOL = re.compile(r"\b(Business|Management|Wharton)\b")    # in a school's name
LIBERAL_ARTS_SCHOOL = re.compile(r"Arts (and|&) Sciences?\b|Letters and Science|Letters, Arts and Sciences|Liberal Arts|"
                                 r"Literature, Science, and the Arts|Humanities")
ART_SCHOOL = re.compile(r"\bArts?\b|Music|Theater|Film")   # once the liberal arts schools are taken out
ENGINEERING_SCHOOL = re.compile(r"\b(Engineering|Computer|Computing)\b")   # computer science schools too
# A college, or what is left of a university after its schools are taken out, counts as a business
# school when two thirds of its degrees are in the business majors, and as a technological one when
# half are in engineering and computing: MIT and Caltech award many science degrees too.
BUSINESS_MAJORS = {"Accounting", "Business Administration", "Business Analytics", "Entrepreneurship & Innovation", "Finance",
                   "Human Resources", "International Business", "Marketing", "Real Estate", "Sports & Entertainment Business"}
TECHNICAL_MAJORS = re.compile(r"Engineering|Computer|^(Artificial Intelligence|Cybersecurity|Data Science|Information Technology)$")
BUSINESS_SHARE, TECHNICAL_SHARE = 2 / 3, 1 / 2
SCHOOL_FLOOR = 50   # degrees a school needs for a dot of its own, as a college needs for the earnings ranking


def school_rows():
    """The dots of the graph that separates schools, as (name, rank, score,
    earnings, mix, basis). A school within a university gets a dot of its own
    when the degrees files give its programs an acceptance rate or SAT
    quartiles and it awards at least SCHOOL_FLOOR degrees with earnings. Its
    selectivity score is the university's with the school's figures put in:

    - the university's adjusted acceptance rate times the school's acceptance
      rate over the university's overall rate;
    - the share of national SAT takers above the school's median, the middle
      of its quartiles after the same allowance for withheld scores as the
      university's.

    A figure the school lacks stays the university's, as does the RD yield. A
    school's rate and quartiles are the averages of its programs', weighted by
    degrees. Its rank is None, `basis` says what the score came from and a last
    element is 1 for a business school, 2 for an engineering or computer
    science school, going by its name, and 0 otherwise. The other dots end
    with 1 or 2 too when their degrees are mostly in those majors. A 3
    is a liberal arts school, by its name, or a college that
    `colleges_rankings.tsv` puts in the liberal arts category, and a 4
    an art or music school, by the same two tests. The
    rest of such a university is one dot with the university's own score and
    rank, and every other college is one dot, both with a `basis` of None.
    Returns the rows, the number of colleges they cover and the number of
    universities with a school of their own."""
    national = {category: mean for category, (mean, _) in program_earnings.category_stats().items()}
    sums = defaultdict(lambda: [0.0, 0.0, 0, 0, 0])
    for p in program_earnings.programs():
        if p["earnings"] is not None and p["degrees"] > 0 and p["category"]:
            s = sums[p["unitid"], p["school"]]
            s[0] += p["earnings"] * p["degrees"]
            s[1] += national[p["category"]] * p["degrees"]
            s[2] += p["degrees"]
            s[3] += p["degrees"] * (p["category"] in BUSINESS_MAJORS)
            s[4] += p["degrees"] * bool(TECHNICAL_MAJORS.search(p["category"]))

    # Each school's acceptance rate and SAT quartiles, averaged over its programs by degrees.
    degrees = {(int(a["unitid"]), s["school_name"], a["cip_code"], a["major_name"]): int(a["ipeds_2025_degrees_awarded"] or 0)
               for a, s in zip(read_tsv("degrees/degrees_awarded.tsv"), read_tsv("degrees/degrees_admissions.tsv"))}
    figures = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
    for relpath, columns in (("degrees/degrees_selectivity.tsv", ["major_acceptance_rate"]),
                             ("degrees/degrees_sat.tsv", ["major_sat_p25", "major_sat_p75"])):
        for row in read_tsv(relpath):
            key = int(row["unitid"]), row["school_name"]
            weight = degrees.get((*key, row["cip_code"], row["major_name"]), 0) + 0.001   # a program without degrees still counts a little
            for column in columns:
                if num(row[column]) is not None:
                    figures[key][column][0] += num(row[column]) * weight
                    figures[key][column][1] += weight
    figure = lambda key, column: figures[key][column][0] / figures[key][column][1] if figures[key][column][1] else None

    top_share = admissions.national_sat_top_share()
    submitted = {int(row["unitid"]): num(row["psubmit"]) for row in read_ranking("admissions/inferred-sat-median.tsv")}
    ranked = {int(row["unitid"]) for row in read_ranking("outcomes/earnings-global.tsv")}
    liberal_arts = {int(row["unitid"]) for row in read_tsv("colleges/colleges_rankings.tsv")
                    if row["institution_category"] == "liberal-arts"}
    art = {int(row["unitid"]) for row in read_tsv("colleges/colleges_rankings.tsv")
           if row["institution_category"] in ("art", "music")}
    rows, covered, split = [], set(), set()
    for row in read_ranking("admissions/selectivity.tsv"):
        unitid, score = int(row["unitid"]), num(row["selscore"])
        if score is None or unitid not in ranked:
            continue
        rest = [0.0, 0.0, 0, 0, 0]
        for (u, school), (earned, mix, n, business, technical) in sorted(sums.items()):
            if u != unitid:
                continue
            rate, p25, p75 = (figure((u, school), c) for c in ("major_acceptance_rate", "major_sat_p25", "major_sat_p75"))
            acceptance, share, basis = num(row["adjaccept"]) / 100, num(row["sattop"]), []
            if rate is not None and num(row["accept"]):
                acceptance = min(acceptance * rate * 100 / num(row["accept"]), 1.0)
                basis.append(f"its {rate * 100:.1f}% acceptance rate".replace(".0%", "%"))
            if p25 is not None and p75 is not None:
                inferred = admissions.inferred_quartiles(p25, p75, submitted.get(u) or 100.0)
                median = inferred[1] if inferred else None
                if median in top_share:
                    share = top_share[median]
                    basis.append(f"its SAT range of {p25:.0f} to {p75:.0f}")
            if basis and n >= SCHOOL_FLOOR and num(row["yield"]):
                school_score = admissions.selectivity_score(acceptance, num(row["yield"]) / 100, share / 100)
                rows.append((f"{school}, {row['name']}", None, round(school_score, 2), round(earned / n), round(mix / n),
                             " and ".join(basis), 1 if BUSINESS_SCHOOL.search(school) else 2 if ENGINEERING_SCHOOL.search(school)
                             else 3 if LIBERAL_ARTS_SCHOOL.search(school) else 4 if ART_SCHOOL.search(school) else 0))
                covered.add(unitid)
                split.add(unitid)
            else:
                rest = [rest[0] + earned, rest[1] + mix, rest[2] + n, rest[3] + business, rest[4] + technical]
        if rest[2] >= SCHOOL_FLOOR:
            others = rest[2] < sum(s[2] for (u, _), s in sums.items() if u == unitid)
            group = (1 if rest[3] >= BUSINESS_SHARE * rest[2] else 2 if rest[4] >= TECHNICAL_SHARE * rest[2]
                     else 3 if unitid in liberal_arts else 4 if unitid in art else 0)
            rows.append((row["name"] + (", other schools" if others else ""), int(row["rank"]), score,
                         round(rest[0] / rest[2]), round(rest[1] / rest[2]), None, group))
            covered.add(unitid)
    return rows, len(covered), len(split)


def scatter_page(path, title, subtitle, note, source, against_mix=False, by_school=False):
    """An HTML page with one dot per college: selectivity score across, most
    selective first, and estimated earnings up. With `against_mix` the height
    is the college's earnings minus what its mix of majors pays nationally.
    With `by_school` the schools of `school_rows` get dots of their own,
    the dots are colored by kind (business, engineering, liberal arts, art,
    other) and the least selective are light grey. Hovering names the college. `note` may use {count},
    {schools}, {split}, {missing} and {r}."""
    selectivity = read_ranking("admissions/selectivity.tsv")
    split = 0
    if by_school:
        rows, colleges, split = school_rows()
        if not against_mix:   # the page takes a row without a mix as one to draw at its earnings
            rows = [(*row[:4], None, *row[5:]) for row in rows]
    else:
        earnings = college_earnings()
        rows = [(row["name"], int(row["rank"]), num(row["selscore"]), *earnings[int(row["unitid"])][:2 if against_mix else 1])
                for row in selectivity
                if num(row["selscore"]) is not None and int(row["unitid"]) in earnings]
        colleges = len(rows)
    scores = [r[2] for r in rows]
    heights = [r[3] - r[4] for r in rows] if against_mix else [r[3] for r in rows]
    r = correlation(scores, heights)
    schools = sum(1 for row in rows if by_school and row[5])
    y_step = 20000
    fills = {
        "__TITLE__": escape(title), "__SUBTITLE__": escape(subtitle), "__SOURCE__": escape(source),
        "__NOTE__": escape((note + " The dashed line is the linear trend through all the dots.").format(count=f"{colleges:,}", schools=schools, split=split, missing=len(selectivity) - colleges,
                                       r=f"{r:.2f}")),
        "__LEGEND__": '<p class="legend"><span>Other</span><span class="business">Business</span><span class="engineering">Engineering &amp; CS</span><span class="liberal">Liberal Arts</span><span class="art">Art or Music</span><span class="faint">Selectivity below 1.0</span></p>\n    ' if by_school else "",
        "__BACKGROUND__": BACKGROUND, "__GRID__": GRID, "__INK__": INK, "__MUTED__": MUTED, "__DOT__": "#1a1a1a" if by_school else "#1b6f9e", "__OPACITY__": ".85" if by_school else ".65",
        "__EDGE__": "none" if by_school else BACKGROUND, "__FAINT_BELOW__": "1" if by_school else "null", "__FAINT__": "#c2c2c2", "__BUSINESS__": "#0a8f2e", "__ENGINEERING__": "#7b2fd0", "__LIBERAL__": "#ff5fa2", "__ART__": "#a81010",
        "__DATA__": json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"),
        # A quarter point of room either side of the scores, and whole steps around the heights.
        "__X0__": str(math.ceil(max(scores) * 4 + 0.5) / 4), "__X1__": str(math.floor(min(scores) * 4 - 0.5) / 4),
        "__Y0__": str(min(heights) // y_step * y_step), "__Y1__": str(-(-max(heights) // y_step) * y_step),
        "__YSTEP__": str(y_step),
    }
    page = SCATTER_PAGE
    for key, value in fills.items():
        page = page.replace(key, value)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"wrote {path}")
    print(f"  {len(rows)} dots, r = {r:.3f}, scores {min(scores)} to {max(scores)}, "
          f"heights {min(heights)} to {max(heights)}")
    if by_school:
        for row in rows:
            if row[6] == 4:
                print(f"    art: {row[0]}")
            elif row[6] == 0 and row[5]:
                print(f"    other: {row[0]}")
        print("   ", {kind: sum(1 for row in rows if row[6] == kind and bool(row[5]) == school) for kind in range(4) for school in (0, 1)} and
              [(kind, school, sum(1 for row in rows if row[6] == kind and bool(row[5]) == school)) for kind in range(4) for school in (False, True)])


def read_ranking(name):
    with open(os.path.join(ROOT, "rankings", name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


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

    scatter_page(
        os.path.join(args.out, "selectivity-vs-earnings.html"),
        "Graduates of more selective colleges earn more",
        "Estimated median earnings five years after graduation, by the college’s selectivity score. "
        "Each dot is a college: point at one to see its name.",
        "{count} colleges, each counted once whatever its size. Earnings are the college’s estimate across its majors, weighted by "
        "degrees awarded, so a college with many engineering or business graduates sits higher. Left out: {missing} colleges "
        "without a selectivity score or an earnings estimate. Correlation between score and earnings: {r}.",
        "SOURCE: ALLRANKINGSAREWRONG RANKINGS (SELECTIVITY; EARNINGS)")

    scatter_page(
        os.path.join(args.out, "selectivity-vs-mix-adjusted-earnings.html"),
        "More selective colleges out-earn their mix of majors",
        "Estimated median earnings five years after graduation, above or below what the college’s mix of majors "
        "pays nationally, by the college’s selectivity score. Each dot is a college: point at one to see its name.",
        "{count} colleges, each counted once whatever its size. A college’s mix of majors is priced by paying every one of its "
        "graduates the national average for their major category (106 categories, weighted by degrees), so a dot at 0 earns what "
        "its majors earn everywhere. Left out: {missing} colleges without a selectivity score or an earnings estimate. "
        "Correlation between score and the gap: {r}.",
        "SOURCE: ALLRANKINGSAREWRONG RANKINGS (SELECTIVITY; EARNINGS)", against_mix=True)

    scatter_page(
        os.path.join(args.out, "selectivity-vs-mix-adjusted-earnings-by-school.html"),
        "Split universities into schools and the biggest premiums are at business and computer science schools",
        "Estimated median earnings five years after graduation, above or below what the mix of majors pays nationally, "
        "by selectivity score. Schools with their own acceptance rate or SAT scores are separate dots: point at one to see its name.",
        "{count} colleges, {split} of them split into {schools} schools. A school’s score is its university’s with the school’s own "
        "acceptance rate, SAT range or both put in; the rest of such a university is one dot with the university’s score. "
        "Left out: {missing} colleges without a selectivity score or an earnings estimate. Correlation between score and the gap: {r}.",
        "SOURCE: ALLRANKINGSAREWRONG RANKINGS (SELECTIVITY; EARNINGS)", against_mix=True, by_school=True)

    scatter_page(
        os.path.join(args.out, "selectivity-vs-earnings-by-school.html"),
        "Carnegie Mellon’s computer science school and Wharton stand far above every other school, at about $250,000",
        "Estimated median earnings five years after graduation, by selectivity score. Schools with their own acceptance "
        "rate or SAT scores are separate dots: point at one to see its name.",
        "{count} colleges, {split} of them split into {schools} schools. A school’s score is its university’s with the school’s own "
        "acceptance rate, SAT range or both put in; the rest of such a university is one dot with the university’s score. "
        "Earnings are the estimate across the dot’s majors, weighted by degrees awarded. "
        "Left out: {missing} colleges without a selectivity score or an earnings estimate. Correlation between score and earnings: {r}.",
        "SOURCE: ALLRANKINGSAREWRONG RANKINGS (SELECTIVITY; EARNINGS)", by_school=True)

if __name__ == "__main__":
    main()
