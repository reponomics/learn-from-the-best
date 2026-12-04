# Generated criterion catalog

The catalog describes Metal and OSPS Baseline criteria used for reference wording and search filters. This directory contains three generated files, ignored by Git and included in the application image:

| File | Contents |
| --- | --- |
| `criteria.json` | Criterion identifiers, aliases, categories, and per-level definitions, including wording, guidance, requirements, answer-field names, flags, and display order. |
| `source.json` | Upstream revision, input and generated-file hashes, generator hash, and check time. |
| `LICENSE.txt` | The upstream MIT license notice. |

The source files are `criteria/criteria.yml`, `criteria/baseline_criteria.yml`, `config/locales/en.yml`, and `LICENSE` from one commit of `ossf/best-practices-badge`. By default, generation uses the upstream `production` branch. It preserves level ordering, inherited guidance, aliases, and lifecycle exclusions; category labels use a local mapping.

Index builds import the catalog into SQLite tables for filtering. Display wording and source information are read from the generated files.

Generation was adapted from Best Practices MCP; its [MIT notice](../third_party/BEST-PRACTICES-MCP-LICENSE.txt) is retained separately. See [licensing and attribution](../docs/LICENSING.md) for how the application credits and serves upstream material.
