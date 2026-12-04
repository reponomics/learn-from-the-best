"""Frozen language distributions and original assessment metadata."""

from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qs

from findings import integer, require_counts, require_mapping
from findings_store import FindingsStore
from project_languages import parse_languages

LANGUAGE_FINDINGS_PATH = Path(__file__).resolve().parents[1] / "analysis/published/languages.json"
LEVELS = {"passing": 100, "silver": 200, "gold": 300}
GROUPINGS = {"highest", "cumulative"}
UNAVAILABLE = "The language findings snapshot is unavailable. Please retry shortly."


def in_cohort(project, level, grouping):
    threshold = LEVELS[level]
    score = project["tiered_percentage"]
    return score >= threshold if grouping == "cumulative" else threshold <= score < threshold + 100


def language_labels(projects):
    spellings: dict[str, Counter[str]] = defaultdict(Counter)
    for project in projects:
        for language in project["languages"]:
            spellings[language["id"]][language["label"]] += 1
    return {key: sorted(values, key=lambda label: (-values[label], label))[0]
            for key, values in sorted(spellings.items())}


def rank_counts(counts):
    ordered = sorted(counts, key=lambda key: (-counts[key], key))
    ranks, previous, rank = {}, None, 0
    for index, key in enumerate(ordered, 1):
        if counts[key] != previous:
            rank = index
        ranks[key], previous = rank, counts[key]
    return ranks


def cohort_distribution(projects):
    counts = Counter(language["id"] for project in projects for language in project["languages"])
    states = Counter(project["state"] for project in projects)
    metadata = {"projects": len(projects), "reported": states["reported"], "unknown": states["unknown"],
                "none": states["none"], "labels": len(counts)}
    return metadata, counts, rank_counts(counts)


def build_summary(projects, grouping):
    labels = language_labels(projects)
    cohorts, values = {}, {}
    for level in LEVELS:
        members = [project for project in projects if in_cohort(project, level, grouping)]
        cohorts[level], counts, ranks = cohort_distribution(members)
        values[level] = {key: {"projects": counts[key],
                               "percent": round(100 * counts[key] / len(members), 4) if members else None,
                               "rank": ranks.get(key)} for key in labels}
    languages = [{"id": key, "label": label, "levels": {level: values[level][key] for level in LEVELS}}
                 for key, label in labels.items()]
    return {"grouping": grouping, "cohorts": cohorts, "languages": languages}


def parse_parameters(query_string, evidence=False):
    params = parse_qs(query_string, keep_blank_values=True)
    allowed = {"grouping", "level", "language", "after", "generation"} if evidence else {"grouping", "generation"}
    if set(params) - allowed or any(len(values) != 1 for values in params.values()):
        raise ValueError("Use each supported language findings parameter once.")
    values = {key: items[0] for key, items in params.items()}
    grouping = values.get("grouping", "highest")
    if grouping not in GROUPINGS:
        raise ValueError("Choose highest or cumulative badge grouping.")
    return grouping, values


def evidence_selection(values):
    level, language = values.get("level", "gold"), values.get("language", "")
    if level not in LEVELS:
        raise ValueError("Choose Passing, Silver or Gold.")
    if not language or len(language) > 200 or "\x00" in language:
        raise ValueError("Choose a language from the findings table.")
    return level, language, integer(values.get("after", "0"), "Page cursor")


def language_matches(project, language):
    if language in {"@unknown", "@none"}:
        return project["state"] == language[1:]
    return any(item["id"] == language for item in project["languages"])


def validate_project(project):
    require_mapping(project, ("id", "name", "repo_url", "source_url", "tiered_percentage", "raw", "state",
                              "languages", "annotations", "project_entry_license", "project_entry_attribution"))
    require_counts(project, ("id", "tiered_percentage"))
    if project["id"] == 0 or not 100 <= project["tiered_percentage"] <= 300:
        raise ValueError("Invalid badge holder")
    for field in ("name", "repo_url", "project_entry_license", "project_entry_attribution"):
        if project[field] is not None and not isinstance(project[field], str):
            raise ValueError("Invalid project metadata")
    expected_source = f"https://www.bestpractices.dev/en/projects/{project['id']}"
    if project["source_url"] != expected_source:
        raise ValueError("Invalid assessment link")
    state, languages, annotations = parse_languages(project["raw"])
    if (project["state"], project["languages"], project["annotations"]) != (state, languages, annotations):
        raise ValueError("Language normalization does not match original evidence")


def validate_artifact(data):
    require_mapping(data, ("format_version", "snapshot", "projects", "analyses"))
    require_mapping(data["snapshot"], ("sha256", "acquired_at", "projects", "badge_holders", "in_progress"))
    require_counts(data["snapshot"], ("projects", "badge_holders", "in_progress"))
    if data["format_version"] != 1 or not isinstance(data["projects"], list):
        raise ValueError("Unsupported language findings artifact")
    for project in data["projects"]:
        validate_project(project)
    ids = [project["id"] for project in data["projects"]]
    if ids != sorted(set(ids)) or len(ids) != data["snapshot"]["badge_holders"]:
        raise ValueError("Language project population does not reconcile")
    if len(ids) + data["snapshot"]["in_progress"] != data["snapshot"]["projects"]:
        raise ValueError("Snapshot population does not reconcile")
    require_mapping(data["analyses"], GROUPINGS)
    for grouping in GROUPINGS:
        if data["analyses"][grouping] != build_summary(data["projects"], grouping):
            raise ValueError("Language counts and ranks do not reconcile with evidence")


class LanguageFindings:
    """Read published language counts; evidence may pin the summary generation."""

    def __init__(self, path=LANGUAGE_FINDINGS_PATH):
        self.path = Path(path)
        self.store = FindingsStore(self.path, validate_artifact, UNAVAILABLE)

    def load(self, generation=None):
        return self.store.load(generation)

    def summary(self, query_string):
        grouping, values = parse_parameters(query_string)
        data = self.load(values.get("generation"))
        return {"snapshot": data["snapshot"], **data["analyses"][grouping]}

    def projects(self, query_string):
        grouping, values = parse_parameters(query_string, evidence=True)
        level, language, after = evidence_selection(values)
        data = self.load(values.get("generation"))
        labels = {row["id"] for row in data["analyses"][grouping]["languages"]}
        if language not in labels | {"@unknown", "@none"}:
            raise ValueError("Choose a language from the findings table.")
        matches = [project for project in data["projects"]
                   if in_cohort(project, level, grouping) and language_matches(project, language)]
        page = [project for project in matches if project["id"] > after][:31]
        return {"projects": page[:30], "total": len(matches), "has_more": len(page) > 30,
                "next_after": page[29]["id"] if len(page) >= 30 else page[-1]["id"] if page else after,
                "snapshot": data["snapshot"]}
