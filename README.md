# All rankings are wrong, but some are useful

`allrankingsarewrong` holds data on 1,307 US four-year colleges and their bachelor's programs, 171 rankings computed from it, and a web page for building a ranking of your own. Colleges are identified by their IPEDS unit ID (`unitid`) throughout.

| Folder | Contents |
| --- | --- |
| [`data/`](data/README.md) | The source tables: 66 per-college TSVs (admissions, costs, outcomes, demographics, climate, athletics and more), the per-program degrees and earnings tables, and a few national reference files. |
| [`rankings/`](rankings/README.md) | 171 rankings as TSVs, each with the college's rank and the figures the rank is built from. Grouped into academics, admissions, demographics, majors, money, outcomes, safety, sports and student experience. |
| [`browse/`](browse/README.md) | A single HTML page that lists every table in `data` and every ranking, and shows each one as a table you can search, filter and sort. It also has a page per college with its rankings, data and degrees, and a page per major with every college that offers it. Open `browse/index.html` in a browser; it needs no server. |
| [`browse/build_your_ranking.html`](browse/build_your_ranking/README.md) | The ranking builder, a page of the explorer that ranks the colleges by criteria and priorities you choose. Reach it from the explorer's Build Your Ranking button, or open the file directly. Its data files and README are in `browse/build_your_ranking/`. |
| [`graphs/`](graphs/README.md) | Graphs drawn from the data and rankings, as PNGs and HTML pages: acceptance rate and regular decision yield by selectivity since 2011, and four scatter plots of selectivity against earnings: plain, with earnings measured against each college's mix of majors, and both again with schools within a university as separate dots. A fifth page has the same graph for each macro category of majors. |
| `scripts/` | The Python scripts that build everything above. |

Each folder's README documents every file and column, its source, and the algorithm behind each ranking.

## Rebuilding

Everything in `rankings` and the ranking builder's data file is derived from `data`. After changing a primary table, run:

```sh
python3 scripts/build_rankings.py         # rankings, a few seconds
python3 scripts/build_ranking_builder.py  # browse/build_your_ranking/data.js, a few seconds
python3 scripts/build_explorer.py         # browse/catalog.js and tables/, a few seconds
```

Both need Python 3 and no extra packages.

One primary table is itself modelled: the cost-of-living-adjusted and predicted earnings in `data/degrees/degrees_earnings.tsv`. A separate script regenerates it:

```sh
python3 scripts/rebuild_major_earnings.py
```

It downloads three source files that are too large for the repo (College Scorecard field-of-study data, Census PSEO graduate flows, BEA metro price parities) into `data_sources/`, which is gitignored. It needs the `duckdb`, `numpy` and `scikit-learn` packages and takes about 10 minutes. Run it when one of those sources publishes a new release, then run the two commands above. See the `degrees_earnings.tsv` section of the primary data README.

The graphs are drawn by `uv run scripts/build_graphs.py`, which fetches the packages it needs. Run it after the rankings are rebuilt.

The other scripts in `scripts/` (`build_*.py`, `extract_*.py`, `scripts/research/`) are the builders of individual primary tables from their public sources. Each table's section in the primary data README names the script that builds it, where there is one.

## Format

All tables are tab-separated with a header row, UTF-8, no quoting. `unitid` joins every file. Units vary between files (some rates are fractions, others percentages), and each README section states them.

## License

- **Code** (`scripts/`, and the HTML and JavaScript in `browse/`) is under the [MIT License](LICENSE).
- **Data and text** (`data/`, `rankings/`, the data files in `browse/`, and the READMEs) are dedicated to the public domain under [CC0 1.0](LICENSE-DATA). You can copy, change and reuse them for any purpose without asking or giving credit.

CC0 covers only the rights held in this compilation. Figures taken from third-party sources remain subject to whatever terms those sources set; each table's README section names its source.
