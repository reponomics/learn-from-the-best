# Licensing and attribution

This project's source code, including the scripts used to generate Findings, is licensed under [MIT](../LICENSE). Original research prose and figures published in Findings are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Reproduced material from the Open Source Security Foundation's (OpenSSF) Best Practices badge project retains its applicable license and attribution.

## Best Practices badge materials

The OpenSSF Best Practices badge project [README](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/README.md#license) licenses repository material under MIT. Non-executable material, including text extracted from code, additionally offers `MIT OR CC-BY-3.0+`. Our copied criterion wording and mapping inputs retain the Best Practices badge project’s MIT notice. These repository terms differ from the terms for assessments published on bestpractices.dev:

| Assessment last updated | Documented license |
| --- | --- |
| On or after `2024-08-23T12:00:00Z` | `CDLA-Permissive-2.0` |
| From `2017-02-20T12:00:00Z` until that transition | `CC-BY-3.0+` |
| Before `2017-02-20T12:00:00Z` | `CC-BY-3.0` |

The Best Practices badge project describes its complete mixed collection as `CC-BY-3.0 AND CDLA-Permissive-2.0`. This is not a choice of any one license for the entire collection. Licenses of the assessed software projects are separate again. The [homepage](https://www.bestpractices.dev/en) requests collective credit to **OpenSSF Best Practices badge contributors**; individual assessment pages also request credit to their named entry owner.

[CDLA §2.1](https://cdla.dev/permissive-2-0/) conditions sharing data on making the agreement text available with it. Section 3.1 imposes no restrictions or obligations on computational results. [CC BY 3.0 §4](https://creativecommons.org/licenses/by/3.0/legalcode) provides for a license copy or URI and supplied author or designated-party credit appropriate to the medium. Source-data license metadata therefore describes inputs; it does not automatically assign that license to every aggregate statistic.

## Differences between API and website license statements

In the referenced Best Practices badge revision, the [API documentation](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/docs/api.md#legal-information) describes only CC licenses. Its [JSON renderer](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/app/views/projects/_project.json.jbuilder#L39) returns only `CC-BY-3.0` or `CC-BY-3.0+`, with attribution naming the entry owner and the former CII contributors. The [HTML license selection](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/app/models/project.rb#L617) includes CDLA, and [HTML wording](https://github.com/ossf/best-practices-badge/blob/ab0c62d810b4fd45d70aae718c221a6b1bfc67f5/config/locales/en.yml#L683) uses OpenSSF credit. That wording also links CC licenses to the US-ported URL, whereas the homepage and README link to the unported license.

## Response attribution

When displaying project-level justification responses, the application includes the attribution supplied in the Best Practices badge API’s `project_entry_attribution` field, including the named author.

## Maintaining attribution and license notices

When changing data handling, preserve `project_entry_license` and `project_entry_attribution` as received from the Best Practices badge API. Pass the supplied attribution through to response cards rather than constructing replacement credit. The display omits only the introductory “Please credit”; the stored string remains unchanged. These fields record the supplied metadata; they do not resolve the differences described above.

`catalog/LICENSE.txt`, `findings/catalog/LICENSE.txt`, and `findings/mappings/upstream/LICENSE.txt` preserve the Best Practices badge project’s MIT notice beside their respective inputs. Catalog generation verifies the copied notice against its recorded checksum.

A copy of the CDLA agreement is included at [third_party/CDLA-Permissive-2.0/LICENSE.txt](../third_party/CDLA-Permissive-2.0/LICENSE.txt).
