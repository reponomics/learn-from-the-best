# Learn from the BEST

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/reponomics/learn-from-the-best/badge)](https://scorecard.dev/viewer/?uri=github.com/reponomics/learn-from-the-best)

_This is an independent community project. Not affiliated with or endorsed by OpenSSF._

Explore the Open Source Security Foundation's (OpenSSF) [Best Practices badge](https://www.bestpractices.dev) public data, from individual responses to patterns across projects.

This application provides visitors with access to the public data that is submitted to [bestpractices.dev](https://www.bestpractices.dev), as well as a UI that allows them to probe the data with complex queries such as:

- "Which implementation language is most common amongst Gold badge projects?"
- "How many justification responses contain the word 'foobar' and have achieved at least 50% progress towards Passing?"
- "Which projects have both a Silver badge and a Level 2 badge for OSPS Baseline?"
- "How many assessments have mentioned MY project?"



**Responses** searches literal text and filters by criterion, language, project, assessment date, and Metal or Baseline progress. Results retain the original explanations, criterion wording, and links to source assessments. See [response search and its API](docs/SEARCH.md) for filter semantics.

**Findings** presents the results of research probes performed over the dataset, such as: the distribution of implementation languages by badge level, review of the upstream's Baseline-to-Metal mappings in comparison with the observable data, which projects are mentioned most frequently by other badge candidates, and other interesting phenomena that this dataset can help us to understand. See [Findings](findings/README.md) for questions, methods, and reproduction commands. And see [METHODOLOGY.md](docs/METHODOLOGY.md) to understand the limitations of reproducibility and the project's justification on the matter.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidance and local development setup. We invite technical and non-technical contributions. If you identify any inaccuracies or flaws in the data or analyses that we provide, please let us know. Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). If you have any concerns about the way the data is presented, please open an Issue, or feel free to contact [best-conduct@reponomics.org](mailto:best-conduct@reponomics.org). 

## Data sources and attribution

Data source: [bestpractices.dev](https://www.bestpractices.dev/en). Credit: **OpenSSF Best Practices badge contributors**, with individual assessment credit as supplied by the upstream API. OpenSSF licenses newer assessment content under [CDLA-Permissive-2.0](https://cdla.dev/permissive-2-0/) and older content under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) or CC BY 3.0 or later. Its repository code and copied criterion wording are available under MIT. See [licensing and attribution](docs/LICENSING.md) for the exact distinctions.

This project's own source code, including the scripts used to generate the Findings, is licensed under MIT. Original research prose and figures published in Findings are licensed under CC-BY-4.0. Reproduced upstream material retains its applicable license and attribution.

MIT (c) 2026 Reponomics

### Broad-filter count performance

Badge-level, criterion, and category selections with no text or project filters can use per-criterion response totals prepared with the search index. Populated-response searches restricted to explicit criteria or categories use the criterion index. Project totals remain exact, including criteria shared across badge levels. Existing indexes without these summaries continue to work through the original count query. Run `make index-counts` to prepare the summaries in an existing local database; full builds and status refreshes also prepare them automatically. As with the default totals, refresh these summaries whenever the underlying response or status records change.

`make benchmark-tracks` measures first-page and exact response/project count timings, including unchecking each metal badge level. These local measurements do not represent hosted capacity.
