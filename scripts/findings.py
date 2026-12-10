"""Read a frozen analysis and its original evidence, independently of search data."""

from pathlib import Path
from urllib.parse import parse_qs

from criterion_text import criterion_rules, load_criteria
from findings_store import FindingsStore
from findings_store import FindingsUnavailable as FindingsUnavailable

FINDINGS_PATH = Path(__file__).resolve().parents[1] / "analysis/published/hurdles.json"
LEVELS = {"passing", "silver", "gold"}
MODES = {"remaining": {1, 3, 5}, "percentage": {90, 95, 98}}
REASONS = {"unanswered", "unmet_required", "unmet_missing_justification", "met_missing_url",
           "met_missing_justification", "na_missing_justification"}
UNAVAILABLE = "The findings snapshot is unavailable. Please retry shortly."


def integer(value, label):
    if not value.isascii() or not value.isdecimal() or not 0 <= int(value) < 2**63:
        raise ValueError(f"{label} must be a nonnegative integer.")
    return int(value)


def parse_selection(query_string, evidence=False, levels=LEVELS, default_level="silver"):
    params = parse_qs(query_string, keep_blank_values=True)
    allowed = {"level", "mode", "value", "generation"}
    if evidence:
        allowed |= {"criterion", "reason", "sole", "after"}
    if set(params) - allowed or any(len(values) != 1 for values in params.values()):
        raise ValueError("Use each supported findings parameter once.")
    values = {key: items[0] for key, items in params.items()}
    level, mode = values.get("level", default_level), values.get("mode", "remaining")
    value = integer(values.get("value", "1" if mode == "remaining" else "95"), "Cohort value")
    if level not in levels or mode not in MODES or value not in MODES[mode]:
        raise ValueError("Choose a supported badge level and findings cohort.")
    return {"level": level, "mode": mode, "value": value}, values


def evidence_filters(values):
    criterion = values.get("criterion", "")
    if not criterion or len(criterion) > 100 or "\x00" in criterion:
        raise ValueError("Choose a criterion from the findings table.")
    reason, sole = values.get("reason"), values.get("sole", "0")
    if reason is not None and reason not in REASONS:
        raise ValueError("Choose a supported remaining-condition reason.")
    if sole not in {"0", "1"}:
        raise ValueError("Use sole=0 or sole=1.")
    return criterion, reason, sole == "1", integer(values.get("after", "0"), "Page cursor")


def cohort_key(selection):
    return f"{selection['level']}:{selection['mode']}:{selection['value']}"


def matches_member(member, criterion, reason, sole):
    failures = member["failures"]
    return (criterion in failures and (reason is None or failures[criterion] == reason)
            and (not sole or len(failures) == 1))


def evidence_row(member, project, criterion):
    answer = project["answers"][criterion]
    return {key: project[key] for key in ("id", "name", "repo_url", "created_at", "source_url",
                                         "project_entry_license", "project_entry_attribution")} | {
        "percentage": member["percentage"], "remaining": len(member["failures"]),
        "reason": member["failures"][criterion], "status": answer["status"], "text": answer["text"],
    }


def require_mapping(value, fields):
    if not isinstance(value, dict) or not set(fields) <= value.keys():
        raise ValueError("Incomplete findings artifact")


def require_counts(value, fields):
    if any(type(value[field]) is not int or value[field] < 0 for field in fields):
        raise ValueError("Invalid findings count")


def validate_project(project):
    require_mapping(project, ("id", "name", "repo_url", "created_at", "source_url", "project_entry_license",
                              "project_entry_attribution", "answers"))
    if type(project["id"]) is not int or not isinstance(project["answers"], dict):
        raise ValueError("Invalid findings project")
    text_fields = ("name", "repo_url", "created_at", "project_entry_license", "project_entry_attribution")
    if any(project[key] is not None and not isinstance(project[key], str) for key in text_fields):
        raise ValueError("Invalid findings project metadata")
    if not isinstance(project["source_url"], str):
        raise ValueError("Invalid findings source URL")
    for answer in project["answers"].values():
        require_mapping(answer, ("status", "text"))
        if not isinstance(answer["text"], str):
            raise ValueError("Invalid findings explanation")


def validate_member(member, projects):
    require_mapping(member, ("id", "percentage", "failures"))
    failures = member["failures"]
    if type(member["id"]) is not int or not isinstance(failures, dict) or not failures:
        raise ValueError("Invalid findings member")
    if type(member["percentage"]) is not int or not 0 <= member["percentage"] <= 100:
        raise ValueError("Invalid findings score")
    project = projects[str(member["id"])]
    if project["id"] != member["id"] or not set(failures) <= project["answers"].keys():
        raise ValueError("Missing findings evidence")
    if not set(failures.values()) <= REASONS:
        raise ValueError("Invalid findings failure reason")


def validate_ranking(row):
    require_mapping(row, ("criterion", "description", "projects", "percent_of_cohort", "sole_remaining", "reasons"))
    require_counts(row, ("projects", "sole_remaining"))
    if not isinstance(row["criterion"], str) or not isinstance(row["description"], str):
        raise ValueError("Invalid findings criterion")
    if not isinstance(row["reasons"], dict) or not row["reasons"].keys() <= REASONS:
        raise ValueError("Invalid findings reasons")
    require_counts(row["reasons"], row["reasons"].keys())
    percent = row["percent_of_cohort"]
    if percent is not None and (type(percent) not in (int, float) or not 0 <= percent <= 100):
        raise ValueError("Invalid findings percentage")


def validate_cohort_metadata(metadata, levels=LEVELS):
    require_mapping(metadata, ("level", "mode", "value", "denominator", "candidates", "prerequisite_excluded",
                               "score_mismatch_excluded", "criteria_count"))
    require_counts(metadata, ("value", "denominator", "candidates", "prerequisite_excluded", "score_mismatch_excluded", "criteria_count"))
    if metadata["level"] not in levels or metadata["mode"] not in MODES:
        raise ValueError("Invalid findings selection")
    if metadata["value"] not in MODES[metadata["mode"]]:
        raise ValueError("Invalid findings cohort value")


def validate_cohort(cohort, projects, levels=LEVELS):
    require_mapping(cohort, ("cohort", "ranking", "members"))
    metadata = cohort["cohort"]
    validate_cohort_metadata(metadata, levels)
    if not isinstance(cohort["ranking"], list) or not isinstance(cohort["members"], list):
        raise ValueError("Invalid findings cohort")
    for row in cohort["ranking"]:
        validate_ranking(row)
    for member in cohort["members"]:
        validate_member(member, projects)
    ids = [member["id"] for member in cohort["members"]]
    if ids != sorted(set(ids)) or len(ids) != metadata["denominator"]:
        raise ValueError("Invalid findings cohort membership")


def validate_artifact(data, levels=LEVELS):
    require_mapping(data, ("format_version", "cohorts", "projects", "snapshot"))
    expected = {f"{level}:{mode}:{value}" for level in levels for mode, values in MODES.items() for value in values}
    require_mapping(data["cohorts"], expected)
    require_mapping(data["snapshot"], ("sha256", "acquired_at", "projects", "catalog_revision"))
    if data["format_version"] != 1 or not isinstance(data["projects"], dict):
        raise ValueError("Unsupported findings artifact")
    for project in data["projects"].values():
        validate_project(project)
    for key, cohort in data["cohorts"].items():
        validate_cohort(cohort, data["projects"], levels)
        if cohort_key(cohort["cohort"]) != key:
            raise ValueError("Findings cohort key mismatch")


class Findings:
    """Read published requirements; evidence may pin its summary's generation."""

    levels = LEVELS
    default_level = "silver"

    def __init__(self, path=FINDINGS_PATH):
        self.path = Path(path)
        self.store = FindingsStore(self.path, lambda data: validate_artifact(data, self.levels), UNAVAILABLE)
        criteria, source = load_criteria()
        self.catalog_revision = source.get("revision")
        self.rules = {(key, variant["level"]): criterion_rules(variant)
                      for key, variants in criteria.items() for variant in variants}

    def load(self, generation=None):
        return self.store.load(generation)

    def selected(self, selection, generation=None):
        data = self.load(generation)
        return data, data["cohorts"][cohort_key(selection)]

    def summary(self, query_string):
        selection, values = parse_selection(query_string, levels=self.levels, default_level=self.default_level)
        data, cohort = self.selected(selection, values.get("generation"))
        ranking = self.summary_ranking(cohort, data["snapshot"])
        return {"snapshot": data["snapshot"], "cohort": cohort["cohort"], "ranking": ranking}

    def summary_ranking(self, cohort, snapshot):
        """Annotate only from the publication's catalog revision and badge level."""
        if not self.catalog_revision or snapshot["catalog_revision"] != self.catalog_revision:
            return cohort["ranking"]
        ranking = []
        for row in cohort["ranking"]:
            rules = self.rules.get((row["criterion"], cohort["cohort"]["level"]))
            ranking.append({**row, "rules": dict(rules)} if rules else row)
        return ranking

    def projects(self, query_string):
        selection, values = parse_selection(query_string, evidence=True, levels=self.levels, default_level=self.default_level)
        criterion, reason, sole, after = evidence_filters(values)
        data, cohort = self.selected(selection, values.get("generation"))
        if criterion not in {row["criterion"] for row in cohort["ranking"]}:
            raise ValueError("Choose a criterion from the selected badge level.")
        members = [member for member in cohort["members"] if matches_member(member, criterion, reason, sole)]
        page = [member for member in members if member["id"] > after][:31]
        rows = [evidence_row(member, data["projects"][str(member["id"])], criterion) for member in page[:30]]
        return {"projects": rows, "total": len(members), "has_more": len(page) > 30,
                "next_after": rows[-1]["id"] if rows else after, "snapshot": data["snapshot"]}
