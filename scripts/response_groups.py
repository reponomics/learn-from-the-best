"""Resolve a published finding's project group without copying its response text."""

from urllib.parse import parse_qs

from findings import LEVELS, Findings, FindingsUnavailable
from findings_store import validate_generation

GROUP_FIELDS = frozenset({"response_group", "group_level", "group_remaining", "group_criterion", "group_generation"})


def parse_response_group(query_string: str) -> dict[str, str] | None:
    """Validate the complete published-group selection, or return None when absent."""
    params = parse_qs(query_string, keep_blank_values=True)
    group_fields = {key for key in params if key == "response_group" or key.startswith("group_")}
    if not group_fields:
        return None
    if group_fields != GROUP_FIELDS or any(len(params[key]) != 1 for key in GROUP_FIELDS):
        raise ValueError("Use each response-group field once, including its published generation.")
    values = {key: params[key][0] for key in GROUP_FIELDS}
    level, remaining = values["group_level"], values["group_remaining"]
    if values["response_group"] != "requirements" or level not in LEVELS or remaining not in {"1", "3", "5"}:
        raise ValueError("Choose a supported finding, badge level, and remaining-requirement group.")
    values["group_generation"] = validate_generation(values["group_generation"])
    return values


def resolve_response_group(query_string: str, findings: Findings, dataset_sha256: object) -> tuple[int, ...] | None:
    """Return None for no restriction, or exact member IDs (including an empty tuple)."""
    values = parse_response_group(query_string)
    if values is None:
        return None
    selection = {"level": values["group_level"], "mode": "remaining", "value": int(values["group_remaining"])}
    data, cohort = findings.selected(selection, values["group_generation"])
    if not isinstance(dataset_sha256, str) or data["snapshot"]["sha256"] != dataset_sha256:
        raise FindingsUnavailable("These findings and the response archive use different data snapshots. This group is unavailable.")
    criterion = values["group_criterion"]
    if criterion not in {row["criterion"] for row in cohort["ranking"]}:
        raise ValueError("Choose a criterion from the selected badge level.")
    return tuple(member["id"] for member in cohort["members"] if criterion in member["failures"])
