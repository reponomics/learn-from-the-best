"""Fixed documented retired criteria excluded from the searchable index."""

from criterion_text import criterion_search_key

# BadgeApp criteria/baseline_criteria_retired.yml at
# ab0c62d810b4fd45d70aae718c221a6b1bfc67f5. Keep unrelated uncatalogued fields.
RETIRED_CRITERIA = frozenset({"osps_br_01_02"})


def is_retired_criterion(criterion):
    return criterion_search_key(criterion) in RETIRED_CRITERIA
