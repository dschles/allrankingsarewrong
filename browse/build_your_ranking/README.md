# Ranking builder

A single web page that ranks the 1,307 colleges by the criteria you choose. It is part of the data explorer in `browse`, whose Build Your Ranking button opens it, and its own buttons at the top lead back to the explorer's lists. It runs entirely in the browser: open `build_your_ranking.html` from disk or serve the `browse` folder from any static web host. It makes no network requests.

| File | Contents |
| --- | --- |
| `../build_your_ranking.html` | The page, one folder up, next to the explorer's `index.html`, with its styles, scripts and icons inline. |
| `data.js` | The criteria and each college's value for every criterion, generated from `data`. |
| `cities.js` | US cities with coordinates, for the hometown search. Loaded the first time the hometown field is used. |

## Using it

Give each criterion a priority from 0 (not considered) to 3, then calculate. The ranking opens as its own page, `build_your_ranking.html#results`, which shows only the table; Edit priorities or the browser's back button returns to the criteria. The 752 criteria are grouped under Admissions, Research, Demographics, Location, Institutional, Outcomes, Student Experience, Safety, Sports, Brand Prestige, Popular Rankings, and twelve areas of study with their majors.

Areas, majors and sports can also be set to Must Have. That is a requirement, not a weight: only colleges that award at least one degree in every required area and major, and field every required sport, appear in the results.

The two distance criteria (Closest to Home, Furthest from Home) need a hometown, chosen under Location.

The results table can be searched, sorted, filtered by selectivity, acceptance rate and college category, and copied to the clipboard as tab-separated text. Filters only hide rows; scores and ranks do not change. Priorities, hometown and filters are kept in the browser's local storage. Results are not, so reloading the results page calculates the ranking again from the saved priorities.

## How the ranking is computed

1. Each chosen criterion becomes a percentile among all colleges that have a value for it, oriented so that better is higher. Tied values share a percentile.
2. Every pair of colleges is compared on the criteria both have values for. The margin is the priority-weighted mean of the percentile differences. A missing value carries no penalty.
3. The outcome of a comparison is 0.5 plus half the margin, so a close comparison counts for less than a lopsided one.
4. Every college starts at an Elo rating of 1,500. Ratings are updated together over 100 rounds of all pairwise comparisons, so the order of the colleges does not affect the result. The expectation uses the usual 400-point scale, and the update factor is 200 divided by the largest number of opponents any college has.
5. Colleges are ranked by rating. Colleges with no usable comparison are left unranked.

The seven Brand Prestige groups count a college once, under the group given the highest priority among those it belongs to. If only Must Have requirements are chosen, the qualifying colleges tie at 1,500.

Correlated criteria reinforce one another, and a criterion with few values makes scores less representative.

## Rebuilding the data

`data.js` is written by `scripts/build_ranking_builder.py`, which reads only `data`. It needs Python 3 and no extra packages, and takes a few seconds. Run it whenever `data` changes.

```sh
python3 scripts/build_ranking_builder.py
```

The script holds the catalog of criteria: each one's title, group, description, direction and the column it is computed from. To add a criterion, add it there. Its icon must also exist among the symbols inlined in `build_your_ranking.html`.

`cities.js` is written by `scripts/build_us_cities.py` from the Census Bureau's 2024 places gazetteer and city population estimates, which it downloads to `data_sources/census/` on first run. It only needs rerunning when the Census publishes new files.

`data.js` sets `window.RANKING_DATA` to one object:

| Key | Contents |
| --- | --- |
| `criteria` | The criteria in display order. Each has `key`, `title`, `group`, `detail`, `direction` (1 when higher is better, -1 when lower is better), `available` (colleges with a value), `offering` (true when Must Have applies) and `icon`. Majors and their sub-items also carry `area`, `parent` or `heading`. |
| `criterion_groups`, `group_icons` | Group names in display order, and the icon of each. |
| `categories`, `acceptance_tiers`, `selectivity_tiers` | Key and label of each results filter. |
| `colleges` | The colleges in `unitid` order: `unitid`, `name`, `short_name`, `degrees`, `category`, `tier`, `selrank`, `latitude`, `longitude`. |
| `values` | For each criterion key, one value per college in the same order as `colleges`, `null` where missing. The two distance criteria have no entry; the page computes them. |
