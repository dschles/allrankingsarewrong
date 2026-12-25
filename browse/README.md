# Data explorer

A single web page for browsing every TSV in `data` and `rankings`. It runs entirely in the browser: open `index.html` from disk or serve the repository from any static web host. It makes no network requests.

| File | Contents |
| --- | --- |
| `index.html` | The page, with its styles and script inline. |
| `catalog.js` | The list of tables, and each college's selectivity tier, acceptance-rate tier and category for the filters. |
| `build_your_ranking.html` | The ranking builder, a separate page opened by the Build Your Ranking button. |
| `build_your_ranking/` | The ranking builder's data files and README. |
| `tables/` | One `.js` file per table, holding a copy of the TSV with its description and column meanings. A table's file is loaded when the table is opened. `tables/majors/` holds the files of the Majors pages: `index.js` and one file per major category. |

## Using it

The buttons at the top switch between five lists:

- College rankings, the landing page: the 143 rankings of colleges. The main ones carry a star and come first.
- Major rankings: the 28 rankings of college and major pairs in `rankings/majors`.
- Colleges: the 1,307 colleges, each linking to its own page.
- Majors: the 106 major categories, each linking to its own page.
- Data tables: the 72 tables in `data/colleges` and `data/degrees`.

A sixth button, Build Your Ranking, opens the ranking builder, `build_your_ranking.html`, which has its own README in `build_your_ranking/`. Its page carries the same buttons to come back.

Each name links to that table. A table's address is its path, for example `index.html#rankings/academics/class-size`, so a table can be bookmarked or linked.

Every page has the same layout: filters on the left, and a table that can be searched and sorted.

- Column headings are short readable names. Hovering over one shows the column's name in the file and its meaning from the README.
- Click a column heading to sort by it, and again to reverse the order. Blank, `NA` and `NR` values always sort last.
- Tables with a `unitid` column (headed ID) can be filtered by selectivity, acceptance rate and college category, the same groups as in the ranking builder. The college's name links to its page.
- A text column with 2 to 15 distinct short values, such as a grade or a `true`/`false` flag, also becomes a filter. At most 12 columns do.
- The search box matches text anywhere in a row.
- Open TSV file opens the source file. It needs the `data` and `rankings` folders next to this one.

### Number format

Each numeric column is shown in one format: no decimals for whole numbers and for values in the thousands, one decimal for values from 10 up, and three decimals for smaller values. A column written with at most one decimal keeps it. The size of a column is judged by its median. Whole numbers get thousands separators only in columns that reach 10,000. Years, identifiers such as `unitid` and codes, and values written with a leading zero or a percent sign are left as written. Sorting uses the full value.

### College pages

`index.html#college/<unitid>` is the page of one college. Its heading gives the city, state and category, a button to the college's website, its rank in each starred ranking, its acceptance rate and its degrees a year. Below are three tables:

- Rankings: the college's rank in every ranking it appears in, with that ranking's figures. Starred rankings come first.
- Information: every value recorded for the college in `data/colleges`, one row per field, with the field's meaning.
- Degrees: one row per bachelor's program, joining the columns of all the `data/degrees` files.

The page reads the table files when it opens, so nothing is stored per college.

### Majors pages

`index.html#major` lists the 106 major categories with their area of study, the bachelor's degrees awarded in them as a first major in 2024-25, the number of colleges that awarded at least one, and mean earnings. Mean earnings is the mean of the programs' `inferred_earnings_5yr_msa` (cost-of-living-adjusted earnings five years after graduation), weighted by degrees.

On this page the selectivity, acceptance rate and college category filters choose which colleges are counted, and the totals are recalculated for them. The number beside each box counts colleges. A major that no remaining college awarded is left out.

`index.html#major/<category>` is the page of one category, for example `index.html#major/computer-science`. Its heading gives the same three totals. Its table has one row per program at a college, sorted by degrees, with columns from the awarded, earnings, debt, selectivity and admissions files of `data/degrees`. A college with several programs in the category has several rows. The columns are listed in `MAJOR_COLUMNS` in `scripts/build_explorer.py`. The category of each degree on a college's page links here.

### Starred rankings and what is left out

The starred rankings are named in the `STARRED` list at the top of `scripts/build_explorer.py`. Add a table's path there, without `.tsv`, and rebuild.

### Column headings

The headings of ranking columns are in the `RANKINGS` dictionary of `scripts/explorer_labels.py`. Columns of the data tables are turned into words from their names by the same file (`sat_p25` becomes "SAT 25th"). Edit that file and rebuild to change a heading.

`data/other`, including the Parquet files in `data/other/trends`, and `data/degrees/majors.yaml` are not included.

## Rebuilding the data

`catalog.js` and `tables/` are written by `scripts/build_explorer.py`. It copies each TSV, writes the Majors pages' files from `data/degrees`, takes descriptions and column meanings from `data/README.md` and `rankings/README.md`, and takes the college filters from `build_your_ranking/data.js` in this folder. It needs Python 3 and no extra packages, and takes a few seconds. Run it after the other build scripts whenever `data` or `rankings` changes.

```sh
python3 scripts/build_explorer.py
```
