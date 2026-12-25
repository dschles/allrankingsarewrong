#!/usr/bin/env python3
"""Build browse/build_your_ranking/data.js, the data file of the in-browser ranking
builder, from data.

    python3 scripts/build_ranking_builder.py

The file sets window.RANKING_DATA to the criteria catalog, the sidebar filter
groups, the colleges in unitid order and, for each criterion, one value per
college in that order (null where missing). The two distance-from-home
criteria get no values: the page computes them from the coordinates."""
import functools
import json
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rankings import academics, admissions, earnings, money, safety, sports
from rankings.common import ROOT, by_unitid, num, read_tsv, short_name

# Criterion groups in display order, each with its icon.
GROUPS = [
    ("Admissions", "checklist"), ("Research", "flask"), ("Demographics", "community"), ("Location", "map"),
    ("Institutional", "piggy-bank"), ("Outcomes", "growth"), ("Student Experience", "cool-person"),
    ("Safety", "shield"), ("Sports", "football"), ("Brand Prestige", "certificate"),
    ("Popular Rankings", "trophy"), ("Majors", "book"),
]

# Sidebar filters: (key, label). CATEGORY_KEYS maps institution_category to a category key.
CATEGORIES = [
    ("university", "Private University"), ("public", "Public University"), ("catholic", "Catholic University"),
    ("christian", "Christian University"), ("religious", "Religious University (Other)"),
    ("liberal_arts", "Liberal Arts"), ("work-college", "Work College"), ("stem", "STEM"), ("business", "Business"),
    ("military", "Military"), ("maritime", "Maritime"), ("art", "Art"), ("music", "Music"),
]
CATEGORY_KEYS = {"public_university": "public", "religious_affiliated_university": "religious",
                 "liberal-arts": "liberal_arts", **{key: key for key, _ in CATEGORIES}}
# Religious universities are split by the religious_affiliation in colleges_religious.tsv;
# any other affiliation, or none on record, stays in "religious".
RELIGIOUS_CATEGORIES = {"Catholic": "catholic", "Protestant": "christian"}
SPECIALIZED = {"stem", "business", "military", "maritime", "art", "music"}
ACCEPTANCE_TIERS = [("accept-0-25", "0–25%"), ("accept-25-50", "25–50%"), ("accept-50-100", "50–100%"),
                    ("unknown", "Unknown")]
SELECTIVITY_TIERS = [("sel-1-50", "1–50"), ("sel-51-100", "51–100"), ("sel-101-150", "101–150"),
                     ("sel-151-200", "151–200"), ("sel-201-plus", "201+")]

# Macro categories (areas) in display order, with their labels.
AREAS = [
    ("engineering", "Engineering"), ("cs_and_math", "Computer Science"),
    ("physical_math", "Physical Sciences & Math"), ("life_natural_sci", "Life & Natural Sciences"),
    ("agriculture", "Agriculture & Food Science"), ("health", "Health Sciences"),
    ("business_finance", "Business & Economics"), ("humanities", "Humanities"),
    ("social_sciences", "Social Sciences"), ("education", "Education"), ("art", "Arts"), ("pro", "Professional"),
]

# The fixed criteria: (key, group, title, detail, direction). Direction 1 means
# higher is better, -1 lower. Sports, areas and majors are added from the data.
CATALOG = [
    ("selectivity", "Admissions", "Selectivity", "A higher selectivity score is better. It combines the acceptance rate, regular-decision yield and median SAT, as on the Selectivity ranking.", 1),
    ("acceptance_rate", "Admissions", "Acceptance rate", "Lower is better.", -1),
    ("regular_decision_yield", "Admissions", "Yield", "Higher share of admitted regular-decision students enrolling is better.", 1),
    ("median_published_sat", "Admissions", "Published SAT (higher = better)", "Higher median SAT among enrolled students who submitted scores is better.", 1),
    ("median_inferred_sat", "Admissions", "Inferred SAT (higher = better)", "Higher submission-adjusted median SAT, estimated for the whole class, is better.", 1),
    ("test_submit_pct", "Admissions", "Test Submission % (more = better)", "A higher share of enrolled students submitting test scores is better.", 1),
    ("early_decision_advantage", "Admissions", "Early Decision Advantage", "Higher is better: the ED/RD acceptance-rate ratio (hooked applicants removed from the ED rate where estimated) times the ratio of students enrolling through ED to those enrolling through RD.", 1),
    ("tuition", "Admissions", "Tuition", "Lower published out-of-state tuition is better.", -1),
    ("tuition_free_limit", "Admissions", "Free tuition income limit", "A higher family income under which admitted students pay no tuition is better, as each college announces it: the limit open to anyone admitted, else the one for residents of the college's state or region. Colleges without a program count as $0.", 1),
    ("legacy_not_considered", "Admissions", "Legacy (not-considered = better)", "Colleges that do not consider legacy status in admissions rank higher (Common Data Set).", 1),
    ("questbridge", "Admissions", "Accepts QuestBridge", "QuestBridge partner colleges rank higher.", 1),
    ("need_blind_domestic", "Admissions", "Need-blind for domestic applicants", "Colleges that admit domestic applicants without regard to ability to pay rank higher.", 1),
    ("science_research_doctorates", "Research", "Awarded PhDs", "More research doctorates awarded in science, engineering, agriculture, and health is better.", 1),
    ("externally_funded_research_dollars", "Research", "Research funding", "Higher externally funded R&D spending is better. Excludes institutional funding.", 1),
    ("postdocs", "Research", "Postdocs", "More postdoctoral researchers across all reported research areas is better.", 1),
    ("qs_academic_reputation", "Research", "Academic reputation", "Higher QS 2027 academic-reputation score is better.", 1),
    ("qs_citations_per_faculty", "Research", "Citations per faculty", "Higher QS 2027 citations-per-faculty score is better.", 1),
    ("arwu_alumni", "Research", "Nobel and Fields alumni", "Higher ShanghaiRanking (ARWU) 2026 Alumni score is better: alumni who won a Nobel Prize or Fields Medal, weighted toward recent degrees. Colleges not listed by ARWU are missing.", 1),
    ("arwu_award", "Research", "Nobel and Fields faculty", "Higher ShanghaiRanking (ARWU) 2026 Award score is better: staff who won a Nobel Prize in Physics, Chemistry, Medicine or Economics or a Fields Medal while at the college, weighted toward recent prizes. Colleges not listed by ARWU are missing.", 1),
    ("arwu_hici", "Research", "Highly cited researchers", "Higher ShanghaiRanking (ARWU) 2026 HiCi score is better: Clarivate Highly Cited Researchers (December 2025 list) with the college as primary affiliation. Colleges not listed by ARWU are missing.", 1),
    ("usnews_rank", "Popular Rankings", "US News Ranking", "A better (lower) 2027 US News National Universities rank is better. Colleges not on that list, including liberal arts colleges, are missing.", -1),
    ("rank_forbes", "Popular Rankings", "Forbes ranking", "A better (lower) Forbes 2027 rank is better. Unranked colleges are missing.", -1),
    ("rank_qs", "Popular Rankings", "QS ranking", "A better (lower) QS World 2027 rank among US colleges is better. Unranked colleges are missing.", -1),
    ("rank_niche", "Popular Rankings", "Niche ranking", "A better (lower) Niche 2027 rank is better. Unranked colleges are missing.", -1),
    ("rank_time", "Popular Rankings", "TIME ranking", "A better (lower) TIME 2026–2027 rank is better. Unranked colleges are missing.", -1),
    ("rank_linkedin", "Popular Rankings", "LinkedIn ranking", "A better (lower) LinkedIn 2026 rank is better. Unranked colleges are missing.", -1),
    ("rank_times_higher_ed", "Popular Rankings", "Times Higher Education ranking", "A better (lower) Times Higher Education 2027 rank is better. Unranked colleges are missing.", -1),
    ("rank_wsj", "Popular Rankings", "WSJ/College Pulse ranking", "A better (lower) WSJ/College Pulse 2026 rank is better. Unranked colleges are missing.", -1),
    ("undergraduate_size_penalty", "Demographics", "Balanced college size (4,000-16,000)", "4,000–16,000 undergraduates tie for best. A proportional penalty grows below or above that range.", -1),
    ("undergrads_smaller", "Demographics", "Smaller Colleges", "Fewer undergraduates is better.", -1),
    ("undergrads_larger", "Demographics", "Larger Colleges", "More undergraduates is better.", 1),
    ("very_small_penalty", "Demographics", "Penalize Very Small Colleges (below 1,500)", "Colleges with at least 1,500 undergraduates tie for best. A proportional penalty grows below that.", -1),
    ("very_large_penalty", "Demographics", "Penalize Very Large Colleges (above 40,000)", "Colleges with at most 40,000 undergraduates tie for best. A proportional penalty grows above that.", -1),
    ("gender_balance", "Demographics", "Prefer Balanced Male-Female Ratio", "A men's share of students closer to 50% is better.", -1),
    ("single_sex_penalty", "Demographics", "Penalize Single-sex", "Single-sex colleges rank lower than coeducational ones.", -1),
    ("demo_pct_native_american", "Demographics", "Enriched for Native Americans", "A higher share of Native American students is better.", 1),
    ("demo_pct_asian_american", "Demographics", "Enriched for Asians", "A higher share of Asian American students is better.", 1),
    ("demo_pct_african_american", "Demographics", "Enriched for Blacks", "A higher share of Black students is better.", 1),
    ("demo_pct_hispanic", "Demographics", "Enriched for Hispanics", "A higher share of Hispanic students is better.", 1),
    ("demo_pct_white", "Demographics", "Enriched for Whites", "A higher share of White students is better.", 1),
    ("demo_pct_mixed", "Demographics", "Enriched for Multiracial", "A higher share of multiracial students is better.", 1),
    ("demo_pct_international", "Demographics", "Enriched for Internationals", "A higher share of international students is better.", 1),
    ("demo_pct_jewish", "Demographics", "Enriched for Jews", "A higher share of Jewish students is better.", 1),
    ("demo_pct_muslim", "Demographics", "Enriched for Muslims", "A higher share of Muslim students is better.", 1),
    ("diversity", "Demographics", "Diversity", "A domestic racial/ethnic mix closer to the US population (2020 Census) is better: the sum of percentage-point differences across Native American, Asian, Black, Hispanic, White and multiracial shares, each rescaled to total 100%.", -1),
    ("income_richer", "Demographics", "Richer Students", "A higher median parental-income percentile among enrolled students is better (Opportunity Insights).", 1),
    ("income_poorer", "Demographics", "Poorer Students", "A lower median parental-income percentile among enrolled students is better (Opportunity Insights).", -1),
    ("temp_warmer", "Location", "Warmer Weather", "A higher annual mean temperature is better (NOAA 1991–2020 normals at the nearest station).", 1),
    ("temp_colder", "Location", "Colder Weather", "A lower annual mean temperature is better (NOAA 1991–2020 normals at the nearest station).", -1),
    ("winter_warmer", "Location", "Warmer Winters", "A higher December–February mean temperature is better (NOAA 1991–2020 normals at the nearest station).", 1),
    ("summer_cooler", "Location", "Cooler Summers", "A lower June–August mean temperature is better (NOAA 1991–2020 normals at the nearest station).", -1),
    ("comfortable_days", "Location", "More Comfortable Days", "More days a year with comfortable weather is better.", 1),
    ("sunshine_hours", "Location", "More Sunshine", "More sunshine hours a year is better.", 1),
    ("dry_days", "Location", "More Dry Days", "More days a year without precipitation is better.", 1),
    ("humidity", "Location", "Less Humid", "Drier air is better: Very Dry, then Nice, Muggy, and Super Muggy.", -1),
    ("city_bigger", "Location", "Bigger City", "A larger city population is better.", 1),
    ("city_smaller", "Location", "Smaller Town", "A smaller city population is better.", -1),
    ("home_closer", "Location", "Closest to Home", "A shorter straight-line distance from the hometown you choose is better.", -1),
    ("home_farther", "Location", "Furthest from Home", "A longer straight-line distance from the hometown you choose is better.", 1),
    ("ski_access", "Location", "Ski Bums", "More operating downhill ski areas within 100 straight-line miles is better (OpenSkiMap); the nearest slope breaks ties.", 1),
    ("surf_access", "Location", "Surf Bros", "More surf breaks within 100 straight-line miles is better (Surf-Forecast's US list); the nearest break breaks ties.", 1),
    ("financial_health", "Institutional", "Financial health", "Higher financial-health score is better.", 1),
    ("fragility_score", "Institutional", "Financial resilience", "Less fragile is better; the source score is already oriented this way.", 1),
    ("endowment_per_student", "Institutional", "Endowment per student", "Higher endowment per full-time-equivalent student is better (IPEDS finance, FY2024).", 1),
    ("professor_pay", "Institutional", "Professor pay (cost-of-living adjusted)", "Higher average full-professor salary (IPEDS 2024-25, nine-month equated) divided by the BEA regional price parity of the college's metro area or non-metro state is better. Colleges reporting fewer than ten full professors are missing.", 1),
    ("adjusted_earnings", "Outcomes", "Global College Earnings", "Higher degree-weighted inferred earnings five years after graduation is better.", 1),
    ("completion_rate_4yr", "Outcomes", "4-year graduation rate", "Higher four-year completion rate is better.", 1),
    ("completion_rate_6yr", "Outcomes", "6-year graduation rate", "Higher six-year completion rate is better.", 1),
    ("transfer_rate_4yr", "Outcomes", "Transfer-out rate", "Lower four-year transfer-out rate is better.", -1),
    ("qs_employment_outcomes", "Outcomes", "Employment outcomes", "Higher QS 2027 employment-outcomes score is better.", 1),
    ("qs_employer_reputation", "Outcomes", "Employer reputation", "Higher QS 2027 employer-reputation score is better.", 1),
    ("med_school", "Outcomes", "Going on to Medical School", "More medical-school applicants (AAMC, 2025–26 cycle) per 100 graduates is better. Colleges AAMC does not list are missing.", 1),
    ("law_school", "Outcomes", "Going on to Law School", "More law-school applicants (LSAC, 2017) per 100 graduates is better. Colleges outside LSAC's top feeders are missing.", 1),
    ("grad_school", "Outcomes", "Going on to Graduate School", "More alumni earning research doctorates per year (2015–2024) per 100 graduates is better.", 1),
    ("success_score", "Outcomes", "Most Likely to Succeed", "A higher success score per 1,000 undergraduates is better: Wikidata alumni, PitchBook venture-backed founders, self-made Fortune 500 billionaires and Fortune 500 CEOs.", 1),
    ("academic_breadth", "Student Experience", "Variety of Majors", "Broader degree offerings, measured by the effective number of major categories (1 / concentration).", 1),
    ("student_to_faculty_ratio", "Student Experience", "Student–faculty ratio", "Fewer students per instructional faculty member is better. Official IPEDS Fall 2024 ratio.", -1),
    ("median_class_size", "Student Experience", "Smaller classes", "A lower median class size is better (Common Data Set class-section counts). Only colleges publishing a Common Data Set have data.", -1),
    ("niche_student_life_grade", "Student Experience", "Student life", "Better Niche student-life grade is better.", -1),
    ("fire_free_speech_score", "Student Experience", "Free speech", "Higher FIRE free-speech score is better.", 1),
    ("antisemitism_grade", "Student Experience", "ADL antisemitism grade", "A better ADL Campus Antisemitism Report Card grade is better, A to F. Colleges ADL did not grade are missing.", 1),
    ("study_abroad", "Student Experience", "Study abroad", "A higher share of undergraduates studying abroad is better (IIE Open Doors, latest of 2021/22–2023/24). Only colleges on an Open Doors leader list have data.", 1),
    ("party_reports", "Student Experience", "Party School", "More on-campus liquor-law and drug arrests plus disciplinary referrals per 1,000 students per year is better (Clery Act, 2022–24). Referrals measure enforcement as much as drinking.", 1),
    ("straight_men", "Student Experience", "Straight Men", "A higher share of students who are straight men is better (FIRE survey).", 1),
    ("nonstraight_men", "Student Experience", "Non-Straight Men", "A higher share of students who are non-straight men is better (FIRE survey).", 1),
    ("straight_women", "Student Experience", "Straight Women", "A higher share of students who are straight women is better (FIRE survey).", 1),
    ("nonstraight_women", "Student Experience", "Non-Straight Women", "A higher share of students who are non-straight women is better (FIRE survey).", 1),
    ("ideology_liberal", "Student Experience", "More Liberal", "A higher share of liberal students is better (FIRE survey).", 1),
    ("ideology_conservative", "Student Experience", "More Conservative", "A higher share of conservative students is better (FIRE survey).", 1),
    ("ideology_moderate", "Student Experience", "More Moderate", "A higher share of moderate students is better (FIRE survey).", 1),
    ("catholic_affiliation", "Student Experience", "Prefer Catholic Affiliation", "Catholic colleges rank higher; every other college counts as not Catholic.", 1),
    ("protestant_affiliation", "Student Experience", "Prefer Christian/Protestant Affiliation", "Protestant colleges, including non-denominational Christian ones, rank higher; every other college counts as not affiliated.", 1),
    ("non_religious", "Student Experience", "Favor Non-Religious Colleges", "Colleges with no religious affiliation rank higher.", 1),
    ("specialized_penalty", "Student Experience", "Penalize Specialized Colleges", "STEM, business, military, maritime, art and music colleges rank lower than universities and liberal arts colleges.", -1),
    ("burglaries", "Safety", "Fewer burglaries", "Fewer on-campus burglaries per 1,000 students per year is better (Clery Act, 2022–24). Clery counts what is reported to campus authorities.", -1),
    ("sex_offenses", "Safety", "Fewer sex offenses", "Fewer on-campus sex offenses (rape, fondling, incest, statutory rape) reported per 1,000 female students per year is better (Clery Act, 2022–24). These are reports, not convictions, and a zero more often means silence than safety. Colleges with fewer than 100 women are missing.", -1),
    ("sports_division", "Sports", "Competitive Sports Divisions (D1 > D2 > D3 > Non)", "NCAA Division I > II > III > not in the NCAA. Unknown classifications stay missing.", 1),
    ("sports_tier", "Sports", "College sports", "D1 with football > D1 without football > D2 > D3 > non-NCAA. Unknown classifications stay missing.", 1),
    ("usnews_reputation", "Brand Prestige", "Reputation", "A higher US News peer-assessment score (1 to 5) is better. Colleges without a listed score are missing.", 1),
]

# Brand Prestige groups: (key and colleges_ivies.tsv column, title, members).
# They share one exclusive group, so a college in several counts once.
IVY_GROUPS = [
    ("hypsm", "HYPSM", "Harvard, Yale, Princeton, Stanford, and MIT."),
    ("ivy_plus", "Ivy-plus", "Brown, Columbia, Cornell, Dartmouth, Penn, and Duke."),
    ("ivy_adjacent", "Ivy-adjacent", "U. of Chicago, Caltech, Johns Hopkins, Northwestern, Vanderbilt, Rice, WashU, and Carnegie Mellon."),
    ("southern_ivies", "Southern Ivies", "Duke, Emory, Rice, Tulane, Vanderbilt, Wake Forest, UVA, William & Mary, Georgia Tech and UNC Chapel Hill."),
    ("public_ivies", "Public Ivies", "UC Berkeley, UCLA, Michigan, UVA, UNC Chapel Hill, UT Austin, William & Mary, Georgia Tech, Wisconsin, Illinois, Washington, Florida, UCSD, Maryland and Purdue."),
    ("little_ivies", "Little Ivies", "Amherst, Bates, Bowdoin, Colby, Connecticut College, Hamilton, Middlebury, Trinity (CT), Wesleyan, Williams, Swarthmore, Haverford, Vassar, Colgate, Union, Lafayette and Bucknell."),
    ("hidden_ivies", "Hidden Ivies", "Pomona, Claremont McKenna, Harvey Mudd, Carleton, Grinnell, Davidson, Macalester, Oberlin and Kenyon."),
]

# CSRankings criteria: (key and colleges_csrankings.tsv column, major, title, detail).
CS_CRITERIA = [
    ("cs_count_per_faculty", "Computer Science", "CS research per faculty", "Higher CSRankings Systems + Theory Count divided by contributing faculty, 2024–2026, is better."),
    ("total_faculty_count", "Computer Science", "CS faculty count", "More distinct faculty publishing across all 27 CSRankings areas, 2024–2026, is better."),
    ("ai_count_per_faculty", "Artificial Intelligence", "AI research per faculty", "Higher CSRankings AI Count divided by contributing faculty, 2024–2026, is better."),
    ("ai_faculty_count", "Artificial Intelligence", "AI faculty count", "More distinct faculty publishing in AI in CSRankings, 2024–2026, is better."),
]

# QS World 2027 columns (qs_2027_world_<column>_score) and their criterion keys.
QS_WORLD = [("academic_reputation", "qs_academic_reputation"), ("employer_reputation", "qs_employer_reputation"),
            ("citations_per_faculty", "qs_citations_per_faculty"), ("employment_outcomes", "qs_employment_outcomes")]

# QS Subject 2026 indicators (qs_2026_<subject>_<column>_score) and their titles.
QS_INDICATORS = [("academic_reputation", "Academic reputation"), ("employer_reputation", "Employer reputation"),
                 ("citations_per_paper", "Citations per paper"), ("h_index", "H-index")]

# QS subjects: (column part, label, the area key or major it is listed under).
QS_SUBJECTS = [
    ("arts_and_humanities", "Arts & Humanities", "humanities"),
    ("engineering_and_technology", "Engineering & Technology", "engineering"),
    ("life_sciences_and_medicine", "Life Sciences & Medicine", "life_natural_sci"),
    ("natural_sciences", "Natural Sciences", "physical_math"),
    ("social_sciences_and_management", "Social Sciences & Management", "social_sciences"),
    ("archaeology", "Archaeology", "History & Archaeology"),
    ("architecture_built_environment", "Architecture / Built Environment", "Architecture"),
    ("art_and_design", "Art & Design", "Fine & Studio Arts"),
    ("classics_and_ancient_history", "Classics & Ancient History", "History & Archaeology"),
    ("english_language_and_literature", "English Language & Literature", "English, Literature & Writing"),
    ("history", "History", "History & Archaeology"),
    ("history_of_art", "History of Art", "Art History & Management"),
    ("linguistics", "Linguistics", "World Languages & Linguistics"),
    ("modern_languages", "Modern Languages", "World Languages & Linguistics"),
    ("music", "Music", "Music"),
    ("performing_arts", "Performing Arts", "Performing Arts"),
    ("philosophy", "Philosophy", "Philosophy & Ethics"),
    ("theology_divinity_and_religious_studies", "Theology, Divinity & Religious Studies", "Religion"),
    ("computer_science_and_information_systems", "Computer Science & Information Systems", "Computer Science"),
    ("data_science_and_artificial_intelligence", "Data Science & Artificial Intelligence", "Artificial Intelligence"),
    ("engineering_chemical", "Chemical Engineering", "Chemical Engineering"),
    ("engineering_civil_and_structural", "Civil & Structural Engineering", "Civil Engineering"),
    ("engineering_electrical_and_electronic", "Electrical & Electronic Engineering", "Electrical & Computer Engineering"),
    ("engineering_mechanical_aeronautical_and_manufacturing", "Mechanical, Aeronautical & Manufacturing Engineering", "Mechanical Engineering"),
    ("engineering_mineral_and_mining", "Mineral & Mining Engineering", "Energy & Mining Engineering"),
    ("petroleum_engineering", "Petroleum Engineering", "Energy & Mining Engineering"),
    ("agriculture_and_forestry", "Agriculture & Forestry", "Plant & Agricultural Systems"),
    ("anatomy_and_physiology", "Anatomy & Physiology", "Human Biology"),
    ("biological_sciences", "Biological Sciences", "Biology"),
    ("dentistry", "Dentistry", "Dentistry & Oral Health"),
    ("medicine", "Medicine", "Human Biology"),
    ("nursing", "Nursing", "Nursing"),
    ("pharmacy_and_pharmacology", "Pharmacy & Pharmacology", "Pharmacy"),
    ("psychology", "Psychology", "Psychology"),
    ("veterinary_science", "Veterinary Science", "Zoology & Veterinary Sciences"),
    ("chemistry", "Chemistry", "Chemistry"),
    ("earth_and_marine_sciences", "Earth & Marine Sciences", "Earth & Atmospheric Sciences"),
    ("environmental_sciences", "Environmental Sciences", "Environmental Science"),
    ("geography", "Geography", "Geography & Cartography"),
    ("geology", "Geology", "Earth & Atmospheric Sciences"),
    ("geophysics", "Geophysics", "Earth & Atmospheric Sciences"),
    ("materials_science", "Materials Science", "Materials Engineering"),
    ("mathematics", "Mathematics", "Pure Mathematics"),
    ("physics_and_astronomy", "Physics & Astronomy", "Physics & Astronomy"),
    ("accounting_and_finance", "Accounting & Finance", "Finance"),
    ("anthropology", "Anthropology", "Sociology & Anthropology"),
    ("business_and_management_studies", "Business & Management Studies", "Business Administration"),
    ("communication_and_media_studies", "Communication & Media Studies", "Media & Communication Studies"),
    ("development_studies", "Development Studies", "International Relations"),
    ("economics_and_econometrics", "Economics & Econometrics", "Economics"),
    ("education", "Education", "General Education"),
    ("hospitality_and_leisure_management", "Hospitality & Leisure Management", "Hospitality & Tourism"),
    ("law", "Law", "Law"),
    ("library_and_information_management", "Library & Information Management", "Information Technology"),
    ("marketing", "Marketing", "Marketing"),
    ("politics_and_international_studies", "Politics & International Studies", "Government & Politics"),
    ("social_policy_and_administration", "Social Policy & Administration", "Human Development & Social Work"),
    ("sociology", "Sociology", "Sociology & Anthropology"),
    ("sports_related_subjects", "Sports-Related Subjects", "Sports & Fitness"),
    ("statistics_and_operational_research", "Statistics & Operational Research", "Applied Mathematics & Statistics"),
]

# 2020 Census shares of the six domestic groups of colleges_demographics.tsv.
US_POPULATION = [("pct_native_american", 0.7), ("pct_asian_american", 5.9), ("pct_african_american", 12.1),
                 ("pct_hispanic", 18.7), ("pct_white", 57.8), ("pct_mixed", 4.1)]

# Criteria copied from one column: (table, column, criterion key). Cells that
# are not numbers, such as "NR" in the rankings, stay missing.
COLUMNS = [
    ("financial", "financial_score", "financial_health"),
    ("fragility", "fragility_score", "fragility_score"),
    ("financial", "endowment_per_fte", "endowment_per_student"),
    ("classes", "median_class_size", "median_class_size"),
    ("niche_student_life", "niche_student_life_grade", "niche_student_life_grade"),
    ("free_speech", "fire_score", "fire_free_speech_score"),
    ("faculty", "student_to_faculty_ratio", "student_to_faculty_ratio"),
    ("climate", "annual_mean_temp_f", "temp_warmer"),
    ("climate", "annual_mean_temp_f", "temp_colder"),
    ("climate", "winter_mean_temp_f", "winter_warmer"),
    ("climate", "summer_mean_temp_f", "summer_cooler"),
    ("geographic", "comfortable_days", "comfortable_days"),
    ("geographic", "sunshine_hours", "sunshine_hours"),
    ("geographic", "no_ppt_days", "dry_days"),
    ("geographic", "city_population", "city_bigger"),
    ("geographic", "city_population", "city_smaller"),
    ("ideology", "pct_liberal", "ideology_liberal"),
    ("ideology", "pct_conservative", "ideology_conservative"),
    ("ideology", "pct_moderate", "ideology_moderate"),
    ("other_rankings", "forbes_2027", "rank_forbes"),
    ("other_rankings", "qs_2027", "rank_qs"),
    ("other_rankings", "niche_2027", "rank_niche"),
    ("other_rankings", "time_2026_2027", "rank_time"),
    ("other_rankings", "linkedin_2026", "rank_linkedin"),
    ("other_rankings", "times_higher_ed_2027", "rank_times_higher_ed"),
    ("other_rankings", "wsj_college_pulse_2026", "rank_wsj"),
    ("shanghai", "arwu_2026_alumni", "arwu_alumni"),
    ("shanghai", "arwu_2026_award", "arwu_award"),
    ("shanghai", "arwu_2026_hici", "arwu_hici"),
    ("usnews", "2027", "usnews_rank"),
    ("reputation", "usnews_reputation", "usnews_reputation"),
]
TABLES = sorted({table for table, _, _ in COLUMNS} | {
    "selectivity", "tuitions", "legacy", "special", "need_blind_domestic", "tuition_free", "antisemitism",
    "ivies", "demographics", "rankings", "religious", "sports", "retention", "qs", "gender_orientation",
    "med_applicants", "law_applicants", "phd", "csrankings", "research_enriched_2024", "recreation",
    "faculty_pay", "passport", "success"})

# Icons, as {icon: the keys shown with it}. KEY_ICONS is by criterion key;
# SUBJECT_ICONS by area key, sport slug or major slug; MAJOR_ICONS by major
# slug, checked before SUBJECT_ICONS, as SPORT_ICONS is for a sport slug.
# A subject in none of them gets the compass.
KEY_ICONS = {
    "checklist": "acceptance_rate selectivity need_blind_domestic",
    "bolt": "early_decision_advantage",
    "campus": (
        "regular_decision_yield undergraduate_size_penalty undergrads_smaller undergrads_larger "
        "very_small_penalty very_large_penalty hypsm ivy_plus ivy_adjacent southern_ivies "
        "public_ivies little_ivies hidden_ivies"),
    "book": "catholic_affiliation protestant_affiliation non_religious academic_breadth",
    "community": (
        "gender_balance single_sex_penalty diversity cs_faculty_count total_faculty_count "
        "ai_faculty_count"),
    "drafting-tools": "specialized_penalty",
    "calculator": "median_published_sat median_inferred_sat test_submit_pct",
    "price-tag": "tuition tuition_free_limit",
    "pot-of-gold": "endowment_per_student income_richer",
    "conversation": "median_class_size student_to_faculty_ratio fire_free_speech_score",
    "star-of-david": "antisemitism_grade demo_pct_jewish",
    "house": "legacy_not_considered home_closer city_smaller",
    "liberty": "questbridge",
    "flask": "science_research_doctorates",
    "dollar-sign": "externally_funded_research_dollars",
    "microscope": "postdocs",
    "trophy": "arwu_alumni arwu_award usnews_rank sports_division",
    "news": "arwu_hici",
    "lantern": "demo_pct_asian_american",
    "woven-pattern": "demo_pct_hispanic",
    "passport": "demo_pct_international study_abroad",
    "crescent": "demo_pct_muslim",
    "piggy-bank": "income_poorer financial_health",
    "sun": "temp_warmer winter_warmer sunshine_hours",
    "snowflake": "temp_colder summer_cooler",
    "plane": "home_farther",
    "cloud": "dry_days humidity",
    "plant": "comfortable_days",
    "skyline": "city_bigger",
    "shield": "fragility_score burglaries sex_offenses",
    "growth": "adjusted_earnings",
    "graduation": "completion_rate_4yr completion_rate_6yr",
    "exit-sign": "transfer_rate_4yr",
    "medical": "med_school",
    "gavel": "law_school",
    "certificate": "grad_school usnews_reputation",
    "party": "niche_student_life_grade party_reports",
    "male-sign": "straight_men",
    "female-sign": "straight_women",
    "rainbow": "nonstraight_men nonstraight_women",
    "football": "sports_tier",
    "ski": "ski_access",
    "water": "surf_access",
    "car": "professor_pay",
    "rocket": "success_score",
    "chart": "cs_count_per_faculty ai_count_per_faculty",
}
SUBJECT_ICONS = {
    "piggy-bank": "agribusiness-economics",
    "compass": "liberal-arts-interdisciplinary",
    "book": "humanities social-sciences-education",
    "pyramids": "history-archaeology",
    "mona-lisa": "art-history-management",
    "gear": "materials-engineering",
    "palette": "art fine-studio-arts applied-design specific-subjects-education",
    "certificate": "special-education",
    "passport": "international-business international-relations",
    "graduation": "education early-education",
    "network": "cs_and_math information-technology",
    "camera": "digital-arts-photography",
    "atom": "physical_math nuclear-engineering applied-engineering-physics",
    "dna": "life_natural_sci biology molecular-biology-genomics",
    "skeleton": "human-biology",
    "plant": "agriculture ecology-plant-biology environmental-engineering",
    "medical": "health health-services healthcare-administration public-health",
    "briefcase": "business_finance pro",
    "community": "social_sciences human-resources regional-ethnic-studies gender-studies",
    "growth": "finance economics",
    "archery": "archery rifle",
    "baseball": "baseball softball",
    "ball": "basketball water-polo",
    "volleyball": "volleyball beach-volleyball",
    "bowling": "bowling",
    "runner": (
        "cross-country track-field-combined track-field-indoor track-field-outdoor "
        "physical-education rehabilitation"),
    "water": "diving swimming swimming-diving",
    "horse": "equestrian rodeo",
    "fencing": "fencing",
    "football": "football",
    "golf": "golf",
    "gymnast": "gymnastics wrestling",
    "hockey": "ice-hockey field-hockey",
    "lacrosse": "lacrosse",
    "rowing": "rowing",
    "sailboat": "sailing marine-ocean-engineering",
    "ski": "skiing",
    "soccer": "soccer",
    "racket": "squash tennis",
    "weights": "weightlifting sports-fitness",
    "shuttlecock": "badminton",
    "gavel": "law",
    "conversation": "professional-communication media-communication-studies languages-education",
    "utensils": "food-science-nutrition",
    "stage": "performing-arts",
    "house": "architecture construction",
    "megaphone": "marketing",
    "fashion": "fashion-apparel",
    "film": "film",
    "music": "music",
    "calculator": "accounting actuarial-science stem-education",
    "chart": "business-analytics",
    "lightbulb": "entrepreneurship-innovation",
    "rocket": "aerospace-engineering",
    "heart": "biomedical-engineering nursing",
    "oil-well": "energy-mining-engineering",
    "flask": "chemistry",
    "chip": "electrical-computer-engineering",
    "microscope": "laboratory-sciences microbiology-immunology clinical-diagnostics",
    "brain": "psychology",
    "plane": "aviation",
    "map": "geography-cartography",
    "news": "journalism",
    "drafting-tools": "engineering",
    "cool-person": "sports-entertainment-business",
    "skyline": "real-estate",
    "spreadsheet": "industrial-engineering",
    "car": "mechanical-engineering",
    "tooth": "dentistry-oral-health",
    "ear": "phonoaudiology",
    "soldier": "military",
    "fire-truck": "public-safety",
    "computer": "computer-science",
}
MAJOR_ICONS = {
    "plant": (
        "biological-agricultural-engineering environmental-science plant-agricultural-systems "
        "environmental-policy-sustainability"),
    "flask": "chemical-engineering",
    "house": "civil-engineering",
    "drafting-tools": "general-engineering",
    "chip": "artificial-intelligence",
    "computer": "computer-science human-computer-interaction",
    "shield": "cybersecurity",
    "chart": "data-science applied-mathematics-statistics",
    "globe": "earth-atmospheric-sciences",
    "atom": "physics-astronomy",
    "calculator": "pure-mathematics",
    "brain": "neuroscience philosophy-ethics cognitive-science research-experimental-psychology",
    "paw": "zoology-veterinary-sciences",
    "pill": "pharmacy",
    "briefcase": "business-administration",
    "utensils": "hospitality-tourism",
    "book": "english-literature-writing religion",
    "conversation": "world-languages-linguistics",
    "campus": "government-politics",
    "community": "human-development-social-work sociology-anthropology",
    "graduation": "general-education",
    "gear": "manufacturing",
    "sailboat": "naval",
}
KEY_ICONS, SUBJECT_ICONS, MAJOR_ICONS = (
    {key: icon for icon, keys in icons.items() for key in keys.split()}
    for icons in (KEY_ICONS, SUBJECT_ICONS, MAJOR_ICONS))
SPORT_ICONS = {"table-tennis": "racket", "synchronized-swimming": "water"}
SUFFIX_ICONS = [("_earnings", "growth"), ("_share", "chart"), ("_academic_reputation", "certificate"),
                ("_employer_reputation", "briefcase"), ("_employment_outcomes", "briefcase"),
                ("_citations_per_paper", "news"), ("_citations_per_faculty", "news"), ("_h_index", "chart")]


def criterion_icon(key):
    """The icon beside a criterion: by key, then by the key's prefix or
    suffix, then by the sport, area or major the key names."""
    if key in KEY_ICONS:
        return KEY_ICONS[key]
    for prefix, icon in (("rank_", "trophy"), ("demo_", "community"), ("ideology_", "ballot")):
        if key.startswith(prefix):
            return icon
    for suffix, icon in SUFFIX_ICONS:
        if key.endswith(suffix):
            return icon
    kind, _, subject = key.partition("_")
    if kind == "sport":
        subject = subject.partition("_")[2]
    for icons in {"sport": [SPORT_ICONS, SUBJECT_ICONS], "area": [SUBJECT_ICONS],
                  "major": [MAJOR_ICONS, SUBJECT_ICONS]}.get(kind, []):
        if subject in icons:
            return icons[subject]
    return "compass"


def criterion(key, group, title, detail, direction=1, **extra):
    """A catalog entry. `available` is filled in once every value is known."""
    return {"key": key, "title": title, "group": group, "detail": detail, "direction": direction,
            "default_weight": 0, "available": 0, "offering": False, "icon": criterion_icon(key), **extra}


def slug(name):
    """"Fine & Studio Arts" -> "fine-studio-arts"."""
    dashed = "".join(c if c.isalnum() else "-" for c in name.lower())
    return "-".join(part for part in dashed.split("-") if part)


def major_key(major):
    return "major_" + slug(major)


def cell(table, unitid, column):
    """A cell of a {unitid: row} table without surrounding quotes; None when
    the college or the column is absent."""
    value = table.get(unitid, {}).get(column)
    return None if value is None else value.strip('"')


def number(table, unitid, column):
    """A cell as a finite float, else None."""
    value = num(cell(table, unitid, column))
    return value if value is not None and math.isfinite(value) else None


@functools.cache
def selectivity():
    """({unitid: selectivity score}, {unitid: selectivity tier key}). The tier
    is the band of 50 the college's place on the Selectivity ranking falls in:
    highest score first, then the colleges without a score by acceptance rate."""
    rows = admissions.acceptance_order()
    scores = {unitid: s[3] for unitid, s in admissions.selectivity_scores(rows).items()}
    order = sorted(rows, key=lambda r: -scores.get(r["unitid"], -math.inf))
    return scores, {r["unitid"]: SELECTIVITY_TIERS[min(i // 50, 4)][0] for i, r in enumerate(order)}


def acceptance_tier(rate):
    """The acceptance tier key of an acceptance rate given as a fraction."""
    pct = -1.0 if rate is None else rate * 100
    return "accept-0-25" if 0 <= pct <= 25 else "accept-25-50" if 25 <= pct <= 50 \
        else "accept-50-100" if 50 <= pct <= 100 else "unknown"


def college_earnings():
    """{unitid: degree-weighted earnings over its programs with degrees and earnings}."""
    sums = defaultdict(lambda: [0, 0])
    for p in earnings.programs():
        if p["degrees"] > 0 and p["earnings"] is not None:
            sums[p["unitid"]][0] += p["earnings"] * p["degrees"]
            sums[p["unitid"]][1] += p["degrees"]
    return {unitid: total / degrees for unitid, (total, degrees) in sums.items()}


@functools.cache
def category_earnings():
    """{(unitid, major category): (earnings * degrees, degrees)} summed over
    the degree rows that have degrees and regionally adjusted earnings."""
    sums = defaultdict(lambda: [0.0, 0.0])
    for a, e in zip(read_tsv("degrees/degrees_awarded.tsv"), read_tsv("degrees/degrees_earnings.tsv")):
        degrees, earned = num(a["ipeds_2025_degrees_awarded"]), num(e["inferred_earnings_5yr_msa"])
        if degrees is not None and degrees > 0 and earned is not None:
            s = sums[int(a["unitid"]), a["major_category"]]
            s[0] += earned * degrees
            s[1] += degrees
    return sums


def research_totals():
    """({unitid: research doctorates in the six science areas}, {unitid:
    postdocs in the eight areas other than education}). A college missing a
    figure in any of those areas has no total."""
    science = {"agriculture", "cs_and_math", "engineering", "health", "life_natural_sci", "physical_math"}
    phds, postdocs = defaultdict(list), defaultdict(list)
    for r in read_tsv("colleges/colleges_research_categories.tsv"):
        if r["macro_key"] in science:
            phds[int(r["unitid"])].append(academics.integer(r["phds"]))
        if r["macro_key"] != "education":
            postdocs[int(r["unitid"])].append(academics.integer(r["postdocs"]))

    def totals(cells, areas):
        return {unitid: sum(v) for unitid, v in cells.items() if len(v) == areas and None not in v}
    return totals(phds, 6), totals(postdocs, 8)


def catalog_values():
    """{unitid: {criterion key: value}} for the criteria of CATALOG and
    IVY_GROUPS, in unitid order. A missing value is None or not finite."""
    t = {name: by_unitid(f"colleges/colleges_{name}.tsv") for name in TABLES}
    funding_columns = [c for c in next(iter(t["research_enriched_2024"].values()))
                       if c.startswith("herd2024_") and c.endswith("_grand_total")]
    scores, _ = selectivity()
    medians = admissions.published_medians()
    ed_rates = admissions.ed_rates()
    income = money.income_bins()[0]
    clery = {r["unitid"]: r for r in safety.clery_rows("burglary")}
    yearly_degrees = academics.yearly_degrees()
    earned = college_earnings()
    phds, postdocs = research_totals()
    out = {}
    for r in sorted(admissions.college_rows(), key=lambda r: r["unitid"]):
        uid = r["unitid"]

        def n(table, column):
            return number(t[table], uid, column)

        def c(table, column):
            return cell(t[table], uid, column)

        def flag(table, column):
            return {"true": 1.0, "false": 0.0}.get(c(table, column))

        v = out[uid] = {key: n(table, column) for table, column, key in COLUMNS}
        v.update(acceptance_rate=r["acceptance"], adjusted_earnings=earned.get(uid), selectivity=scores.get(uid),
                 completion_rate_6yr=r["grad6"], science_research_doctorates=phds.get(uid), postdocs=postdocs.get(uid))
        # Colleges without a profile carry no graduation figures or size.
        undergrads = None
        if r["profile"]:
            v["completion_rate_4yr"] = n("retention", "completion_rate_4yr")
            v["transfer_rate_4yr"] = n("retention", "transfer_rate_4yr")
            undergrads = admissions.integer(c("demographics", "undergrads"))
        if undergrads is not None and undergrads >= 0:
            v.update(undergrads_smaller=undergrads, undergrads_larger=undergrads,
                     very_small_penalty=max(0.0, (1500 - undergrads) / 1500),
                     very_large_penalty=max(0.0, (undergrads - 40000) / 40000),
                     undergraduate_size_penalty=max(0.0, (4000 - undergrads) / 4000, (undergrads - 16000) / 16000))

        admitted, enrolled = n("selectivity", "regular_decision_admitted"), n("selectivity", "regular_decision_enrolled")
        if admitted is not None and enrolled is not None and admitted > 0 and 0 <= enrolled <= admitted:
            v["regular_decision_yield"] = enrolled / admitted
        # Every ED admit enrolls, so ED admits are the ED enrollment.
        if uid in ed_rates:
            ed_rate, rd_rate, rd_enrolled, ed_admitted, _ = ed_rates[uid]
            if ed_admitted is not None and ed_admitted >= 0 and rd_enrolled is not None and rd_enrolled > 0:
                v["early_decision_advantage"] = ed_rate / rd_rate * ed_admitted / rd_enrolled

        # The inferred median is the published one where every student submitted.
        submit = r["submit"] if r["submit"] is not None and 0 < r["submit"] <= 100 else None
        v["median_published_sat"] = medians.get(uid)
        v["test_submit_pct"] = submit
        if r["sat_p25"] is not None and r["sat_p75"] is not None and submit is not None:
            if submit >= 100:
                v["median_inferred_sat"] = medians.get(uid)
            else:
                inferred = admissions.inferred_quartiles(r["sat_p25"], r["sat_p75"], float(submit))
                v["median_inferred_sat"] = inferred and inferred[1]

        tuition = n("tuitions", "tuition_out_of_state")
        v["tuition"] = tuition if tuition is not None and tuition > 0 else None
        legacy = flag("legacy", "legacy")
        v["legacy_not_considered"] = None if legacy is None else 1.0 - legacy
        v["questbridge"] = flag("special", "questbridge")
        v["need_blind_domestic"] = float(uid in t["need_blind_domestic"])
        # No tuition-free program counts as a $0 limit.
        v["tuition_free_limit"] = max(n("tuition_free", "tuition_free_income_limit") or 0.0, 0.0)
        v["antisemitism_grade"] = {"A": 4.0, "B": 3.0, "C": 2.0, "D": 1.0, "F": 0.0}.get(c("antisemitism", "adl_grade"))
        for key, _, _ in IVY_GROUPS:
            v[key] = float(c("ivies", key) == "true")

        pct_men = n("demographics", "pct_men")
        v["gender_balance"] = abs(pct_men - 0.5) if pct_men is not None and 0 <= pct_men <= 1 else None
        v["single_sex_penalty"] = float(c("rankings", "gender_restricted") in ("female", "male"))
        affiliation = c("religious", "religious_affiliation")
        v["catholic_affiliation"] = float(affiliation == "Catholic")
        v["protestant_affiliation"] = float(affiliation == "Protestant")
        v["non_religious"] = float(not affiliation)
        v["specialized_penalty"] = float(CATEGORY_KEYS.get(c("rankings", "institution_category")) in SPECIALIZED)
        for column in [column for column, _ in US_POPULATION] + ["pct_international", "pct_jewish", "pct_muslim"]:
            v["demo_" + column] = n("demographics", column)
        # Each domestic share is rescaled so the six total 100%, as the US shares are.
        shares = [n("demographics", column) for column, _ in US_POPULATION]
        if all(s is not None and s >= 0 for s in shares) and sum(shares) > 0:
            us_total = sum(p for _, p in US_POPULATION)
            v["diversity"] = sum(abs(s / sum(shares) * 100 - p / us_total * 100)
                                 for s, (_, p) in zip(shares, US_POPULATION))
        enrollees, applicants = money.income_balance(income.get(uid, []))
        v["income_richer"] = v["income_poorer"] = None if applicants is None else enrollees
        for sex in ("men", "women"):
            share, straight = n("gender_orientation", "pct_" + sex), n("gender_orientation", "pct_straight_" + sex)
            if share is not None and straight is not None and 0 <= straight <= 1:
                v["straight_" + sex] = share * straight
                v["nonstraight_" + sex] = share * (1.0 - straight)

        division, football = c("sports", "NCAA"), c("sports", "Football")
        v["sports_division"] = {"D1": 3.0, "D2": 2.0, "D3": 1.0, "No": 0.0}.get(division)
        if division == "D1":
            v["sports_tier"] = 4.0 if football in ("Bowl", "Championship", "Yes") else 3.0 if football == "No" else None
        else:
            v["sports_tier"] = {"D2": 2.0, "D3": 1.0, "No": 0.0}.get(division)
        v["humidity"] = {"Very Dry": 0.0, "Nice": 1.0, "Muggy": 2.0, "Super Muggy": 3.0}.get(c("geographic", "muggyness"))
        for column, key in QS_WORLD:
            v[key] = n("qs", f"qs_2027_world_{column}_score")

        degrees = yearly_degrees.get(uid, 0)
        for key, table, column, years in (("med_school", "med_applicants", "med_applicants", 1),
                                          ("law_school", "law_applicants", "law_applicants_2017", 1),
                                          ("grad_school", "phd", "phd_recipients_2015_2024", 10)):
            count = n(table, column)
            v[key] = count / years / degrees * 100 if count is not None and degrees > 0 else None
        for key, _, _, _ in CS_CRITERIA:
            v[key] = n("csrankings", key)
        hhi = n("fragility", "program_hhi")
        v["academic_breadth"] = 1.0 / hhi if hhi is not None and 0 < hhi <= 1 else None
        # External funding is the total less institutional funds, in every
        # research field; the file is in thousands of dollars.
        funding = [(n("research_enriched_2024", column),
                    n("research_enriched_2024", column.replace("_grand_total", "_institutional")))
                   for column in funding_columns]
        if all(total is not None and own is not None and 0 <= own <= total for total, own in funding):
            v["externally_funded_research_dollars"] = sum((total - own) * 1000 for total, own in funding)

        if uid in clery:
            v.update(burglaries=clery[uid]["burglary"], party_reports=clery[uid]["party"],
                     sex_offenses=clery[uid]["sexoff"])
        # Areas or breaks within 100 miles; the nearest one breaks ties.
        for key, count, miles in (("ski_access", "ski_areas_100mi", "ski_miles"),
                                  ("surf_access", "surf_breaks_100mi", "surf_miles")):
            nearest = n("recreation", miles)
            v[key] = None if nearest is None else (n("recreation", count) or 0.0) - nearest / 10000
        professors = n("faculty_pay", "professors")
        if professors is not None and professors >= 10:
            v["professor_pay"] = n("faculty_pay", "adjusted_professor_salary")
        v["study_abroad"] = next((x for x in (n("passport", f"abroad_rate_{y}") for y in ("2324", "2223", "2122"))
                                  if x is not None), None)
        score, students = n("success", "success_score"), n("demographics", "undergrads")
        if score is not None and students is not None and students > 0:
            v["success_score"] = score / students * 1000
    return out


def sports_criteria(values):
    """Add a 0/1 criterion per men's and per women's sport that some college
    fields, for the colleges with athletics data: those with athletes,
    revenue or expenses in colleges_sports.tsv. Returns the criteria."""
    codes = [code for code, _ in sports.SPORTS] + ["OthSpts"]
    columns = [f"{prefix}_{code}" for code in codes for prefix in (
        "SUM_PARTIC_MEN", "REVENUE_MENALL", "EXPENSE_MENALL", "SUM_PARTIC_WOMEN", "REVENUE_WOMENALL",
        "EXPENSE_WOMENALL", "TOTAL_REVENUE_ALL", "TOTAL_EXPENSE_ALL")] + ["UNDUP_CT_PARTIC_MEN", "UNDUP_CT_PARTIC_WOMEN"]
    athletics = {unitid: r for unitid, r in by_unitid("colleges/colleges_sports.tsv").items()
                 if unitid in values and any(sports.whole(r.get(column)) for column in columns)}
    criteria = []
    for gender, label in (("MEN", "men's"), ("WOMEN", "women's")):
        for code, name in sports.SPORTS:
            fields = {unitid: float(sports.whole(r[f"SUM_PARTIC_{gender}_{code}"]) > 0) for unitid, r in athletics.items()}
            if not any(fields.values()):
                continue
            key = f"sport_{gender.lower()}_{sports.slug(name)}"
            for unitid, value in fields.items():
                values[unitid][key] = value
            criteria.append(criterion(
                key, "Sports", name, f"Prefer a {label} {name} team (EADA athletics data). Must Have requires one.",
                offering=True, section=label.capitalize() + " sports"))
    return criteria


def degree_criteria(values, key, heading, area, majors, scope, min_degrees, **extra):
    """Add the three criteria of an area or a major covering the categories
    in `majors`: degrees awarded, share of the college's degrees, and
    degree-weighted earnings where at least `min_degrees` degrees have them.
    A college with no degree rows has no degrees or share: a listed program
    with no degrees counts as zero. `scope` words the details. Returns
    (the degrees criterion, [the share and earnings criteria])."""
    all_degrees, paid = academics.degrees_by_category(), category_earnings()
    for unitid, v in values.items():
        reported = all_degrees.get(unitid)
        if reported is not None:
            v[key] = sum(reported.get(major, 0) for major in majors)
            if sum(reported.values()) > 0:
                v[key + "_share"] = 100.0 * v[key] / sum(reported.values())
        sums = [paid[unitid, major] for major in majors if (unitid, major) in paid]
        degrees = sum(d for _, d in sums)
        if degrees >= min_degrees:
            v[key + "_earnings"] = sum(total for total, _ in sums) / degrees
    main = criterion(key, "Majors", "Degrees Awarded (More is Better)",
                     f"More degrees awarded {scope} (IPEDS 2025) is better. Must Have requires at least one.",
                     offering=True, area=area, heading=heading, **extra)
    children = [
        criterion(key + "_share", "Majors", "% of Degrees Awarded (More is Better)",
                  f"A larger share of the college's degrees awarded (IPEDS 2025) in {scope.split(' ', 1)[1]} is better.",
                  parent=key),
        criterion(key + "_earnings", "Majors", "Earnings",
                  "Higher degree-weighted inferred earnings five years after graduation, regionally adjusted, "
                  f"is better. Requires at least {min_degrees} degrees.", parent=key),
    ]
    return main, children


def major_criteria(values):
    """Add the area, major, QS subject and CSRankings criteria. Returns them
    in listing order: areas, their sub-items, majors, their sub-items."""
    catalog = sorted(earnings.category_macro().items())
    area_keys = [key for key, _ in AREAS]
    areas, area_children, majors, major_children = [], [], [], []
    for area, label in AREAS:
        members = [major for major, macro in catalog if macro == area]
        if members:
            main, children = degree_criteria(values, "area_" + area, label, area, members, "across this area's majors", 50)
            areas.append(main)
            area_children += children
    for major, area in catalog:
        main, children = degree_criteria(values, major_key(major), major, area, [major], "in this major", 10,
                                         parent="area_" + area)
        majors.append(main)
        major_children += children
    qs = by_unitid("colleges/colleges_qs.tsv")
    for subject, label, target in QS_SUBJECTS:
        shared = sum(1 for s in QS_SUBJECTS if s[2] == target) > 1
        for indicator, name in QS_INDICATORS:
            key = f"qs_{subject}_{indicator}"
            scores = {unitid: number(qs, unitid, f"qs_2026_{subject}_{indicator}_score") for unitid in values}
            if all(score is None for score in scores.values()):
                continue
            for unitid, score in scores.items():
                values[unitid][key] = score
            item = criterion(key, "Majors", f"{label}: {name}" if shared else name,
                             f"Higher QS 2026 {label} {name.lower()} score is better.",
                             parent="area_" + target if target in area_keys else major_key(target))
            (area_children if target in area_keys else major_children).append(item)
    cs = [criterion(key, "Majors", title, detail, parent=major_key(major)) for key, major, title, detail in CS_CRITERIA]
    return areas + area_children + majors + major_children + cs


def build():
    """The RANKING_DATA object."""
    values = catalog_values()
    criteria = [criterion(*entry) for entry in CATALOG]
    criteria += [criterion(key, "Brand Prestige", title, f"{members} Colleges in several Brand Prestige groups "
                           "count once, under the group given the highest priority.", exclusive="ivies")
                 for key, title, members in IVY_GROUPS]
    criteria += sports_criteria(values) + major_criteria(values)

    _, tiers = selectivity()
    categories = by_unitid("colleges/colleges_rankings.tsv")
    geographic = by_unitid("colleges/colleges_geographic.tsv")
    religion = by_unitid("colleges/colleges_religious.tsv")
    degrees = academics.yearly_degrees()

    def category(unitid):
        key = CATEGORY_KEYS.get(cell(categories, unitid, "institution_category"), "")
        if key == "religious":
            return RELIGIOUS_CATEGORIES.get(cell(religion, unitid, "religious_affiliation"), key)
        return key

    colleges = []
    for r in sorted(admissions.college_rows(), key=lambda r: r["unitid"]):
        unitid = r["unitid"]
        college = {"unitid": unitid, "name": r["full_name"], "short_name": short_name(r["full_name"]),
                   "degrees": degrees.get(unitid) or None,
                   "category": category(unitid),
                   "tier": acceptance_tier(r["acceptance"]), "selrank": tiers[unitid],
                   "latitude": number(geographic, unitid, "latitude"),
                   "longitude": number(geographic, unitid, "longitude")}
        colleges.append({k: v for k, v in college.items() if v is not None})

    def value(unitid, key):
        v = values[unitid].get(key)
        if v is None or not math.isfinite(v):
            return None
        return int(v) if v == int(v) else v

    located = sum(1 for c in colleges if "latitude" in c and "longitude" in c)
    columns = {}
    for item in criteria:
        if item["key"].startswith("home_"):
            item["available"] = located
        else:
            column = columns[item["key"]] = [value(c["unitid"], item["key"]) for c in colleges]
            item["available"] = sum(1 for v in column if v is not None)
    return {"criteria": criteria, "criterion_groups": [name for name, _ in GROUPS], "group_icons": dict(GROUPS),
            "categories": CATEGORIES, "acceptance_tiers": ACCEPTANCE_TIERS, "selectivity_tiers": SELECTIVITY_TIERS,
            "colleges": colleges, "values": columns}


if __name__ == "__main__":
    path = os.path.join(ROOT, "browse", "build_your_ranking", "data.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write("window.RANKING_DATA = " + json.dumps(build(), separators=(",", ":"), ensure_ascii=False) + ";\n")
    print("wrote", os.path.relpath(path, ROOT), os.path.getsize(path), "bytes")
