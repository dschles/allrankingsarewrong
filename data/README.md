# Primary data

Source tables for the rankings in `rankings` and for the in-browser ranking builder in `browse/build_your_ranking`. There are three folders.

| Folder | Contents |
| --- | --- |
| `colleges/` | One TSV per topic, keyed by college. |
| `degrees/` | One row per bachelor's program at a college, plus the list of major categories. |
| `other/` | National reference tables and per-college time series. |

## Conventions

- Files are tab-separated with a header row, UTF-8, no quoting.
- `unitid` is the IPEDS unit ID of the college and joins every file. The college set has 1,307 colleges; files that cover all of them have 1,307 rows, and the others cover only the colleges the source reports.
- The second column is the college name, usually `university_name`. A few files name it differently (`institution_name`, `a1_name_of_college_or_university`, `name`), as noted in their sections.
- Units differ between files. Some rates are fractions from 0 to 1 and others are percentages from 0 to 100. Each section states the unit of its columns.
- Missing values are blank in most files. Some files write `NA` or `NR` instead, as noted in their sections.
- "Not documented" in a table means the repository does not record the source or definition of that item.
- Script names refer to the `scripts` folder. Some scripts read raw downloads that are not part of this repository.

## Colleges

### `colleges/colleges_admin_bloat.tsv`

Administrative staffing and spending inputs from IPEDS: staff by occupation (EAP2024, Fall 2024, provisional), 12-month enrollment (EFIA2024, 2023-24) and finance (F2324_F1A / F2324_F2 and DRVF2024, fiscal 2024). One row per college, 1,307 rows, sorted by `unitid`.

Built by `scripts/build_admin_bloat.py`. Staff FTE is full-time headcount plus part-time headcount divided by 3, summed over four occupational categories: management, business and financial operations, office and administrative support, and student and academic affairs and other education services. Medical-school employees are excluded. GASB finance figures are used where present, FASB otherwise. Blank cells mean the college did not report the figure.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `fte_students_2024` | 12-month FTE enrollment, undergraduate plus graduate, 2023-24. Count. |
| `admin_staff_fte_2024` | Staff in the four administrative occupations, FTE, medical school excluded, Fall 2024. Blank for 3 colleges. |
| `admin_spending_fy2024` | Institutional support plus student services expenses, fiscal 2024, dollars. Blank for 18 colleges. |
| `tuition_revenue_fy2024` | Tuition and fees revenue net of discounts and allowances, fiscal 2024, dollars. Blank for 18 colleges. |
| `core_expenses_fy2024` | Core expenses (hospitals, auxiliaries and independent operations excluded), fiscal 2024, dollars. |

### `colleges/colleges_antisemitism.tsv`

Anti-Defamation League campus antisemitism grade. One row per graded college, 150 rows. The year of the ADL report card is not documented. No script builds the file.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `adl_grade` | Letter grade: `A` (26), `B` (66), `C` (49), `D` (5), `F` (4). |

### `colleges/colleges_applications.tsv`

Application plans each college offers. One row per college, 1,307 rows. This file is the base of the college set: the other full-coverage `colleges_*.tsv` files carry the same `unitid` and `university_name` for every row. The source of most columns is not documented. `rolling_admissions` is filled by `scripts/build_rolling_admissions.py` from the Common App 2026-27 "First-year deadlines, fees and requirements" grid.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID of the college. |
| `university_name` | Name of the college as used across the `colleges_*.tsv` files. |
| `accepts_common_app` | `true` or `false`: whether the college takes the Common App. |
| `domestic_students_only` | `true` or `false`. Not documented. It is `true` only for the five federal service academies. |
| `ea_allowed_with_rea` | `true` or `false`. Not documented. It is `true` for four colleges (University of Southern California, Tulane University, Villanova University, Southern Methodist University). |
| `rolling_admissions` | `true` when the Common App grid's RD/Rolling column says "Rolling", `false` when the grid gives a regular decision date, blank when the college is not in the grid (342 rows). |
| `has_restrictive_early_action` | `true` or `false`: the college has an REA round. |
| `has_early_decision_0` | `true` or `false`: the college has an ED round ahead of ED 1, labelled "Early Decision 0" on the site. Two colleges. |
| `has_early_decision_1` | `true` or `false`: the college has an ED 1 round. |
| `has_early_decision_2` | `true` or `false`: the college has an ED 2 round. |
| `has_early_action_1` | `true` or `false`: the college has an EA round. When `has_early_action_2` is `false` this is the college's only EA round. |
| `has_early_action_2` | `true` or `false`: the college has a second EA round. |

### `colleges/colleges_banking_feeders.tsv`

Curated list of the top investment banking feeder colleges, in six tiers. One row per college, 31 rows. Source: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `rank` | Curated order of the list, 1 to 31. |
| `tier` | Tier number, 1 to 6, 1 highest. |
| `tier_name` | Tier label, `Tier 1` to `Tier 6`. |
| `comment` | Display text: the college name, with the business school in parentheses where one is named, for example "University of Pennsylvania (Wharton)". |

### `colleges/colleges_classes.tsv`

Undergraduate class sections by size, from section I3 of each college's CDS. One row per college with a usable recent I3 table, 353 rows: 329 from 2025-26, 23 from 2024-25 and 1 from 2022-23. Lab, discussion and other subsections are excluded. No script in `scripts` builds the file; the counts were extracted from the CDS files directly.

`median_class_size` is the median the college publishes where it publishes one (University of Kansas, Williams College, Skidmore College and Bethel University in Minnesota). Otherwise it is estimated by finding the band that contains half the sections and interpolating uniformly within it: `median = L + w * (N / 2 - C) / f`, where `N` is the total, `C` the count before the median band, `f` the count in that band, `L` its lower boundary and `w` its width (1.5 and 8 for 2-9, 9.5 and 10 for 10-19, and so on, 49.5 and 50 for 50-99). Each section counts equally, whatever its enrollment.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `cds_year` | CDS academic year the counts come from: `2025-26`, `2024-25` or `2022-23`. |
| `class_sections_2_9` | Undergraduate class sections with 2-9 students. Count. |
| `class_sections_10_19` | Sections with 10-19 students. |
| `class_sections_20_29` | Sections with 20-29 students. |
| `class_sections_30_39` | Sections with 30-39 students. |
| `class_sections_40_49` | Sections with 40-49 students. |
| `class_sections_50_99` | Sections with 50-99 students. |
| `class_sections_100_plus` | Sections with 100 or more students. |
| `class_sections_total` | Sum of the seven bands. |
| `median_class_size` | Published or estimated median number of students per class section. One decimal. |

### `colleges/colleges_clery.tsv`

On-campus crime, arrest and disciplinary-referral counts from the Department of Education's Campus Safety and Security Survey (Clery Act), bundle Crime2025EXCEL.zip, calendar years 2022-24. One row per college in the survey, 1,300 rows, sorted by unitid. Built by `scripts/build_clery.py` (run with `uv run --with xlrd`).

Only the on-campus workbooks are used; noncampus and public-property counts are left out. A college's campuses are summed. Every count is the total over the years the college reported, so a yearly rate per 1,000 students is `count / years_reported / clery_students * 1000`.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `clery_students` | Enrollment the institution reports to the survey. Count. |
| `clery_women` | Female enrollment the institution reports to the survey. Count. |
| `years_reported` | Calendar years with data out of 2022-24. 3 for every row. |
| `burglary` | Burglaries (Oncampuscrime `BURGLA`). |
| `motor_vehicle_theft` | Motor vehicle thefts, which include mopeds and golf carts but not bicycles (`VEHIC`). |
| `robbery` | Robberies (`ROBBE`). |
| `aggravated_assault` | Aggravated assaults (`AGG_A`). |
| `rape` | Rapes (`RAPE`). |
| `fondling` | Fondling offenses (`FONDL`). |
| `incest` | Incest offenses (`INCES`). |
| `statutory_rape` | Statutory rapes (`STATR`). |
| `dating_violence` | Dating violence reports (Oncampusvawa `DATING`). |
| `domestic_violence` | Domestic violence reports (Oncampusvawa `DOMEST`). |
| `stalking` | Stalking reports (Oncampusvawa `STALK`). |
| `liquor_arrests` | Arrests for liquor-law violations (Oncampusarrest `LIQUOR`). |
| `drug_arrests` | Arrests for drug-abuse violations (Oncampusarrest `DRUG`). |
| `liquor_referrals` | Referrals for disciplinary action, liquor-law violations (Oncampusdiscipline `LIQUOR`). |
| `drug_referrals` | Referrals for disciplinary action, drug-abuse violations (Oncampusdiscipline `DRUG`). |
| `murder` | Murders (Oncampuscrime `MURD`). |

### `colleges/colleges_climate.tsv`

Temperature normals from the NOAA U.S. Climate Normals 1991-2020 (annual/seasonal, by station). One row per college, 1,307 rows, sorted by unitid. Built by `scripts/build_climate.py`. Each college takes the nearest station, by great-circle distance from its coordinates in `colleges_geographic.tsv`, among stations that report an annual mean temperature. Station elevation is not adjusted for.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `noaa_station` | GHCN-Daily ID of the station used. |
| `noaa_station_name` | Station name as NOAA publishes it. |
| `station_distance_km` | Distance from the college to the station, kilometers. The largest is 43.1. |
| `annual_mean_temp_f` | Annual mean temperature (`ANN-TAVG-NORMAL`), degrees Fahrenheit. |
| `winter_mean_temp_f` | December-February mean temperature (`DJF-TAVG-NORMAL`), degrees Fahrenheit. |
| `summer_mean_temp_f` | June-August mean temperature (`JJA-TAVG-NORMAL`), degrees Fahrenheit. |

### `colleges/colleges_closure_risk.tsv`

Estimated chance that a college closes or is absorbed within six years, with the measures behind it. One row per college, 1,307 rows, of which 1,281 are scored. The 26 unscored rows have only `unitid` and `university_name`. Measures are for fiscal 2024 unless noted.

Built by `scripts/build_closure_risk.py`. The script trains a scorecard on two past snapshots of every four-year college: fiscal 2014 checked against the 2020 IPEDS directory, and fiscal 2019 checked against the 2025 directory. A college counts as closed or absorbed when it is missing from the later directory, inactive in it, or carries a close date. Each measure is cut into bands. A band's evidence is its smoothed log odds of closure against the cohort's (weight of evidence), and neighbouring bands are pooled until the closure rate only rises or only falls along them. A ridge logistic regression on those evidence values sets each measure's weight. A measure is dropped when its own AUC is under 0.58 (unless one band holds at least 5 closures at twice the base rate) or when its weight comes out negative. A missing measure contributes nothing. Private and public colleges are fitted separately. The public outcome is nearly always a merger into a sister campus, so a public college's tier is a consolidation risk. The fitted weights are printed by the script and are not stored in the file.

Sources: IPEDS (HD, finance F1A / F2, EFFY, EF part C and D, ADM, SFA, IC), Federal Student Aid's composite score workbook (award year 2022-23) and Heightened Cash Monitoring list (March 2025), the IRS exempt-organisation Form 990 extract processed in 2024, the Department of Education's DAPIP accreditation actions, and WICHE's Knocking at the College Door projections (11th edition, December 2024).

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `sector` | `private` or `public`, from the finance form the college files. |
| `closure_probability` | Estimated probability of closing or being absorbed within six years, fraction 0-1. |
| `risk_tier` | Tier by probability: `severe` (0.25 or more), `high` (0.10 or more), `elevated` (0.05 or more), `guarded` (0.02 or more), `low`. A recorded distress event raises the tier one step. |
| `undergrads` | 12-month undergraduate headcount (EFFY 2024-25). Count. |
| `primary_reserve` | Expendable net assets divided by total expenses. Ratio. |
| `core_margin` | (Core revenues minus core expenses) divided by core revenues. Fraction; negative is a deficit. |
| `tuition_share` | Net tuition and fees divided by core revenues. Fraction 0-1. |
| `endowment_per_student` | Year-end endowment divided by 12-month headcount of all students. Dollars. |
| `net_tuition_change` | Natural log of net tuition revenue over the same figure five years before. |
| `undergrad_change` | Natural log of undergraduate headcount over the same figure five years before. Uses degree-seeking undergraduates when both EFFY files split them out. |
| `retention` | Full-time first-year retention rate (EF part D). Percent 0-100. |
| `freshman_discount` | Institutional grants to first-time full-time freshmen as a share of sticker tuition (share receiving times average grant, divided by tuition). Fraction; blank when sticker tuition is under $1,000. 35 colleges exceed 1. |
| `admit_rate` | Admitted divided by applicants, fall admissions (ADM). Fraction 0-1. |
| `yield` | Enrolled divided by admitted. Fraction 0-1. |
| `pricing_power` | `none` when the admit rate is over 85% and yield under 15%, otherwise `some`. |
| `composite_score` | Federal Student Aid's financial responsibility composite, -1 to 3. Under 1.5 fails, under 1.0 fails outright. Private colleges only. |
| `cash_monitoring` | Heightened Cash Monitoring status: `no`, `HCM1, financial`, `HCM1, other`, `HCM2`. |
| `days_cash` | (Cash plus savings and temporary investments) divided by daily cash expenses, from the Form 990 extract. Days. Private colleges only; churches do not file. |
| `accreditor_action` | Worst institutional-accreditor action in the three years before the build (DAPIP): `none`, `monitoring`, `warning`, `probation or show cause`. |
| `hs_grads_change` | Natural log of projected high school graduates, class of 2031 over class of 2026 (WICHE), weighted by where first-time students come from: home state, adjacent states, rest of the US. |
| `state_funding_share` | State appropriations divided by core revenues. Fraction 0-1. Public colleges only. |
| `in_system` | `yes` when the college reports as part of a multi-campus system, else `no`. Public colleges only. |
| `endowment_draw` | Endowment spending distribution divided by beginning-of-year endowment. Fraction. Written unscored. |
| `band_<measure>` | The band the college's value falls in, written for each measure kept by at least one sector's scorecard; blank when the value is missing or that sector's scorecard does not use the measure. Band labels are listed below. No band columns exist for `admit_rate`, `yield`, `days_cash`, `hs_grads_change` or `state_funding_share`, which were dropped from scoring. |
| `measures_scored` | Number of non-blank `band_` columns, 7 to 13. |
| `distress_events` | Events (announced exigency, layoffs, programme cuts, downgrades) read from `colleges_distress_events.tsv`, joined with `; `. Blank in every row. |

Band labels:

| Column | Bands |
| --- | --- |
| `band_undergrads` | `under 500`, `500-999`, `1,000-1,999`, `2,000-4,999`, `5,000+` |
| `band_primary_reserve` | `negative`, `under 0.15`, `0.15-0.4`, `0.4-1`, `1+` |
| `band_core_margin` | `deficit over 10%`, `deficit`, `0-5%`, `5%+` |
| `band_tuition_share` | `under 60%`, `60-85%`, `over 85%` |
| `band_endowment_per_student` | `under $5k`, `$5k-20k`, `$20k-75k`, `$75k+` |
| `band_net_tuition_change` | `down 14%+`, `down`, `up to 16%`, `up 16%+` |
| `band_undergrad_change` | `down 22%+`, `down 10-22%`, `flat`, `up 5%+` |
| `band_retention` | `under 60%`, `60-69%`, `70-79%`, `80%+` |
| `band_freshman_discount` | `under 30%`, `30-50%`, `over 50%` |
| `band_pricing_power` | `none`, `some` |
| `band_composite_score` | `fails (under 1.0)`, `zone (1.0-1.4)`, `passes`, `2.5+` |
| `band_cash_monitoring` | `HCM2`, `HCM1, financial`, `HCM1, other`, `no` |
| `band_accreditor_action` | `probation or show cause`, `warning`, `monitoring`, `none` |
| `band_in_system` | `yes`, `no` |

### `colleges/colleges_core_curriculum.tsv`

How much of a core curriculum each college requires, read from its general-education catalog. One row per college when every undergraduate has the same requirements, otherwise one row per bachelor's-granting undergraduate school: 1,914 rows for 1,305 colleges. No script in `scripts` builds the file. The catalog years are not documented.

Each catalog is rated on whether every student must take a course in twelve subjects: composition, literature, a foreign language to the intermediate level, U.S. government or history, economics, mathematics, natural science, fine arts, philosophy, theology, world history and Western civilization. A dedicated requirement scores 1. A subject covered only inside a seminar, or offered as an either/or with another subject, scores 0.5. A menu the student can satisfy outside the subject scores 0. The columns are sums of those credits.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. Repeats when a college has several rows. |
| `university_name` | College name. |
| `school` | The undergraduate school the row rates, spelled as `school_name` in `degrees/degrees_admissions.tsv`. Blank when the college has one set of requirements. Schools that share requirements have duplicate rows. |
| `core_credits` | Credits across the twelve subjects, 0-12 in steps of 0.5. The sum of the five columns below. |
| `credit_stem` | Mathematics and natural science, 0-2. |
| `credit_english` | Composition and literature, 0-2. |
| `credit_hum` | U.S. government or history, economics, philosophy, theology, world history and Western civilization, 0-6. |
| `credit_foreign` | Foreign language to the intermediate level, 0-1. |
| `credit_art` | Fine arts, 0-1. |

### `colleges/colleges_csrankings.tsv`

Computer science publication activity from CSRankings (GitHub revision b2e76bcec658a429c26011530767528839d524df, dated 2026-09-12), for publications in calendar years 2024 through 2026. 2026 is partial in that snapshot. One row per college that CSRankings marks as a US institution and that is in the college set, 195 rows, sorted by unitid. Built by `scripts/build_csrankings.mjs`, which calls `scripts/extract_csrankings.py` to read the pinned snapshot and match institutions by exact normalized name.

For each group of areas, Count is the geometric mean over the areas of (adjusted publication count + 1), as on the CSRankings site with its default venues. CSRankings splits each paper's credit among its coauthors. Faculty counts are publication-active faculty in the snapshot, not department headcount.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `cs_count_per_faculty` | CSRankings Count over the 15 Systems and Theory areas (arch, comm, sec, mod, da, bed, hpc, mobile, metrics, ops, plan, soft, act, crypt, log), divided by `cs_faculty_count`. Ratio, ten decimal places. Blank when `cs_faculty_count` is 0. |
| `ai_count_per_faculty` | CSRankings Count over the 5 AI areas (ai, vision, mlmining, nlp, inforet), divided by `ai_faculty_count`. Blank when `ai_faculty_count` is 0. |
| `cs_faculty_count` | Distinct faculty with at least one included Systems or Theory publication in 2024-2026. Count. |
| `ai_faculty_count` | Distinct faculty with at least one included AI publication in 2024-2026. Count. |
| `total_faculty_count` | Distinct faculty with at least one included publication in any of the 27 CSRankings areas, interdisciplinary areas included. Each person counts once, so this is not the sum of the two columns above. |

### `colleges/colleges_dates.tsv`

Application deadlines and decision dates for the 2026-27 admissions cycle (dates run from October 2026 to April 2027). One row per college, 1,307 rows, sorted by the earliest date in any column. Source: not documented.

All dates are ISO `YYYY-MM-DD`. A round the college does not offer (its `has_` flag in `colleges_applications.tsv` is `false`) has both cells blank. A round it does offer can still have a blank deadline or decision date.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `regular_application_deadline` | RD application deadline. Never blank. |
| `regular_decision_date` | Date RD decisions are released. Never blank. |
| `restrictive_early_action_application_deadline`, `restrictive_early_action_decision_date` | REA deadline and decision date. |
| `early_decision_0_application_deadline`, `early_decision_0_decision_date` | Deadline and decision date of the ED round ahead of ED 1. |
| `early_decision_1_application_deadline`, `early_decision_1_decision_date` | ED 1 deadline and decision date. |
| `early_decision_2_application_deadline`, `early_decision_2_decision_date` | ED 2 deadline and decision date. |
| `early_action_1_application_deadline`, `early_action_1_decision_date` | EA (first round) deadline and decision date. |
| `early_action_2_application_deadline`, `early_action_2_decision_date` | EA second round deadline and decision date. |

### `colleges/colleges_demographics.tsv`

Undergraduate enrollment and its composition. The enrollment, race/ethnicity and sex columns come from IPEDS EFFY2025, the 12-month unduplicated enrollment for 2024-25, restricted to full-time degree/certificate-seeking undergraduates (`EFFYALEV=23`). One row per college, 1,307 rows. `scripts/build_demographics_2025.py` refreshes those columns in place and leaves `pct_jewish`, `pct_muslim`, `pct_in_state` and `pct_in_region` untouched.

All `pct_` columns are fractions from 0 to 1. The race/ethnicity shares divide by `undergrads` and keep four decimal places. Students of unknown race are in the denominator but have no column, so the shares need not sum to 1.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `undergrads` | Full-time degree/certificate-seeking undergraduates enrolled at any point in 2024-25 (`EFYTOTLT`). Count. This is a 12-month headcount, not a fall census figure. |
| `pct_native_american` | American Indian or Alaska Native plus Native Hawaiian or Pacific Islander (`EFYAIANT + EFYNHPIT`). |
| `pct_asian_american` | Asian (`EFYASIAT`). |
| `pct_african_american` | Black or African American (`EFYBKAAT`). |
| `pct_hispanic` | Hispanic (`EFYHISPT`). |
| `pct_white` | White (`EFYWHITT`). |
| `pct_mixed` | Two or more races (`EFY2MORT`). |
| `pct_international` | U.S. nonresident (`EFYNRALT`). |
| `pct_men` | Men (`EFYTOTLM`). |
| `pct_women` | Women (`EFYTOTLW`). |
| `pct_jewish` | Share of students who are Jewish. Source and year: Not documented. |
| `pct_muslim` | Share of students who are Muslim. Present for 28 colleges. Source and year: Not documented. |
| `pct_in_state` | Share of students from the college's own state. Blank for 61 colleges. Source and year: Not documented. |
| `pct_in_region` | Share of students "from region", as the site labels it. Blank for 61 colleges. The definition of region, source and year: Not documented. |

### `colleges/colleges_ed_historic.tsv`

ED applications and admits by year, 2011 to 2025. One row per college, 196 rows. Source: not documented. By the convention of `colleges_waitlist.tsv`, which is described as laid out the same way, the year is the fall the class entered. The site charts these against IPEDS totals and continues the series past 2025 from the per-year selectivity files.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `ed_applied_<year>` | ED applications for that year, count, 2011 through 2025. `0` means the college had no ED round that year. `NA` means no figure. |
| `ed_admitted_<year>` | ED admits for that year, count. Same conventions. |

### `colleges/colleges_endowment_reported.tsv`

Endowment totals that universities have announced for fiscal years after the IPEDS year (fiscal 2025 or 2026), collected by hand from the pages in `source_url`. One row per college that has such a figure, 29 rows. `scripts/build_financial.py` reads it to fill the `latest_endowment_` columns of `colleges_financial.tsv`.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `fiscal_year` | Fiscal year of the announced figure, `2025` or `2026`. |
| `endowment_total` | Announced endowment value. Dollars. |
| `source_url` | Page the figure was read from. |

### `colleges/colleges_faculty.tsv`

Faculty counts and the official student-to-faculty ratio from IPEDS, Fall 2024 (2024-25 collection, provisional release, downloaded September 23, 2026): Human Resources file EAP2024 and enrollment file EF2024D. One row per college, 1,307 rows, sorted by `unitid`.

Built by `scripts/build_faculty.mjs`. Faculty means non-medical instructional staff (EAPCAT 21000), with or without faculty status. It excludes medical-school employees, research-only and public-service-only employees, graduate assistants and non-instructional staff. Counts are institution-wide. Missing source values stay blank; no older year is substituted.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `year` | `2024`: Fall 2024 staffing and enrollment. The HR snapshot date is November 1, 2024. |
| `faculty_full_time` | Full-time non-medical instructional staff (EAPFTTYP). Headcount. |
| `faculty_part_time` | Part-time non-medical instructional staff (EAPPTTYP). Headcount. Blank where the source is blank or not applicable. |
| `faculty_total` | Total non-medical instructional staff (EAPTYP). Headcount. |
| `faculty_fte` | `faculty_full_time` plus (`faculty_total` minus `faculty_full_time`) divided by 3. Six decimals. |
| `student_to_faculty_ratio` | Official IPEDS ratio (STUFACR): students per instructional-staff FTE. Integer. It cannot generally be recreated from the headcounts in this file. |
| `faculty_full_time_source_flag` | IPEDS flag for `faculty_full_time`: `R` reported, `N` NCES nearest-neighbor imputation, `A` not applicable. Blank when there is no source record. |
| `faculty_part_time_source_flag` | The same flag for `faculty_part_time`. |
| `faculty_total_source_flag` | The same flag for `faculty_total`. |
| `student_to_faculty_ratio_source_flag` | The same flag for `student_to_faculty_ratio`. `R` in every row. |

### `colleges/colleges_faculty_pay.tsv`

Full-professor salaries against local prices. Salaries are from IPEDS Human Resources SAL2024_IS (2024-25), locations from HD2024, and price levels from the BEA regional price parities, all items, 2024 (US = 100). One row per college that reports full-professor salaries to IPEDS, 1,279 rows, sorted by `unitid`.

Built by `scripts/build_faculty_pay.py`. A college in a metropolitan statistical area gets that area's parity (BEA table MARPP). Other colleges get the parity of their state's non-metropolitan portion (FRED series `{ST}NMPRPPALL`), or the statewide parity if FRED cannot be reached, in which case `price_area` says "(statewide)".

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `professors` | Full-time full professors, 2024-25. Count. |
| `professor_salary` | Their average salary equated to nine months. Dollars. |
| `all_ranks_salary` | The same average across all instructional ranks. Dollars. |
| `price_area` | The BEA area whose price level applies: a metropolitan area, or a state's non-metropolitan portion. |
| `rpp` | That area's all-items regional price parity, 2024, US = 100. |
| `adjusted_professor_salary` | `professor_salary` times 100 divided by `rpp`. Dollars at national prices. |

### `colleges/colleges_financial.tsv`

A replication of the Forbes College Financial Grades from IPEDS data: finance files F2324_F2, F2324_F1A and DRVF2024 (fiscal 2024), F2223_F2 and F2223_F1A (prior-year total assets), SFA2324, and ADM2022 to ADM2024. One row per college, 1,307 rows; 1,206 have a grade.

Built by `scripts/build_financial.py`. Nine components are each scored 0-1, with full credit at a cutoff and linear credit below it, and multiplied by their points. The points sum to `financial_score` (0-100), `financial_gpa` is the score divided by 100 times 4.5, and the letter grade is the standard grade-point letter nearest the GPA. A college gets a score, GPA and grade only when all nine components are present. Forbes grades only private nonprofits; public colleges are graded here with the GASB analogues. Public systems that report one balance sheet for all campuses leave the two ratios and return on assets blank for each campus.

| Component | Points | Full credit at | Zero credit at |
| --- | --- | --- | --- |
| Endowment per FTE | 15 | $337,980 | 0 |
| Primary reserve ratio | 15 | 2.5 | 0 or below |
| Viability ratio | 10 | 2.5, or no plant debt | 0 or below |
| Core operating margin | 10 | 45% | 0 or below |
| Tuition share of core revenues | 15 | 10% or less | 100% |
| Return on assets | 10 | 7% | 0 or below |
| Admission yield | 10 | 50% | 0 |
| Freshmen with institutional grants | 7.5 | 40% or less | credit falls 0.01 per point above 40%, so 100% earns 0.4 |
| Instruction per FTE | 7.5 | $45,000 | 0 |

Forbes states the cutoffs for endowment, primary reserve, viability, tuition share, institutional grants and instruction. The cutoffs for operating margin, return on assets and yield, the zero point for tuition share, and the GPA-to-letter mapping are assumptions made by the script. Lowest GPA for each letter: A+ 4.25, A 3.85, A- 3.5, B+ 3.15, B 2.85, B- 2.5, C+ 2.15, C 1.85, C- 1.35, D 0.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `fiscal_year` | Fiscal year of the finance data, `2024`. Blank when the college filed no finance form. |
| `accounting_standard` | Form the college filed: `FASB` or `GASB`. State-related publics such as Penn State file FASB. |
| `endowment_per_fte` | Endowment assets per 12-month FTE student, fiscal 2024 (DRVF). Dollars. |
| `endowment_total` | Year-end endowment assets, fiscal 2024. Dollars. Unscored. |
| `latest_endowment_year` | Fiscal year of the newest endowment on record: `2024` from IPEDS, or `2025` / `2026` when `colleges_endowment_reported.tsv` has a newer figure. |
| `latest_endowment_total` | Endowment in that year. Dollars. Unscored. |
| `latest_endowment_per_fte` | `latest_endowment_total` divided by the fiscal 2024 FTE. Dollars. Unscored. |
| `primary_reserve_ratio` | Expendable net assets divided by total expenses. Ratio. |
| `viability_ratio` | Expendable net assets divided by plant-related debt. Ratio; blank when there is no debt. |
| `plant_debt` | Debt related to property, plant and equipment (FASB) or long-term debt (GASB). Dollars. |
| `core_operating_margin` | (Core revenues minus core expenses) divided by core revenues. Fraction. |
| `tuition_pct_core_revenue` | Tuition and fees as a share of core revenues (DRVF). Fraction 0-1. |
| `return_on_assets` | Change in net assets divided by prior-year total assets. Fraction. |
| `admission_yield` | Enrolled divided by admitted, averaged over fall 2022 to fall 2024. Fraction 0-1. |
| `pct_freshmen_institutional_grants` | Share of first-time full-time freshmen receiving institutional grants (SFA 2023-24). Fraction 0-1. |
| `instruction_per_fte` | Instruction expenses per FTE student, fiscal 2024 (DRVF). Dollars. |
| `points_<component>` | Points earned on each component: `endowment`, `primary_reserve`, `viability`, `operating_margin`, `tuition_dependence`, `return_on_assets`, `yield`, `institutional_grants`, `instruction`. Maximums are in the table above. |
| `financial_score` | Sum of the nine `points_` columns, 0-100. |
| `financial_gpa` | Score on a 4.5 scale. |
| `financial_grade` | Letter grade: `A+`, `A`, `A-`, `B+`, `B`, `B-`, `C+`, `C`, `C-`, `D`. |

### `colleges/colleges_fragility.tsv`

A fragility index (demand, operating trajectory, reputation and program mix) and a policy-exposure index (revenue that depends on visas, federal grants, donors and the market for computer science graduates). One row per college, 1,307 rows; 1,305 have a fragility score and 1,289 a policy-exposure score. Neither index was fitted to closures.

Built by `scripts/build_fragility.py` from IPEDS (EFFY2019 and EFFY2025, SFA1819 and SFA2324, IC2018_AY and IC2023_AY, EF2019D and EF2024D, DRVF2021 to DRVF2024, finance files for fiscal 2019, 2020 and 2024), the admissions trend file `other/trends/adm_combined.parquet`, `degrees/degrees_awarded.tsv`, WICHE's projections, `colleges_usnews.tsv`, `colleges_niche_student_life.tsv`, `colleges_tuitions.tsv`, `colleges_geographic.tsv` and `colleges_demographics.tsv`. Trends compare 2018-19 with 2023-24 and skip 2020 to 2022.

Scoring: each scored feature is turned into a percentile within its sector, oriented so 1 is most fragile, then averaged with the weights below over the features a college has. `fragility_score` is 100 minus that weighted mean on a 0-100 scale, so 0 is the most fragile and 100 the least. Missing features drop out and the others are reweighted. Fewer than 7 scored features leaves the score blank. `policy_exposure_score` is built the same way from its five features and is blank with fewer than 3 of them; 0 is the most exposed.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `sector` | `private` or `public`, from `college_type` in `colleges_rankings.tsv`. |
| `intl_tuition_share_est` | (International undergraduates plus graduates) times out-of-state sticker tuition, divided by core revenues, capped at 1. An upper-bound estimate. Fraction 0-1. Policy weight 7.5. |
| `intl_share_grad` | International share of 12-month graduate headcount, 2024-25. Fraction 0-1. Policy weight 7.5. |
| `government_grants_share` | Government grants and contracts as a share of core revenues, fiscal 2024. Fraction 0-1. Policy weight 5. |
| `gifts_share` | Private gifts and contributions from affiliated entities divided by core revenues, fiscal 2024. Fraction 0-1. Policy weight 5. |
| `cs_share_no_absorber` | `cs_share` when engineering plus mathematics and statistics (CIP 14 and 27) are under 5% of completions, else 0. Fraction 0-1. Policy weight 7.5. |
| `interest_expense_share` | Interest expense divided by total expenses, fiscal 2024. Fraction 0-1. Fragility weight 5. |
| `deficit_years` | Fiscal years 2020 to 2024 in which core expenses exceeded core revenues, 0-5. Fragility weight 7.5. |
| `applicants_change` | Natural log of applicants, fall 2023-24 average over fall 2018-19 average. Fragility weight 5, higher is safer. |
| `yield_change` | Admission yield, 2023-24 average minus 2018-19 average. Difference of fractions. Fragility weight 5, higher is safer. |
| `freshmen_change` | Natural log of first-year enrollment, 2023-24 average over 2018-19 average. Fragility weight 5, higher is safer. |
| `undergrad_enrollment_change` | Natural log of 12-month undergraduate headcount, 2024-25 over 2018-19. Fragility weight 5, higher is safer. |
| `discount_change` | Change in institutional grants to first-time full-time freshmen as a share of sticker tuition, 2023-24 minus 2018-19. Difference of fractions; blank when a sticker is under $1,000. Fragility weight 7.5. |
| `retention_change` | Full-time first-year retention rate, fall 2024 minus fall 2019. Percentage points. Fragility weight 5, higher is safer. |
| `hs_grads_change` | Natural log of projected high school graduates, class of 2031 over class of 2026 (WICHE), weighted by student origin: `pct_in_state` on the home state, `pct_in_region` on the adjacent states, the rest on the US. Fragility weight 5, higher is safer. |
| `usnews_rank_change` | Natural log of (mean US News rank 2024-2026 plus 10) over (mean rank 2019-2021 plus 10). Blank unless ranked in both windows (166 colleges have a value). Fragility weight 7.5. |
| `niche_student_life_rank` | Rank in `colleges_niche_student_life.tsv`, 1 is best. Fragility weight 5. |
| `program_hhi` | Herfindahl index of 2025 completions by two-digit CIP, 0-1. Fragility weight 2.5. |
| `health_share` | Share of completions in CIP 51, health professions. Fraction 0-1. Fragility weight 2.5, higher is safer. |
| `intl_share_undergrad` | International share of 12-month undergraduate headcount, 2024-25. Fraction 0-1. Unscored. |
| `cs_share` | Share of completions in CIP 11, computer and information sciences. Fraction 0-1. Unscored. |
| `net_assets_change` | Natural log of total net assets, fiscal 2024 over fiscal 2019. Unscored. |
| `hs_grads_change_state` | The home state's change in projected high school graduates alone. Unscored. |
| `features_scored` | How many of the 13 fragility features went into the score. |
| `fragility_score` | 0-100, higher is less fragile. |
| `fragility_grade` | Letter for the score: `A` (65 or more), `B` (50 or more), `C` (35 or more), `D` (20 or more), `F` (below 20). No college currently has an `F`. |
| `policy_exposure_score` | 0-100, higher is less exposed. |

### `colleges/colleges_free_speech.tsv`

FIRE College Free Speech Rankings: the 2027 rankings, published September 2026, which FIRE's API files under survey year 2026. One row per ranked campus in the college set, 260 rows. Built by `scripts/build_fire_free_speech.py` from `data/fire_rankings.json`, a saved copy of the FIRE rankings API payload.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `fire_year` | FIRE survey year. `2026` in every row. |
| `fire_score` | FIRE overall score, 0-100, higher means a freer speech climate. Values run from 45.0 to 81.4. |
| `fire_rank` | FIRE's overall rank among its ranked campuses, 1 is best. Ranks run to 261; 95 and 148 do not appear in this file. |
| `self_censorship_rank` | FIRE component rank, 1 is best: how often students hold back opinions. |
| `political_tolerance_rank` | FIRE component rank, 1 is best: tolerance for controversial speakers from both sides. |
| `disruptive_conduct_rank` | FIRE component rank, 1 is best: acceptability of shouting down, blocking or using violence against speakers. |

### `colleges/colleges_gender_orientation.tsv`

Gender and sexual-orientation shares of survey respondents, from the pooled respondent file of FIRE's College Free Speech Rankings surveys (fielded by College Pulse), survey years 2020-2026. One row per surveyed college, 268 rows. Built by `scripts/build_fire_gender_orientation.py`. Every survey year a college appears in is pooled, and each respondent is weighted by FIRE's within-campus weight. Respondents who left either question unanswered are dropped from the shares.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `survey_years` | First and last survey year the college appears in, for example `2021-2026`, or a single year. |
| `n_respondents` | Respondents pooled across those years, unweighted count. The smallest is 101. |
| `pct_men` | Weighted male share of respondents, fraction 0-1. Blank at women's colleges (5 rows). |
| `pct_straight_men` | Heterosexual share of the men, fraction 0-1. Blank at women's colleges. |
| `pct_women` | Weighted female share of respondents, fraction 0-1. `pct_men` and `pct_women` do not sum to 1 because gender non-conforming respondents are in the denominator. |
| `pct_straight_women` | Heterosexual share of the women, fraction 0-1. |

### `colleges/colleges_geographic.tsv`

Location and weather summary for each college. One row per college, 1,307 rows. No script in `scripts/` builds this file. The source of the location, population and weather columns is not documented. `scripts/build_climate.py` and `scripts/build_recreation.py` read the coordinates from here.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `city` | City. |
| `state` | Two-letter state code (50 states and DC). |
| `zip_code` | ZIP code, five digits or ZIP+4. |
| `longitude` | Longitude, decimal degrees. |
| `latitude` | Latitude, decimal degrees. |
| `city_population` | Population shown on the site as "Population", rounded. Values run from 3,000 to 14,000,000 and several small cities carry a figure far above their own population (Palo Alto is 2,800,000), so the figure appears to describe a surrounding area. The geography and year are not documented. |
| `comfortable_days` | Days a year with comfortable weather. Count, 28 to 200. The definition of comfortable is not documented. |
| `comfortable_days_pct` | The college's percentile on `comfortable_days` among the colleges, integer 1-100. |
| `sunshine_hours` | Sunshine hours a year. |
| `sunshine_hours_pct` | Percentile on `sunshine_hours`, integer 1-100. |
| `no_ppt_days` | Days a year without precipitation. |
| `no_ppt_days_pct` | Percentile on `no_ppt_days`, integer 0-100. |
| `muggyness` | Summer humidity label: `Nice`, `Very Dry`, `Muggy`, `Super Muggy`. Thresholds: Not documented. |

### `colleges/colleges_honors.tsv`

Honors colleges and programs. One row per college that has one, 147 rows. Source and year: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `honors_college_name` | Name of the honors college or program. |
| `honors_college_students` | Honors students enrolled, count. Blank in 9 rows where enrollment is unpublished. |

### `colleges/colleges_honors_list.tsv`

Curated list of honors colleges behind the site's honors-college ranking. One row per college, 74 rows, all of which are also in `colleges_honors.tsv`. Source: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `rank` | Curated order of the list, 1 to 74. |
| `tier` | Tier number. `1` in every row. |
| `tier_name` | Tier label. `Tier 1` in every row. |
| `comment` | Display text: the college name with a short honors-college label in parentheses, for example "Arizona State University (Arizona State (Barrett))". |

### `colleges/colleges_ideology.tsv`

Student political ideology on a liberal-to-conservative scale, based on FIRE survey data, with estimated scores for colleges FIRE did not survey. One row per college with a score, 935 rows, sorted from most liberal to most conservative. 269 rows carry survey shares; the other 666 have an estimated score only.

`scripts/build_fire_ideology.py` names this file as its output, but the script writes different columns (per-year `pct_<group>_<year>` shares, `princeton_2027`, `niche_2027`). How the five columns here were derived from that output, including the estimation method, is not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `fire_2026_impute` | Ideology score as a fraction from -1 (more liberal) to +1 (more conservative); the site multiplies by 100. Values run from -0.96 to 0.58. Estimated where the college has no survey data. Formula: Not documented. |
| `fire_trend` | Change on the same scale; negative is a shift toward liberal. The period it covers is not documented. `NA` for the 666 colleges without survey data. |
| `pct_liberal` | Share of students identifying as liberal, fraction 0-1. In the build script, liberal is FIRE ideology codes 1-3, the share is weighted by FIRE's school weight and the denominator is all valid ideology responses. Blank without survey data. |
| `pct_moderate` | Share identifying as moderate (code 4), fraction 0-1. |
| `pct_conservative` | Share identifying as conservative (codes 5-7), fraction 0-1. The three shares sum to less than 1 because other identifications stay in the denominator. |

### `colleges/colleges_inflation_hedge.tsv`

Past tuition and instruction spending from IPEDS, for comparing price growth with spending growth: published charges from IC2018_AY, finance from F1314_F1A / F1314_F2 (fiscal 2014) and DRVF2024 (fiscal 2024), and 12-month enrollment from EFIA2014. One row per college, 1,307 rows, sorted by `unitid`.

Built by `scripts/build_inflation_hedge.py`. The 2026-27 tuition these figures are compared with is in `colleges_tuitions.tsv`.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `tuition_fees_in_state_2016_17` | Published in-state tuition and required fees, 2016-17. Dollars. Blank for 9 colleges. |
| `tuition_fees_out_of_state_2016_17` | Published out-of-state tuition and required fees, 2016-17. Dollars. Blank for 9 colleges. |
| `instruction_per_fte_fy2014` | Instruction expenses divided by 12-month FTE enrollment, fiscal 2014. Dollars. Blank for 28 colleges. |
| `instruction_per_fte_fy2024` | Instruction expenses per FTE student, fiscal 2024. Dollars. |
| `tuition_revenue_per_fte_fy2024` | Tuition and fees revenue per FTE student, net of discounts and allowances, fiscal 2024. Dollars. |

### `colleges/colleges_ivies.tsv`

Membership of seven informal prestige groups. One row per college that belongs to at least one group, 63 rows. A college not listed belongs to none. The groupings are curated; no source is documented. A college can belong to more than one group.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `hypsm` | `true` or `false`: Harvard, Yale, Princeton, Stanford and MIT. 5 colleges. |
| `ivy_plus` | `true` or `false`: Brown, Columbia, Cornell, Dartmouth, Penn and Duke. 6 colleges. |
| `ivy_adjacent` | `true` or `false`: University of Chicago, Caltech, Johns Hopkins, Northwestern, Vanderbilt, Rice, Washington University in St. Louis and Carnegie Mellon. 8 colleges. |
| `southern_ivies` | `true` or `false`: Duke, Emory, Rice, Tulane, Vanderbilt, Wake Forest, University of Virginia, William & Mary, Georgia Tech and University of North Carolina at Chapel Hill. 10 colleges. |
| `public_ivies` | `true` or `false`: 15 public universities, among them UC Berkeley, UCLA, Michigan and University of Virginia. |
| `little_ivies` | `true` or `false`: 17 liberal arts colleges, among them Amherst, Williams, Bowdoin and Middlebury. |
| `hidden_ivies` | `true` or `false`: Pomona, Claremont McKenna, Harvey Mudd, Carleton, Grinnell, Davidson, Macalester, Oberlin and Kenyon. 9 colleges. |

### `colleges/colleges_law_applicants.tsv`

Applicants to ABA-accredited law schools by undergraduate college, with their LSAT and GPA profile, for 2015, 2016 and 2017. Source: LSAC's "Top 240 Feeder Schools for ABA Applicants", 2015-2017. One row per college, 226 rows. Only the colleges sending the most applicants are in the source, so a missing college is absent, not low. Applicants are counted, not admits. No script builds the file.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `lsac_codes` | LSAC code of the undergraduate institution. Two codes joined by `;` where LSAC lists the college under two codes (one row). |
| `law_applicants_<year>` | Applicants to ABA-accredited law schools, count, for 2015, 2016 and 2017. |
| `lsat_mean_<year>` | Mean highest LSAT score of that year's applicants, 120 to 180 scale. |
| `gpa_median_<year>` | Median undergraduate GPA of that year's applicants, 4.0 scale. |

### `colleges/colleges_legacy.tsv`

Whether a college considers legacy status in admission. One row per college, 207 rows, all with `cds_year` 2025-26. The `cds_year` column and the CDS name spelling point to the CDS as the source; which CDS item was read is not documented. No script builds it. The site treats a college missing from this file as considering legacy.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `a1_name_of_college_or_university` | College name. |
| `cds_year` | CDS year. `2025-26` in every row. |
| `legacy` | `true` if the college considers legacy status (91 rows), `false` if not (116 rows). |

### `colleges/colleges_library.tsv`

Library use, holdings, spending and staff from the IPEDS Academic Libraries survey (AL2024, fiscal 2024 / 2023-24, provisional), with 12-month FTE enrollment from EFIA2024. One row per college, 1,307 rows, sorted by `unitid`.

Built by `scripts/build_library.py`. Libraries spending under $100,000 report only collections and circulation, so their expense and staff cells are blank.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `fte_students_2024` | 12-month FTE enrollment, undergraduate plus graduate, 2023-24. Count. |
| `library_retrievals_2024` | Total circulation: physical loans plus e-book, e-media and e-serial retrievals, 2023-24. Count. Blank for 27 colleges. |
| `physical_loans_2024` | Physical circulation, 2023-24. Count. Blank for 32 colleges. |
| `physical_books_2024` | Physical books held. Count. Blank for 32 colleges. |
| `library_expenses_2024` | Total library expenses, fiscal 2024. Dollars. Blank for 34 colleges. |
| `library_staff_fte_2024` | Library staff, FTE. Blank for 28 colleges. |

### `colleges/colleges_med_applicants.tsv`

Applicants to U.S. MD-granting medical schools by undergraduate college, 2025-26 cycle. Source: AAMC FACTS Table A-2. One row per college, 196 rows. The AAMC publishes no figures below 50 applicants, so smaller colleges are absent. Applicants are counted, not admits. No script builds the file.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `cycle` | Application cycle. `2025-26` in every row. |
| `med_applicants` | Applicants from the college, count. Minimum 50. |

### `colleges/colleges_need_blind_domestic.tsv`

Colleges that admit domestic applicants without regard to ability to pay. A curated membership list, one row per college, 109 rows. Source: not documented. The site also uses membership as a yes/no criterion in its ranking builder.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `rank` | Curated order of the list, 1 to 109. |
| `tier` | Tier number. `1` in every row. |
| `tier_name` | Tier label. Blank in every row. |
| `comment` | Display text for the row. Here it repeats the college name. |

### `colleges/colleges_need_blind_intl.tsv`

Colleges that are need-blind for international applicants. A curated membership list, one row per college, 10 rows. Source: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `rank` | Curated order of the list, 1 to 10. |
| `tier` | Tier number. `1` in every row. |
| `tier_name` | Tier label. Blank in every row. |
| `comment` | Display text for the row. Here it repeats the college name. |

### `colleges/colleges_niche_student_life.tsv`

Niche "Best College Student Life" grades. One row per college that Niche lists, 1,302 rows, in rank order. Built by `scripts/build_niche.py` from a Niche export. The edition year is not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `niche_student_life_grade` | Niche letter grade as a number: 1 is A+, 2 is A, 3 is A-, down to 12 for D-. |
| `niche_student_life_rank` | Order among the colleges in this file, 1 is best. This is not Niche's published rank. Niche numbers only the top of its list; the script keeps the export's order, slots unranked colleges in by grade and renumbers. The numbers run to 1,303 with one gap (1160). |

### `colleges/colleges_off_cds_admits.tsv`

Admission offers a college makes outside the fall class its CDS counts: spring starts, a first term abroad, a feeder or alternate campus. One row per college and pathway, 15 rows covering 12 colleges. Compiled by hand from the page in `source_url`; no script builds it. The site adds `estimated_admits` over `applicants` to the published acceptance rate to show an adjusted rate.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. Repeats when a college has several pathways. |
| `university_name` | College name. |
| `pathway_name` | Name of the program, for example "N.U.in" or "Spring Start". |
| `pathway_type` | One of `spring_matriculant`, `alternate_campus`, `pre_matriculated_abroad`. |
| `applicants` | The college's total first-year applications, count. The same on every row of a college. |
| `off_cds_enrolled` | Students who enrolled through the pathway, count. |
| `published_offers` | Offers made through the pathway where the college or its press published a count. Blank otherwise. |
| `estimated_yield` | Assumed share of pathway offers that enroll, fraction 0 to 1. Blank when `published_offers` is filled. |
| `estimated_admits` | Offers used by the site, count: `published_offers` where present, otherwise `off_cds_enrolled` divided by `estimated_yield`. |
| `data_status` | Free-text tag stating which term or class the enrolled figure is for and whether the yield is assumed, for example `enrolled_fall_2026_yield_assumed`, `enrolled_approx_yield_assumed`, `offers_reported_spring_2026`. Each of the 11 distinct values is specific to its row. |
| `source_url` | Page the enrolled or offer count was taken from. |

### `colleges/colleges_other_rankings.tsv`

Current ranks from eight publishers side by side, with a composite order. One row per college that appears in at least one of the eight rankings, 794 rows, sorted by `composite`. No script in `scripts/` builds this file. `tests/usnews.rs` checks that `usnews_2027` equals the `2027` column of `colleges_usnews.tsv` and that the rows are in composite order.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `composite` | Position in the composite order, 1 to 794 with no ties. Colleges with three or more available rankings come first, then those with two, then one. Within each group the order is by median published rank, with average rank breaking ties. |
| `forbes_2027` | Forbes 2027 rank. `NR` when not ranked. |
| `qs_2027` | QS 2027 rank. `NR` when not ranked. |
| `niche_2027` | Niche 2027 rank. `NR` when not ranked. |
| `time_2026_2027` | Time 2026-27 rank. `NR` when not ranked. |
| `linkedin_2026` | LinkedIn 2026 rank (50 colleges have one). `NR` when not ranked. |
| `times_higher_ed_2027` | Times Higher Education 2027 rank. `NR` when not ranked. |
| `wsj_college_pulse_2026` | Wall Street Journal / College Pulse 2026 rank (100 colleges have one). `NR` when not ranked. |
| `usnews_2027` | US News 2027 rank. Blank, not `NR`, when the college has none. |

### `colleges/colleges_passport.tsv`

Study-abroad participation and Fulbright, Rhodes and Marshall counts. Sources: IIE Open Doors leading-institutions tables for 2021/22 to 2023/24 (the top 40 of each Carnegie type by undergraduate participation, and by total study-abroad students); the Fulbright Program top-producing institutions table for the U.S. Student program, 2021-22 to 2025-26; Rhodes Trust lists of American Rhodes Scholars, classes of 2021 to 2026; Marshall Scholars, classes of 2021 to 2026. One row per college that appears in any of those sources, 371 rows, sorted by unitid. Built by `scripts/build_passport.py` (run with `uv run --with openpyxl`; needs `pdftotext`).

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `degrees_2025` | Bachelor's degrees awarded in 2024-25, summed from the degrees-awarded table. Count. |
| `abroad_students_2122`, `abroad_students_2223`, `abroad_students_2324` | Study-abroad students in 2021/22, 2022/23 and 2023/24, where Open Doors lists the college. Count. |
| `abroad_rate_2122`, `abroad_rate_2223`, `abroad_rate_2324` | Undergraduate study-abroad participation, percent: study-abroad students divided by undergraduate degrees conferred. It can exceed 100; the largest value is 302.1. |
| `abroad_rate_source` | `IIE` when the rate is the estimate Open Doors publishes. `derived from IPEDS degrees` when the college is only on the by-total list and the rate is its student count divided by `degrees_2025`. Blank when there is no rate. |
| `fulbright_grants` | Fulbright U.S. Student grants, 2021-22 through 2025-26. Count. |
| `fulbright_top_years` | Years in that span the college carried the Top Producer mark, 0 to 5. |
| `fulbright_per_1000` | `fulbright_grants / 5 / degrees_2025 * 1000`: grants a year per 1,000 bachelor's degrees. |
| `rhodes_scholars` | American Rhodes Scholars, classes of 2021 to 2026. Count. |
| `rhodes_per_1000` | `rhodes_scholars / 6 / degrees_2025 * 1000`. |
| `marshall_scholars` | Marshall Scholars, classes of 2021 to 2026. Count. |
| `marshall_per_1000` | `marshall_scholars / 6 / degrees_2025 * 1000`. |

### `colleges/colleges_pca.tsv`

Principal-component coordinates used by the site's Most Similar Schools page. One row per college, 1,307 rows, sorted by unitid. Built by `scripts/build_pca.py` from the ranking builder's `/rankings/data` payload on a running server. Each criterion is percentile-normalized to 0-1 with ties averaged, a missing value is set to 0.5, the matrix is centered but not scaled, and the ten leading components are kept for each of two sets of criteria.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `name` | College name. |
| `category` | Institution category: `Public University`, `Private University`, `Religious University`, `Liberal Arts`, `STEM`, `Art`, `Business`, `Music`, `Military`, `Maritime`, `Work College`. |
| `academics_1` to `academics_10` | Scores on the ten leading components of the academics space: the Majors, Research, Outcomes, Popular Rankings and Brand Prestige criteria, plus selectivity, testing and the academic Student Experience criteria (breadth, class size, faculty ratio, study abroad, specialized colleges). Unitless, five decimal places. |
| `experience_1` to `experience_10` | Scores on the ten leading components of the experience space: Demographics, Location, Institutional, Safety, Sports, the rest of Student Experience, and the cost and admissions-policy criteria. Unitless. |

### `colleges/colleges_phd.tsv`

Research doctorates earned by each college's bachelor's alumni. Source: National Science Foundation, Survey of Earned Doctorates. One row per college, 1,307 rows. No script builds the file.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `phd_recipients_2015_2024` | Research doctorates earned in the United States from 2015 through 2024 by people who took their bachelor's degree at the college, count over the ten years. Blank in 9 rows. |

### `colleges/colleges_qs.tsv`

QS scores from two workbooks: the 2027 QS World University Rankings (version 1.3) and the QS World University Rankings by Subject 2026 (public results version 1.4, all 60 result tabs). One row per college that QS lists under United States of America and that is in the college set, 217 rows, sorted by unitid. 181 of them appear in the World ranking; the rest appear only in subject tabs. Built by `scripts/build_qs.mjs`, which calls `scripts/extract_qs.py`.

The file has 378 columns: 2 identifiers, 16 World columns and 360 subject columns (60 subjects times 6 scores). Ranks, rank bands and prior-year ranks are left out. Every score is a QS score on a 0-100 scale, higher is better, copied as published. A blank means QS published no value; it is not a zero. Published zeros are kept.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `qs_2027_world_country` | Country as QS gives it. Always `United States of America` when present. |
| `qs_2027_world_region` | QS region. Always `Americas` when present. |
| `qs_2027_world_size_classification` | QS size code, copied as published: `S`, `M`, `L`, `XL`. |
| `qs_2027_world_focus_classification` | QS focus code, copied as published: `FC`, `CO`, `FO`. |
| `qs_2027_world_research_classification` | QS research code, copied as published: `VH`, `HI`, `MD`. |
| `qs_2027_world_status` | `Public` or `Private not for Profit`. |
| `qs_2027_world_<indicator>_score` | World 2027 indicator score, 0-100. Indicators: `academic_reputation`, `employer_reputation`, `faculty_student`, `citations_per_faculty`, `international_faculty`, `international_students`, `international_research_network`, `employment_outcomes`, `sustainability`. |
| `qs_2027_world_overall_score` | World 2027 overall composite, 0-100. Blank where QS publishes no overall score (88 of 181 have one). |
| `qs_2026_<subject>_<indicator>_score` | Subject 2026 indicator score, 0-100. Indicators: `academic_reputation`, `employer_reputation`, `citations_per_paper`, `h_index`, `international_research_network`. All five columns exist for every subject, including indicators QS does not use for that subject, which are blank throughout. |
| `qs_2026_<subject>_overall_score` | Subject 2026 overall composite, 0-100. Blank where QS publishes no overall score. |

The 60 `<subject>` values, in column order, are the 5 broad faculty areas (`arts_and_humanities`, `engineering_and_technology`, `life_sciences_and_medicine`, `natural_sciences`, `social_sciences_and_management`) and 55 narrow subjects:

`arts_and_humanities`, `archaeology`, `architecture_built_environment`, `art_and_design`, `classics_and_ancient_history`, `english_language_and_literature`, `history`, `history_of_art`, `linguistics`, `modern_languages`, `music`, `performing_arts`, `philosophy`, `theology_divinity_and_religious_studies`, `engineering_and_technology`, `computer_science_and_information_systems`, `data_science_and_artificial_intelligence`, `engineering_chemical`, `engineering_civil_and_structural`, `engineering_electrical_and_electronic`, `engineering_mechanical_aeronautical_and_manufacturing`, `engineering_mineral_and_mining`, `petroleum_engineering`, `life_sciences_and_medicine`, `agriculture_and_forestry`, `anatomy_and_physiology`, `biological_sciences`, `dentistry`, `medicine`, `nursing`, `pharmacy_and_pharmacology`, `psychology`, `veterinary_science`, `natural_sciences`, `chemistry`, `earth_and_marine_sciences`, `environmental_sciences`, `geography`, `geology`, `geophysics`, `materials_science`, `mathematics`, `physics_and_astronomy`, `social_sciences_and_management`, `accounting_and_finance`, `anthropology`, `business_and_management_studies`, `communication_and_media_studies`, `development_studies`, `economics_and_econometrics`, `education`, `hospitality_and_leisure_management`, `law`, `library_and_information_management`, `marketing`, `politics_and_international_studies`, `social_policy_and_administration`, `sociology`, `sports_related_subjects`, `statistics_and_operational_research`.

### `colleges/colleges_rankings.tsv`

Classification of each college: category, control, reach and single-sex status. One row per college, 1,307 rows. The classification is curated; no source is documented. Despite the file name it holds no ranks.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `institution_category` | Category the site groups the college under. Values: `public_university` (488), `religious_affiliated_university` (338), `liberal-arts` (263), `university` (124), `art` (35), `stem` (30), `business` (8), `military` (6), `music` (5), `maritime` (5), `work-college` (5). The site counts `liberal-arts` and `work-college` as liberal arts colleges. |
| `selectivity_subcategory` | Subgroup used in the selectivity ranking. Blank for 1,185 rows. Values: `art`, `stem`, `business`, `military`, `music`, `maritime`, `work-college` (each repeating `institution_category`), and `female-only` (22), `male-only` (4), `special-needs` (2). |
| `college_type` | Control: `public` (522) or `private` (785). |
| `geographical_reach` | `national` (321) or `regional` (986). The criterion is not documented. |
| `gender_restricted` | `female` (23) or `male` (4) for single-sex colleges. Blank otherwise. |

### `colleges/colleges_recreation.tsv`

Each college's nearest downhill ski area and nearest surf break. Sources: OpenSkiMap `ski_areas.geojson` (US areas with status operating whose activities include downhill) and the Surf-Forecast United States break list. One row per college, 1,307 rows, sorted by unitid. Built by `scripts/build_recreation.py`. Distances are great-circle miles from the coordinates in `colleges_geographic.tsv`.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `ski_area` | Name of the nearest operating downhill ski area. Blank in 2 rows. |
| `ski_state` | Its state, two-letter code. |
| `ski_miles` | Miles to it. |
| `ski_vertical_ft` | Its vertical drop in feet, the highest minus the lowest mapped run elevation. Blank where OpenSkiMap has no run elevations (66 rows). |
| `ski_areas_100mi` | Operating downhill ski areas within 100 miles. Count. |
| `surf_break` | Name of the nearest surf break on the Surf-Forecast US list. |
| `surf_region` | Its Surf-Forecast region (42 values, for example `Lake Michigan`, `New Jersey`, `Florida – Gulf`). Great Lakes breaks are included. |
| `surf_miles` | Miles to it. |
| `surf_breaks_100mi` | Surf breaks within 100 miles. Count. |

### `colleges/colleges_religious.tsv`

Religious affiliation. One row per college that has one, 498 rows. Source: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `religious_affiliation` | Broad tradition: `Protestant` (340), `Catholic` (151), `Latter-day Saints` (5), `Jewish` (2). |
| `religious_group` | Denomination or order, 66 distinct values. The site shows this one as the college's religious affiliation. Catholic rows are `Catholic` or `Catholic (<order>)` with the orders Augustinian, Benedictine, Dominican, Franciscan, Jesuit, Lasallian, Marianist, Norbertine and Vincentian. The other values: African Methodist Episcopal; Assemblies of God; Baptist; Brethren Church; Brethren in Christ; Charis Fellowship; Charismatic Christian; Christian Churches; Christian Methodist Episcopal; Christian Reformed; Christian and Missionary Alliance; Church of God; Church of the Brethren; Church of the Nazarene; Churches of Christ; Churches of Christ in Christian Union; Churches of God; Community of Christ; Disciples of Christ; Disciples of Christ / UCC; Episcopal; Evangelical Covenant Church; Evangelical Friends; Evangelical Lutheran Synod; Free Methodist; Free Will Baptist; General Baptist; Independent Lutheran; Interdenominational Christian; Interdenominational Evangelical; Jewish; Latter-day Saints; Lutheran (ELCA); Lutheran (LCMS); Lutheran (WELS); Mennonite; Mennonite Brethren; Moravian; Multi-denominational; Non-denominational Christian; Non-denominational Evangelical; Nonsectarian (Historical Baptist Ties); Pentecostal Holiness; Presbyterian; Quaker; Reformed Church in America; Seventh-day Adventist; Southern Baptist; United Brethren in Christ; United Church of Christ; United Church of Christ & Baptist; United Church of Christ & Disciples of Christ; United Church of Christ & United Methodist; United Church of Christ, Presbyterian, & United Methodist; United Methodist; Wesleyan Church. |

### `colleges/colleges_reputation.tsv`

US News peer-assessment score. One row per college with a listed score, 81 rows. The US News edition is not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `usnews_reputation` | US News peer-assessment score on a 1 to 5 scale, one decimal, higher is better. Values in the file run from 3.3 to 4.8. |

### `colleges/colleges_research.tsv`

Research level, R&D spending by field and graduate degree counts. One row per college, 1,307 rows. No script in `scripts/` builds this file, and its sources are not documented. The spending columns are blank for 732 colleges and the degree columns for 593.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `research_level` | Carnegie research activity classification: `1`, `2` or `3`, shown on the site as R1, R2, R3. Blank for colleges without one (841). |
| `expenditures_computer_science` | R&D expenditure in computer science, thousands of dollars. Equals `herd2024_computer_science_grand_total` in `colleges_research_enriched_2024.tsv` for 570 of the 571 colleges that have both, so the figures are NSF HERD fiscal 2024. |
| `expenditures_engineering` | R&D expenditure in engineering, thousands of dollars. Equals the HERD fiscal 2024 engineering total for 568 of 571 colleges. |
| `expenditures_math` | R&D expenditure in mathematics, thousands of dollars. Source and year: Not documented. |
| `expenditures_exact_sciences` | R&D expenditure in the "exact sciences", thousands of dollars. Which fields are included: Not documented. |
| `expenditures_earth_sciences` | R&D expenditure in earth sciences, thousands of dollars. Source and year: Not documented. |
| `expenditures_life_sciences` | R&D expenditure in life sciences, thousands of dollars. Source and year: Not documented. |
| `expenditures_psychology` | R&D expenditure in psychology, thousands of dollars. Source and year: Not documented. |
| `expenditures_social_sciences` | R&D expenditure in social sciences, thousands of dollars. Source and year: Not documented. |
| `research_other` | R&D expenditure in other fields, thousands of dollars. Which fields are included: Not documented. |
| `graduate_degrees_biz_econ` | Graduate degrees in business and economics, count. Degree levels, source and year: Not documented. |
| `graduate_degrees_eng_cs_math` | Graduate degrees in engineering, computer science and math, count. Not documented beyond the name. |
| `graduate_degrees_humanities` | Graduate degrees in humanities, count. Not documented beyond the name. |
| `graduate_degrees_life_sci` | Graduate degrees in life sciences, count. Not documented beyond the name. |

### `colleges/colleges_research_categories.tsv`

Research figures by area in long format, the table the college page's Research tab reads. One row per college and research area, 11,061 rows covering 1,245 colleges and nine areas. Built by `scripts/research/build_app_table.py`, which unpivots `colleges_research_enriched_2024.tsv`. A row is written only when at least one measure is non-blank. Blank means the source does not report the figure; zero means the college reported and the figure was nil.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `macro_key` | Research area: `agriculture`, `business_finance`, `cs_and_math`, `education`, `engineering`, `health`, `humanities_social`, `life_natural_sci`, `physical_math`. These correspond in that order to the enriched file's areas `agriculture_food_science`, `business_economics`, `computer_science`, `education`, `engineering`, `health_sciences`, `humanities_social_sciences`, `life_natural_sciences`, `physical_sciences_math`. |
| `expenditure_k` | R&D expenditure in the area from all funding sources, NSF HERD fiscal 2024, thousands of dollars (`herd2024_<area>_grand_total`). |
| `federal_k` | Federally funded R&D expenditure, thousands of dollars (`herd2024_<area>_fed_total`). |
| `business_k` | R&D expenditure funded by business, thousands of dollars (`herd2024_<area>_business`). Blank for HERD short-form colleges. |
| `phds` | Research doctorates awarded in 2023-24, IPEDS completions (`ipeds2024_<area>_doctoral_research_degrees`). Count. |
| `masters` | Master's degrees awarded in 2023-24, IPEDS completions. Count. |
| `doctoral_students` | Doctoral students enrolled, NSF Survey of Graduate Students and Postdoctorates (GSS), fall 2024. Count. Always blank for `education`, which GSS does not survey. |
| `postdocs` | Postdoctoral appointees, GSS fall 2024. Count. Always blank for `education`. |

### `colleges/colleges_research_enriched_2024.tsv`

Research spending, graduate enrollment and graduate degrees by research area in wide format. Sources: NSF HERD fiscal 2024 (standard and short forms), NSF GSS 2024 and IPEDS Completions 2023-24 (file C2024_A). One row per college in `colleges_research.tsv`, 1,307 rows. Built by `scripts/research/build_category_tables.py` (maps HERD fields, GSS disciplines and CIP codes to nine areas using the hand-maintained crosswalks in `other/`) followed by `scripts/research/build_enriched.py` (pivots to wide). `scripts/research/fetch.sh` downloads the raw files.

The file has 238 columns: 16 base columns, 2 HERD flags and 135 HERD columns (9 areas times 15 measures), 1 GSS flag and 56 GSS columns (8 areas times 7 measures), 1 IPEDS flag and 27 IPEDS columns (9 areas times 3 measures).

Blank and zero differ. Every column of a source is blank when the college is absent from that source. When the college is in the source but reports nothing in an area, the value is 0. For HERD short-form colleges, areas the short form cannot separate are blank, and so is all agency and funding-source detail.

`<area>` takes these values: `agriculture_food_science`, `business_economics`, `computer_science`, `education`, `engineering`, `health_sciences`, `humanities_social_sciences`, `life_natural_sciences`, `physical_sciences_math`. GSS columns have no `education` area. GSS covers science, engineering and selected health fields only, so its `business_economics` figures are economics only and its `humanities_social_sciences` figures are psychology and the social sciences only.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `research_level` | Copied from `colleges_research.tsv`: `1`, `2`, `3`, or blank. |
| `expenditures_*`, `research_other`, `graduate_degrees_*` (13 columns) | The columns of the same names in `colleges_research.tsv`, copied unchanged. |
| `herd2024_present` | 1 if the college is in HERD fiscal 2024, else 0 (749 are). |
| `herd2024_form` | `standard` (576), `short` (173), or blank when not in HERD. |
| `herd2024_<area>_grand_total` | R&D expenditure in the area from all sources, thousands of dollars. |
| `herd2024_<area>_fed_total` | Federally funded R&D expenditure, thousands of dollars. |
| `herd2024_<area>_<agency>` | Federally funded expenditure by agency, thousands of dollars. `<agency>` is `dod`, `doe`, `hhs`, `nasa`, `nsf`, `usda` or `fed_other` (all other agencies). |
| `herd2024_<area>_nonfed_total` | Nonfederally funded R&D expenditure, thousands of dollars. |
| `herd2024_<area>_<source>` | Nonfederal expenditure by source, thousands of dollars. `<source>` is `business`, `nonprofit`, `state_local` (state and local government), `institutional` (institution funds) or `nonfed_other` (all other sources). |
| `gss2024_present` | 1 if the college is in GSS 2024, else 0 (549 are). |
| `gss2024_<area>_grad_students` | Graduate students, full-time plus part-time. Count. |
| `gss2024_<area>_masters_students` | Master's students, full-time plus part-time. Count. |
| `gss2024_<area>_doctoral_students` | Doctoral students, full-time plus part-time. Count. |
| `gss2024_<area>_ft_students` | Full-time graduate students. Count. |
| `gss2024_<area>_pt_students` | Part-time graduate students. Count. |
| `gss2024_<area>_postdocs` | Postdoctoral appointees. Count. |
| `gss2024_<area>_nonfaculty_researchers` | Nonfaculty researchers. Count. |
| `ipeds2024_present` | 1 if the college has graduate completions in IPEDS C2024_A, else 0 (1,183 do). |
| `ipeds2024_<area>_masters_degrees` | Master's degrees awarded 2023-24 (AWLEVEL 7, first majors). Count. |
| `ipeds2024_<area>_doctoral_research_degrees` | Research doctorates awarded 2023-24 (AWLEVEL 17). Count. |
| `ipeds2024_<area>_doctoral_professional_degrees` | Professional-practice doctorates awarded 2023-24 (AWLEVEL 18). Count. |

### `colleges/colleges_retention.tsv`

Graduation, transfer-out and first-year retention rates. One row per college, 1,307 rows. No script in `scripts/` builds this file. The transfer and retention rates come from IPEDS (see the table); the source of the two graduation rates is not documented.

All rates are fractions from 0 to 1.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `cds_year` | Academic year label for the row: `2024-25` (1,109 rows) or `2025-26` (198 rows). Which columns it dates is not documented. |
| `completion_rate_4yr` | 4-year graduation rate. Blank for 3 colleges. |
| `completion_rate_6yr` | 6-year graduation rate. |
| `transfer_rate_4yr` | Share of students who transfer out within four years. Source: IPEDS Graduation Rates, GRTYPE 4 divided by GRTYPE 2, with non-reporters filled from IPEDS Outcome Measures. |
| `retention_rate_ft` | Share of full-time first-year students who return for a second year. Source: IPEDS Fall Enrollment part D, `RET_PCF`. |

### `colleges/colleges_sat.tsv`

SAT quartiles of enrolled first-year students and the share who submitted a test score. One row per college that publishes SAT quartiles, 869 rows. The `cds_year` column names the CDS edition (566 rows 2024-25, 297 rows 2025-26, 6 rows 2026-27). No script builds it. Quartiles describe only the students who submitted scores.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `a1_name_of_college_or_university` | College name in the CDS spelling. |
| `cds_year` | CDS year the figures come from. |
| `test_submit` | Share of enrolled students who submitted any test score, percent 0 to 100. |
| `sat_p25`, `sat_p75` | 25th and 75th percentile composite SAT score, 400 to 1600 scale. |
| `sat_rw_p25`, `sat_rw_p75` | 25th and 75th percentile SAT Reading and Writing score, 200 to 800. Blank in two rows. |
| `sat_math_p25`, `sat_math_p75` | 25th and 75th percentile SAT Math score, 200 to 800. Blank in two rows. |

### `colleges/colleges_selectivity.tsv` and `colleges/colleges_selectivity_<year>.tsv`

Applicants, admits, enrollees and acceptance rates for first-year admission, overall, by residency and by round. The per-year files `colleges_selectivity_2024-25.tsv` (941 rows), `colleges_selectivity_2025-26.tsv` (368 rows) and `colleges_selectivity_2026-27.tsv` (126 rows) are the masters, one row per college per CDS year. The 2025-26 CDS describes the class entering in Fall 2025. No script in `scripts/` builds the per-year files, and the source of individual figures is not documented beyond the `cds_year` column. Olin College's 2024-25 applicants and acceptance rates were corrected by hand in December 2026, from 3,150 and 8.0% to the 1,000 and 25.2% it reported to IPEDS for Fall 2024.

`colleges_selectivity.tsv` is derived from the per-year files and should not be edited: the reference database build (`merge_selectivity_years` in `src/college_yaml.rs`) rewrites it, and `tests/selectivity_merge.rs` fails when it is stale. It has one row per college, 1,307 rows, sorted by `acceptance_rate` ascending and then name. The columns are merged in five groups, and each group is taken from the college's newest year in which the group's required columns are all published, or from its newest year when no year qualifies. A row can therefore mix years between groups but not within one. The groups are:

1. `acceptance_rate` (required), with `applied_total`, `admitted_total`, `enrolled_total`. `cds_year` and `university_name` follow this group.
2. The three `regular_decision_*_acceptance_rate` columns by residency (all required).
3. `applied_*` and `admitted_*` by residency (required), with `enrolled_*` by residency, `in_state_pct`, `out_of_state_pct`, `intl_pct`.
4. The three `early_decision_*_acceptance_rate` columns by residency (required), with the two `estimated_unhooked_*` columns.
5. `early_decision_applications`, `early_decision_admitted`, `regular_decision_applications`, `regular_decision_admitted`, `regular_decision_acceptance_rate` (required), with `pct_early_decision`, `regular_decision_enrolled`, `early_decision_acceptance_rate`.

All three per-year files and the merged file share the same header. Rates and shares are fractions from 0 to 1 with three decimals (`0.037` is 3.7%). Counts are whole numbers. `NA` means not published. The two `estimated_unhooked_*` columns are blank, not `NA`, for most colleges.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `cds_year` | CDS year of the row: `2024-25`, `2025-26` or `2026-27`. In the merged file, the year the totals group was taken from. |
| `acceptance_rate` | Overall acceptance rate, fraction. Equal to `admitted_total` over `applied_total` in most rows; about 180 rows across the 2024-25 and 2025-26 files differ from that ratio. |
| `regular_decision_in_state_acceptance_rate`, `regular_decision_out_of_state_acceptance_rate`, `regular_decision_intl_acceptance_rate` | RD acceptance rate for in-state, out-of-state and international applicants, fraction. When the three are identical the college does not publish a split and the value is its single RD rate (900 of 941 rows in 2024-25, 73 of 368 in 2025-26). The site also uses these rates for EA and REA rounds. |
| `early_decision_in_state_acceptance_rate`, `early_decision_out_of_state_acceptance_rate`, `early_decision_intl_acceptance_rate` | ED acceptance rate for in-state, out-of-state and international applicants, fraction. `NA` for colleges with no ED figures. |
| `estimated_unhooked_in_state_ed_acceptance_rate`, `estimated_unhooked_out_of_state_ed_acceptance_rate` | Estimated ED acceptance rate for domestic applicants with hooked applicants removed, fraction. Hooked means legacy, recruited athletes, faculty-related and Questbridge applicants. Present for 116 colleges in the merged file. The estimation method is not documented. |
| `pct_early_decision` | `early_decision_admitted` over `enrolled_total`: ED admits as a share of the entering class, fraction. |
| `in_state_pct`, `out_of_state_pct`, `intl_pct` | Share of the enrolled class that is in-state, out-of-state and international, fraction. The three sum to 1 in all but a few rows. |
| `applied_in_state`, `applied_out_of_state`, `applied_international` | Applicants by residency, count. Published by a minority of colleges (289 in the merged file). |
| `applied_total` | Total first-year applicants, count. |
| `admitted_in_state`, `admitted_out_of_state`, `admitted_international` | Admits by residency, count. |
| `admitted_total` | Total admits, count. |
| `enrolled_in_state`, `enrolled_out_of_state`, `enrolled_international` | Enrolled first-year students by residency, count. |
| `enrolled_total` | Total enrolled first-year students, count. |
| `regular_decision_applications` | `applied_total` minus `early_decision_applications`, count. |
| `regular_decision_admitted` | `admitted_total` minus `early_decision_admitted`, count. |
| `regular_decision_enrolled` | `enrolled_total` minus `early_decision_admitted`, count. Every ED admit is taken to enroll. |
| `early_decision_applications` | ED applications, count. `0` when the college has no ED round. For colleges with REA (for example Harvard) the REA counts are in these columns. |
| `early_decision_admitted` | ED admits, count. |
| `regular_decision_acceptance_rate` | `regular_decision_admitted` over `regular_decision_applications`, fraction. |
| `early_decision_acceptance_rate` | `early_decision_admitted` over `early_decision_applications`, fraction. `NA` when there is no ED round. |

### `colleges/colleges_sex_admissions.tsv`

Applicants, admits and enrollees by sex, from CDS section C1. One row per college, 443 rows, taken from the college's most recent CDS file that reports C1 by sex (400 rows are 2025-26, 42 are 2024-25, one is 2016-17). Built by `scripts/build_cds_sex_waitlist.py`, which reads the CDS files (PDF, xlsx, docx, HTML) as text and applies label patterns. The script leaves out Kent State, Idaho State and Mississippi State and corrects one misprinted count for Cincinnati.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `cds_year` | CDS year the row was read from, for example `2025-26`. |
| `applied_men`, `applied_women` | First-year applicants, count. |
| `admitted_men`, `admitted_women` | Admits, count. |
| `enrolled_men`, `enrolled_women` | Enrolled first-year students, count. |
| `acceptance_rate_men`, `acceptance_rate_women` | Admitted over applied, fraction 0 to 1. |
| `yield_men`, `yield_women` | Enrolled over admitted, fraction 0 to 1. |

A blank cell means the CDS file gave no value. Single-sex colleges have zeros or blanks for the other sex.

### `colleges/colleges_shanghai.tsv`

Three indicator scores from the ShanghaiRanking Academic Ranking of World Universities (ARWU) 2026. One row per college that ARWU lists, 165 rows. A college ARWU does not list is absent; a listed zero is data. No script in `scripts/` builds this file.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name used across these files. |
| `arwu_2026_alumni` | ARWU Alumni score, 0-100: alumni who won a Nobel Prize or Fields Medal, weighted toward recent degrees. |
| `arwu_2026_award` | ARWU Award score, 0-100: staff who won a Nobel Prize in Physics, Chemistry, Medicine or Economics or a Fields Medal while at the college, weighted toward recent prizes. |
| `arwu_2026_hici` | ARWU HiCi score, 0-100: Clarivate Highly Cited Researchers (December 2025 list) with the college as primary affiliation. |

### `colleges/colleges_socioeconomic.tsv`

Opportunity Insights' college-by-parental-income statistics (`CollegeAdmissions_Data.csv`, from https://opportunityinsights.org/paper/collegeadmissions/), covering SAT/ACT takers from the 2011, 2013 and 2015 cohorts at 139 selective colleges. One row per college and parental-income bin, 14 bins per college, 1,946 rows.

Built by `scripts/build_socioeconomic.py`, which replaces the source's `super_opeid` and `name` columns with `unitid` and `university_name`, keeps every statistic column verbatim, and appends three estimated columns (`share_test_takers`, `share_enrolled`, `share_enrolled_oostate`). Rates are fractions 0-1. Relative rates are ratios where 1.0 means the same rate as the comparison group. Numbers from the source are written without a leading zero (`.0167`).

The 14 bins are `0-20`, `20-40`, `40-60`, `60-70`, `70-80`, `80-90`, `90-95`, `95-96`, `96-97`, `97-98`, `98-99`, `99-99.9`, `Top 1` and `Top 0.1`. `Top 1` pools `99-99.9` and `Top 0.1`, so the other 13 are mutually exclusive.

The 72 statistic columns combine a base name with prefixes and suffixes:

| Pattern | Meaning |
| --- | --- |
| `attend` | Attendance rate at the college for test takers in the bin, test-score adjusted. Fraction 0-1. |
| `attend_level` | The same rate across all income groups. It repeats on each of the college's rows. In the unweighted family the name is `attend_unwgt_level`. |
| `rel_attend` | `attend` divided by `attend_level`: the bin's attendance rate relative to students with the same test scores from all income groups. |
| `rel_apply` | The bin's application rate relative to students with the same test scores from all income groups. |
| `rel_att_cond_app` | Attendance rate among applicants, relative to same-score applicants from all income groups. Equal to `rel_attend` divided by `rel_apply`. |
| `stderr_` prefix | Standard error of the named statistic. |
| `_instate`, `_oostate` suffix | The statistic for in-state or out-of-state students. Filled for public colleges only. |
| `_unwgt` | The statistic without the test-score adjustment: the plain rate among test takers in the bin. |
| `_sat` suffix | Not documented. |

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `par_income_bin` | The bin's parental-income percentile, at its midpoint for the bins below the 99th percentile (`10`, `30`, `50`, `65`, ...); `99.400002` for `99-99.9`, `99.5` for `Top 1`, `100` for `Top 0.1`. |
| `par_income_lab` | The bin's label, as listed above. |
| `public` | `Public` or `Private`. |
| `flagship` | `1` for a public flagship, else `0`. |
| `tier` | Opportunity Insights' selectivity tier: `Ivy Plus`, `Other elite schools (public and private)`, `Highly selective private`, `Highly selective public`, `Selective private`, `Selective public`. |
| `tier_name` | The same values as `tier`. |
| `test_band_tier` | A second grouping: `Ivy Plus`, `Tier 2 Private`, `NESCAC`, `Other Top 100 Private`, `Flagship`, `Other Top 100 Public`. Its use in the source is not documented. |
| `share_enrolled` | Estimated share of the college's enrollees from the bin, fraction 0-1. Sums to 1 over the 13 exclusive bins. Opportunity Insights publishes rates, not counts, so the share is `attend_unwgt` times `share_test_takers`, normalised within the college. |
| `share_test_takers` | Fitted share of all SAT/ACT takers in the bin, fraction 0-1, the same for every college. Found by least squares so that each college's bin rates, weighted by these shares, reproduce its overall rate (`attend_unwgt_level`). |
| `share_enrolled_oostate` | The same estimate as `share_enrolled` for a public college's out-of-state students, over the 12 bins that carry residency splits (the 11 bins below the 99th percentile and the pooled `Top 1`; `99-99.9` and `Top 0.1` are blank). |

### `colleges/colleges_special.tsv`

Recruited-athlete counts and Questbridge participation. One row per college, 1,209 rows. Source: not documented. The site reads only `questbridge` from this file, to decide whether Questbridge is listed among the hooks removed from the unhooked ED rate. A college missing from the file is treated as taking part.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `institution_name` | College name. The spelling can differ from `university_name` in the other files (for example "California Institute of Technology"). |
| `athletes_per_year` | Not documented. A count, 0 to 426. |
| `athletes_pct` | Not documented. A fraction 0 to 1. For about a third of rows it equals `athletes_per_year` over `enrolled_total` in `colleges_selectivity.tsv`. |
| `questbridge` | `true` if the college takes part in Questbridge (55 rows), otherwise `false`. |

### `colleges/colleges_sports.tsv`

Athletics participation, revenue and expenses from the U.S. Department of Education's Equity in Athletics Data Analysis (EADA) survey. The survey year is not documented. One row per college in the EADA file, 1,206 rows. No script in `scripts/` builds this file. The site reads it in `src/sports.rs`.

The file has 965 columns: 2 identifiers, 11 institution-level columns and 952 per-sport columns named `<prefix>_<sport code>`. Dollar columns are whole dollars. A blank per-sport cell means the college has no such team; 59 percent of all cells are blank.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `institution_name` | Institution name as EADA spells it (for example `Alabama A & M University`), which differs from `university_name` in the other files. |
| `NCAA` | NCAA division: `D1` (350), `D2` (274), `D3` (376), or `No` (206) when the college is not in the NCAA. |
| `Football` | Football classification: `Bowl` (128) and `Championship` (126) are the two Division I football subdivisions; `Yes` (375) is a football team at a D2 or D3 college; `No` (577) is no football. |
| `UNDUP_CT_PARTIC_MEN`, `UNDUP_CT_PARTIC_WOMEN` | Unduplicated male and female athletes: one who plays on several teams counts once. Count. |
| `EFMaleCount`, `EFFemaleCount` | Full-time male and female undergraduates, as EADA reports them. Count. |
| `STUDENTAID_MEN`, `STUDENTAID_WOMEN`, `STUDENTAID_TOTAL` | Athletically related student aid, dollars. The total exceeds men plus women in 104 rows; the reason is not documented. |
| `GRND_TOTAL_REVENUE`, `GRND_TOTAL_EXPENSE` | The athletics department's grand total revenue and expenses, dollars. They include money not attributed to any team and are reported only for both sexes together. |
| `PARTIC_MEN_<sport>`, `PARTIC_WOMEN_<sport>` | Participants on the men's team and on the women's team. Count. `PARTIC_MEN_` has 30 sports (none for Badminton, Eqstrian, FldHcky, Rifle, Softball, SynSwim, TblTennis); `PARTIC_WOMEN_` has 34 (none for Baseball, Football, SynSwim). Every other prefix has all 37 sports. |
| `PARTIC_COED_MEN_<sport>`, `PARTIC_COED_WOMEN_<sport>` | Men and women on a coed team. Count. |
| `SUM_PARTIC_MEN_<sport>`, `SUM_PARTIC_WOMEN_<sport>` | Men and women in the sport across the single-sex and coed teams (`PARTIC_` plus `PARTIC_COED_`, which holds in every row). The site uses these as the athlete counts. |
| `TOTAL_OPEXP_MENWOMEN_<sport>`, `TOTAL_OPEXP_COEDTEAM_<sport>`, `TOTAL_OPEXP_INCLCOED_<sport>` | EADA operating expenses, dollars: men's and women's teams together, the coed team, and their sum. These are smaller than the `EXP_` figures. The site does not read them and the definition of operating expenses is not documented here. |
| `REV_MEN_<sport>`, `REV_WOMEN_<sport>` | Revenue of the men's team and of the women's team, dollars. |
| `REV_COED_MEN_<sport>`, `REV_COED_WOMEN_<sport>`, `TOTAL_REV_COED_<sport>` | Coed-team revenue attributed to men, to women, and their sum, dollars. |
| `REVENUE_MENALL_<sport>`, `REVENUE_WOMENALL_<sport>` | Men's revenue and women's revenue in the sport with the coed share included (`REV_` plus `REV_COED_`), dollars. |
| `TOTAL_REVENUE_ALL_<sport>` | Revenue in the sport for men and women together, as EADA totals it, dollars. |
| `EXP_MEN_<sport>`, `EXP_WOMEN_<sport>`, `TOTAL_EXP_MENWOMEN_<sport>` | Expenses of the men's team, of the women's team, and their sum, dollars. |
| `EXP_COED_MEN_<sport>`, `EXP_COED_WOMEN_<sport>`, `TOTAL_EXP_COED_<sport>` | Coed-team expenses attributed to men, to women, and their sum, dollars. |
| `EXPENSE_MENALL_<sport>`, `EXPENSE_WOMENALL_<sport>` | Men's expenses and women's expenses in the sport with the coed share included, dollars. |
| `TOTAL_EXPENSE_ALL_<sport>` | Expenses in the sport for men and women together, as EADA totals them, dollars. |

The 37 `<sport>` codes:

| Code | Sport |
| --- | --- |
| `Archery` | Archery |
| `Badminton` | Badminton |
| `Baseball` | Baseball |
| `Bskball` | Basketball |
| `BchVoll` | Beach volleyball |
| `Bowling` | Bowling |
| `XCountry` | Cross country |
| `Diving` | Diving |
| `Eqstrian` | Equestrian |
| `Fencing` | Fencing |
| `FldHcky` | Field hockey |
| `Football` | Football |
| `Golf` | Golf |
| `Gymn` | Gymnastics |
| `IceHcky` | Ice hockey |
| `Lacrsse` | Lacrosse |
| `Rifle` | Rifle |
| `Rodeo` | Rodeo |
| `Rowing` | Rowing |
| `Sailing` | Sailing |
| `Skiing` | Skiing |
| `Soccer` | Soccer |
| `Softball` | Softball |
| `Squash` | Squash |
| `Swimming` | Swimming |
| `SwimDivng` | Swimming and diving |
| `SynSwim` | Synchronized swimming |
| `TblTennis` | Table tennis |
| `Tennis` | Tennis |
| `Trckcomb` | Track and field (combined) |
| `TrkFldIn` | Track and field (indoor) |
| `TrkFldOut` | Track and field (outdoor) |
| `Vollball` | Volleyball |
| `WaterPolo` | Water polo |
| `WgtLift` | Weightlifting |
| `Wrestling` | Wrestling |
| `OthSpts` | Other sports |

### `colleges/colleges_states.tsv`

State and control of each college. One row per college, 1,350 rows: the 1,307 colleges of `colleges_applications.tsv` plus 43 outside that set. Sorted by `unitid`. Source: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `state` | Two-letter postal abbreviation. The 50 states and `DC`. |
| `name` | College name. The spelling is the formal name and can differ from `university_name` in the other files. |
| `type` | Control: `public` (524) or `private` (826). |

### `colleges/colleges_success.tsv`

Counts of four kinds of prominent alumni and a success score that combines them. One row per college with a score, 1,257 rows, highest score first. The years the counts cover are not documented, and no script in `scripts` builds the file.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `wiki` | People with a Wikidata "educated at" claim on the college. Count. |
| `pitchbook_founders` | Venture-backed founders counted by PitchBook. Count. |
| `self_made_billionaires` | Self-made billionaire alumni, inherited fortunes excluded. Count. The list they are drawn from is not documented. |
| `fortune_500_ceo` | Fortune 500 chief executives. Count. |
| `success_score` | Score combining the four counts. The formula is not documented. The "Most Likely to Succeed" ranking divides it by undergraduate enrollment. |

### `colleges/colleges_testing.tsv`

Standardized-test policy. One row per college, 1,307 rows. Source and year: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `test_policy` | `required` (59 rows), `optional` (1,170) or `blind` (78): whether applicants must submit a score, may submit one, or scores are not considered. |
| `sat_single_sitting` | `true` if the college uses the best single sitting (Reading and Writing plus Math from one test date), `false` if it superscores across sittings. `true` in 71 rows. |

### `colleges/colleges_tuition_free.tsv`

Colleges that promise free tuition to families below a stated income, with the threshold. Figures were read from each college's official financial aid, admissions or news pages, cited in `source_url`. One row per college with such a policy, 153 rows; colleges without one have no row. Rows are sorted by threshold, largest first, then by name.

A college is included when an official page states a family income at or below which admitted students pay no tuition. Programs that cover tuition only after other grants are applied count. Thresholds are the most recently announced policy, even when it takes effect with a future entering class. Excluded: free tuition with no income cap or based only on residency, programs defined only by Pell eligibility or a poverty-line multiple with no dollar figure, and state scholarships a college merely accepts. System-wide programs get one row per campus.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `tuition_free_income_limit` | Family income at or below which admitted students pay no tuition. Dollars. Usually adjusted gross income with typical assets. |
| `full_cost_free_income_limit` | Income at or below which the college also covers housing and food, where the policy states one (27 rows). Dollars. Equal to the tuition limit when the program covers full cost at a single threshold. |
| `effective_class` | First entering class the current threshold applies to, as `fall YYYY` (`fall 2020` to `fall 2027`). Blank when the policy is long-standing or the start is not stated. |
| `residency` | `all` when any admitted student qualifies (43 rows), otherwise the state or region the program is limited to, as free text (for example `New York`, `North Carolina, South Carolina`, `Philadelphia County, Pennsylvania`). Citizenship rules are in `notes`. |
| `program_name` | The college's name for the program. Blank when unnamed. |
| `source_url` | Page the threshold was read from. |
| `notes` | Asset tests, Pell or GPA requirements, half-tuition tiers above the limit, previous thresholds, and how the figure was verified. |

### `colleges/colleges_tuitions.tsv`

List prices for 2026-27 with net-price and aid figures from the College Scorecard and IPEDS. One row per college, 1,307 rows. How the list prices were collected is not documented; no script in `scripts` builds the file.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `cds_year` | Academic year of the list prices. `2026-27` in every row. |
| `tuition_in_state` | Published tuition and required fees for in-state students. Dollars. `0` at four service academies. |
| `tuition_out_of_state` | Published tuition and required fees for out-of-state students. Dollars. Equal to the in-state figure at colleges that charge one price. |
| `food_and_housing_on_campus_first_year` | First-year on-campus food and housing. Dollars. Blank for 35 colleges that publish none. |
| `scholarship_non_aid_total` | Not documented. Dollars; equals `scholarship_non_aid_avg` times `scholarship_non_aid_students`. Filled for 169 colleges. |
| `scholarship_non_aid_avg` | Not documented. Dollars. |
| `scholarship_non_aid_students` | Not documented. Count. |
| `scorecard_net_price_in_state` | College Scorecard average net price: full cost of attendance less grant aid (`NPT4_PUB` for publics, else `NPT4_PRIV`). Dollars. Publics report in-state students only. |
| `scorecard_net_price_out_of_state` | The same figure for private colleges only (`NPT4_PRIV`); blank for publics. Dollars. |
| `ipeds_books_supplies` | Books and supplies allowance in the cost of attendance (Scorecard `BOOKSUPPLY`). Dollars. |
| `ipeds_other_expenses` | Other (personal) expenses allowance for on-campus students (Scorecard `OTHEREXPENSE_ON`). Dollars. |
| `ipeds_grant_aid_pct` | Share of first-year students who receive any grant aid, IPEDS 2023-24. Percent 0-100. |

### `colleges/colleges_urls.tsv`

Homepage and alternate name of each college. One row per college, 1,307 rows, sorted by `university_name`. `tests/url_tsvs.rs` requires the same `unitid` set and names as `colleges_applications.tsv`. Source of the URLs: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `alias` | Alternate or formal name, for example "California State Polytechnic University - Pomona" for "Cal Poly - Pomona". Blank in 1,262 rows. |
| `url` | Homepage URL of the college. |

### `colleges/colleges_usnews.tsv`

Published US News ranks by edition year, 1984 to 2027. One row per college that appears in the US News data in any edition, 244 rows. Which US News list the ranks come from is not documented. No script in `scripts/` builds this file.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution identifier. |
| `university_name` | College name. Some rows use a longer spelling than the other files (for example `Massachusetts Institute of Technology` here, `MIT` elsewhere), so join on `unitid`. |
| `1984`, `1986`, `1988` to `2027` | Published rank in that edition, 1 is best (42 columns; there are no 1985 or 1987 columns). `NR` means not ranked in that edition. A blank means no value is available for that edition. The site treats both as unavailable. |

### `colleges/colleges_waitlist.tsv`

Waiting-list counts from CDS section C2, 2021 to 2025. One row per college with any waiting-list count in those files, 234 rows. Built by `scripts/build_cds_sex_waitlist.py`. The year is the first year of the CDS file name, so 2025 is the 2025-26 CDS (Fall 2025 admissions). For Montclair State, Pratt and Dayton, which report more students admitted off the list than accepted a place on it, the script sets accepted equal to admitted.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. |
| `university_name` | College name. |
| `waitlist_offered_<year>` | Applicants offered a place on the waiting list, count, 2021 through 2025. |
| `waitlist_accepted_<year>` | Applicants who accepted a place on the waiting list, count. |
| `waitlist_admitted_<year>` | Applicants admitted from the waiting list, count. |

A blank cell means no figure for that year.

### `colleges/school_urls.tsv`

Registry of the undergraduate schools and colleges inside each university, with their web pages. One row per college and school, 4,025 rows covering all 1,307 colleges. Sorted by `university_name`, then `school_name`. Each `(unitid, school_name)` pair is unique. The site takes school names and URLs from this file. Source of the URLs: not documented.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID. Repeats for each school of a college. |
| `university_name` | College name, matching `colleges_applications.tsv`. |
| `school_name` | Name of the school within the college, for example "College of Arts and Sciences". |
| `url` | Web page of the school. |

## Degrees

Five `degrees_*.tsv` files (awarded, earnings, debt, admissions and selectivity) hold the same 63,082 rows: one row per bachelor's program at a college, for 1,307 colleges, 1,230 CIP codes and 106 major categories. A row is identified by `unitid`, `cip_code`, `major_name` and `major_category` together. `unitid` plus `cip_code` is almost unique (63,074 distinct pairs) because a few colleges list one CIP code under more than one major name. The files are kept in the same row order by `scripts/sort_tsvs.py` (college order, then `school_name`, `cip_code`, `major_name`), and `tests/degrees_tsv.rs` checks that the awarded, earnings and admissions files line up row for row. `scripts/resync_major_files.py` realigns the other four files after rows of `degrees_awarded.tsv` are renamed or deleted by hand, and `scripts/merge_absent_cips.py` adds new rows to the files from a report written by `scripts/build_degrees_2025.py`.

These key columns open every file and are not repeated in the tables below.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution id. |
| `university_name` | College name as used across the repository. |
| `cip_code` | Six-digit CIP code of the program, written `NN.NNNN`. 89 rows carry a letter suffix (for example `14.0000a`, `45.0601b`) that IPEDS does not use; it separates majors a college lists under one CIP code. |
| `major_name` | The college's own name for the major. |
| `major_category` | One of the 106 categories defined in `degrees/majors.yaml`. |

### `degrees/degrees_awarded.tsv`

Bachelor's degrees awarded per program per year, from IPEDS Completions, 2015 to 2025. 63,082 rows, 59 columns.

The 2025 columns are built by `scripts/build_degrees_2025.py` from the IPEDS Completions file `c2025_a.csv`. It reads only `AWLEVEL=5` (bachelor's degree) rows and skips the institution grand-total row (`CIPCODE` 99). First-major rows (`MAJORNUM=1`) feed every 2025 column except `ipeds_2025_degrees_awarded_secondary`, which is the total from the second-major row (`MAJORNUM=2`). A program with no 2025 bachelor's row gets 0. The script that built the 2015 to 2024 columns is not in the repository; the 2025 script says its layout matches the 2024 columns.

All values are counts of degrees. The website draws every degree count it shows from the 2025 columns.

| Column | Meaning |
| --- | --- |
| `ipeds_<year>_degrees_awarded` | Bachelor's degrees awarded as a first major. Years 2015 to 2025. For 2025 this is IPEDS `CTOTALT`. |
| `ipeds_<year>_degrees_awarded_male` | Of those, awarded to men. Years 2015 to 2025. For 2025 this is `CTOTALM`. |
| `ipeds_<year>_degrees_awarded_female` | Of those, awarded to women. Years 2015 to 2025. For 2025 this is `CTOTALW`. |
| `ipeds_<year>_degrees_awarded_international` | Of those, awarded to U.S. nonresidents. Years 2015 to 2025. For 2025 this is `CNRALT`. |
| `ipeds_<year>_degrees_awarded_secondary` | Bachelor's degrees awarded in the program as a second major. 2024 and 2025 only. |
| `ipeds_<year>_asian` | First-major degrees awarded to Asian students. 2024 and 2025 only. For 2025 this is `CASIAT`. |
| `ipeds_<year>_black` | First-major degrees awarded to Black or African American students. 2024 and 2025 only. For 2025 this is `CBKAAT`. |
| `ipeds_<year>_hispanic` | First-major degrees awarded to Hispanic students. 2024 and 2025 only. For 2025 this is `CHISPT`. |
| `ipeds_<year>_white` | First-major degrees awarded to White students. 2024 and 2025 only. For 2025 this is `CWHITT`. |

The 2025 columns have no blanks. The four 2024 race columns are blank on 491 rows, and one row is blank for 2015 to 2018 and for `ipeds_2019_degrees_awarded_international`. The loader in `src/college_yaml.rs` drops a row's race counts when the four of them sum to more than the row's degree total.

### `degrees/degrees_earnings.tsv`

Median earnings five years after graduation per program, the cost-of-living adjustment applied to them, and a 10-year return on investment. 63,082 rows, 61 columns. Sources are the College Scorecard field-of-study file (bachelor's programs, joined on `unitid` and four-digit CIP), Census Post-Secondary Employment Outcomes (PSEO) graduate flows, and the Bureau of Economic Analysis regional price parities (RPP): the metro-level MARPP table for 2024 and the state values in `other/rpp.tsv`. Earnings are in dollars. RPP values are index numbers where 100 is the national price level.

`scripts/rebuild_major_earnings.py` regenerates the file. It is separate from `scripts/build_rankings.py` and takes about 10 minutes. It needs three source files that are too large for the repo and downloads them to `data_sources/major_earnings/` (gitignored) when they are not already there:

| File | Source |
| --- | --- |
| `Most-Recent-Cohorts-Field-of-Study.csv` | College Scorecard field-of-study file, from the zip linked at <https://collegescorecard.ed.gov/data/> (about 200 MB) |
| `pseof_all.csv.gz` | Census PSEO graduate flows, <https://lehd.ces.census.gov/data/pseo/latest_release/all/pseof_all.csv.gz> (about 200 MB, 3.4 GB unpacked; read compressed) |
| `MARPP_MSA.csv` | BEA metro regional price parities, the `MARPP_MSA_<years>.csv` member of <https://apps.bea.gov/regional/zip/MARPP.zip> |

A file already in that folder is used as it is, so delete one to fetch its current release. The script requires the `duckdb`, `numpy` and `scikit-learn` Python packages. Run `python3 scripts/rebuild_major_earnings.py`, then `python3 scripts/build_rankings.py` to carry the new earnings into `rankings`.

It runs three scripts in order, with `scripts/generate_all_data.py` run after the first to prepare the model's input table.

`scripts/build_major_earnings_new.py` keeps the first 11 columns as they are and rewrites columns `sc_cip4` to `adj_earn_5yr`:

1. Scorecard earnings. For each program it looks up the Scorecard row with the same `unitid`, four-digit CIP and `CREDLEV=3`, and keeps the median earnings 5, 4 and 1 years after graduation with the count of working graduates behind each. A cell based on fewer than 10 graduates, or suppressed by the Scorecard, is dropped.
2. One 5-year figure per program (`nominal_earn_5yr`), taken from the first available of: the Scorecard 5-year median; the `ipeds_2024_earn_5_year_p50` value already in the file; the Scorecard 4-year median; the Scorecard 1-year median. A 4-year or 1-year median is multiplied by the national median ratio of 5-year to 4-year (or 1-year) earnings for the same four-digit CIP, falling back to the two-digit CIP and then to all programs when fewer than 10 programs support the ratio.
3. The campus price level. A college in a metro area's principal city is assigned that MSA. Otherwise it is assigned the nearest MSA in its state within 80 km, measured to the centroid of the colleges already matched to that MSA. `rpp_instate`, the price level charged to graduates who stay in state, is half the MSA RPP and half the state RPP, or the state RPP alone when no MSA matched. The half-and-half split is an assumption in the script, not a measurement.
4. Where graduates work. PSEO flows give the share of employed bachelor's graduates in each of the nine Census Divisions and the share employed in the college's own state, pooled over all graduation cohorts and industries, five years after graduation (one year after when the 5-year cell is suppressed). The script uses the college's own flows for the program's two-digit CIP, then the college's flows for all fields, then its state's flows for the two-digit CIP, then its state's flows for all fields. Colleges are matched to PSEO by OPEID.
5. The blended index. Each division's RPP (`div_rpp1` to `div_rpp9`) is the mean RPP of its MSAs, weighted by the metro population recorded for the colleges placed in each MSA. Then

   `weighted_rpp = flow_instate_share x rpp_instate + (home division share - flow_instate_share) x rpp_home_div + sum over other divisions of flow_div<d> x div_rpp<d>`

   When no flow pattern is available, `weighted_rpp` equals `rpp_instate`.
6. `adj_earn_5yr = nominal_earn_5yr / (weighted_rpp / 100)`, rounded to a dollar. It is blank when the program has no nominal figure (26,786 rows).

`scripts/impute_adj_earnings.py` fills those gaps. It trains a random forest (400 trees, minimum leaf size 2) on the rows with an observed `adj_earn_5yr`, using as features the other columns of the table `scripts/generate_all_data.py` builds (the three degrees files joined to every `colleges_*.tsv` column, plus derived per-college and per-group earnings statistics) and leaving out the earnings, employment and ROI columns that would leak the target. It writes `adj_earn_5yr_imputed`, `adj_earn_5yr_final` and `adj_earn_5yr_is_imputed`, and copies `adj_earn_5yr_final` into `inferred_earnings_5yr_msa`.

`scripts/rebuild_roi.py` then recomputes the two ROI columns:

`roi = 10.3 x inferred_earnings_5yr_msa - 4 x tuition - 180,000 / (state RPP / 100)`

Tuition is the college's `tuition_in_state` or `tuition_out_of_state`. The 180,000 is four years of forgone wages at $45,000 a year, deflated by the RPP of the college's state. The 10.3 multiplier is 10 years of earnings plus the growth implied over the window; the script recovered the formula from earlier values of the column.

`rankings/README.md` describes the rankings derived from this file (earnings z-scores, earnings percentiles and ROI percentiles).

| Column | Meaning |
| --- | --- |
| `ipeds_2024_earn_5_year_p50` | Median earnings five years after graduation, dollars. Present on 34,618 rows. Where the College Scorecard field-of-study join finds a 5-year median (29,278 rows) it equals `sc_earn_5yr`; the other 5,340 rows are the `repo_5yr` basis below. The column keeps `ipeds_2024` in its name although the values are Scorecard medians and the vintage has since moved on. |
| `inferred_earnings_5yr` | Unadjusted 5-year earnings estimate, dollars. Equal to `ipeds_2024_earn_5_year_p50` wherever that is present. How the other 25,602 values were estimated: Not documented. Blank on 2,862 rows. |
| `inferred_earnings_5yr_msa` | Cost-of-living-adjusted 5-year earnings, dollars. The earnings figure the website shows. Equal to `adj_earn_5yr_final` on every row. |
| `ipeds_2024_employment` | Share of graduates employed, a fraction from 0 to 1. Present on 34,609 rows, all of which have `ipeds_2024_earn_5_year_p50`. From the College Scorecard field-of-study file: graduates working and not enrolled over those working plus those not working, five years after graduation. |
| `roi_10_year_minus_opp_cost_in_state` | 10-year ROI net of opportunity cost with in-state tuition, dollars, one decimal. Can be negative. |
| `roi_10_year_minus_opp_cost_out_of_state` | The same with out-of-state tuition. |
| `sc_cip4` | Four-digit CIP used for the Scorecard and PSEO joins: the first four digits of `cip_code` without the dot. |
| `sc_earn_5yr`, `sc_earn_4yr`, `sc_earn_1yr` | Scorecard median earnings 5, 4 and 1 years after graduation, dollars. Blank where the join finds nothing or the cell covers fewer than 10 graduates. |
| `sc_n_5yr`, `sc_n_4yr`, `sc_n_1yr` | Number of working graduates behind each Scorecard median. |
| `earn_basis` | Which measurement `nominal_earn_5yr` uses: `5yr` (Scorecard 5-year median), `repo_5yr` (`ipeds_2024_earn_5_year_p50`), `4yr` or `1yr` (rescaled Scorecard median). Blank when there is none. |
| `earn_ratio_to_5yr` | Multiplier applied to reach a 5-year equivalent. 1.0000 for `5yr` and `repo_5yr`. |
| `earn_ratio_source` | Level the ratio was taken from: `none` (no rescaling), `cip4`, `cip2` or `global`. |
| `nominal_earn_5yr` | 5-year-equivalent earnings before the cost-of-living adjustment, dollars. Present on 36,296 rows. |
| `nominal_earn_n` | Graduate count behind `nominal_earn_5yr`. Blank for `repo_5yr`. |
| `msa_code` | BEA GeoFIPS code of the MSA assigned to the college. Blank when none matched. |
| `msa_name` | Name of that MSA. |
| `msa_rpp` | RPP of that MSA, all items, 2024. |
| `msa_match` | How the MSA was assigned: `city` (the college's city is a principal city of the MSA), `nearest` (nearest MSA centroid in the state within 80 km) or `none`. |
| `msa_match_km` | Distance to the matched MSA centroid in km. 0.0 for `city`. |
| `state_rpp` | RPP of the college's state, from `other/rpp.tsv`. |
| `rpp_instate` | Price level charged to graduates who stay in state. |
| `rpp_instate_source` | `msa+state` (mean of `msa_rpp` and `state_rpp`) or `state` (no MSA matched). |
| `flow_source` | Whose PSEO flows were used: `institution`, `state` or `none`. |
| `flow_cip_level` | CIP level of the flow pattern: `2` (the program's two-digit CIP) or `A` (all fields). Blank when `flow_source` is `none`. |
| `flow_grads_emp` | Employed graduates in the flow pattern, a count. |
| `flow_instate_share` | Fraction of them employed in the college's state, capped at the home division's share. |
| `flow_div1` to `flow_div9` | Fraction of employed graduates working in each Census Division: 1 New England, 2 Middle Atlantic, 3 East North Central, 4 West North Central, 5 South Atlantic, 6 East South Central, 7 West South Central, 8 Mountain, 9 Pacific. |
| `home_division` | Census Division (1 to 9) of the college's state. |
| `div_rpp1` to `div_rpp9` | Population-weighted mean MSA RPP of each division. The same nine values on every row. |
| `rpp_home_div` | `div_rpp` of the home division. |
| `rpp_outflow` | Flow-weighted mean `div_rpp` of the divisions other than the home division. Written for reference; `weighted_rpp` uses the division terms directly. |
| `weighted_rpp` | The blended price index defined above. |
| `adj_earn_5yr` | `nominal_earn_5yr / (weighted_rpp / 100)`, dollars. Blank where there is no nominal figure. |
| `adj_earn_5yr_imputed` | Random-forest prediction of `adj_earn_5yr`, dollars, written on every row. |
| `adj_earn_5yr_final` | `adj_earn_5yr` where observed, otherwise `adj_earn_5yr_imputed`. |
| `adj_earn_5yr_is_imputed` | 1 when `adj_earn_5yr_final` is the model's prediction (26,786 rows), otherwise 0. |

### `degrees/degrees_debt.tsv`

Student debt per program. 63,082 rows, 7 columns, the same rows as the other degrees files. The website joins it by key, not by row position. Source and year: Not documented.

| Column | Meaning |
| --- | --- |
| `debt` | Debt in dollars. Definition (median or mean, which borrowers): Not documented. 0 on 58,892 rows, greater than 0 on 4,190. |
| `debt_to_earn_ratio` | Debt-to-earnings ratio as a fraction (0.095 is 9.5%). Present on 3,979 rows, all with `debt` above 0. Formula: Not documented. |

### `degrees/degrees_admissions.tsv`

How each program admits students. 63,082 rows, 7 columns. This file has one extra key column, `school_name`, placed after `university_name`.

| Column | Meaning |
| --- | --- |
| `school_name` | The school or college within the university that offers the major (for example "School of Engineering"). |
| `admits_by` | `college` (54,898 rows), `school` (4,027) or `major` (4,157). Definition: Not documented. |

### `degrees/degrees_selectivity.tsv`

Acceptance rates specific to a program. 63,082 rows, 10 columns, with `school_name` after `university_name` as in `degrees_admissions.tsv`. Source and year: Not documented.

| Column | Meaning |
| --- | --- |
| `major_acceptance_rate` | Acceptance rate for the major, a fraction from 0 to 1. Present on 1,850 rows at 25 colleges. |
| `major_acceptance_rate_in_state` | The same for in-state applicants. Present on 291 rows at 5 colleges. |
| `major_acceptance_rate_out_of_state` | The same for out-of-state applicants. Present on the same rows. |
| `major_acceptance_rate_international` | The same for international applicants. Present on the same rows. |

### `degrees/degrees_sat.tsv`

SAT quartiles specific to a program. Unlike the other degrees files it holds only the 997 programs of the 11 colleges that publish such figures, in the same order and with the same key columns and `school_name` as `degrees_admissions.tsv`. Source and year: Not documented.

| Column | Meaning |
| --- | --- |
| `major_sat_p25` | 25th-percentile composite SAT score of students in the major. Present on 761 rows. |
| `major_sat_p75` | 75th-percentile composite SAT score. Present on the same rows. |

### `degrees/majors.yaml`

Descriptions of the 106 major categories used in the `major_category` column. The file is a YAML list with one entry per category. The majors that belong to a category are not listed here; they come from `degrees_awarded.tsv`.

| Field | Meaning |
| --- | --- |
| `category` | Category name, matching `major_category` in the degrees files. |
| `macro_category` | One of the 12 macro categories below. |
| `about_the_majors.during_college` | Prose on what studying these majors involves. Paragraphs are separated by a literal `\n`. |
| `about_the_majors.after_college` | Prose on what graduates go on to do. |
| `about_the_majors.famous_people` | List of strings, each a person and the degree they hold. Empty or absent for 22 categories. |
| `ranking` | The website ranking attached to the category. Absent for two categories (Naval, Human Development & Social Work). |
| `ranking.id` | Slug of the ranking. |
| `ranking.title` | Display title of the ranking. |
| `ranking.icon` | Icon name. |
| `ranking.group` | Display group, for example "Engineering" or "Business & Economics". |
| `ranking.description` | Optional subtitle. Present on 13 entries. |
| `ranking.source`, `ranking.country` | Optional. Present on 8 entries, where `source` is empty and `country` is `US`. |

The macro categories, with the number of categories in each: `engineering` (15), `business_finance` (14), `social_sciences` (12), `health` (10), `art` (9), `education` (8), `humanities` (8), `cs_and_math` (7), `pro` (7), `life_natural_sci` (6), `agriculture` (5), `physical_math` (5).

## Other

### Research crosswalks

Four hand-maintained tables used by the scripts in `scripts/research/`, which build `colleges/colleges_research_enriched_2024.tsv`. Each file starts with comment lines marked `##` that explain its rules; skip them before parsing. The first three assign source codes to nine research categories: Agriculture & Food Science, Business & Economics, Computer Science, Education, Engineering, Health Sciences, Humanities & Social Sciences, Life & Natural Sciences, and Physical Sciences & Math. A code that fits none of them is `unclassified`.

`other/cip_crosswalk.tsv` maps IPEDS CIP 2020 codes to a category. 106 rows. The rules are prefixes and the longest matching prefix wins.

| Column | Meaning |
| --- | --- |
| `cip_prefix` | CIP code prefix of two, four or six digits, matched against the literal code (`45`, `45.06`, `44.0502`). |
| `category` | Research category, or `unclassified`. |
| `note` | Reason for the assignment. Often blank. |

`other/field_crosswalk.tsv` maps field codes of the NSF Higher Education Research and Development (HERD) survey, fiscal year 2024, to a category. 51 rows.

| Column | Meaning |
| --- | --- |
| `source` | `herd_standard` for the 40 leaf codes of the standard form (questionnaires 09 and 11), `herd_short` for the 11 codes of the short form (questionnaire 02). |
| `code` | HERD field code. |
| `label` | HERD's name for the field. |
| `category` | Research category, or `unclassified`. Short-form rows can also be `unassignable` (the field spans more than one category) or `grand_total`. |
| `note` | Reason for the assignment. Often blank. |

`other/gss_crosswalk.tsv` maps discipline codes of the NSF Survey of Graduate Students and Postdoctorates (GSS), 2024, to a category. 108 rows. No GSS discipline maps to Education; the file's comment lines list the coverage of each category.

| Column | Meaning |
| --- | --- |
| `gss_code` | GSS discipline code. |
| `label` | Discipline name, transcribed from the GSS 2024 user guide. |
| `category` | Research category, or `unclassified`. |
| `note` | Reason for the assignment. Often blank. |

`other/herd_inst_map.tsv` gives the IPEDS unit ID for HERD reporters whose HERD record carries none. 25 rows. The comment lines at the end list the reporters left unmapped on purpose.

| Column | Meaning |
| --- | --- |
| `herd_inst_id` | HERD institution ID. |
| `unitid` | IPEDS unit ID the reporter's spending is assigned to. |
| `herd_name` | Institution name as HERD reports it. |
| `verified` | How the match was established: `content` (the nine field totals rebuilt from HERD equal the college's research figures to the dollar), `name` (a one-to-one name match, used where there was no spending to compare) or `decision` (a judgment call explained in `note`). |
| `note` | Explanation. Often blank. |

### `other/rpp.tsv`

Regional price parity by state. 51 rows: the 50 states and the District of Columbia. `scripts/build_major_earnings_new.py` and `scripts/rebuild_roi.py` read it for the state price level. Source and year: Not documented.

| Column | Meaning |
| --- | --- |
| `state_name` | State name. |
| `state_code` | Two-letter postal code. |
| `rpp` | Regional price parity, a whole-number index where 100 is the national price level. Values run from 87 to 113. |

### `other/sat_2026.tsv`

National SAT percentile for each composite score. 121 rows, one per score from 1600 down to 400 in steps of 10. The website uses 100 minus the percentile as the percent of national test takers scoring above a score. Source: Not documented.

| Column | Meaning |
| --- | --- |
| `Score` | Composite SAT score. |
| `Percentile` | Percentile of that score among national test takers, written as a percent with a `%` sign (`99.965%`). |

### `other/trends/adm_combined.parquet`

IPEDS admissions data pivoted wide: one row per college (1,337 rows), one column per variable and year, named `<VARIABLE>_<year>`, for 2011 to 2024. 1,132 columns. Values are null where a college did not report. The script that built the file is not in the repository. Variable names are the IPEDS ones; the meanings below marked "IPEDS" follow the IPEDS variable names and were checked against the values only where stated.

| Column | Meaning |
| --- | --- |
| `UNITID` | IPEDS institution id. |
| `APPLCN_<year>` | Applicants, count. 2011 to 2024. |
| `ADMSSN_<year>` | Applicants admitted, count. 2011 to 2024. |
| `ENRLT_<year>` | Admitted applicants who enrolled, count. 2011 to 2024. |
| `ENRLM_<year>`, `ENRLW_<year>` | Enrolled men and women. 2011 to 2024. |
| `APPLCNM_<year>`, `APPLCNW_<year>` | Applicants who are men and women. 2011 to 2024. |
| `ADMSSNM_<year>`, `ADMSSNW_<year>` | Admitted men and women. 2011 to 2024. |
| `ENRLFT_<year>`, `ENRLPT_<year>` | Enrolled full time and part time. 2011 to 2024. The two sum to `ENRLT`. |
| `ENRLFTM_<year>`, `ENRLFTW_<year>`, `ENRLPTM_<year>`, `ENRLPTW_<year>` | Full-time and part-time enrolled, men and women. 2011 to 2024. |
| `APPLCNAN_<year>`, `APPLCNUN_<year>`, `ADMSSNAN_<year>`, `ADMSSNUN_<year>`, `ENRLAN_<year>`, `ENRLUN_<year>`, `ENRLFTAN_<year>`, `ENRLFTUN_<year>`, `ENRLPTAN_<year>`, `ENRLPTUN_<year>` | The same counts for the two further IPEDS gender categories, another gender (`AN`) and gender unknown (`UN`). 2022 to 2024 only. For 2024, men, women, `AN` and `UN` applicants sum to `APPLCN` at 972 of the 1,272 colleges reporting. |
| `SATNUM_<year>`, `ACTNUM_<year>` | Enrolled students who submitted SAT and ACT scores, counts (IPEDS). 2011 to 2024. |
| `SUBMITPCT_<year>` | Percent of the entering class submitting a test score, 0 to 100. SAT and ACT submitters are added and the result is capped at 100, since a student can send both. 2011 to 2024. |
| `SATVR25_<year>`, `SATVR75_<year>` | 25th and 75th percentile SAT reading and writing section score. 2011 to 2024. |
| `SATMT25_<year>`, `SATMT75_<year>` | 25th and 75th percentile SAT math section score. 2011 to 2024. |
| `SATVR50_<year>`, `SATMT50_<year>` | Median SAT section scores (IPEDS). 2022 to 2024 only. |
| `SATWR25_<year>`, `SATWR75_<year>` | 25th and 75th percentile SAT writing section score (IPEDS). 2011 to 2015 only. |
| `ADMCON1_<year>` to `ADMCON9_<year>` | IPEDS admission-consideration codes, one variable per criterion. 2011 to 2024. Values seen: 1, 2, 3, 5 and -2. Criteria and code meanings: Not documented. |
| `ADMCON10_<year>` to `ADMCON12_<year>` | Three further admission-consideration codes. 2022 to 2024 only. Not documented. |
| `X<VARIABLE>_<year>` | IPEDS status flag for the variable of the same name (for example `XAPPLCN_2024` for `APPLCN_2024`), text. Values seen: `R`, `A`, `S`, `B`, `Z`, `C`, `N`, `P`. Code meanings: Not documented. |
| `PEO1ISTR` to `PEO6ISTR`, `CNTLAFFI`, `PUBPRIME`, `PUBSECON`, `RELAFFIL`, `LEVEL1` to `LEVEL8`, `LEVEL12`, `LEVEL17` to `LEVEL19`, `OPENADMP`, `APPDATE`, `SATACTDT`, `CREDITS1` to `CREDITS4`, `SLO3`, `SLO5`, `SLO51` to `SLO53`, `SLO6`, `SLO7`, `SLO8`, `SLO81` to `SLO83`, `SLO9`, `YRSCOLL`, `STUSRV1` to `STUSRV4`, `STUSRV8`, `STUSRV9`, `LIBFAC`, `ATHASSOC`, `ASSOC1` to `ASSOC6`, `SPORT1` to `SPORT4`, `CONFNO1` to `CONFNO4`, `CALSYS`, `APPLFEEU`, `APPLFEEG`, `FT_UG`, `FT_FTUG`, `FT_GD`, `PT_UG`, `PT_FTUG`, `PT_GD`, `TUITVARY`, `ROOM`, `ROOMCAP`, `BOARD`, `MEALSWK`, `ROOMAMT`, `BOARDAMT`, `RMBRDAMT`, `ALLONCAM`, `TUITPL`, `TUITPL1` to `TUITPL4`, `DISAB`, `DISABPCT`, `DISTNCED`, `FTGDNIDP`, `PTGDNIDP`, `DOCPP`, `DOCPPSP`, `DSTNCED1` to `DSTNCED3` (each with a `_<year>` suffix) | Other IPEDS variables carried along from the 2011 to 2013 source files. They exist only for 2011 to 2013 (`SLO3`, `FT_GD` and `PT_GD` for 2011 only; `FTGDNIDP`, `PTGDNIDP`, `DOCPP`, `DOCPPSP` and `DSTNCED1` to `DSTNCED3` for 2012 and 2013 only). No code in the repository reads them. Meanings: Not documented. |

The website (`src/adm_trends.rs`) reads `APPLCN`, `ADMSSN`, `ENRLT`, `ENRLM`, `ENRLW`, the four `SATVR`/`SATMT` quartile columns and `SUBMITPCT`, and computes acceptance rate as `ADMSSN / APPLCN` and yield as `ENRLT / ADMSSN`. `scripts/build_fragility.py` reads `APPLCN`, `ADMSSN` and `ENRLT`.

### `other/trends/effy_ft_degree_seeking_ug.parquet`

Headcounts of full-time degree-seeking undergraduates and of the first-time students among them, by race and sex, 2011 to 2025. One row per college (1,340 rows), 271 columns: `unitid` plus 18 measures for each of 15 years, named `<measure>_<year>`. All values are counts (32-bit integers); a missing count is null, never 0.

Built by `scripts/build_enrollment_trends.py`, with the 2025 columns also refreshed by `scripts/build_demographics_2025.py`. Years 2011 to 2019 are fall headcounts from the IPEDS Fall Enrollment files `EF2011A` to `EF2019A` (`EFALEVEL` 23 and 24). Years 2020 to 2025 are 12-month headcounts from `EFFY2020` to `EFFY2025` (`EFFYALEV` 23 and 24). The two periods are not comparable without allowing for that change. Level 23 is all full-time degree-seeking undergraduates; level 24 is the first-time students among them.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution id. |
| `total_<year>` | Full-time degree-seeking undergraduates (`EFYTOTLT`, or `EFTOTLT` before 2020). |
| `native_<year>` | American Indian or Alaska Native plus Native Hawaiian or Other Pacific Islander (`EFYAIANT` + `EFYNHPIT`). |
| `asian_<year>` | Asian (`EFYASIAT`). |
| `black_<year>` | Black or African American (`EFYBKAAT`). |
| `hispanic_<year>` | Hispanic (`EFYHISPT`). |
| `white_<year>` | White (`EFYWHITT`). |
| `intl_<year>` | U.S. nonresidents (`EFYNRALT`). |
| `men_<year>` | Men (`EFYTOTLM`). |
| `women_<year>` | Women (`EFYTOTLW`). |
| `entering_total_<year>`, `entering_native_<year>`, `entering_asian_<year>`, `entering_black_<year>`, `entering_hispanic_<year>`, `entering_white_<year>`, `entering_intl_<year>`, `entering_men_<year>`, `entering_women_<year>` | The same nine counts for first-time full-time degree-seeking undergraduates (level 24). |

Students of two or more races or unknown race are in the totals but have no column, so the six groups do not sum to `total`.

### `other/trends/gr_cohort_demographics.parquet`

Six-year graduation outcomes by race and sex from the IPEDS Graduation Rates survey, 2011 to 2024. One row per college (1,339 rows), 253 columns: `unitid` plus 18 measures for each of 14 years, named `<measure>_<year>`. All values are counts (32-bit integers), null where missing. The script that built the file is not in the repository. The year is the Graduation Rates survey year; whether it is the year the cohort entered or the year its six-year window closed is not documented.

Each year carries two populations (`src/outcome_trends.rs`): the adjusted cohort of full-time first-time degree-seeking students at a 4-year institution (IPEDS `GRTYPE=2`), and those of them who finished within 150% of normal time, six years for a bachelor's (`GRTYPE=3`). The website divides the second by the first for the six-year graduation rate, overall and per group.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS institution id. |
| `total_<year>` | Students in the adjusted cohort. |
| `native_<year>`, `asian_<year>`, `black_<year>`, `hispanic_<year>`, `white_<year>`, `intl_<year>` | Cohort members in each race or residency group. The group names match the enrollment file above; the IPEDS columns behind them are not documented for this file. |
| `men_<year>`, `women_<year>` | Men and women in the cohort. |
| `grad_total_<year>` | Cohort members who completed within 150% of normal time. |
| `grad_native_<year>`, `grad_asian_<year>`, `grad_black_<year>`, `grad_hispanic_<year>`, `grad_white_<year>`, `grad_intl_<year>` | Completers in each race or residency group. |
| `grad_men_<year>`, `grad_women_<year>` | Completers who are men and women. |
