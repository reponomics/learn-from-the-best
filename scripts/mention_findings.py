"""Project-reference rankings and streamed original response evidence."""

import gzip
import hashlib
import json
import threading
import zlib
from pathlib import Path
from urllib.parse import parse_qs

from criterion_text import LEVEL_LABELS, display_metadata
from findings import integer, require_counts, require_mapping
from findings_store import FindingsStore, FindingsUnavailable, source_location, validate_generation

MENTION_FINDINGS_PATH = Path(__file__).resolve().parents[1] / "analysis/published/mentions.json.gz"
MODES = ("url", "name", "combined")
SCOPES = ("all", "external", "self")
UNAVAILABLE = "The project mention findings snapshot is unavailable. Please retry shortly."
NOTES = [
    "A response is one nonblank assessment–criterion explanation. Repeated mentions in a response count once for response frequency.",
    "URL references use recorded project identities; shared URLs and hosting-account roots are not attributed to individual projects.",
    "Name and combined modes contain text candidates, not confirmed identities. Reviewed broad aliases such as Python and Linux can denote more than the named implementation.",
    "Name matching skips URL text. Unreviewed short, generic and duplicate names are excluded; aliases are documented and frozen with the study.",
    "External means a different assessment ID, not necessarily an independent organization. Repeated templates and related projects can dominate frequency.",
]


def selected_spans(spans, mode):
    return spans if mode == "combined" else [span for span in spans if span["kind"] == mode]


def in_scope(source, target, scope):
    return scope == "all" or (source == target) == (scope == "self")


def counts_for(citations, target, scope):
    rows = [row for row in citations if in_scope(row[0], target, scope)]
    return {"responses": sum(row[1] for row in rows), "occurrences": sum(row[2] for row in rows), "projects": len(rows),
            "self_responses": sum(row[1] for row in rows if row[0] == target),
            "external_responses": sum(row[1] for row in rows if row[0] != target)}


def target_row(target, mode, scope):
    return {key: value for key, value in target.items() if key not in {"statistics", "citations"}} | {
        "counts": target["statistics"][mode][scope]}


def ranked_rows(data, mode, scope):
    rows = [target_row(target, mode, scope) for target in data["targets"] if target["statistics"][mode][scope]["responses"]]
    rows.sort(key=lambda row: (-row["counts"]["responses"], row["id"]))
    previous, rank = None, 0
    for index, row in enumerate(rows, 1):
        if row["counts"]["responses"] != previous:
            rank = index
        row["rank"], previous = rank, row["counts"]["responses"]
    return rows


def parse_parameters(query, kind="summary"):
    params = parse_qs(query, keep_blank_values=True)
    allowed = {"mode", "scope", "generation"}
    if kind != "summary":
        allowed.add("project")
    if kind == "responses":
        allowed.add("after")
    if set(params) - allowed or any(len(value) != 1 for value in params.values()):
        raise ValueError("Use each supported project mention parameter once.")
    values = {key: value[0] for key, value in params.items()}
    selection = {"mode": values.get("mode", "url"), "scope": values.get("scope", "all")}
    if selection["mode"] not in MODES or selection["scope"] not in SCOPES:
        raise ValueError("Choose a supported mention matching mode and source population.")
    if kind != "summary":
        values["project"] = integer(values.get("project", "0"), "Mentioned project")
    if kind == "responses":
        values["after"] = integer(values.get("after", "0"), "Page cursor")
    return selection, values


def validate_citations(citations, source_ids):
    if not isinstance(citations, list) or any(not isinstance(row, list) or len(row) != 3 for row in citations):
        raise ValueError("Invalid mention citation rows")
    if any(any(type(value) is not int or value < 1 for value in row) or row[2] < row[1] for row in citations):
        raise ValueError("Invalid mention citation counts")
    ids = [row[0] for row in citations]
    if ids != sorted(set(ids)) or not set(ids) <= source_ids:
        raise ValueError("Invalid mention source population")


def validate_project(project):
    require_mapping(project, ("id", "name", "source_url", "repo_url", "homepage_url", "tiered_percentage",
                              "project_entry_license", "project_entry_attribution"))
    require_counts(project, ("id", "tiered_percentage"))
    if project["id"] < 1 or project["tiered_percentage"] > 300:
        raise ValueError("Invalid mention project identity")
    if project["source_url"] != f"https://www.bestpractices.dev/en/projects/{project['id']}":
        raise ValueError("Invalid mention project link")
    for field in ("name", "repo_url", "homepage_url", "project_entry_license", "project_entry_attribution"):
        if project[field] is not None and not isinstance(project[field], str):
            raise ValueError("Invalid mention project metadata")


def validate_target(target, source_ids):
    validate_project(target)
    require_mapping(target, ("highest_badge", "name_policy", "statistics", "citations"))
    if target["id"] not in source_ids or target["tiered_percentage"] < 100:
        raise ValueError("Invalid mention target identity")
    expected_level = ("passing", "silver", "gold")[min(target["tiered_percentage"] // 100 - 1, 2)]
    if target["highest_badge"] != expected_level:
        raise ValueError("Invalid mention target badge")
    require_mapping(target["name_policy"], ("status", "reason", "aliases"))
    if target["name_policy"]["status"] not in {"excluded", "candidate", "reviewed_candidate"}:
        raise ValueError("Invalid name review status")
    for mode in MODES:
        citations = target["citations"][mode]
        validate_citations(citations, source_ids)
        expected = {scope: counts_for(citations, target["id"], scope) for scope in SCOPES}
        if target["statistics"][mode] != expected:
            raise ValueError("Mention counts do not reconcile with source assessments")


def validate_artifact(data):
    require_mapping(data, ("format_version", "snapshot", "population", "targets", "sources", "auxiliary_files"))
    if data["format_version"] != 1 or set(data["auxiliary_files"]) != {"evidence.jsonl.gz"}:
        raise ValueError("Unsupported project mention artifact")
    validate_generation(data["auxiliary_files"]["evidence.jsonl.gz"])
    require_counts(data["population"], ("projects", "responses", "badge_holders", "excluded_names", "shared_url_identities"))
    for source in data["sources"]:
        validate_project(source)
    ids = [source["id"] for source in data["sources"]]
    if ids != sorted(set(ids)) or len(ids) != data["population"]["projects"]:
        raise ValueError("Mention source population does not reconcile")
    target_ids = [target["id"] for target in data["targets"]]
    if target_ids != sorted(set(target_ids)) or len(target_ids) != data["population"]["badge_holders"]:
        raise ValueError("Mention target population does not reconcile")
    source_ids = set(ids)
    for target in data["targets"]:
        validate_target(target, source_ids)
    for mode in MODES:
        counts = data["population"]["matching_responses"][mode]
        require_counts(counts, SCOPES)
        if not max(counts["external"], counts["self"]) <= counts["all"] <= data["population"]["responses"]:
            raise ValueError("Invalid distinct matched-response population")


def utf16_spans(text, spans):
    return [{**span, "start": len(text[:span["start"]].encode("utf-16-le")) // 2,
             "end": len(text[:span["end"]].encode("utf-16-le")) // 2} for span in spans]


def response_view(response, target, selection, sources):
    match = next((match for match in response["matches"] if match["target"] == target["id"]), None)
    if match is None or not in_scope(response["project_id"], target["id"], selection["scope"]):
        return None
    spans = selected_spans(match["spans"], selection["mode"])
    if not spans:
        return None
    # Route current assessment links without rewriting the captured evidence.
    level = display_metadata(response["criterion_id"])["level"]
    return {key: response[key] for key in ("id", "criterion_id", "criterion_label", "status", "text")} | {
        "level": level if level in LEVEL_LABELS else None,
        "project": sources[response["project_id"]], "self": response["project_id"] == target["id"],
        "matches": utf16_spans(response["text"], spans)}


class MentionFindings:
    """Keep summary artifacts cached and stream evidence without retaining its text."""

    def __init__(self, path=MENTION_FINDINGS_PATH):
        self.path = Path(path)
        self.store = FindingsStore(self.path, validate_artifact, UNAVAILABLE)
        self._verified = set()
        self._lock = threading.Lock()

    def load(self, generation=None):
        return self.store.load(generation)

    def summary(self, query_string):
        selection, values = parse_parameters(query_string)
        data = self.load(values.get("generation"))
        population = {**data["population"], "matched_responses": data["population"]["matching_responses"][selection["mode"]][selection["scope"]]}
        return {"snapshot": data["snapshot"], "selection": selection, "population": population,
                "projects": ranked_rows(data, **selection), "notes": NOTES}

    def _selected(self, query_string, kind):
        selection, values = parse_parameters(query_string, kind)
        data = self.load(values.get("generation"))
        target = next((target for target in data["targets"] if target["id"] == values["project"]), None)
        if target is None:
            raise ValueError("Choose a mentioned project from the findings table.")
        return selection, values, data, target

    def detail(self, query_string):
        selection, _, data, target = self._selected(query_string, "detail")
        sources = {source["id"]: source for source in data["sources"]}
        citations = [row for row in target["citations"][selection["mode"]] if in_scope(row[0], target["id"], selection["scope"])]
        citations.sort(key=lambda row: (-row[1], row[0]))
        return {"snapshot": data["snapshot"], "selection": selection, "project": target_row(target, **selection),
                "comparisons": [{"mode": mode, "scope": scope, "counts": target["statistics"][mode][scope]} for mode in MODES for scope in SCOPES],
                "sources": [{**sources[row[0]], "responses": row[1], "occurrences": row[2]} for row in citations[:20]]}

    def _evidence_path(self, data, generation):
        path = source_location(self.path, generation)[0].parent / "evidence.jsonl.gz"
        stat = path.stat()
        expected = data["auxiliary_files"][path.name]
        identity = (str(path), stat.st_ino, stat.st_mtime_ns, stat.st_size, expected)
        with self._lock:
            if identity not in self._verified:
                with path.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                        raise ValueError("Mention evidence checksum mismatch")
                self._verified = {identity}
        return path

    def _page(self, data, target, selection, values):
        sources = {source["id"]: source for source in data["sources"]}
        path = self._evidence_path(data, data["snapshot"]["generation"])
        rows = []
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                response = json.loads(line)
                if response["id"] <= values["after"]:
                    continue
                row = response_view(response, target, selection, sources)
                if row is not None:
                    rows.append(row)
                if len(rows) == 31:
                    break
        return rows

    def responses(self, query_string):
        selection, values, data, target = self._selected(query_string, "responses")
        try:
            rows = self._page(data, target, selection, values)
        except (OSError, EOFError, ValueError, KeyError, TypeError, zlib.error) as error:
            raise FindingsUnavailable(UNAVAILABLE) from error
        page = rows[:30]
        return {"snapshot": data["snapshot"], "selection": selection, "project": target_row(target, **selection),
                "responses": page, "total": target["statistics"][selection["mode"]][selection["scope"]]["responses"],
                "has_more": len(rows) > 30, "next_after": page[-1]["id"] if page else values["after"]}
