"""Validate and serve aggregate counts of Met answers missing required URLs."""

import re
from pathlib import Path
from urllib.parse import parse_qs

from findings import require_counts
from findings_store import FindingsStore, snapshot_identity
from provenance import acquisition_fields, parse_timestamp

MISSING_URL_FINDINGS_PATH = Path(__file__).resolve().parents[1] / "analysis/published/missing-urls.json"
LEVELS = ("passing", "silver", "gold")
UNAVAILABLE = "The missing-URL findings are unavailable. Please retry shortly."
COUNT_FIELDS = (
    "eligible_assessments", "score_mismatch_excluded", "verified_assessments", "matching_assessments",
    "matching_responses", "justification_qualified_responses", "justification_qualified_assessments",
    "assessments_with_only_qualified_url_conditions", "only_url_responses")
RANK_FIELDS = ("assessments", "justification_qualified", "only_url_assessments")


def exact_fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= set(value) or set(value) - set(required) - set(optional):
        raise ValueError("Unexpected fields in aggregate missing-URL findings")


def validate_distribution(level, criterion_count):
    distribution = level["only_url_condition_count_distribution"]
    if not isinstance(distribution, dict):
        raise ValueError("Invalid remaining-condition distribution")
    for key, count in distribution.items():
        if not isinstance(key, str) or not re.fullmatch(r"[1-9][0-9]*", key):
            raise ValueError("Invalid remaining-condition count")
        if int(key) > criterion_count or type(count) is not int or count < 1:
            raise ValueError("Invalid remaining-condition frequency")
    if sum(distribution.values()) != level["assessments_with_only_qualified_url_conditions"]:
        raise ValueError("Remaining-condition assessment totals do not reconcile")
    if sum(int(key) * value for key, value in distribution.items()) != level["only_url_responses"]:
        raise ValueError("Remaining-condition response totals do not reconcile")


def validate_level(level, source_count):
    exact_fields(level, ("level", *COUNT_FIELDS, "only_url_condition_count_distribution"))
    require_counts(level, COUNT_FIELDS)
    if level["level"] not in LEVELS:
        raise ValueError("Unknown badge level")
    if level["eligible_assessments"] != level["verified_assessments"] + level["score_mismatch_excluded"]:
        raise ValueError("Eligible assessment counts do not reconcile")
    ordered = [source_count, level["eligible_assessments"], level["verified_assessments"],
               level["matching_assessments"], level["justification_qualified_assessments"],
               level["assessments_with_only_qualified_url_conditions"]]
    if ordered != sorted(ordered, reverse=True):
        raise ValueError("Assessment subsets do not reconcile")
    responses = [level["matching_responses"], level["justification_qualified_responses"], level["only_url_responses"]]
    if responses != sorted(responses, reverse=True) or any(a > r for a, r in zip(ordered[3:], responses, strict=True)):
        raise ValueError("Response subsets do not reconcile")


def validate_ranking(row, levels):
    exact_fields(row, ("level", "criterion", *RANK_FIELDS))
    require_counts(row, RANK_FIELDS)
    if row["level"] not in levels or not isinstance(row["criterion"], str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,99}", row["criterion"]):
        raise ValueError("Invalid ranking criterion")
    counts = [row[key] for key in RANK_FIELDS]
    if counts[0] == 0 or counts != sorted(counts, reverse=True):
        raise ValueError("Ranking counts do not reconcile")
    population = levels[row["level"]]
    limits = [population["matching_assessments"], population["justification_qualified_assessments"],
              population["assessments_with_only_qualified_url_conditions"]]
    if any(count > limit for count, limit in zip(counts, limits, strict=True)):
        raise ValueError("Ranking counts exceed assessment populations")


def validate_rankings(rows, levels):
    if not isinstance(rows, list):
        raise ValueError("Expected aggregate ranking rows")
    for row in rows:
        validate_ranking(row, levels)
    keys = [(row["level"], row["criterion"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate aggregate ranking row")
    for level, population in levels.items():
        selected = [row for row in rows if row["level"] == level]
        totals = [sum(row[key] for row in selected) for key in RANK_FIELDS]
        expected = [population[key] for key in ("matching_responses", "justification_qualified_responses", "only_url_responses")]
        if totals != expected:
            raise ValueError("Ranking totals do not reconcile")
        validate_distribution(population, len(selected))


def validate_missing_link_rankings(rows, source_count):
    if not isinstance(rows, list):
        raise ValueError("Expected aggregate missing-link rankings")
    seen = set()
    for row in rows:
        exact_fields(row, ("level", "criterion", "assessments"))
        if (row["level"] not in LEVELS or not isinstance(row["criterion"], str)
                or not re.fullmatch(r"[a-z][a-z0-9_]{0,99}", row["criterion"])):
            raise ValueError("Invalid missing-link ranking criterion")
        if type(row["assessments"]) is not int or not 1 <= row["assessments"] <= source_count:
            raise ValueError("Invalid missing-link assessment count")
        key = (row["level"], row["criterion"])
        if key in seen:
            raise ValueError("Duplicate missing-link ranking row")
        seen.add(key)


def validate_snapshot(snapshot):
    exact_fields(snapshot, ("sha256", "acquired_at", "acquisition_started_at", "acquisition_completed_at",
                            "projects", "catalog_revision"), ("analysis_completed_at",))
    snapshot_identity(snapshot)
    if not isinstance(snapshot["catalog_revision"], str) or not re.fullmatch(r"[0-9a-f]{40}", snapshot["catalog_revision"]):
        raise ValueError("Invalid catalog revision")
    if "analysis_completed_at" in snapshot:
        analyzed = parse_timestamp(snapshot["analysis_completed_at"], "Analysis completion")
        if analyzed < parse_timestamp(snapshot["acquired_at"], "Acquisition completion"):
            raise ValueError("Analysis precedes acquisition")


def validate_artifact(data):
    exact_fields(data, ("format_version", "snapshot", "levels", "rankings"), ("missing_link_rankings",))
    if type(data["format_version"]) is not int or data["format_version"] not in (1, 2):
        raise ValueError("Unsupported missing-URL findings artifact")
    if (data["format_version"] == 2) != ("missing_link_rankings" in data):
        raise ValueError("Missing-link rankings require artifact version 2")
    validate_snapshot(data["snapshot"])
    if data["format_version"] == 2:
        validate_missing_link_rankings(data["missing_link_rankings"], data["snapshot"]["projects"])
    if not isinstance(data["levels"], list) or len(data["levels"]) != len(LEVELS):
        raise ValueError("Expected all three badge levels")
    for level in data["levels"]:
        validate_level(level, data["snapshot"]["projects"])
    if [level["level"] for level in data["levels"]] != list(LEVELS):
        raise ValueError("Badge levels must be distinct and ordered")
    if sum(level["eligible_assessments"] for level in data["levels"]) > data["snapshot"]["projects"]:
        raise ValueError("Exclusive badge populations exceed the source population")
    validate_rankings(data["rankings"], {level["level"]: level for level in data["levels"]})


def build_artifact(summary, rankings, provenance):
    snapshot = {"sha256": provenance["snapshot_sha256"], **acquisition_fields(provenance["acquisition"]),
                "projects": summary["source_assessments"], "catalog_revision": provenance["catalog_revision"],
                "analysis_completed_at": provenance["analyzed_at"]}
    # JSON object keys are strings in published artifacts, including histogram bins.
    levels = [{**level, "only_url_condition_count_distribution": {
        str(key): value for key, value in level["only_url_condition_count_distribution"].items()}}
              for level in summary["levels"]]
    artifact = {"format_version": 2, "snapshot": snapshot, "levels": levels, "rankings": rankings,
                "missing_link_rankings": summary["missing_link_rankings"]}
    validate_artifact(artifact)
    return artifact


class MissingUrlFindings:
    def __init__(self, path=MISSING_URL_FINDINGS_PATH):
        self.store = FindingsStore(path, validate_artifact, UNAVAILABLE)

    def summary(self, query_string):
        params = parse_qs(query_string, keep_blank_values=True)
        if set(params) - {"generation"} or any(len(values) != 1 for values in params.values()):
            raise ValueError("Use only one optional generation parameter.")
        data = self.store.load(params.get("generation", [None])[0])
        result = {key: data[key] for key in ("snapshot", "levels", "rankings")}
        if "missing_link_rankings" in data:
            result["missing_link_rankings"] = data["missing_link_rankings"]
        return result
