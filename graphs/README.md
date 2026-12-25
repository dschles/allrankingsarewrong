# Graphs

Graphs drawn from `data` and `rankings`, in the FiveThirtyEight style. `scripts/build_graphs.py` builds them all:

```sh
uv run scripts/build_graphs.py
```

It needs [uv](https://docs.astral.sh/uv/), which fetches `matplotlib` and `polars`. The groups and the scatter plot's figures come from `rankings`, so rebuild the rankings first. The headlines and notes are written by hand in the script: reread them when the data changes.

| File | Contents |
| --- | --- |
| `acceptance-rate-by-selectivity.png` | Percent change in average acceptance rate since fall 2011, by selectivity band, to fall 2024. |
| `regular-decision-yield-by-selectivity.png` | Percent change in average regular decision (RD) yield since fall 2011, by selectivity band, to fall 2024. |
| `selectivity-vs-earnings.html` | A scatter plot with one dot per college: selectivity score across, most selective at the left, and estimated earnings up. Pointing at a dot shows the college's name. Open it in a browser; it needs no server. |

## Method

The first five points are about the two line graphs.

- **Bands.** Top 1–20, 21–50, 51–75, 76–100, 101–200 and 201+, by current rank in `rankings/admissions/selectivity.tsv`. A college stays in its current band in every year. The top bands therefore hold the colleges that ended up most selective, which makes their fall in acceptance rate steeper: −56% for the top 20, against −48% if the colleges are ranked by acceptance rate afresh each year.
- **Averages.** Each band's average is the unweighted mean over the colleges with a figure in all 14 years, so that a line never moves because a different set of colleges reported.
- **Change since 2011.** Each line is the percent change in the band's average from its fall 2011 average, so every line starts at 0. The change is relative, not in percentage points: −50% means the average halved. The note on each graph gives the 2011 averages and the number of colleges.
- **Acceptance rate.** Admitted over applied (`ADMSSN / APPLCN`), from `data/other/trends/adm_combined.parquet`.
- **RD yield.** (Enrolled − ED admits) ÷ (admitted − ED admits), taking every early decision (ED) admit to enroll, as in the rankings. Totals come from the same IPEDS file and ED admits from `data/colleges/colleges_ed_historic.tsv`.
- **Scatter plot.** The selectivity score is `selscore` in `rankings/admissions/selectivity.tsv`. Earnings are `earnings` in `rankings/outcomes/earnings-global.tsv`: the college's estimated median earnings five years after graduation across its majors, weighted by degrees awarded. It shows the 1,251 colleges that have both and leaves out the other 56. Every dot is the same whatever the college's size. The correlation between the two is 0.69.

## Limits

- The scatter plot does not hold the mix of majors constant: a college with many engineering or business graduates sits higher than an equally selective one without them.
- RD yield covers fewer colleges: 7 of the top 20 (MIT, Brown, Penn, Rice, Carnegie Mellon, Dartmouth and Juilliard) and 22 of ranks 21–50. The top line is therefore a rough guide: leaving out any one of its colleges puts its 2024 value between +11% and +21%. A college is left out when its ED admits are missing for any year, or when it has early decision or restrictive early action today but no row in the ED file. The second rule leaves out Harvard, Stanford, Yale, Princeton, Caltech, Notre Dame and Georgetown.
- Colleges with neither a row in the ED file nor an early round today are taken to have had no early round since 2011. Unrestricted early action admits count as regular decision.
- In the 2011 to 2013 IPEDS files, about a fifth of colleges reported the previous fall's class (`APPDATE_<year>` is 1). Their figures are shown under the file's year. Leaving those colleges out moves each line's 2024 value by less than 4 points.
- The series stop at fall 2024, the last year in the IPEDS file. The per-year selectivity files go further but cover too few colleges below the top 100.
