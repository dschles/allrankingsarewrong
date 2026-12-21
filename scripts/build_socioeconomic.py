#!/usr/bin/env python3
"""Rekey Opportunity Insights' college-by-parental-income pipeline statistics
(CollegeAdmissions_Data.csv, the college × income-bin file from
https://opportunityinsights.org/paper/collegeadmissions/) onto unitid, as
data/colleges/colleges_socioeconomic.tsv.

The source keys on `super_opeid` and OI's own name spelling. The output keeps
every statistic column verbatim and swaps the two key columns for the site's
`unitid, university_name` pair, so the file joins the other colleges_*.tsv on
unitid. Rows are 14 per college (one per parental-income bin, `Top 1` pooling
`99-99.9` and `Top 0.1`), ordered like colleges_applications.tsv, then by bin.

Two columns are appended. `share_test_takers` is the fitted share of SAT/ACT
takers in each bin (the same for every college), which the college page uses to
merge bins into wider groups. `share_enrolled_oostate` is the same estimate for
a public college's out-of-state students, over the 12 bins that carry residency
splits (`Top 1` is not split into its halves there). `share_enrolled` is each college's estimated share of
enrollees from that bin, summing to 1 over the 13 exclusive bins (`Top 1` is
the sum of its two halves). OI publishes per-bin attendance *rates* among test
takers, not counts, so the bin sizes are recovered first: every college's
overall rate (`attend_unwgt_level`) must equal its bin rates weighted by the
share of test takers in each bin, and a least-squares fit across the colleges
pins down those 13 shares (they reproduce the overall rates to ~0.1%).

Usage:  python3 scripts/build_socioeconomic.py path/to/CollegeAdmissions_Data.csv
        python3 scripts/build_socioeconomic.py            (recompute shares only)
"""
import csv
import re
import sys

COLLEGES_DIR = "data/colleges"
OUT = f"{COLLEGES_DIR}/colleges_socioeconomic.tsv"

# OI names that no site name or alias spells the same way.
MANUAL = {
    "108": 215293,     # University Of Pittsburgh System -> University of Pittsburgh
    "1414": 130590,    # Trinity College of Hartford, CT -> Trinity College (CT)
    "2629": 186380,    # Rutgers, The State University Of New Jersey -> New Brunswick
    "2707": 190150,    # Columbia University In The City Of New York
    "2837": 196088,    # State University Of New York At Buffalo -> University at Buffalo
    "2838": 196097,    # State University Of New York At Stony Brook -> Stony Brook University
    "2974": 199120,    # University Of North Carolina - Chapel Hill
    "3184": 207500,    # University Of Oklahoma -> Norman
    "3632": 228723,    # Texas A&M University -> College Station
    "3705": 231624,    # College Of William & Mary -> William & Mary
    "3754": 233921,    # Virginia Polytechnic Institute & State University -> Virginia Tech
}


def norm(s):
    s = s.lower().replace("&", " and ")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())


def rekey(src):
    with open(f"{COLLEGES_DIR}/colleges_applications.tsv", newline="") as f:
        base = [(int(r["unitid"]), r["university_name"]) for r in csv.DictReader(f, delimiter="\t")]
    site_name = dict(base)
    order = {uid: i for i, (uid, _) in enumerate(base)}
    by_name = {}
    for uid, name in base:
        by_name.setdefault(norm(name), uid)
    with open(f"{COLLEGES_DIR}/colleges_urls.tsv", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            for n in (r["university_name"], r["alias"]):
                if n:
                    by_name.setdefault(norm(n), int(r["unitid"]))

    with open(src, newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)
    i_opeid, i_name = header.index("super_opeid"), header.index("name")
    i_bin = header.index("par_income_bin")
    keep = [i for i in range(len(header)) if i not in (i_opeid, i_name)]

    unitid_of = {}
    for r in rows:
        opeid = r[i_opeid]
        if opeid in unitid_of:
            continue
        uid = MANUAL.get(opeid) or by_name.get(norm(r[i_name]))
        if uid is None or uid not in site_name:
            sys.exit(f"no site college for {opeid} {r[i_name]!r}")
        unitid_of[opeid] = uid
    dupes = {u for u in unitid_of.values() if list(unitid_of.values()).count(u) > 1}
    if dupes:
        sys.exit(f"several OI colleges map to unitid(s) {sorted(dupes)}")

    out = []
    for r in rows:
        uid = unitid_of[r[i_opeid]]
        out.append((order[uid], float(r[i_bin]), [str(uid), site_name[uid]] + [r[i] for i in keep]))
    out.sort(key=lambda t: (t[0], t[1]))

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["unitid", "university_name"] + [header[i] for i in keep])
        for _, _, cells in out:
            w.writerow(cells)
    for opeid, uid in sorted(unitid_of.items(), key=lambda kv: order[kv[1]]):
        oi = next(r[i_name] for r in rows if r[i_opeid] == opeid)
        print(f"{uid}\t{site_name[uid]}\t<- {oi}")
    print(f"wrote {OUT}: {len(out)} rows, {len(unitid_of)} colleges")


EXCLUSIVE_BINS = ["0-20", "20-40", "40-60", "60-70", "70-80", "80-90", "90-95",
                  "95-96", "96-97", "97-98", "98-99", "99-99.9", "Top 0.1"]


def fnum(s):
    return float(s) if s not in ("", None) else None


def fit_bin_weights(by_college):
    """Share of test takers in each exclusive bin, by least squares on
    sum_b attend_unwgt[b] * w[b] = attend_unwgt_level, one equation per college
    (scaled by the level so every college counts equally)."""
    n = len(EXCLUSIVE_BINS)
    m = [[0.0] * n for _ in range(n)]
    v = [0.0] * n
    for bins in by_college.values():
        rates = [fnum(bins[b]["attend_unwgt"]) for b in EXCLUSIVE_BINS if b in bins]
        level = fnum(bins[EXCLUSIVE_BINS[0]]["attend_unwgt_level"])
        if len(rates) < n or None in rates or not level:
            continue
        a = [r / level for r in rates]
        for i in range(n):
            v[i] += a[i]
            for j in range(n):
                m[i][j] += a[i] * a[j]
    aug = [m[i] + [v[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(aug[r][c]))
        aug[c], aug[p] = aug[p], aug[c]
        for r in range(n):
            if r != c:
                k = aug[r][c] / aug[c][c]
                aug[r] = [x - k * z for x, z in zip(aug[r], aug[c])]
    return [aug[i][n] / aug[i][i] for i in range(n)]


def add_shares():
    with open(OUT, newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        header = next(reader)
        rows = list(reader)
    col = {h: i for i, h in enumerate(header)}
    for name in ("share_test_takers", "share_enrolled", "share_enrolled_oostate"):
        if name not in col:
            header.append(name)
            for r in rows:
                r.append("")
    col = {h: i for i, h in enumerate(header)}
    by_college = {}
    for r in rows:
        by_college.setdefault(r[col["unitid"]], {})[r[col["par_income_lab"]]] = {
            "attend_unwgt": r[col["attend_unwgt"]],
            "attend_unwgt_level": r[col["attend_unwgt_level"]],
            "attend_unwgt_oostate": r[col["attend_unwgt_oostate"]],
        }
    w = dict(zip(EXCLUSIVE_BINS, fit_bin_weights(by_college)))
    print("share of test takers per bin:", " ".join(f"{b}={w[b]:.4f}" for b in EXCLUSIVE_BINS))
    shares = {}
    for uid, bins in by_college.items():
        raw = {b: (fnum(bins[b]["attend_unwgt"]) or 0.0) * w[b] for b in EXCLUSIVE_BINS if b in bins}
        total = sum(raw.values())
        shares[uid] = {b: x / total for b, x in raw.items()} if total else {}
        if "99-99.9" in raw and "Top 0.1" in raw:
            shares[uid]["Top 1"] = shares[uid]["99-99.9"] + shares[uid]["Top 0.1"]
    w["Top 1"] = w["99-99.9"] + w["Top 0.1"]
    # Out-of-state students of public colleges: the national test-taker
    # weights fit their overall out-of-state rates to ~0.5%, so the same
    # estimate works. (In-state does not: each state has its own income mix.)
    oos_bins = EXCLUSIVE_BINS[:-2] + ["Top 1"]
    oos_shares = {}
    for uid, bins in by_college.items():
        rates = {b: fnum(bins[b]["attend_unwgt_oostate"]) for b in oos_bins if b in bins}
        if len(rates) < len(oos_bins) or None in rates.values():
            continue
        raw = {b: r * w[b] for b, r in rates.items()}
        total = sum(raw.values())
        if total:
            oos_shares[uid] = {b: x / total for b, x in raw.items()}
    for r in rows:
        lab = r[col["par_income_lab"]]
        r[col["share_test_takers"]] = f"{w[lab]:.6f}" if lab in w else ""
        v = shares.get(r[col["unitid"]], {}).get(lab)
        r[col["share_enrolled"]] = f"{v:.6f}" if v is not None else ""
        v = oos_shares.get(r[col["unitid"]], {}).get(lab)
        r[col["share_enrolled_oostate"]] = f"{v:.6f}" if v is not None else ""
    print(f"wrote share_enrolled_oostate for {len(oos_shares)} public colleges")
    with open(OUT, "w", newline="") as f:
        wr = csv.writer(f, delimiter="\t", lineterminator="\n")
        wr.writerow(header)
        wr.writerows(rows)
    print(f"wrote share_enrolled for {len(shares)} colleges")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        rekey(sys.argv[1])
    add_shares()
