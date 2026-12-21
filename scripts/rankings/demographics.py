"""The `demographics` rankings: demographic shares, religious affiliation, gender
crossover in majors, ideology, sexual orientation and free speech."""
import functools
import math
from decimal import ROUND_HALF_UP, Decimal

from .common import by_unitid, full_names, num, read_tsv, write_ranking


def finite(cell):
    """A cell as a float, or None when it is blank, not a number, NaN or infinite."""
    v = num(cell)
    return v if v is not None and math.isfinite(v) else None


def whole(cell):
    """A cell as an int, or None when it is not a whole number."""
    try:
        return int(cell)
    except (TypeError, ValueError):
        return None


def half_up(v):
    """v rounded to a whole number, halves away from zero."""
    return int(Decimal(v).quantize(Decimal(1), rounding=ROUND_HALF_UP))


# ranking: (colleges_demographics.tsv column, output column)
SHARES = {
    "most-asian-americans": ("pct_asian_american", "asian"),
    "most-black-students": ("pct_african_american", "black"),
    "most-hispanics": ("pct_hispanic", "hispanic"),
    "most-international-students": ("pct_international", "intl"),
    "most-white-students": ("pct_white", "white"),
    "most-native-americans": ("pct_native_american", "interest"),
    "most-muslim-students": ("pct_muslim", "interest"),
    "most-jewish-students": ("pct_jewish", "interest"),
}


def demographic_shares(out_dir):
    """Every college with the group's share in colleges_demographics.tsv,
    highest share first, then full name. The share is written as a whole
    percent. The Jewish list adds the ADL campus antisemitism grade (A-F)
    from colleges_antisemitism.tsv."""
    names = full_names()
    demographics = by_unitid("colleges/colleges_demographics.tsv")
    adl = {u: r["adl_grade"] for u, r in by_unitid("colleges/colleges_antisemitism.tsv").items()
           if r["adl_grade"] in ("A", "B", "C", "D", "F")}
    for key, (source, column) in SHARES.items():
        shares = {u: num(r[source]) for u, r in demographics.items()
                  if u in names and num(r[source]) is not None}
        # The site prints the three `interest` shares with round-half-even
        # and the other five with halves rounded up.
        if column == "interest":
            pct = lambda s: format(s * 100, ".0f")
        else:
            pct = lambda s: half_up(s * 100)
        rows = [{"unitid": u, column: pct(shares[u]), "adl": adl.get(u)}
                for u in sorted(shares, key=lambda u: (-shares[u], names[u]))]
        columns = [column, "adl"] if key == "most-jewish-students" else [column]
        write_ranking(out_dir, "demographics/" + key, columns, rows)


AFFILIATIONS = {
    "catholic-colleges": "Catholic",
    "christian-colleges": "Protestant",
    "latter-day-saints-colleges": "Latter-day Saints",
}


def religious(out_dir):
    """Every college with the religious affiliation in colleges_religious.tsv,
    lowest acceptance rate first (colleges without one last), then full name.
    `denomination` is the religious group; the Catholic list shows the order
    alone ("Catholic (Jesuit)" becomes "Jesuit")."""
    names = full_names()
    acceptance = {u: num(r["acceptance_rate"])
                  for u, r in by_unitid("colleges/colleges_selectivity.tsv").items()}
    religion = by_unitid("colleges/colleges_religious.tsv")
    for key, affiliation in AFFILIATIONS.items():
        members = [u for u, r in religion.items()
                   if u in names and r["religious_affiliation"] == affiliation]
        members.sort(key=lambda u: (acceptance.get(u) is None, acceptance.get(u) or 0, names[u]))
        rows = []
        for u in members:
            group = religion[u]["religious_group"] or None
            if group and affiliation == "Catholic" and group.startswith("Catholic (") and group.endswith(")"):
                group = group[len("Catholic ("):-1]
            rows.append({"unitid": u, "denomination": group})
        write_ranking(out_dir, "demographics/" + key, ["denomination"], rows)


def gender_cross(out_dir):
    """men-in-female-majority-majors: men's share of each college's 2024-25 bachelor's degrees in
    majors (CIP codes) that are at least 60% female across all rows of
    degrees_awarded.tsv; women-in-male-majority-majors: women's share in majors at least 60%
    male. The expected share is the one the college would have if each of
    those majors matched its nationwide split, weighted by the college's own
    degrees in them. Colleges with fewer than 20 gendered degrees in those
    majors are dropped. Highest observed/expected ratio first, then most
    degrees, then full name."""
    names = full_names()
    national = {}
    records = []
    for r in read_tsv("degrees/degrees_awarded.tsv"):
        men = whole(r["ipeds_2025_degrees_awarded_male"]) or 0
        women = whole(r["ipeds_2025_degrees_awarded_female"]) or 0
        cip = r["cip_code"].strip()
        m, w = national.get(cip, (0, 0))
        national[cip] = (m + men, w + women)
        records.append((int(r["unitid"]), cip, men, women))

    for key, female_majors in (("men-in-female-majority-majors", True), ("women-in-male-majority-majors", False)):
        # The minority gender's nationwide share of each qualifying major.
        minority_share = {}
        for cip, (m, w) in national.items():
            majority = w if female_majors else m
            if m + w > 0 and majority / (m + w) >= 0.6:
                minority_share[cip] = (m + w - majority) / (m + w)
        totals = {}  # unitid: [minority degrees, gendered degrees, expected minority degrees]
        for unitid, cip, men, women in records:
            if cip in minority_share and unitid in names:
                t = totals.setdefault(unitid, [0, 0, 0.0])
                t[0] += men if female_majors else women
                t[1] += men + women
                t[2] += (men + women) * minority_share[cip]
        found = []
        for unitid, (count, total, expected) in totals.items():
            if total < 20:
                continue
            pct = count / total * 100
            expected_pct = expected / total * 100
            ratio = pct / expected_pct if expected_pct > 0 else None
            found.append((unitid, pct, count, total, expected_pct, ratio))
        found.sort(key=lambda f: (-f[5] if f[5] is not None else math.inf, -f[3], names[f[0]]))
        rows = [{"unitid": u, "crosspct": f"{pct:.1f}", "crosscount": count, "crosstotal": total,
                 "crossexpected": f"{expected_pct:.1f}",
                 "crossratio": None if ratio is None else f"{ratio:.2f}"}
                for u, pct, count, total, expected_pct, ratio in found]
        write_ranking(out_dir, "demographics/" + key,
                      ["crosspct", "crosscount", "crosstotal", "crossexpected", "crossratio"], rows)


def ideological_spectrum(out_dir):
    """Every college with an ideology score (`fire_2026_impute`) in
    colleges_ideology.tsv, lowest (most liberal) first, then full name.
    Scores, trends and survey shares are stored as fractions and written
    times 100."""
    names = full_names()
    found = []
    for r in read_tsv("colleges/colleges_ideology.tsv"):
        unitid, score = int(r["unitid"]), finite(r["fire_2026_impute"])
        if unitid in names and score is not None:
            found.append((score * 100, names[unitid], unitid, r))
    found.sort(key=lambda f: f[:2])

    def scaled(cell, decimals):
        v = finite(cell)
        return None if v is None else format(v * 100, f".{decimals}f")

    rows = [{"unitid": unitid, "ideology": format(score, ".0f"),
             "ideologytrend": scaled(r["fire_trend"], 0),
             "liberal": scaled(r["pct_liberal"], 1),
             "moderate": scaled(r["pct_moderate"], 1),
             "conservative": scaled(r["pct_conservative"], 1)}
            for score, _, unitid, r in found]
    write_ranking(out_dir, "demographics/ideological-spectrum",
                  ["ideology", "ideologytrend", "liberal", "moderate", "conservative"], rows)


def sexual_orientation(out_dir):
    """Every college in colleges_gender_orientation.tsv with a straight share
    for women and an enrollment gender split in colleges_demographics.tsv.
    Men's and women's shares are as surveyed. The college-wide straight share
    weights them by enrollment (pct_men, pct_women); where men have no share
    it is the women's. Highest non-straight share first, then full name."""
    names = full_names()
    demographics = by_unitid("colleges/colleges_demographics.tsv")
    found = []
    for r in read_tsv("colleges/colleges_gender_orientation.tsv"):
        unitid = int(r["unitid"])
        straight_men, straight_women = num(r["pct_straight_men"]), num(r["pct_straight_women"])
        d = demographics.get(unitid)
        if unitid not in names or straight_women is None or d is None:
            continue
        men, women = num(d["pct_men"]), num(d["pct_women"])
        if men is None or women is None:
            continue
        if straight_men is None:
            straight_all = straight_women
        else:
            straight_all = (men * straight_men + women * straight_women) / (men + women)
        found.append((unitid, straight_men, straight_women, straight_all))
    found.sort(key=lambda f: (-(1 - f[3]) * 100, names[f[0]]))

    def pct(v):
        return None if v is None else format(v * 100, ".0f")

    rows = [{"unitid": u,
             "straightmen": pct(sm), "nonstraightmen": None if sm is None else pct(1 - sm),
             "straightwomen": pct(sw), "nonstraightwomen": pct(1 - sw),
             "straightall": pct(sa), "nonstraightall": pct(1 - sa)}
            for u, sm, sw, sa in found]
    write_ranking(out_dir, "demographics/sexual-orientation",
                  ["straightmen", "nonstraightmen", "straightwomen", "nonstraightwomen",
                   "straightall", "nonstraightall"], rows)


def walking_on_eggshells(out_dir):
    """Every college in colleges_free_speech.tsv with a FIRE score and all
    three component ranks, highest score (most free) first, then full name."""
    names = full_names()
    found = []
    for r in read_tsv("colleges/colleges_free_speech.tsv"):
        unitid, score = int(r["unitid"]), num(r["fire_score"])
        ranks = [whole(r[c]) for c in
                 ("self_censorship_rank", "political_tolerance_rank", "disruptive_conduct_rank")]
        if unitid in names and score is not None and None not in ranks:
            found.append((score, names[unitid], unitid, ranks))
    found.sort(key=lambda f: (-f[0], f[1]))
    rows = [{"unitid": unitid, "firescore": f"{score:.1f}", "selfcensor": ranks[0],
             "tolerance": ranks[1], "disruption": ranks[2]}
            for score, _, unitid, ranks in found]
    write_ranking(out_dir, "demographics/free-speech-climate",
                  ["firescore", "selfcensor", "tolerance", "disruption"], rows)


def build(out_dir):
    demographic_shares(out_dir)
    religious(out_dir)
    gender_cross(out_dir)
    ideological_spectrum(out_dir)
    sexual_orientation(out_dir)
    walking_on_eggshells(out_dir)
