# Reviewed criterion catalog

This catalog was generated from OpenSSF Best Practices badge repository revision `32447ea1c63d44c6b8bb749779979d5781d5a773`, retained independently of the application's current search catalog. `source.json` records the source-file hashes and `criteria.json` checksum; `LICENSE.txt` preserves its MIT notice.

The remaining-requirements analysis applies scoring behavior reviewed at this revision. The mapped-criteria study uses the corresponding directional mapping. Keeping these inputs fixed allows new assessment exports to be compared without silently changing the interpretation. Updating these files requires reviewing the analysis rules and their tests, then regenerating the complete Findings publication. A routine `make catalog-refresh` updates search metadata only.

## Reproduce the catalog

After `make setup-catalog`, run from the repository root:

```sh
venv/bin/python scripts/refresh_catalog.py \
  --revision 32447ea1c63d44c6b8bb749779979d5781d5a773 \
  --output-dir output/catalog-check
cmp findings/catalog/criteria.json output/catalog-check/criteria.json
cmp findings/catalog/LICENSE.txt output/catalog-check/LICENSE.txt
```

The command downloads `criteria/criteria.yml`, `criteria/baseline_criteria.yml`, `config/locales/en.yml`, and `LICENSE` from the pinned revision and generates the three catalog files in a separate directory. Successful comparisons produce no output. `source.json` records a new `checked_at` timestamp and the current generator hash, so it can differ even when the catalog and license are identical.
