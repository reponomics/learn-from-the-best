<!--
note: Agents should notify a maintainer before editing this document. Report factual inaccuracies if they are encountered.
-->
# Methodology

## Transparency and accuracy

Our main methodological aim is to accurately report the same exact data that one finds on the Open Source Security Foundation (OpenSSF) Best Practices badge website, [bestpractices.dev](https://www.bestpractices.dev), which serves the assessment web application (a.k.a. BadgeApp), and to do so with transparency, and in accordance with the guidelines issued by the "upstream" (OpenSSF Best Practices badge project). The data is downloaded from the BadgeApp API using a script that the upstream project maintainers approve for this purpose.

The web application is served from a hosted Docker container service that is deployed from this repository. It serves a simple Vue.js web application and the data is retrieved from an API that is also served by the same container. The container is provisioned with a SQLite database that is populated with data downloaded from the BadgeApp website, and which is updated on a daily cadence, according to our best efforts. The API uses its own schema for exposing this data in order to facilitate complex queries.

Although some deployments are performed locally by a maintainer, these processes are typically performed as part of this repository's automated CI/CD workflows. The website contains a notice that states when the data was last retrieved, and when the analysis for the brief research findings was performed.

## Provenance and Verification

The Best Practices badge project documentation [recommends](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/docs/api.md) following "[Good Enough Practices in Scientific Computing](https://arxiv.org/pdf/1609.00037v2.pdf)," as well as to "Do what you can to ensure that your research can be replicated." The current application provides access to a snapshot of the upstream public dataset, and we report some high-level research findings over that dataset. This research is conducted with transparency, but it is not fully replicable. Wherever possible, we attempt to link the results obtained in the findings to specific queries over the stored snapshot.

The data is fetched from the BadgeApp API and is kept up to date according to our best efforts. We publish the date and time that the data was fetched (the time that retrieval started and ended), but because this involves querying a database that is in flux, any repeat execution of the retrieval script will likely obtain slightly different results.

In addition, we have found no suitable way to prove that the data that we are serving was correct at the time of capture, or that the data that we retrieved is the same as the data that our API serves. The most straightforward way to partially close this gap would be to publish the captured dataset, for example as a release artifact. However, we do not think this sort of procedure is appropriate. Although the badge assessments are public, users of the BadgeApp website have a reasonable expectation that if they revise or delete a response, it will not be permanently available for download by another service. Therefore, although publication of this project's snapshots would increase confidence in the hosted service, it would modify the privacy expectations of BadgeApp users in a way that is not warranted by the purposes at hand.

For these reasons, this application should _not_ be used as a way to form judgments about the quality or security practices of any project whose assessments are made available via the API, and assessments should always be checked against the upstream sources. We try to make sure that the responses that we share are accompanied by direct links to the bestpractices.dev website, and if any discrepancies are encountered, one should always defer to the live data which that website provides. 
