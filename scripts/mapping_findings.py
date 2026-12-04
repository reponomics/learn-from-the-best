"""Inspect frozen Baseline-to-Metal status mappings and their original evidence."""

from pathlib import Path
from urllib.parse import parse_qs

from findings import integer, require_counts, require_mapping
from findings_store import FindingsStore

MAPPING_FINDINGS_PATH = Path(__file__).resolve().parents[1] / "analysis/published/mappings.json.gz"
STATUSES = ("Met", "Unmet", "N/A", "?")
OUTCOMES = {"all", "agree", "disagree", "missing_target", "no_source", "skipped"}
UNAVAILABLE = "The mapping findings snapshot is unavailable. Please retry shortly."


def query_values(query_string, detail, evidence):
    params = parse_qs(query_string, keep_blank_values=True)
    allowed = {"population", "confidence", "reuse", "generation"}
    if detail or evidence:
        allowed.add("pair")
    if evidence:
        allowed |= {"outcome", "source_status", "target_status", "after"}
    if set(params) - allowed or any(len(values) != 1 for values in params.values()):
        raise ValueError("Use each supported mapping parameter once.")
    return {key: items[0] for key, items in params.items()}


def parse_selection(query_string, detail=False, evidence=False):
    values = query_values(query_string, detail, evidence)
    selection = {"population": values.get("population", "baseline"),
                 "confidence": integer(values.get("confidence", "1"), "Confidence"),
                 "reuse": values.get("reuse", "all")}
    if selection["population"] not in {"baseline", "all"} or selection["confidence"] not in {1, 2, 3}:
        raise ValueError("Choose a supported population and confidence threshold.")
    if selection["reuse"] not in {"all", "unmarked"}:
        raise ValueError("Choose all records or records without mapping markers.")
    return selection, values


def evidence_filters(values):
    outcome = values.get("outcome", "disagree")
    source, target = values.get("source_status"), values.get("target_status")
    if outcome not in OUTCOMES or any(value is not None and value not in STATUSES for value in (source, target)):
        raise ValueError("Choose a supported outcome and recorded status.")
    return outcome, source, target, integer(values.get("after", "0"), "Page cursor")


def answer(project, criterion_id):
    return project["answers"].get(criterion_id, ["?", ""])


def pair_markers(project, pair):
    source_id, target_id = pair["source"]["id"], pair["target"]["id"]
    source_text, target_text = answer(project, source_id)[1], answer(project, target_id)[1]
    source_names = [source_id, *pair["source"].get("aliases", [])]
    forward = any(f"[{name}]" in target_text for name in source_names)
    reverse = f"[{target_id}]" in source_text
    return forward or reverse


def rule_for(pair, status):
    return next((rule for rule in pair["rules"] if rule["source_status"] == status), None)


def outcome_for(pair, source, target, confidence):
    rule = rule_for(pair, source)
    if rule is None:
        return "no_source", None, 0
    expected = rule["target_status"] if rule["confidence"] else None
    if rule["confidence"] < confidence:
        return "skipped", expected, rule["confidence"]
    if target == "?":
        return "missing_target", expected, rule["confidence"]
    return "agree" if target == expected else "disagree", expected, rule["confidence"]


def empty_matrix():
    return [[0 for _ in STATUSES] for _ in STATUSES]


def pair_statistics(projects, pair):
    statistics = {population: {"cells": empty_matrix(), "marked": empty_matrix()} for population in ("all", "baseline")}
    for project in projects:
        source, target = answer(project, pair["source"]["id"])[0], answer(project, pair["target"]["id"])[0]
        row, column = STATUSES.index(source), STATUSES.index(target)
        marked = pair_markers(project, pair)
        for population in ("all", "baseline") if project["baseline"] else ("all",):
            statistics[population]["cells"][row][column] += 1
            statistics[population]["marked"][row][column] += marked
    return statistics


def selected_matrix(pair, selection):
    statistics = pair["statistics"][selection["population"]]
    marked = sum(map(sum, statistics["marked"]))
    matrix = [[count - (statistics["marked"][i][j] if selection["reuse"] == "unmarked" else 0)
               for j, count in enumerate(row)] for i, row in enumerate(statistics["cells"])]
    return matrix, marked


def summarize_pair(pair, selection, include_matrix=False):
    matrix, marked = selected_matrix(pair, selection)
    counts = dict.fromkeys(("no_source", "skipped", "missing_target", "agree", "disagree"), 0)
    for row, source in enumerate(STATUSES):
        for column, target in enumerate(STATUSES):
            outcome, _expected, _confidence = outcome_for(pair, source, target, selection["confidence"])
            counts[outcome] += matrix[row][column]
    comparable = counts["agree"] + counts["disagree"]
    counts.update(population=sum(map(sum, matrix)), comparable=comparable, marked=marked,
                  marked_excluded=marked if selection["reuse"] == "unmarked" else 0)
    result = {key: pair[key] for key in ("id", "source", "target", "rules")}
    result.update(counts=counts, agreement_percent=round(100 * counts["agree"] / comparable, 2) if comparable else None,
                  disagreement_percent=round(100 * counts["disagree"] / comparable, 2) if comparable else None)
    if include_matrix:
        result["matrix"] = {"statuses": list(STATUSES), "cells": matrix}
    return result


def population_summary(data, selection):
    return {"all": data["snapshot"]["projects"], "baseline": data["snapshot"]["baseline_projects"],
            "selected": data["snapshot"]["baseline_projects"] if selection["population"] == "baseline" else data["snapshot"]["projects"]}


def project_matches(project, pair, selection, filters):
    outcome_filter, source_filter, target_filter, _after = filters
    if selection["population"] == "baseline" and not project["baseline"]:
        return False
    if selection["reuse"] == "unmarked" and pair_markers(project, pair):
        return False
    source, target = answer(project, pair["source"]["id"])[0], answer(project, pair["target"]["id"])[0]
    outcome = outcome_for(pair, source, target, selection["confidence"])[0]
    return ((outcome_filter == "all" or outcome == outcome_filter)
            and (source_filter is None or source == source_filter) and (target_filter is None or target == target_filter))


def project_row(project, pair, selection):
    source, target = answer(project, pair["source"]["id"]), answer(project, pair["target"]["id"])
    outcome, expected, confidence = outcome_for(pair, source[0], target[0], selection["confidence"])
    return {key: project[key] for key in ("id", "name", "repo_url", "source_url", "project_entry_license",
                                         "project_entry_attribution")} | {
        "source": {"status": source[0], "text": source[1]}, "target": {"status": target[0], "text": target[1]},
        "expected": expected, "confidence": confidence, "outcome": outcome, "marked": pair_markers(project, pair)}


def validate_definition(definition):
    require_mapping(definition, ("id", "label", "description", "levels", "aliases"))
    if any(not isinstance(definition[field], str) or not definition[field] for field in ("id", "label", "description")):
        raise ValueError("Invalid mapped criterion")
    if not isinstance(definition["levels"], list) or not definition["levels"]:
        raise ValueError("Missing mapped criterion levels")
    if not isinstance(definition["aliases"], list) or any(not isinstance(value, str) for value in definition["aliases"]):
        raise ValueError("Invalid mapped criterion aliases")


def validate_pair(pair):
    require_mapping(pair, ("id", "source", "target", "rules", "statistics"))
    for side in ("source", "target"):
        validate_definition(pair[side])
    if pair["id"] != pair["source"]["id"] + ":" + pair["target"]["id"]:
        raise ValueError("Invalid mapping pair ID")
    if not isinstance(pair["rules"], list) or len(pair["rules"]) != 3:
        raise ValueError("Missing mapping status rules")
    if {rule["source_status"] for rule in pair["rules"]} != set(STATUSES[:3]):
        raise ValueError("Invalid source statuses")
    for rule in pair["rules"]:
        require_counts(rule, ("confidence",))
        if rule["confidence"] > 3 or rule["target_status"] not in STATUSES[:3]:
            raise ValueError("Invalid mapping rule")


def validate_answer(value):
    if not isinstance(value, list) or len(value) != 2 or value[0] not in STATUSES or not isinstance(value[1], str):
        raise ValueError("Invalid mapped answer")


def validate_project(project, criterion_ids):
    require_mapping(project, ("id", "name", "repo_url", "source_url", "baseline", "answers", "project_entry_license", "project_entry_attribution"))
    if type(project["id"]) is not int or project["id"] <= 0 or type(project["baseline"]) is not bool:
        raise ValueError("Invalid mapping project")
    if project["source_url"] != f"https://www.bestpractices.dev/en/projects/{project['id']}":
        raise ValueError("Invalid assessment link")
    if not isinstance(project["answers"], dict) or not project["answers"].keys() <= criterion_ids:
        raise ValueError("Invalid mapped answers")
    for value in project["answers"].values():
        validate_answer(value)


def validate_population(data):
    ids = [project["id"] for project in data["projects"]]
    if ids != sorted(set(ids)) or len(ids) != data["snapshot"]["projects"]:
        raise ValueError("Mapping project population does not reconcile")
    if sum(project["baseline"] for project in data["projects"]) != data["snapshot"]["baseline_projects"]:
        raise ValueError("Baseline participation does not reconcile")
    pair_ids = [pair["id"] for pair in data["pairs"]]
    if len(pair_ids) != len(set(pair_ids)):
        raise ValueError("Duplicate mapping pair IDs")


def validate_artifact(data):
    require_mapping(data, ("format_version", "snapshot", "pairs", "projects"))
    require_mapping(data["snapshot"], ("sha256", "acquired_at", "projects", "baseline_projects", "mapping_revision"))
    require_counts(data["snapshot"], ("projects", "baseline_projects"))
    if data["format_version"] != 1 or not isinstance(data["pairs"], list) or not isinstance(data["projects"], list):
        raise ValueError("Unsupported mapping findings artifact")
    criterion_ids: set[str] = set()
    for pair in data["pairs"]:
        validate_pair(pair)
        criterion_ids.update((pair["source"]["id"], pair["target"]["id"]))
    for project in data["projects"]:
        validate_project(project, criterion_ids)
    validate_population(data)
    for pair in data["pairs"]:
        if pair["statistics"] != pair_statistics(data["projects"], pair):
            raise ValueError("Mapping matrices do not reconcile with evidence")


class MappingFindings:
    """Serve validated observations; mapping confidence is not an empirical probability."""

    def __init__(self, path=MAPPING_FINDINGS_PATH):
        self.path = Path(path)
        self.store = FindingsStore(self.path, validate_artifact, UNAVAILABLE)

    def load(self, generation=None):
        return self.store.load(generation)

    def summary(self, query_string):
        selection, values = parse_selection(query_string)
        data = self.load(values.get("generation"))
        pairs = [summarize_pair(pair, selection) for pair in data["pairs"]]
        pairs.sort(key=lambda pair: (-pair["counts"]["disagree"], pair["id"]))
        return {"snapshot": data["snapshot"], "selection": selection, "population": population_summary(data, selection), "pairs": pairs}

    def selected_pair(self, query_string, evidence=False):
        selection, values = parse_selection(query_string, detail=True, evidence=evidence)
        data = self.load(values.get("generation"))
        pair = next((pair for pair in data["pairs"] if pair["id"] == values.get("pair")), None)
        if pair is None:
            raise ValueError("Choose a mapping pair from the findings table.")
        return data, pair, selection, values

    def detail(self, query_string):
        data, pair, selection, _values = self.selected_pair(query_string)
        return {"snapshot": data["snapshot"], "selection": selection, "population": population_summary(data, selection),
                "pair": summarize_pair(pair, selection, include_matrix=True)}

    def projects(self, query_string):
        data, pair, selection, values = self.selected_pair(query_string, evidence=True)
        filters = evidence_filters(values)
        matches = [project for project in data["projects"] if project_matches(project, pair, selection, filters)]
        page = [project for project in matches if project["id"] > filters[3]][:31]
        rows = [project_row(project, pair, selection) for project in page[:30]]
        return {"projects": rows, "total": len(matches), "has_more": len(page) > 30,
                "next_after": rows[-1]["id"] if rows else filters[3], "snapshot": data["snapshot"]}
