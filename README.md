# Learn from the BEST

_An independent community project built by Reponomics. Not affiliated with or endorsed by OpenSSF._

Explore the Open Source Security Foundation's (OpenSSF) [Best Practices badge assessments](https://www.bestpractices.dev) public data, through advanced search queries and carefully obtained research findings.

This application provides visitors with access to the public data that is submitted to [bestpractices.dev](https://www.bestpractices.dev), as well as a UI that allows them to probe the data with complex queries such as:

- "Which implementation language is most commonly used amongst Gold badge holders?"
- "How many justification responses contain the word 'foobar' and have achieved at least 50% progress towards Passing?"
- "Which projects have both a Silver badge and a Level 2 badge for OSPS Baseline?"
- "How many assessments have mentioned MY project?"

Users can perform full-text search across justification text, as well as apply a variety of filters over the result set, including: specific criteria, or criteria categories; implementation language; project name; and more.  

**Responses** searches literal text and filters by criterion, language, project, assessment date, and Metal or Baseline progress. Results retain the original explanations, criterion wording, and links to source assessments. See [response search and its API](docs/SEARCH.md) for filter semantics.

**Findings** presents the results of research probes performed over the dataset, such as: the distribution of implementation languages by badge level, review of the upstream's Baseline-to-Metal mappings in comparison with the observable data, which projects are mentioned most frequently by other badge candidates, and other interesting phenomena that this dataset can help us to understand. See [Findings](findings/README.md) for questions, methods, and reproduction commands.

## Run the application

Use Python 3.12 or later and Node 24 with npm. From the repository root:

```sh
make setup-dev
make fetch
make refresh-index findings-refresh
make serve
```

Open <http://127.0.0.1:8765>. The fetch downloads public project records and records the retrieval interval. Each fetch needs a fresh output directory. For subsequent acquisitions, use `make fetch refresh-index findings-refresh SNAPSHOT_DIR=data/raw/new-capture` so both search and Findings use the newly downloaded capture.

If an export already exists, skip fetching and build both search and Findings from its `projects.json` file:

```sh
make refresh-index findings-refresh SNAPSHOT=path/to/projects.json
```

Keep the matching `acquisition.json` alongside it, then run `make serve`.

The Python server serves the compiled Vue application. Production does not require a Node server.

## Data source and interpretation

Data source: [bestpractices.dev](https://www.bestpractices.dev/en). Credit: **OpenSSF Best Practices badge contributors**, with individual assessment credit as supplied upstream. Upstream licenses newer assessment content under [CDLA-Permissive-2.0](https://cdla.dev/permissive-2-0/) and older content under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) or CC BY 3.0 or later. Its repository code and copied criterion wording are available under MIT. See [licensing and attribution](docs/LICENSING.md) for the exact distinctions. For more information about the project's methodology, see [METHODOLOGY.md](docs/METHODOLOGY.md).

## License

MIT (c) 2026 Reponomics
