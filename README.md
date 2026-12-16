# Publication Analyzer

**TU Darmstadt project · Python · SQLite · Flask**

I built Publication Analyzer at TU Darmstadt’s [Telecooperation Lab (TK)](https://www.informatik.tu-darmstadt.de/telekooperation/telecooperation_group/index.en.jsp) for [Prof. Dr. Max Mühlhäuser](https://www.informatik.tu-darmstadt.de/telekooperation/staff_tk/tk_staff_details_23168.en.jsp). To complete the annual publication list, we needed to compare the lab’s publications with the university’s records and identify any missing papers.

The original desktop application compared a local BibTeX file with external bibliographic sources. The current edition saves comparisons and review decisions in a local SQLite catalogue.

[Run the offline demo](#offline-demo) · [Database design and queries](docs/catalogue.md) · [Matching logic](pub_analyzer/core/comparison.py) · [Tests](#development)

![Local and source publications side by side, with a DOI conflict and controls for reviewing title matches.](docs/screenshot.png)

## Offline demo

Python 3.10+ · SQLite with FTS5 · macOS or Linux

```sh
git clone https://github.com/MaTichy/TU-Darmstadt-publication-App.git publication-analyzer
cd publication-analyzer
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
pub-analyzer --demo --db demo.sqlite3
```

Open [the local app](http://127.0.0.1:8765/reviews) if the browser does not open automatically. Use Ctrl+C to stop the server.

Example mode runs offline without API keys and includes two entirely synthetic collections of eight records each. The ten findings comprise three DOI matches, three manual review pairs including conflicting DOIs, two source-only records, and two local-only records.

The demo has two records titled *Cognitive Load in Virtual Reality Navigation* with synthetic DOIs `10.0000/example.03` and `10.0000/example.030`. Decisions can be reopened without overwriting publications.

To review conflicting DOIs, filter **Needs review**, select **Keep separate**, open **Distinct**, and choose **Reopen**.

![A heatmap shows annual comparison counts for fictional publications from 2021 to 2025. Ten findings comprise three DOI matches, three review pairs, two local-only rows and two source-only rows.](docs/annual-comparison.svg)

[View the plotting script](figures/plot.py)

## How the catalogue works

The current version runs locally for one user with Flask, Waitress and SQLite.

Import UTF-8 files up to 8 MB, then compare two saved snapshots. Filter the catalogue by contributor, year, or search text, and export data in BibTeX or CSV format.

![Searchable collection with publication titles, ordered authors and source labels.](docs/catalogue.png)

| Stage | Implementation |
| :--- | :--- |
| Import | [BibTeX parsing and stable export keys](pub_analyzer/core/bibtex_io.py) |
| Storage | [Transactions, publication metadata and source observations](pub_analyzer/catalogue.py) |
| Search | [FTS5 index, ordered authorship and year filters](pub_analyzer/schema.sql) |
| Comparison | [One-to-one DOI matches and review candidates](pub_analyzer/core/comparison.py) |
| Review | [Append-only decisions and current outcomes](docs/catalogue.md) |

An automatic match requires a unique nonempty DOI on each side after removing the DOI URL prefix and normalizing case, while preserving punctuation. Title-only hits are suggestions. Ambiguous groups remain separate without arbitrary pairing. Manual decisions are logged and can be reopened. For repeated or ambiguous records that cannot be resolved in the app, compare filtered subsets instead.

SQLite stores imported fields and search results in plaintext. Identical publication metadata is reused while observation rows remain intact, and reimporting an identical named snapshot is idempotent. Author names serve as display labels without identity resolution. All writes run in transactions, including schema creation.

## Using your own records

```sh
pub-analyzer --db my-library.sqlite3
```

The default location is `~/.pub-analyzer/catalogue.sqlite3`. Use `--no-browser` to start without opening a tab.

Searches can query Crossref from 2000, DBLP, and Semantic Scholar. Google Scholar is available optionally through `python -m pip install '.[scholar]'`, and the optional `btac` command can complete citations. Contributor names are sent to providers only when you explicitly search. Citation completion may contact external services.

Each provider reports its own outcome as ok, partial, empty, or failed, and coverage is provisional when any source fails or returns partial results. A failed search cannot serve as the only evidence for a comparison.

[Crossref REST](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) · [DBLP search](https://dblp.org/faq/How+to+use+the+dblp+search+API.html) · [Semantic Scholar Graph API](https://api.semanticscholar.org/api-docs/graph) · [Optional Google Scholar adapter](pub_analyzer/services/google_scholar.py)

## Development

```sh
python -m pip install -e '.[dev]'
python -m pytest -q
ruff check pub_analyzer tests
mypy pub_analyzer
```

[Database and source tests](tests/test_catalogue.py) · [Local interface tests](tests/test_web.py) · Synthetic fixtures · Mocked providers
