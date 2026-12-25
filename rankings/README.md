# Processed data: rankings

Each TSV in this folder is one ranking. The folders group them by topic: `academics`, `admissions`, `demographics`, `majors`, `money`, `outcomes`, `safety`, `sports` and `student-experience`.

## Rebuilding

Every file here is written by `scripts/build_rankings.py` from the tables in `data`. The code for each folder is in `scripts/rankings/<folder>.py` (`student_experience.py` for `student-experience`). It needs Python 3 and no extra packages.

```sh
python3 scripts/build_rankings.py              # every ranking
python3 scripts/build_rankings.py money demographics  # only these folders
```

The earnings and ROI rankings read `data/degrees/degrees_earnings.tsv`. That file's adjusted and predicted earnings come from a separate script, `scripts/rebuild_major_earnings.py`, which downloads large source files and is described in `data/README.md`. `build_rankings.py` does not run it.

To rank colleges by criteria of your own choosing, use the page in `browse/build_your_ranking`. It has its own data file, built from `data` by `scripts/build_ranking_builder.py`, and its own README.

## Conventions

Every file starts with the same three columns.

| Column | Meaning |
| --- | --- |
| `unitid` | IPEDS unit ID of the college. Use it to join with the files in `data`. |
| `rank` | Position in the ranking, 1 first. Ties get consecutive ranks in the order given by the tiebreakers described for each file. |
| `name` | Short display name of the college (for example "U. of Pennsylvania"). |

The remaining columns are the figures that ranking is built from. Other conventions:

- A blank cell means the source has no value for that college.
- Where the description of a ranking ends its sort order with "then name", the tiebreaker is the college's full name in `data`, not the short name.
- Percentages are plain numbers: `36` means 36%.
- Dollar amounts are plain numbers in whole dollars (`112274`), except where a column is stated to be in millions.
- Ratios are plain numbers: `2.59` means 2.59 times.
- Text appears only in label columns such as names, grades and categories.
- Files in `majors/` have one row per college and major, so a `unitid` can repeat.

Terms used below:

- Macro category: one of twelve groups of majors. The keys used in file names are `agriculture` (Agriculture & Food Science), `art` (Arts), `business_finance` (Business & Economics), `cs_and_math` (Computer Science), `education`, `engineering`, `health` (Health Sciences), `humanities`, `life_natural_sci` (Life & Natural Sciences), `physical_math` (Physical Sciences & Math), `pro` (Professional) and `social_sciences`.
- CDS: the Common Data Set a college publishes each year.
- FTE: full-time equivalent.
- RD and ED: regular decision and early decision.

## Academics

### Majority-degree lists

Files: `academics/stem-majority.tsv`, `humanities-majority.tsv`, `bio-majority.tsv`, `business-majority.tsv`, `art-majority.tsv`.

Algorithm: for each college, sum bachelor's degrees awarded in the macro categories of the group and divide by all its degrees. Keep colleges where the share is above 50%. Highest share first.

| File | Macro categories counted |
| --- | --- |
| `stem-majority` | `engineering`, `cs_and_math`, `physical_math` |
| `humanities-majority` | `social_sciences`, `education`, `humanities` |
| `bio-majority` | `life_natural_sci`, `health`, `agriculture` |
| `business-majority` | `business_finance` |
| `art-majority` | `art` |

| Column | Meaning |
| --- | --- |
| `interest` | Share of the college's bachelor's degrees awarded in the group's majors, percent. |

### `academics/class-size.tsv`

Smallest undergraduate classes. Source: each college's Common Data Set.

Algorithm: class sections are weighted by estimated enrollment, using the midpoint of each CDS size band and 150 students for the 100+ band. The median is interpolated within its size band; when it falls in 100+ it is set to 150. Labs and discussion subsections are excluded. Smallest median first, ties broken by the smallest 100+ share.

| Column | Meaning |
| --- | --- |
| `classmedian` | Estimated median size of a student's classes. The ranking figure. |
| `classunder20` | Estimated share of a student's classes with fewer than 20 students, percent. |
| `class20to49` | Share with 20-49 students. |
| `class50to99` | Share with 50-99 students. |
| `class100plus` | Share with 100 or more students. |

### `academics/double-majors.tsv`

Most double majors. Source: IPEDS Completions, 2024-25.

Algorithm: every college awarding bachelor's degrees in 2024-25. Second majors completed per 100 bachelor's degrees, highest first. Each graduate counts once under the first major and a second major does not add a degree, so the rate is roughly the share of graduates who double-majored. Colleges that do not report second majors show zero.

| Column | Meaning |
| --- | --- |
| `dmdegrees` | Bachelor's degrees awarded, 2024-25. |
| `secondmaj` | Second majors completed, 2024-25. |
| `dmrate` | Second majors per 100 degrees. The ranking figure. |

### `academics/honors-colleges.tsv`

Most exclusive honors colleges.

Algorithm: every honors college on record, ranked by honors students as a share of all undergraduates, smallest share first. Colleges whose honors enrollment is unpublished are at the end.

| Column | Meaning |
| --- | --- |
| `honors` | Name of the honors college or program. |
| `honorsn` | Honors students enrolled. |
| `undergrads` | Total undergraduates. |
| `honorspct` | Honors students as a share of undergraduates, percent. The ranking figure. |

### `academics/investment-banking-feeders.tsv`

Top investment banking feeders. A curated list with no computed figure: `rank` is the order in `data/colleges/colleges_banking_feeders.tsv`, which also holds the tiers.

### `academics/law-school-feeders.tsv`

Top law school feeders. Source: LSAC's Top 240 Feeder Schools for ABA Applicants, 2015-2017, the last edition LSAC released publicly.

Algorithm: applicants to ABA-accredited law schools by undergraduate institution. Most 2017 applicants first. Only the 240 colleges sending the most applicants are listed, so smaller colleges are absent, not low. Applicants are counted, not admits.

| Column | Meaning |
| --- | --- |
| `app2015` | Applicants, 2015 cycle. |
| `app2016` | Applicants, 2016 cycle. |
| `feeder` | Applicants, 2017 cycle. The ranking figure. |
| `per100` | 2017 applicants per 100 yearly bachelor's degrees. |
| `lsat` | Mean highest LSAT score of 2017 applicants. |
| `gpa` | Median undergraduate GPA of 2017 applicants. |

### `academics/library-use.tsv`

Heaviest library use. Source: IPEDS Academic Libraries survey, 2023-24.

Algorithm: every college reporting physical library loans. Each figure is divided by 12-month FTE enrollment. Most physical loans per student first. Retrievals are not ranked on, because branch campuses report their whole system's digital counts against their own enrollment. Libraries spending under $100,000 report only collections and circulation, so some spending and staff cells are blank.

| Column | Meaning |
| --- | --- |
| `loans` | Physical loans per FTE student, 2023-24. The ranking figure. |
| `retrievals` | Physical loans plus e-book, e-media and e-serial retrievals per FTE student. |
| `books` | Physical books held per FTE student. |
| `libspend` | Total library expenses per FTE student, fiscal 2024, dollars. |
| `libstaff` | Library staff FTE per 1,000 FTE students. |

### `academics/medical-school-feeders.tsv`

Top medical school feeders. Source: AAMC FACTS Table A-2.

Algorithm: applicants to U.S. MD-granting medical schools in the 2025-26 cycle by undergraduate institution. Most applicants first. The AAMC publishes no figures below 50 applicants, so smaller colleges are absent, not low. Applicants are counted, not admits.

| Column | Meaning |
| --- | --- |
| `feeder` | Applicants, 2025-26 cycle. The ranking figure. |
| `per100` | Applicants per 100 yearly bachelor's degrees. |

### `academics/phd-feeders.tsv`

Top PhD feeders. Source: NSF Survey of Earned Doctorates.

Algorithm: research doctorates earned in the United States from 2015 through 2024 by people who took their bachelor's degree at the college. Most doctorates first.

| Column | Meaning |
| --- | --- |
| `feeder` | Doctorates earned 2015-2024 by the college's bachelor's alumni. The ranking figure. |
| `per100` | Yearly average of those doctorates per 100 yearly bachelor's degrees. |

### `academics/research-spending.tsv`

Most research spending. Sources: NSF HERD survey (fiscal 2024), IPEDS, NSF GSS.

Algorithm: research and development spending from all funding sources, summed across nine research areas. Highest total first, then name. The total leaves out the small residual HERD cannot assign to an area. All dollar figures are in millions.

| Column | Meaning |
| --- | --- |
| `rtotal` | Total R&D expenditure across the nine areas, FY2024, $ millions. The ranking figure. |
| `rfed` | Share of total R&D funded by federal agencies, percent. |
| `rbiz` | Share funded by business, percent. |
| `rphds` | Research doctorates awarded, 2023-24 (IPEDS). |
| `rdocstu` | Doctoral students enrolled, fall 2024 (NSF GSS; science, engineering and selected health fields). |
| `rpostdocs` | Postdoctoral appointees, fall 2024 (NSF GSS). |
| `rarea0` | Engineering R&D, $ millions. |
| `rarea1` | Computer science and math R&D. |
| `rarea2` | Physical sciences and mathematics R&D. |
| `rarea3` | Life and natural sciences R&D. |
| `rarea4` | Health sciences R&D. |
| `rarea5` | Agriculture and food science R&D. |
| `rarea6` | Business and economics R&D. |
| `rarea7` | Humanities and social sciences R&D. |
| `rarea8` | Education R&D. |

### `academics/smallest-core-curriculum.tsv`

Smallest core curriculum. Source: each college's general-education catalog.

Algorithm: each catalog is read for whether every student must take a course in twelve subjects: composition, literature, a foreign language to the intermediate level, U.S. government or history, economics, mathematics, natural science, fine arts, philosophy, theology, world history and Western civilization. A dedicated requirement scores 1. A subject covered only inside a seminar, or offered as an either/or with another subject, scores 0.5. A menu the student can satisfy outside the subject scores 0. Fewest credits first, then name, then school. A university whose undergraduate schools set different requirements has one row per school.

| Column | Meaning |
| --- | --- |
| `school` | The undergraduate school the row rates, where a university's schools differ. Blank when the college has one set of requirements. |
| `corecredits` | Credits across the twelve subjects, out of 12. The ranking figure. |
| `corestem` | Mathematics and natural science, out of 2. |
| `coreenglish` | Composition and literature, out of 2. |
| `corehum` | U.S. government or history, economics, philosophy, theology, world history and Western civilization, out of 6. |
| `coreforeign` | Foreign language to the intermediate level, out of 1. |
| `coreart` | Fine arts, out of 1. |

### `academics/student-faculty-ratio.tsv`

Fewest students per faculty. Source: IPEDS, Fall 2024.

Algorithm: every college with an IPEDS student-to-faculty ratio. Fewest students per faculty first, then the smallest part-time share. The official ratio counts three part-timers as one full-time equivalent.

| Column | Meaning |
| --- | --- |
| `ratio` | Students per instructional-staff FTE, Fall 2024. The ranking figure. |
| `ftfac` | Full-time non-medical instructional staff, headcount. |
| `ptfac` | Part-time non-medical instructional staff, headcount. |
| `ptshare` | Part-time share of that headcount, percent. |

## Admissions

### `admissions/selectivity.tsv`

Every college, most selective first, on one score.

Algorithm:

1. Raw score = −log10( SAT odds × (Adj. Accept² ÷ RD Yield)^weight ). Higher is more selective. Acceptance and yield enter as fractions.
2. SAT odds are s ÷ (1 − s), where s is the share of national SAT takers scoring above the college's inferred whole-class SAT median (see `inferred-sat-median`).
3. The weight is (1 − 2s)², floored at 0. Acceptance and yield count in full for the strongest classes and not at all at or below the national median SAT.
4. The Accept² ÷ Yield term is capped at 12.
5. The adjusted acceptance rate applies three corrections. Where a college publishes early-round counts, the rate is the early and regular rates weighted by each round's share of the enrolled class, taking every early admit to enroll. A test-optional rate is divided by 1 minus 20% times the share of the class that withheld scores (15% for test-blind colleges and where the share is unknown). At public universities that publish applicants, admits and enrollees by residency, the rate is multiplied by the ratio of the rate the enrolled class faced (each residency's rate weighted by its enrolled students) to the pooled rate.
6. A college with no SAT figures takes the SAT share found at the same position among SAT-reporting colleges as its six-year graduation rate holds among theirs.
7. The score is the raw score put on a scale of 0 to 10. A raw score above 1.09 moves up by 4.91, so the gaps between the most selective colleges stay as they are. Raw scores at or below 1.09 are spread over 0 to 6 in proportion, the lowest raw score of any college being 0.
8. Colleges missing an acceptance rate or RD yield have no score and sit at the bottom in acceptance-rate order.

| Column | Meaning |
| --- | --- |
| `accept` | Overall acceptance rate, percent. |
| `accdom` | Domestic (in-state plus out-of-state) acceptance rate. |
| `accintl` | International acceptance rate. Where the college publishes no applicant counts but does publish rates that differ by residency, this is the regular-decision rate. |
| `accin` | In-state acceptance rate, same caveat. |
| `accout` | Out-of-state acceptance rate, same caveat. |
| `yield` | RD yield: share of admits outside the early rounds who enroll, percent. |
| `acceptyield` | Acceptance rate squared over RD yield, both in percent. |
| `adjaccept` | Adjusted acceptance rate from step 5, percent. |
| `sattop` | Share of national SAT takers above the college's inferred SAT median, percent. |
| `sattopimputed` | 1 when `sattop` is imputed from the graduation rate (step 6), 0 when it comes from SAT figures. |
| `selscore` | The selectivity score, 0 to 10. The ranking figure. |

### `admissions/yield.tsv`

Algorithm: every college that does not admit everyone, ranked by yield among regular-decision admits (RD enrolled over RD admitted), highest first. Each college's counts come from the newest year publishing them. Early-decision admits are not published by residency, so they are estimated as ED applications split by the overall applicant residency mix times each residency's ED acceptance rate, scaled to the actual ED admit count; ED enrollees are those admits times the ED yield. A college without ED admits has non-ED yields equal to its plain yields.

| Column | Meaning |
| --- | --- |
| `ynoned` | Yield among regular-decision admits, percent. The ranking figure. |
| `yin` | In-state yield with early-decision admits removed. |
| `yout` | Out-of-state yield with early-decision admits removed. |
| `yintl` | International yield with early-decision admits removed. |
| `yield` | RD yield as shown in the other rankings. |

### `admissions/early-decision-advantage.tsv`

Biggest early decision advantage.

Algorithm: every college with early decision admits, including restrictive early action rounds. ED Advantage is the ED/RD acceptance-rate ratio times the ratio of students enrolling through ED to those enrolling through regular decision; every ED admit is taken to enroll. Where an estimate exists, legacy, recruited-athlete, faculty-related and Questbridge applicants are removed from the ED rate. Highest ED Advantage first.

| Column | Meaning |
| --- | --- |
| `edshare` | ED admits as a share of the entering class, percent. |
| `edrate` | ED acceptance rate with hooked applicants removed where estimated, percent. |
| `rdrate` | RD acceptance rate, percent. |
| `edrd` | ED acceptance rate over RD acceptance rate. |
| `edenrol` | Students enrolling through ED over students enrolling through RD. |
| `edadv` | `edrd` times `edenrol`. The ranking figure. |

### `admissions/acceptance-gap-by-sex.tsv`

Biggest gap between men's and women's acceptance rates. Source: each college's latest Common Data Set.

Algorithm: every college reporting applicants and admits for both men and women, at least 100 of each. Sex Advantage is the favored sex's acceptance rate over the other's. Largest first, then name. Single-sex colleges are left out.

| Column | Meaning |
| --- | --- |
| `appmen` | Men who applied. |
| `appwomen` | Women who applied. |
| `womenapp` | Women as a share of applicants, percent. |
| `accmen` | Men admitted over men who applied, percent. |
| `accwomen` | Women admitted over women who applied, percent. |
| `yieldmen` | Men enrolled over men admitted, percent. |
| `yieldwomen` | Women enrolled over women admitted, percent. |
| `menwomen` | Men's acceptance rate over women's. Above 1 favors men. |
| `favored` | The sex admitted at the higher rate. |
| `sexadv` | The favored sex's rate over the other's. The ranking figure. |

### `admissions/waitlist-admission.tsv`

Longest odds off the waitlist. Source: Common Data Set, the latest of Fall 2021 to Fall 2025 each college reports.

Algorithm: every college reporting a waiting list with at least 50 students accepting a place. Smallest share of those students admitted first, then most left waiting, then name.

| Column | Meaning |
| --- | --- |
| `wloffered` | Students offered a place on the waiting list. |
| `wlaccepted` | Students who accepted a place. |
| `wlpctacc` | Accepting over offered, percent. |
| `wladmitted` | Students admitted off the list. |
| `wlpctadm` | Admitted over accepting, percent. The ranking figure. |
| `wlleft` | Accepting minus admitted. |
| `wlclass` | Offered as a share of the enrolled first-year class, percent. |

### `admissions/inferred-sat-median.tsv`

Inferred whole-class SAT median.

Algorithm: every college with published SAT quartiles and a submit share. Published quartiles describe only the students who submitted scores; the inferred quartiles estimate what the whole class scored, given the share that withheld them. Highest inferred median first, ties broken by the inferred 25th percentile. Colleges whose median cannot be read off the score distribution are left out.

| Column | Meaning |
| --- | --- |
| `psat25` | Published SAT 25th percentile (submitters only). |
| `psat50` | Published SAT median (submitters only). |
| `psat75` | Published SAT 75th percentile (submitters only). |
| `psubmit` | Share of enrolled students who submitted a test score, percent. |
| `policy` | Test policy: whether applicants must submit a score. |
| `inf25` | Inferred whole-class 25th percentile. |
| `inf50` | Inferred whole-class median. The ranking figure. |
| `inf75` | Inferred whole-class 75th percentile. |
| `gap` | Published median minus inferred median. |

### `admissions/other-publishers-rankings.tsv`

Other publishers' rankings side by side: the US News history and eight current rankings.

This file is not one ranking. Rows are in alphabetical order and `rank` is blank; the site re-ranks the table by `usn20` or `altcomposite` depending on the tab. Rows are the union of colleges in the US News data since 1984 and colleges in any of the other rankings.

Algorithm for the position columns: `usn20` orders colleges by median published US News rank over 2020-2027, with average rank breaking ties. Earlier periods use average rank. Only available ranks are used, and each column holds the college's place in that order (1 is best). `altcomposite` puts colleges with at least three available rankings first, then those with two, then one; within each group they are ordered by median published rank, with average rank breaking ties.

| Column | Meaning |
| --- | --- |
| `usn80` | Position on average US News rank, 1980-1999. |
| `usn00` | Position on average US News rank, 2000-2009. |
| `usn10` | Position on average US News rank, 2010-2019. |
| `usn20` | Position on median US News rank, 2020-2027. |
| `top25` | Editions in the US News top 25 over the last 30 years (1998-2027). |
| `top50` | Editions in the top 50. |
| `top75` | Editions in the top 75. |
| `altcomposite` | Position in the composite order of the eight rankings below. |
| `altusnews` | US News 2027 rank. |
| `altforbes` | Forbes 2027 rank. |
| `altqs` | QS 2027 rank. |
| `altniche` | Niche 2027 rank. |
| `alttime` | Time 2026-27 rank. |
| `altlinkedin` | LinkedIn 2026 rank. |
| `altthe` | Times Higher Education 2027 rank. |
| `altwsj` | Wall Street Journal / College Pulse 2026 rank. |

### Need-blind lists

Files: `admissions/need-blind-domestic.tsv` (need-blind for domestic applicants) and `admissions/need-blind-international.tsv` (need-blind for international applicants).

Curated membership lists with no computed figure. `rank` is the curated order of the list.

## Demographics

### Demographic share lists

Algorithm: every college with the share on record, highest share first.

| File | Column | Meaning |
| --- | --- | --- |
| `demographics/most-asian-americans.tsv` | `asian` | Share of Asian students, percent. |
| `demographics/most-black-students.tsv` | `black` | Share of Black students, percent. |
| `demographics/most-hispanics.tsv` | `hispanic` | Share of Hispanic students, percent. |
| `demographics/most-international-students.tsv` | `intl` | Share of international students, percent. |
| `demographics/most-white-students.tsv` | `white` | Share of white students, percent. |
| `demographics/most-native-americans.tsv` | `interest` | Share of Native American students, percent. |
| `demographics/most-muslim-students.tsv` | `interest` | Share of Muslim students, percent. |
| `demographics/most-jewish-students.tsv` | `interest` | Share of Jewish students, percent. |

`most-jewish-students` has one more column: `adl`, the Anti-Defamation League campus antisemitism grade (A-F).

### Religious affiliation lists

Files: `demographics/catholic-colleges.tsv`, `demographics/christian-colleges.tsv` (Protestant), `demographics/latter-day-saints-colleges.tsv`.

Algorithm: every college with that religious affiliation, lowest acceptance rate first, then name. Colleges without an acceptance rate are at the end.

| Column | Meaning |
| --- | --- |
| `denomination` | Denomination. In the Catholic file this is the order alone (for example "Jesuit"). |

### `demographics/men-in-female-majority-majors.tsv` and `demographics/women-in-male-majority-majors.tsv`

Men in female-majority majors, and women in male-majority majors. Source: IPEDS Completions, 2024-25 bachelor's degrees.

Algorithm:

1. A major qualifies if it is at least 60% female (`men-in-female-majority-majors`) or 60% male (`women-in-male-majority-majors`) across all colleges in the data.
2. For each college, the observed share is the other gender's degrees in the qualifying majors over all degrees with a reported gender in those majors.
3. The expected share is what the college would have if each of those majors matched its nationwide split, weighted by the college's own degrees in them.
4. Colleges with fewer than 20 such degrees are dropped.
5. Highest observed-to-expected ratio first, then most degrees.

| Column | Meaning |
| --- | --- |
| `crosspct` | Observed share, percent. |
| `crosscount` | Degrees earned by the other gender in those majors. |
| `crosstotal` | Degrees with a reported gender in those majors. |
| `crossexpected` | Expected share, percent. |
| `crossratio` | Observed share divided by expected share. The ranking figure. |

### `demographics/ideological-spectrum.tsv`

Liberal to conservative. Source: FIRE survey data, with estimated scores where survey data is unavailable.

Algorithm: colleges sorted by ideology score ascending, most liberal first, then name.

| Column | Meaning |
| --- | --- |
| `ideology` | Ideology score: −100 is more liberal, +100 more conservative. The ranking figure. |
| `ideologytrend` | Change on the same scale: negative is a shift toward liberal. |
| `liberal` | Students identifying as liberal, percent. |
| `moderate` | Students identifying as moderate, percent. |
| `conservative` | Students identifying as conservative, percent. |

### `demographics/sexual-orientation.tsv`

Most non-straight students. Source: FIRE's College Free Speech Rankings surveys, 2020-2026, pooled.

Algorithm: every college FIRE has surveyed, ranked by the share of students who are not heterosexual, highest first. Men's and women's shares are as reported. The college-wide share weights them by the college's enrollment gender split, not by the survey's respondent mix.

| Column | Meaning |
| --- | --- |
| `straightmen` | Share of men who are heterosexual, percent. |
| `nonstraightmen` | Share of men who are not heterosexual. |
| `straightwomen` | Share of women who are heterosexual. |
| `nonstraightwomen` | Share of women who are not heterosexual. |
| `straightall` | Share of all students who are heterosexual. |
| `nonstraightall` | Share of all students who are not heterosexual. The ranking figure. |

### `demographics/free-speech-climate.tsv`

Free speech climate. Source: FIRE's 2027 College Free Speech Rankings.

Algorithm: every college FIRE ranks, ordered by its overall score, most free first.

| Column | Meaning |
| --- | --- |
| `firescore` | FIRE overall free-speech score (0-100). The ranking figure. |
| `selfcensor` | FIRE self-censorship rank (1 = least self-censorship). |
| `tolerance` | FIRE political-tolerance rank (1 = most tolerant of controversial speakers). |
| `disruption` | FIRE disruptive-conduct rank (1 = least accepting of shout-downs, blockades and violence). |

## Majors

Files in `majors/` have one row per college and major. Only pairs with at least 10 degrees awarded are considered, and each file holds 50 rows. Pairs tied on the ranking figure keep the order of the degrees files.

### `majors/earnings/*.tsv`

Algorithm: college-major pairs ordered by estimated median earnings five years after graduation.

| File | Contents |
| --- | --- |
| `top-paying-majors` | The 50 highest-paying pairs across all majors. |
| `lowest-paying-majors` | The 50 lowest-paying pairs across all majors. |
| `<macro>` (12 files) | The 50 highest-paying pairs within one macro category. |

| Column | Meaning |
| --- | --- |
| `major` | Name of the major. |
| `earnings` | Estimated median 5-year earnings, dollars. The ranking figure. |
| `earnpctl` | Earnings percentile (0-100): where those earnings rank among graduates of the same major nationally, weighted by degrees awarded. |
| `earnz` | Earnings z-score: standard deviations above or below the national average for the same major. |

### `majors/roi/*.tsv`

Algorithm: college-major pairs ordered by out-of-state ROI percentile, ties broken by most degrees awarded.

| File | Contents |
| --- | --- |
| `top-roi-majors` | The 50 highest-ROI pairs across all majors. |
| `lowest-roi-majors` | The 50 lowest-ROI pairs across all majors. |
| `<macro>` (12 files) | The 50 highest-ROI pairs within one macro category. |

| Column | Meaning |
| --- | --- |
| `major` | Name of the major. |
| `roi` | ROI percentile, net of opportunity cost, 1-100. The ranking figure. |

## Money

### `money/administrative-staffing.tsv`

Administrative bloat. Source: IPEDS Human Resources (Fall 2024) and Finance (fiscal 2024).

Algorithm: every college with Fall 2024 administrative staff counts and 12-month FTE enrollment. Administrative staff are FTE staff in management, business and financial operations, office and administrative support, and student and academic affairs, a part-timer counting as a third. Faculty, researchers, lab and IT staff, librarians, health-care, dining and maintenance workers are not counted, and medical-school employees are excluded. Most administrative staff per 100 students first.

| Column | Meaning |
| --- | --- |
| `staff100` | Administrative FTE staff per 100 FTE students. The ranking figure. |
| `stafffte` | Administrative staff, FTE. |
| `studentfte` | 12-month FTE enrollment, 2023-24. |
| `payrolltuition` | Institutional support plus student services expenses as a share of net tuition and fees revenue, fiscal 2024, percent. |
| `payrollbudget` | The same expenses as a share of core expenses, percent. |

### `money/endowment-per-student.tsv`

Endowment per student. Source: IPEDS Finance, fiscal 2024, plus later figures universities have announced.

Algorithm: every college reporting an endowment. Endowment assets at the end of fiscal 2024 divided by FTE enrollment, highest first, then name.

| Column | Meaning |
| --- | --- |
| `endowment` | Endowment per FTE student, fiscal 2024, dollars. The ranking figure. |
| `endowtotal` | Endowment assets at the end of fiscal 2024, dollars. |
| `endowyear` | Fiscal year of the newest endowment figure on record. |
| `endowlatest` | Endowment at the end of that year, dollars. |
| `endowlatestfte` | Latest endowment divided by fiscal 2024 FTE enrollment, dollars. |

### `money/financial-health.tsv`

Estimated closure risk. Sources: IPEDS finances (fiscal 2024), Federal Student Aid, accreditors, WICHE.

Algorithm: colleges are ranked by Risk, the estimated chance of closing or being absorbed by another college within six years, safest first. Ties go to the higher Wealth score, then name. Colleges without a risk score follow. Risk comes from a scorecard fitted to what happened to every four-year college after fiscal 2014 and fiscal 2019, then applied to the newest finances. Each measure is cut into bands and weighted by how well it separated the colleges that closed: undergraduate headcount, endowment per student, tuition as a share of revenue, five-year changes in net tuition revenue and enrollment, retention, operating margin, reserves, discounting, pricing power, Federal Student Aid's financial responsibility score and cash-monitoring list, and accreditor sanctions. Public colleges have their own scorecard. Fragility and Policy do not feed Risk.

Risk tiers: low is under 2%, guarded 2-5%, elevated 5-10%, high 10-25%, severe 25% or more.

| Column | Meaning |
| --- | --- |
| `risk` | Estimated chance of closing or being absorbed within six years, percent. The tier follows from the thresholds above. The ranking figure. |
| `health` | Wealth: a replica of Forbes' College Financial Grades (endowment per student, reserve and viability ratios, operating margin, tuition dependence, return on assets, yield, institutional grants and instruction spending), scaled so the worst college is 0 and the best 100. |
| `healthgrade` | Letter grade for `health`. |
| `fragility` | Fragility score (0-100, 0 is most fragile). Ranks thirteen trends within public or within private colleges: five-year changes in applicants, yield, enrollment, discounting and retention, years in deficit, US News and Niche moves, program concentration and the projected fall in high-school graduates in the college's feeder states. |
| `fragilitygrade` | Letter grade for `fragility`. |
| `policy` | Policy exposure (0-100, 0 is most exposed): international tuition, federal grants, gifts and computer science concentration. |
| `warnings` | Federal cash monitoring, accreditor sanctions and announced distress. |
| `endowfte` | Endowment per FTE student, dollars. |
| `reserve` | Primary reserve ratio: expendable net assets over a year of expenses. |
| `margin` | Core operating margin, fiscal 2024, percent. |
| `tuitionrev` | Net tuition and fees as a share of core revenues, percent. |
| `nettuition` | Change in net tuition revenue, fiscal 2019 to 2024, percent. |
| `fedscore` | Federal Student Aid financial responsibility composite score, fiscal 2023 (-1 to 3; under 1.5 fails). Private colleges only. |
| `intlrev` | Estimated share of core revenues from international students, percent. |
| `deficits` | Fiscal years 2020-2024 with core expenses above core revenues. |
| `applicants` | Change in applicants, 2018-19 to 2023-24, percent. |

### `money/free-tuition-income-limits.tsv`

Free-tuition income limits. Source: each college's financial aid pages as of October 2026.

Algorithm: colleges that charge no tuition to families earning up to a stated income, highest limit first. The newest announced limit is used even when it starts with a later class. Ties are broken by `freeeverything`.

| Column | Meaning |
| --- | --- |
| `freetuition` | Family income at or below which admitted students pay no tuition, dollars. The ranking figure. |
| `freeeverything` | Family income at or below which housing and food are covered too, where stated. |
| `freeresidency` | Who qualifies: anyone admitted, or residents of a state or region. |

### `money/list-price.tsv`

Highest list price.

Algorithm: every college's published 2026-27 list prices, ranked by total out-of-state cost before aid, highest first. Colleges without a published food-and-housing figure have no total and sort last.

| Column | Meaning |
| --- | --- |
| `tuitionin` | Published in-state tuition, 2026-27, dollars. |
| `tuitionout` | Published out-of-state tuition, 2026-27, dollars. |
| `roomboard` | First-year on-campus food and housing, 2026-27, dollars. |
| `totalin` | In-state tuition plus room and board. |
| `stickertotal` | Out-of-state tuition plus room and board. The ranking figure. |

### `money/median-parental-income.tsv`

Where each college's applicants and enrollees balance on the parental-income scale. Source: Opportunity Insights' College Admissions data (Chetty, Deming and Friedman, 2023).

Algorithm: each figure is the income percentile with half the group above it and half below, found as the weighted median over the income bins, interpolated within the bin that crosses half. Enrollees use the estimated share of students from each income group (see `student-wealth`). Applicants divide those shares by Opportunity Insights' attendance rate among applicants for each group. Highest applicant figure first, then name.

| Column | Meaning |
| --- | --- |
| `balapp` | Parental-income percentile where the applicant pool balances. The ranking figure. |
| `balenr` | Parental-income percentile where the entering class balances. |

### `money/net-price.tsv`

Highest net price. Sources: 2026-27 list prices, College Scorecard average net price, IPEDS.

Algorithm: every college with a list-price total, a Scorecard average net price and the IPEDS expense allowances. Students with a grant pay the Scorecard average net price less the books, supplies and personal-expense allowances, which puts it on the same tuition-and-housing basis as the list price. Everyone else pays the list price in full. The two are weighted by the share of first-year students who receive any grant aid (IPEDS, 2023-24). Highest real cost first. Public colleges report a net price for in-state students only, so theirs is the in-state figure.

| Column | Meaning |
| --- | --- |
| `totalin` | In-state tuition plus room and board, 2026-27, dollars. |
| `totalout` | Out-of-state tuition plus room and board, 2026-27, dollars. |
| `realcost` | Blended cost described above, dollars. The ranking figure. |
| `discount` | Share of the in-state list price that grant aid removes, percent. |

### `money/out-of-state-student-wealth.tsv`

Wealthiest out-of-state students at public universities. Source: Opportunity Insights' College Admissions data, 2011, 2013 and 2015 high-school cohorts.

Algorithm: public universities ranked by the share of their out-of-state students from top-10% families, highest first, then name. A student is out-of-state by home address when tested. Shares are estimated by weighting Opportunity Insights' per-group attendance rates by each group's size among test takers.

| Column | Meaning |
| --- | --- |
| `oostop10` | Share of out-of-state students from the top 10% of parental income, percent. The ranking figure. |
| `alltop10` | Share of all students from the top 10%. |
| `oostop1` | Share of out-of-state students from the top 1%. |
| `alltop1` | Share of all students from the top 1%. |

### `money/professor-pay.tsv`

Full-professor pay, cost-of-living adjusted. Sources: IPEDS Human Resources 2024-25, Bureau of Economic Analysis regional price parities.

Algorithm: every college reporting at least ten full professors. The average salary of full-time full professors, equated to nine months, is divided by the regional price parity for the college's metro area, or its state's non-metro portion, where the US average is 100. Highest adjusted salary first, then name.

| Column | Meaning |
| --- | --- |
| `adjpay` | Adjusted average full-professor salary, dollars. The ranking figure. |
| `profs` | Full-time full professors, 2024-25. |

### `money/student-wealth.tsv`

Wealthiest students. Source: Opportunity Insights' College Admissions data, which covers 139 selective colleges.

Algorithm: share of each college's students by parental-income percentile, ranked by the top-10% share, highest first, then name. Opportunity Insights publishes attendance rates per income group, not head counts, so shares are estimated by weighting those rates by the size of each group among test takers. The first four columns add up to 100%.

| Column | Meaning |
| --- | --- |
| `inc040` | Share of students from the bottom 40% of parental income, percent. |
| `inc4070` | Share from the 40th-70th percentiles. |
| `inc7090` | Share from the 70th-90th percentiles. |
| `inctop10` | Share from the top 10%. The ranking figure. |
| `inctop1` | Share from the top 1% (part of the top 10%). |
| `inctop01` | Share from the top 0.1% (part of the top 10%). |

### `money/tuition-growth.tsv`

Tuition growth against inflation. Sources: IPEDS, each college's 2026-27 list price, CPI-U.

Algorithm: every college with published out-of-state tuition and required fees (housing excluded) for both 2016-17 and 2026-27. Real growth is the ten-year increase after removing the 38.6% rise in CPI-U from June 2016 to June 2026. Fastest real growth first.

| Column | Meaning |
| --- | --- |
| `tuition2016` | Out-of-state tuition and required fees, 2016-17, dollars. |
| `tuition2026` | Out-of-state tuition and required fees, 2026-27, dollars. |
| `growth` | Ten-year increase before inflation, percent. |
| `realgrowth` | Ten-year increase net of CPI-U, percent. The ranking figure. |
| `instruction` | Instruction expenses per FTE student, fiscal 2024, dollars. |
| `instshare` | Instruction expenses as a share of net tuition and fees revenue, fiscal 2024, percent. |
| `instgrowth` | Change in instruction per student, fiscal 2014-2024, net of 31.8% inflation, percent. |

## Outcomes

### `outcomes/earnings-global.tsv`

Algorithm: each major at each college gets a z-score: how many standard deviations its graduates' estimated earnings sit above or below the average for that major across colleges. A college's score is the average of its majors' z-scores, weighted by degrees awarded. Every college with at least 50 degrees, highest score first, then name.

### `outcomes/earnings-<macro>.tsv`

Twelve files, one per macro category.

Algorithm: the same z-score, averaged over the college's majors in that macro category only. Colleges with at least 50 degrees in the category, highest score first, then name.

Columns for both:

| Column | Meaning |
| --- | --- |
| `earnings` | Estimated median 5-year earnings, dollars (for the macro files, within that category). |
| `earnpctl` | Earnings percentile (0-100) among colleges. |
| `earnz` | Degree-weighted average earnings z-score. The ranking figure. |

### `outcomes/alumni-success.tsv`

Success score per undergraduate. Sources: Wikidata, PitchBook, Fortune 500.

Algorithm: every college with a success score and undergraduate enrollment. The score combines four kinds of alumni and is read as given from the `success_score` column of `data/colleges/colleges_success.tsv`; how the four counts are weighted is not documented here. Most score per 1,000 undergraduates first, then name.

| Column | Meaning |
| --- | --- |
| `success1000` | Success score per 1,000 undergraduates. The ranking figure. |
| `success` | Success score. |
| `wiki` | People with a Wikidata "educated at" claim on the college. |
| `founders` | Venture-backed founders counted by PitchBook. |
| `billionaires` | Self-made billionaires in the Fortune 500, inherited fortunes excluded. |
| `ceos` | Fortune 500 chief executives. |
| `undergrads` | Undergraduate enrollment. |

### `outcomes/transfer-out-rate.tsv`

Algorithm: every college with a 4-year transfer-out rate, lowest first.

| Column | Meaning |
| --- | --- |
| `transfers` | Share of students who transfer out within four years, percent. |

### `outcomes/four-year-graduation-rate.tsv`

Algorithm: every college with a 4-year graduation rate, highest first, with the 6-year rate breaking ties.

| Column | Meaning |
| --- | --- |
| `grad4` | 4-year graduation rate, percent. |
| `grad6` | 6-year graduation rate, percent. |

### `outcomes/first-year-retention.tsv`

Algorithm: every college with a first-year retention rate, highest first.

| Column | Meaning |
| --- | --- |
| `retention` | Share of first-year students who return for a second year, percent. |

## Safety

All three files use the Clery Act Campus Safety and Security Survey for calendar years 2022-24. The counts in `data/colleges/colleges_clery.tsv` already cover every campus of the institution and all the years it reported. Each count is divided by the years reported and by the enrollment the institution reports to the survey, then multiplied by 1,000. The per-woman rates in `sex-offenses` are left out for colleges reporting fewer than 100 women. Lowest rate first, then name. Clery counts what is reported to campus police and security authorities.

### `safety/violent-crime.tsv`

| Column | Meaning |
| --- | --- |
| `violent` | Robberies, aggravated assaults and murders a year per 1,000 students. The ranking figure. |
| `vrobbery` | Robberies a year per 1,000 students. |
| `vassault` | Aggravated assaults a year per 1,000 students. |
| `murder` | Murders and non-negligent manslaughters a year per 1,000 students. |
| `vstudents` | Enrollment reported to the Clery survey. |

### `safety/property-crime.tsv`

| Column | Meaning |
| --- | --- |
| `burglary` | Burglaries a year per 1,000 students. The ranking figure. |
| `vehicle` | Motor vehicle thefts a year per 1,000 students. |
| `clerystudents` | Enrollment reported to the Clery survey. |

### `safety/sex-offenses.tsv`

| Column | Meaning |
| --- | --- |
| `sexoff` | Rape, fondling, incest and statutory rape reports a year per 1,000 female students. The ranking figure. |
| `fondling` | Fondling reports a year per 1,000 female students. |
| `stalking` | Stalking reports a year per 1,000 female students. |
| `clerywomen` | Female enrollment reported to the Clery survey. |

## Sports

Source for all sports files: U.S. Department of Education, Equity in Athletics Data Analysis (EADA).

### `sports/overall/all.tsv`, `men.tsv`, `women.tsv`

Algorithm: colleges ranked by their number of athletes across all teams (or all men's or women's teams), each athlete counted once however many teams they play on. Most athletes first, then name.

| Column | Meaning |
| --- | --- |
| `athletes` | Unduplicated athletes. The ranking figure. |
| `athletepct` | Athletes as a share of undergraduates, percent. In `men` and `women` the denominator is male or female undergraduates, estimated from total undergraduates and the college's enrollment shares. |
| `revenue` | In `all`, the athletics department's grand total, including money not attributed to a team. In `men` and `women`, the sum over that gender's teams. Dollars. |
| `expenses` | Expenses on the same basis, dollars. |
| `net` | Revenue minus expenses, dollars. |

### `sports/men/<sport>.tsv` and `sports/women/<sport>.tsv`

One file per sport: 31 for men and 32 for women.

Algorithm: colleges fielding that team, ranked by participants on it. Most participants first, then name.

| Column | Meaning |
| --- | --- |
| `athletes` | Participants on the team. The ranking figure. |
| `revenue` | The team's own revenue, dollars. |
| `expenses` | The team's own expenses, dollars. |
| `net` | Revenue minus expenses, dollars. |

## Student experience

### `student-experience/campus-weather.tsv`

Best campus weather. Source: NOAA 1991-2020 Climate Normals at the station nearest each campus.

Algorithm: every college with a comfortable-days count. Most comfortable days a year first, then most sunshine hours.

| Column | Meaning |
| --- | --- |
| `comfort` | Days a year with comfortable weather. The ranking figure. |
| `comfortpctl` | The college's percentile on `comfort` among the listed colleges. |
| `sunshine` | Sunshine hours a year. |
| `sunshinepctl` | The college's percentile on `sunshine` among the listed colleges. |
| `drydays` | Days a year without precipitation. |
| `winter` | December-February mean temperature, °F. |
| `summer` | June-August mean temperature, °F. |
| `muggy` | Summer humidity label. |

### `student-experience/closest-ski-slopes.tsv`

Closest ski slopes. Source: OpenSkiMap.

Algorithm: every college with coordinates, ranked by the number of operating downhill ski areas within 100 straight-line miles of campus, most first. The nearest area breaks ties, then name.

| Column | Meaning |
| --- | --- |
| `skiarea` | Nearest operating downhill ski area. |
| `collegestate` | State of the college. |
| `skimiles` | Great-circle miles from campus to that area. |
| `skivert` | Its mapped vertical drop, feet. |
| `ski100` | Ski areas within 100 miles. The ranking figure. |

### `student-experience/closest-surf-breaks.tsv`

Closest surf breaks. Source: Surf-Forecast's United States list, which includes Great Lakes and river breaks.

Algorithm: every college with coordinates, ranked by the number of surf breaks within 100 straight-line miles of campus, most first. The nearest break breaks ties, then name.

| Column | Meaning |
| --- | --- |
| `surfbreak` | Nearest surf break. |
| `surfregion` | Its Surf-Forecast region. |
| `surfmiles` | Great-circle miles from campus. |
| `surf100` | Surf breaks within 100 miles. The ranking figure. |

### `student-experience/liquor-and-drug-reports.tsv`

Liquor and drug reports. Source: Clery Act Campus Safety and Security Survey, calendar years 2022-24.

Algorithm: on-campus liquor-law and drug arrests plus disciplinary referrals as a yearly rate per 1,000 students using the enrollment the institution reports to the survey. Highest rate first, then name.

| Column | Meaning |
| --- | --- |
| `party` | Arrests plus referrals a year per 1,000 students. The ranking figure. |
| `liquorarr` | Liquor-law arrests a year per 1,000 students. |
| `liquorref` | Liquor-law disciplinary referrals a year per 1,000 students. |
| `drugarr` | Drug arrests a year per 1,000 students. |
| `drugref` | Drug disciplinary referrals a year per 1,000 students. |
| `clerystudents` | Enrollment the institution reports to the Clery survey. |

### `student-experience/study-abroad-and-scholarships.tsv`

Study abroad and the big scholarships. Sources: IIE Open Doors, the Fulbright Program's top-producing institutions, Rhodes and Marshall class lists.

Algorithm: every college on an Open Doors study-abroad leader list in 2021/22, 2022/23 or 2023/24. Open Doors publishes only the top 40 of each institutional type by participation and by head count. The share is study-abroad students over undergraduate enrollment, averaged over 2023/24 and 2022/23 where both are listed, else the one year listed (2021/22 as a last resort). Highest share first, then name.

| Column | Meaning |
| --- | --- |
| `abroad` | Study-abroad students per undergraduate, percent. The ranking figure. |
| `fulbright` | Fulbright U.S. Student grants, 2021-22 through 2025-26. |
| `fulbright1000` | Fulbright grants a year per 1,000 bachelor's degrees. |
| `rhodes` | American Rhodes Scholars, classes of 2021 to 2026. |
| `rhodes1000` | Rhodes Scholars a year per 1,000 bachelor's degrees. |
| `marshall` | Marshall Scholars, classes of 2021 to 2026. |
| `marshall1000` | Marshall Scholars a year per 1,000 bachelor's degrees. |
