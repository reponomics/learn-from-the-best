# Learn from the BEST

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/reponomics/learn-from-the-best/badge)](https://scorecard.dev/viewer/?uri=github.com/reponomics/learn-from-the-best)

_This is an independent community project. Not affiliated with or endorsed by OpenSSF._

Explore the Open Source Security Foundation's (OpenSSF) [Best Practices badge](https://www.bestpractices.dev) public data, from individual responses to patterns across projects.

This application provides access to the public data that is submitted to [bestpractices.dev](https://www.bestpractices.dev), as well as a UI that allows you to probe the data with complex queries such as:

- "How many justification responses contain the word 'foobar' and have achieved at least 50% progress towards Passing?"
- "Which implementation language is most common amongst Gold badge projects?"
- "Which projects have both a Silver badge and a Level 2 badge for the Baseline series?"
- "How many assessments have mentioned _my_ project?"

**Responses:** Full-text search over all recorded assessment justifications and filter by criterion, language, project, assessment date, Metal or Baseline progress, and more. Results retain the original explanations, criterion wording, and links to source assessments. See [response search and its API](docs/SEARCH.md) for filter semantics.

**Findings:** Brief studies that analyze the dataset and provide insight into high-level patterns:

1) [_The last hurdle — Part I: Metal series_](https://best.reponomics.org/#findings/requirements)  
    When a project has just one criterion left before its next Metal series badge, what is it?

2) [_The last hurdle — Part II: Baseline series_](https://best.reponomics.org/#findings/baseline-requirements)  
    When a project has just one criterion left before its next Baseline series badge, what is it?

3) [_Missing links_](https://best.reponomics.org/#findings/missing-urls)  
    How many projects are one URL away from a badge?

4) [_Languages across badge levels_](https://best.reponomics.org/#findings/languages)  
    Which languages appear most often among Passing, Silver, and Gold badge holders?

The application queries an independent snapshot of the Best Practices badge data that is refreshed frequently, and the findings are recalculated on a regular basis. The scripts used to calculate the findings can be found in this project's `findings/` directory. Discussion of the methodology can be found [here](docs/METHODOLOGY.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidance and local development setup. We invite technical and non-technical contributions. If you identify any inaccuracies or flaws in the data or analyses that we provide, please let us know. Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). If you have any concerns about the way the data is presented, please open an Issue, or feel free to contact [best-conduct@reponomics.org](mailto:best-conduct@reponomics.org). 

## Data sources and attribution

Data source: [bestpractices.dev](https://www.bestpractices.dev/en). Credit: **OpenSSF Best Practices badge contributors**, with individual assessment credit as supplied by the upstream API. OpenSSF licenses newer assessment content under [CDLA-Permissive-2.0](https://cdla.dev/permissive-2-0/) and older content under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) or CC BY 3.0 or later. Its repository code and copied criterion wording are available under MIT. See [licensing and attribution](docs/LICENSING.md) for the exact distinctions.

This project's own source code, including the scripts used to generate the Findings, is licensed under MIT. Original research prose and figures published in Findings are licensed under CC-BY-4.0. Reproduced upstream material retains its applicable license and attribution.

MIT (c) 2026 Reponomics
