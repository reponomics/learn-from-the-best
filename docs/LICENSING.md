# Licensing and attribution

This document distinguishes upstream repository material, assessment content, and this application's own source.

## Upstream terms

The [upstream README](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/README.md#license) licenses repository material under MIT. Non-executable material, including text extracted from code, additionally offers `MIT OR CC-BY-3.0+`. Our copied criterion wording and mapping inputs retain the upstream MIT notice. These repository terms differ from the terms for assessments managed by the application:

| Assessment last updated | Upstream's documented license |
| --- | --- |
| On or after `2024-08-23T12:00:00Z` | `CDLA-Permissive-2.0` |
| From `2017-02-20T12:00:00Z` until that transition | `CC-BY-3.0+` |
| Before `2017-02-20T12:00:00Z` | `CC-BY-3.0` |

Upstream describes its complete mixed collection as `CC-BY-3.0 AND CDLA-Permissive-2.0`. This is not a choice of any one license for the entire collection. Licenses of the assessed software projects are separate again. The [homepage](https://www.bestpractices.dev/en) requests collective credit to **OpenSSF Best Practices badge contributors**; individual assessment pages also request credit to their named entry owner.

[CDLA §2.1](https://cdla.dev/permissive-2-0/) conditions sharing data on making the agreement text available with it. Section 3.1 imposes no restrictions or obligations on computational results. [CC BY 3.0 §4](https://creativecommons.org/licenses/by/3.0/legalcode) provides for a license copy or URI and supplied author or designated-party credit appropriate to the medium. Source-data license metadata therefore describes inputs; it does not automatically assign that license to every aggregate statistic.

## Upstream metadata discrepancy

The [API documentation](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/docs/api.md#legal-information) still describes only CC licenses. Its [JSON renderer](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/app/views/projects/_project.json.jbuilder#L39) returns only `CC-BY-3.0` or `CC-BY-3.0+`, with attribution naming the entry owner and the former CII contributors. The [HTML license selection](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/app/models/project.rb#L617) includes CDLA, and [HTML wording](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/config/locales/en.yml#L683) uses OpenSSF credit. That wording also links CC licenses to the US-ported URL, whereas the homepage and README link to the unported license.

Preserve `project_entry_license` and `project_entry_attribution` exactly as received. Do not silently relicense records or treat their reported license as a complete resolution of these discrepancies. The interface's general notice covers both license families and links the original assessments.

## License files and deployment

`catalog/LICENSE.txt`, `findings/catalog/LICENSE.txt`, and `findings/mappings/upstream/LICENSE.txt` preserve the upstream MIT license beside their respective inputs. Catalog generation retains byte and checksum verification so a refresh cannot silently substitute a notice.

The application serves the current catalog notice at `/licenses/best-practices/LICENSE.txt`. The complete CDLA agreement is stored at [third_party/CDLA-Permissive-2.0/LICENSE.txt](../third_party/CDLA-Permissive-2.0/LICENSE.txt), copied unchanged from upstream [LICENSES/CDLA-2.0](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/LICENSES/CDLA-2.0), and served at `/licenses/CDLA-Permissive-2.0/LICENSE.txt`. Both are linked from About the data; the footer also links CDLA and CC terms.
