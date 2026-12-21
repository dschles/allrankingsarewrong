"""Short, readable headings for the columns shown by the table explorer.

Ranking columns have terse names, so each gets a heading here. Other columns
are named in words already and are turned into headings by `label`.
"""
import re

# Columns that mean the same thing in every table.
COMMON = {
    "unitid": "ID", "rank": "Rank", "name": "College", "university_name": "College",
    "institution_name": "College", "a1_name_of_college_or_university": "College",
    "school_name": "School", "school": "School", "major_name": "Major", "major": "Major",
    "major_category": "Category", "cip_code": "CIP", "url": "Website", "state": "State", "city": "City",
}

# Ranking columns, by name. A "table:column" key overrides a name for one table.
RANKINGS = {
    "interest": "Share %",
    "classmedian": "Median class", "classunder20": "Under 20 %", "class20to49": "20–49 %",
    "class50to99": "50–99 %", "class100plus": "100+ %",
    "dmdegrees": "Degrees", "secondmaj": "Second majors", "dmrate": "Per 100 degrees",
    "honors": "Honors college", "honorsn": "Honors students", "undergrads": "Undergrads", "honorspct": "Honors %",
    "app2015": "Applicants 2015", "app2016": "Applicants 2016", "feeder": "Applicants", "per100": "Per 100 degrees",
    "lsat": "LSAT", "gpa": "GPA",
    "academics/phd-feeders:feeder": "Doctorates", "academics/law-school-feeders:feeder": "Applicants 2017",
    "loans": "Loans / student", "retrievals": "Retrievals / student", "books": "Books / student",
    "libspend": "Spending / student", "libstaff": "Staff / 1,000",
    "rtotal": "R&D $M", "rfed": "Federal %", "rbiz": "Business %", "rphds": "Doctorates",
    "rdocstu": "Doctoral students", "rpostdocs": "Postdocs", "rarea0": "Engineering $M",
    "rarea1": "Computer science $M", "rarea2": "Physical sci $M", "rarea3": "Life sci $M", "rarea4": "Health $M",
    "rarea5": "Agriculture $M", "rarea6": "Business $M", "rarea7": "Humanities $M", "rarea8": "Education $M",
    "corecredits": "Core credits", "corestem": "STEM", "coreenglish": "English", "corehum": "Humanities",
    "coreforeign": "Language", "coreart": "Arts",
    "ratio": "Students / faculty", "ftfac": "Full-time faculty", "ptfac": "Part-time faculty", "ptshare": "Part-time %",
    "appmen": "Men applied", "appwomen": "Women applied", "womenapp": "Women applicants %",
    "accmen": "Men accepted %", "accwomen": "Women accepted %", "yieldmen": "Men yield %",
    "yieldwomen": "Women yield %", "menwomen": "Men / women", "favored": "Favored", "sexadv": "Advantage",
    "edshare": "ED class %", "edrate": "ED accept %", "rdrate": "RD accept %", "edrd": "ED / RD",
    "edenrol": "ED / RD enrolled", "edadv": "ED advantage",
    "psat25": "SAT 25th", "psat50": "SAT median", "psat75": "SAT 75th", "psubmit": "Submitted %",
    "policy": "Test policy", "inf25": "Inferred 25th", "inf50": "Inferred median", "inf75": "Inferred 75th",
    "gap": "Gap",
    "usn80": "US News 1980s–90s", "usn00": "US News 2000s", "usn10": "US News 2010s", "usn20": "US News 2020s",
    "top25": "Years in top 25", "top50": "Years in top 50", "top75": "Years in top 75",
    "altcomposite": "Composite", "altusnews": "US News", "altforbes": "Forbes", "altqs": "QS", "altniche": "Niche",
    "alttime": "Time", "altlinkedin": "LinkedIn", "altthe": "Times Higher Ed", "altwsj": "WSJ",
    "accept": "Accept %", "accdom": "Domestic %", "accintl": "International %", "accin": "In-state %",
    "accout": "Out-of-state %", "yield": "Yield %", "acceptyield": "Accept² / yield", "adjaccept": "Adjusted accept %",
    "sattop": "SAT takers above %", "sattopimputed": "SAT imputed", "selscore": "Score",
    "wloffered": "Offered", "wlaccepted": "Accepted place", "wlpctacc": "Accepted %", "wladmitted": "Admitted",
    "wlpctadm": "Admitted %", "wlleft": "Left waiting", "wlclass": "Offered / class %",
    "ynoned": "RD yield %", "yin": "In-state yield %", "yout": "Out-of-state yield %", "yintl": "International yield %",
    "denomination": "Denomination",
    "firescore": "FIRE score", "selfcensor": "Self-censorship rank", "tolerance": "Tolerance rank",
    "disruption": "Disruption rank",
    "ideology": "Ideology", "ideologytrend": "Trend", "liberal": "Liberal %", "moderate": "Moderate %",
    "conservative": "Conservative %",
    "crosspct": "Share %", "crosscount": "Degrees", "crosstotal": "All degrees", "crossexpected": "Expected %",
    "crossratio": "Ratio",
    "asian": "Asian %", "black": "Black %", "hispanic": "Hispanic %", "intl": "International %",
    "adl": "ADL grade", "white": "White %",
    "straightmen": "Straight men %", "nonstraightmen": "Non-straight men %", "straightwomen": "Straight women %",
    "nonstraightwomen": "Non-straight women %", "straightall": "Straight %", "nonstraightall": "Non-straight %",
    "earnings": "Earnings $", "earnpctl": "Earnings percentile", "earnz": "Earnings z-score", "roi": "ROI percentile",
    "staff100": "Staff / 100 students", "stafffte": "Admin staff", "studentfte": "Students",
    "payrolltuition": "Admin / tuition %", "payrollbudget": "Admin / budget %",
    "endowment": "Endowment / student $", "endowtotal": "Endowment $", "endowyear": "Latest year",
    "endowlatest": "Latest endowment $", "endowlatestfte": "Latest / student $",
    "risk": "Closure risk %", "health": "Wealth score", "healthgrade": "Wealth grade", "fragility": "Fragility score",
    "fragilitygrade": "Fragility grade", "money/financial-health:policy": "Policy score", "warnings": "Warnings",
    "endowfte": "Endowment / student $", "reserve": "Reserve ratio", "margin": "Margin %",
    "tuitionrev": "Tuition / revenue %", "nettuition": "Net tuition change %", "fedscore": "Federal score",
    "intlrev": "International revenue %", "deficits": "Deficit years", "applicants": "Applicants change %",
    "freetuition": "Free tuition up to $", "freeeverything": "All free up to $", "freeresidency": "Who qualifies",
    "tuitionin": "In-state tuition $", "tuitionout": "Out-of-state tuition $", "roomboard": "Room and board $",
    "totalin": "In-state total $", "stickertotal": "Out-of-state total $", "totalout": "Out-of-state total $",
    "balapp": "Applicants percentile", "balenr": "Enrolled percentile",
    "realcost": "Real cost $", "discount": "Discount %",
    "oostop10": "Out-of-state top 10% %", "alltop10": "All top 10% %", "oostop1": "Out-of-state top 1% %",
    "alltop1": "All top 1% %",
    "adjpay": "Adjusted pay $", "profs": "Full professors",
    "inc040": "Bottom 40% %", "inc4070": "40–70th %", "inc7090": "70–90th %", "inctop10": "Top 10% %",
    "inctop1": "Top 1% %", "inctop01": "Top 0.1% %",
    "tuition2016": "Tuition 2016 $", "tuition2026": "Tuition 2026 $", "growth": "Growth %",
    "realgrowth": "Real growth %", "instruction": "Instruction / student $", "instshare": "Instruction / tuition %",
    "instgrowth": "Instruction growth %",
    "success1000": "Score / 1,000", "success": "Score", "wiki": "Notable alumni", "founders": "Founders",
    "billionaires": "Billionaires", "ceos": "CEOs",
    "retention": "Retention %", "grad4": "4-year grad %", "grad6": "6-year grad %", "transfers": "Transfer out %",
    "burglary": "Burglaries / 1,000", "vehicle": "Vehicle thefts / 1,000", "clerystudents": "Students",
    "sexoff": "Sex offenses / 1,000", "fondling": "Fondling / 1,000", "stalking": "Stalking / 1,000",
    "clerywomen": "Women", "violent": "Violent / 1,000", "vrobbery": "Robberies / 1,000",
    "vassault": "Assaults / 1,000", "murder": "Murders / 1,000", "vstudents": "Students",
    "athletes": "Athletes", "revenue": "Revenue $", "expenses": "Expenses $", "net": "Net $",
    "athletepct": "Athletes %",
    "comfort": "Comfortable days", "comfortpctl": "Comfort percentile", "sunshine": "Sunshine hours",
    "sunshinepctl": "Sunshine percentile", "drydays": "Dry days", "winter": "Winter °F", "summer": "Summer °F",
    "muggy": "Humidity",
    "skiarea": "Nearest ski area", "collegestate": "State", "skimiles": "Miles", "skivert": "Vertical ft",
    "ski100": "Within 100 mi", "surfbreak": "Nearest surf break", "surfregion": "Region", "surfmiles": "Miles",
    "surf100": "Within 100 mi",
    "party": "Reports / 1,000", "liquorarr": "Liquor arrests", "liquorref": "Liquor referrals",
    "drugarr": "Drug arrests", "drugref": "Drug referrals",
    "abroad": "Study abroad %", "fulbright": "Fulbright", "fulbright1000": "Fulbright / 1,000",
    "rhodes": "Rhodes", "rhodes1000": "Rhodes / 1,000", "marshall": "Marshall", "marshall1000": "Marshall / 1,000",
}

# Words of data column names that are not written as they are spelled.
WORDS = {
    "pct": "%", "sat": "SAT", "act": "ACT", "fte": "FTE", "ipeds": "IPEDS", "cds": "CDS", "cip": "CIP",
    "msa": "MSA", "rpp": "RPP", "roi": "ROI", "gpa": "GPA", "lsat": "LSAT", "ncaa": "NCAA", "url": "URL",
    "id": "ID", "ea": "EA", "ed": "ED", "rd": "RD", "rea": "REA", "us": "US", "usnews": "US News", "qs": "QS",
    "arwu": "ARWU", "adl": "ADL", "fire": "FIRE", "noaa": "NOAA", "herd": "HERD", "gss": "GSS", "nsf": "NSF",
    "nasa": "NASA", "usda": "USDA", "hhs": "HHS", "dod": "DOD", "doe": "DOE", "wsj": "WSJ", "phd": "PhD",
    "intl": "international", "avg": "average", "num": "number", "ft": "full-time", "pt": "part-time",
    "instate": "in-state", "oostate": "out-of-state", "rev": "revenue", "exp": "expenses", "partic": "participants",
    "ppt": "precipitation", "univ": "university", "undup": "unduplicated", "ct": "count",
}


# colleges_sports.tsv: institution columns, then <measure>_<sport code> columns.
SPORTS_TABLE = "data/colleges/colleges_sports"
SPORTS_COLUMNS = {
    "NCAA": "NCAA division", "Football": "Football", "UNDUP_CT_PARTIC_MEN": "Men athletes",
    "UNDUP_CT_PARTIC_WOMEN": "Women athletes", "EFMaleCount": "Men undergrads", "EFFemaleCount": "Women undergrads",
    "STUDENTAID_MEN": "Athletic aid men $", "STUDENTAID_WOMEN": "Athletic aid women $",
    "STUDENTAID_TOTAL": "Athletic aid $", "GRND_TOTAL_REVENUE": "Total revenue $",
    "GRND_TOTAL_EXPENSE": "Total expenses $",
}
SPORTS_MEASURES = {
    "PARTIC_MEN": "men's team", "PARTIC_WOMEN": "women's team", "PARTIC_COED_MEN": "coed men",
    "PARTIC_COED_WOMEN": "coed women", "SUM_PARTIC_MEN": "men athletes", "SUM_PARTIC_WOMEN": "women athletes",
    "TOTAL_OPEXP_MENWOMEN": "team operating $", "TOTAL_OPEXP_COEDTEAM": "coed operating $",
    "TOTAL_OPEXP_INCLCOED": "operating $",
    "REV_MEN": "men's team revenue $", "REV_WOMEN": "women's team revenue $", "REV_COED_MEN": "coed men revenue $",
    "REV_COED_WOMEN": "coed women revenue $", "TOTAL_REV_COED": "coed revenue $", "REVENUE_MENALL": "men revenue $",
    "REVENUE_WOMENALL": "women revenue $", "TOTAL_REVENUE_ALL": "revenue $",
    "EXP_MEN": "men's team expenses $", "EXP_WOMEN": "women's team expenses $",
    "TOTAL_EXP_MENWOMEN": "team expenses $", "EXP_COED_MEN": "coed men expenses $",
    "EXP_COED_WOMEN": "coed women expenses $", "TOTAL_EXP_COED": "coed expenses $",
    "EXPENSE_MENALL": "men expenses $", "EXPENSE_WOMENALL": "women expenses $", "TOTAL_EXPENSE_ALL": "expenses $",
}
SPORTS = {
    "Archery": "Archery", "Badminton": "Badminton", "Baseball": "Baseball", "Bskball": "Basketball",
    "BchVoll": "Beach volleyball", "Bowling": "Bowling", "XCountry": "Cross country", "Diving": "Diving",
    "Eqstrian": "Equestrian", "Fencing": "Fencing", "FldHcky": "Field hockey", "Football": "Football",
    "Golf": "Golf", "Gymn": "Gymnastics", "IceHcky": "Ice hockey", "Lacrsse": "Lacrosse", "Rifle": "Rifle",
    "Rodeo": "Rodeo", "Rowing": "Rowing", "Sailing": "Sailing", "Skiing": "Skiing", "Soccer": "Soccer",
    "Softball": "Softball", "Squash": "Squash", "Swimming": "Swimming", "SwimDivng": "Swimming and diving",
    "SynSwim": "Synchronized swimming", "TblTennis": "Table tennis", "Tennis": "Tennis",
    "Trckcomb": "Track and field", "TrkFldIn": "Indoor track", "TrkFldOut": "Outdoor track",
    "Vollball": "Volleyball", "WaterPolo": "Water polo", "WgtLift": "Weightlifting", "Wrestling": "Wrestling",
    "OthSpts": "Other sports",
}


def sports_label(column):
    """Heading for a colleges_sports.tsv column, or None when it follows no known pattern."""
    measure, _, sport = column.rpartition("_")
    if measure in SPORTS_MEASURES and sport in SPORTS:
        return f"{SPORTS[sport]}: {SPORTS_MEASURES[measure]}"
    return SPORTS_COLUMNS.get(column)


def words(name):
    """`name` in words, sentence case: ipeds_2025_degrees_awarded -> IPEDS 2025 degrees awarded."""
    parts = []
    for part in re.split(r"[_\s]+", name.strip("_")):
        low = part.lower()
        year = re.fullmatch(r"(fy|ipeds|herd|gss)(\d{4})", low)
        if year:
            parts.append(f"{WORDS.get(year[1], 'FY')} {year[2]}")
        elif re.fullmatch(r"p\d{2}", low):
            parts.append(f"{low[1:]}th")
        else:
            parts.append(WORDS.get(low, low))
    text = " ".join(parts)
    return text[:1].upper() + text[1:]


def label(table_id, column):
    """Heading for `column` of the table `table_id` (rankings/... or data/...)."""
    source, _, rel = table_id.partition("/")
    if source == "rankings":
        found = RANKINGS.get(f"{rel}:{column}") or COMMON.get(column) or RANKINGS.get(column)
        return found or words(column)
    if table_id == SPORTS_TABLE and sports_label(column):
        return sports_label(column)
    return COMMON.get(column) or words(column)
