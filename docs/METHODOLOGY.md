<!--
note: Agents should notify a maintainer before editing this document. Report factual inaccuracies if they are encountered.
-->
# Methodology

## Transparency and accuracy

Our main methodological aim is to accurately report the same exact data that one finds on the Open Source Security Foundation (OpenSSF) Best Practices badge website, bestpractices.dev, which serves the assessment web application (a.k.a. BadgeApp), and to do so with transparency, and in accordance with the guidelines issued by the "upstream" (OpenSSF Best Practices badge project). The data is downloaded from the BadgeApp API using the script that that the upstream maintainers already provide for this purpose (modified slightly in order to flush the data to disk incrementally).

The web application is served from a hosted Docker container service that is deployed from this repository. It serves a simple Vue.js web application and the data is retrieved from an API that is also served by the same container. The container is provisioned with a SQLite database that is populated with data downloaded from the BadgeApp website, which is updated on a daily cadence, according to our best efforts. The API uses its own schema for exposing this data in order to facilitate complex queries over the data.

## Provenance and Verification

The project has considered various methods of increasing public confidence in the veracity of the data that the website serves, but none have been deemed acceptable. Because the upstream data source does not publish any hash of their data, there are few means available to guarantee that the data we collect is veridical at the time of capture. Although the source code is open for inspection, we have not, so far, discovered any way to guarantee that the data served to the client matches the data that is retrieved from the upstream source. In addition, since the upstream data retrieved from the API is constantly in flux, we cannot guarantee that a user who executes the same scripts that we did to capture upstream data, will achieve equivalent results.

The only way we have identified that could improve the reproducibility of our reported results would be to publish our downloaded raw data captures, for instance in an immutable release. This would at least allow an external user to verify that our computed results are correct relative to the dataset against which they were computed.

## Verification and Privacy

Although these considerations are open to change based on community feedback, we have tentatively decided that publishing the snapshots of the upstream dataset extends the ordinary user's expectations regarding the data they submit to the BadgeApp application, in ways that are not jusified by the present use case. Although BadgeApp responses are public data, and are therefore open to being permanently archived, since historical response data is not directly offered by the BadgeApp API, users have a reasonable expectation that if they revise or delete their assessment responses, the previous entries will not be permanantly available through any comparable service. As a result, if we retained a public record of the downloaded datasets, that might increase confidence in the veracity of the application's public reports, but it would compromise the user's normal expectations regarding the availability of historical BadgeApp assessments.

## Scope Limitations

For the reasons discussed above, this application should _not_ be used as a way to form judgments about the quality or security practices of any project whose assessments are made available via the API. There is no guarantee (a) that the data we have captured accurately reflects the data as it was stored on the BadgeApp website at the time of capture; or, (b) that the data accurately represents the current assessments on bestpractices.dev. The application is intended to be used to study demographic patterns and trends that exist in aggregate, and which provide insight into the badge population or the criteria themselves.

Besides providing access to response data via a search UI, the website also publishes certain "findings": interesting data points or observations that we have made using general statistical analysis. Findings are recalculated daily by default from that day’s capture; the search database can also be refreshed without recalculating Findings. Each finding retains the retrieval dates of the data it analyzed. The methodology for each of the findings is published in this repository's [`findings/`](../findings/) directory, and due to the modest rate of change relative to the size of the population, comparable results to those that have recently been published can be obtained by any inquisitive user with the same scripts, using a fresh copy of the upstream data.

For the same reasons as cited above, the Findings UI displays aggregate results, and project-level data is shown only for those data points that do not invite any positive or negative judgment about the projects in question (for instance, which projects use which implementation language). Although publication of item-level data on the website would improve the credibility of the claims made in such findings, we do not think that this justifies any potential reputational damage or undue attention that the publication of such detailed facts might incur.

## Good Enough Practices

The upstream project's documentation [recommends](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/docs/api.md) following "[Good Enough Practices in Scientific Computing](https://arxiv.org/pdf/1609.00037v2.pdf)," as well as to "Do what you can to ensure that your research can be replicated." We believe that the methodology that is documented here and elsewhere in the repository satisfies the aforementioned paper to a large extent. And to the extent that we fail to provide means to replicate our research findings in any strict manner, we hope that the reasons given here suffice to justify such a methodological gap.
