"""Inspect descriptive binary criterion associations and frozen assessment evidence."""

import gzip
import hashlib
import json
import math
import zlib
from itertools import combinations
from pathlib import Path
from urllib.parse import parse_qs

from findings import integer, require_counts, require_mapping
from findings_store import FindingsStore, FindingsUnavailable, source_location, validate_generation

COUPLING_FINDINGS_PATH = Path(__file__).resolve().parents[1] / "analysis/published/coupling.json.gz"
STATUSES = ("Met", "Unmet", "N/A", "?")
POPULATIONS = ("all", "badge", "in-progress")
SCOPES = ("all", "within-level", "cross-level", "cross-track")
SORTS = ("phi", "inverse", "agreement", "support")
UNAVAILABLE = "The coupling findings snapshot is unavailable. Please retry shortly."
DEFAULTS = {"population": "all", "scope": "all", "track": "all", "min_n": 100,
            "min_state": 20, "sort": "phi", "q": "", "limit": 200, "reuse": "all"}


def parse_selection(query_string, evidence=False):
    params = parse_qs(query_string, keep_blank_values=True)
    allowed = set(DEFAULTS) | {"pair", "generation"}
    if evidence:
        allowed |= {"a_status", "b_status", "outcome", "after"}
    if set(params) - allowed or any(len(values) != 1 for values in params.values()):
        raise ValueError("Use each supported coupling parameter once.")
    values = {key: items[0] for key, items in params.items()}
    selection = {key: values.get(key, default) for key, default in DEFAULTS.items()}
    for key in ("min_n", "min_state"):
        selection[key] = integer(str(selection[key]), key)
        if not 1 <= selection[key] <= 1000000:
            raise ValueError("Support thresholds must be between 1 and 1000000.")
    validate_selection(selection)
    return selection, values


def validate_selection(selection):
    choices = {"population": POPULATIONS, "scope": SCOPES, "track": ("all", "metal", "baseline"),
               "sort": SORTS, "reuse": ("all", "unmarked")}
    if any(selection[key] not in values for key, values in choices.items()):
        raise ValueError("Choose supported coupling filters.")
    if len(selection["q"]) > 200:
        raise ValueError("Criterion search must have at most 200 characters.")
    if selection["limit"] != "all":
        selection["limit"] = integer(str(selection["limit"]), "Limit")
        if not 1 <= selection["limit"] <= 1000:
            raise ValueError("Choose a limit from 1 to 1000, or all.")


def percent(numerator, denominator):
    return round(100 * numerator / denominator, 6) if denominator else None


def binary_statistics(cells):
    mm, mu, um, uu = cells
    n = sum(cells)
    margins = (mm + mu, um + uu, mm + um, mu + uu)
    denominator = math.prod(margins)
    phi = (mm * uu - mu * um) / math.sqrt(denominator) if denominator else None
    return {"n": n, "cells": cells, "phi": phi, "agreement_percent": percent(mm + uu, n),
            "minority": min(margins), "conditional": {
                "b_met_given_a_met": percent(mm, mm + mu), "b_unmet_given_a_unmet": percent(uu, um + uu),
                "a_met_given_b_met": percent(mm, mm + um), "a_unmet_given_b_unmet": percent(uu, mu + uu)}}


def population_cells(pair, population, prefix=""):
    if population != "in-progress":
        return pair["statistics"][prefix + population]
    return [a - b for a, b in zip(pair["statistics"][prefix + "all"], pair["statistics"][prefix + "badge"], strict=True)]


def selected_cells(pair, selection):
    cells = population_cells(pair, selection["population"])
    marked = population_cells(pair, selection["population"], "marked_")
    return [a - b for a, b in zip(cells, marked, strict=True)] if selection["reuse"] == "unmarked" else cells


def summarize_pair(pair, selection):
    cells = selected_cells(pair, selection)
    result = {key: pair[key] for key in ("id", "a", "b")} | binary_statistics([cells[i] for i in (0, 1, 4, 5)])
    result["marked"] = sum(population_cells(pair, selection["population"], "marked_"))
    return result


def population_summary(data, selection):
    all_count, badge = data["snapshot"]["projects"], data["snapshot"]["badge_holders"]
    values = {"all": all_count, "badge": badge, "in_progress": all_count - badge}
    values["selected"] = values[selection["population"].replace("-", "_")]
    return values


def scope_matches(a, b, selection):
    shared = bool(set(a["levels"]) & set(b["levels"]))
    cross_track = a["track"] != b["track"]
    scope = {"all": True, "within-level": shared, "cross-level": not shared and not cross_track,
             "cross-track": cross_track}[selection["scope"]]
    track = selection["track"]
    return scope and (track == "all" or a["track"] == b["track"] == track)


def pair_matches(pair, definitions, selection):
    a, b = definitions[pair["a"]], definitions[pair["b"]]
    text = " ".join(str(item[field]) for item in (a, b) for field in ("id", "label", "description")).casefold()
    return scope_matches(a, b, selection) and selection["q"].strip().casefold() in text


def ranking_key(row, sort):
    value = {"phi": row["phi"], "inverse": -row["phi"], "agreement": row["agreement_percent"], "support": row["n"]}[sort]
    return (-value, -row["n"], row["id"])


def ranked_pairs(data, selection):
    definitions = {item["id"]: item for item in data["criteria"]}
    rows = [summarize_pair(pair, selection) for pair in data["pairs"] if pair_matches(pair, definitions, selection)]
    rows = [row for row in rows if row["phi"] is not None and row["n"] >= selection["min_n"] and row["minority"] >= selection["min_state"]]
    return sorted(rows, key=lambda row: ranking_key(row, selection["sort"]))


def project_masks(projects, count):
    bits = [[0] * 4 for _ in range(count)]
    badge = 0
    for index, project in enumerate(projects):
        bit = 1 << index
        if project["score"] >= 100:
            badge |= bit
        for column, status in enumerate(project["statuses"]):
            bits[column][int(status)] |= bit
    return bits, badge


def pair_matrices(projects, criteria):
    bits, badge = project_masks(projects, len(criteria))
    marked = marked_matrices(projects, criteria)
    pairs = []
    for a, b in combinations(range(len(criteria)), 2):
        intersections = [left & right for left in bits[a] for right in bits[b]]
        pair = {"id": criteria[a]["id"] + ":" + criteria[b]["id"], "a": criteria[a]["id"], "b": criteria[b]["id"],
                "statistics": {"all": [value.bit_count() for value in intersections],
                               "badge": [(value & badge).bit_count() for value in intersections]}}
        pair["statistics"].update(marked.get(pair["id"], {"marked_all": [0] * 16, "marked_badge": [0] * 16}))
        pairs.append(pair)
    return pairs


def marked_matrices(projects, criteria):
    columns = {criterion["id"]: index for index, criterion in enumerate(criteria)}
    result: dict[str, dict[str, list[int]]] = {}
    for project in projects:
        for pair_id in project["markers"]:
            a, b = (columns[key] for key in pair_id.split(":"))
            cell = int(project["statuses"][a]) * 4 + int(project["statuses"][b])
            matrices = result.setdefault(pair_id, {"marked_all": [0] * 16, "marked_badge": [0] * 16})
            matrices["marked_all"][cell] += 1
            matrices["marked_badge"][cell] += project["score"] >= 100
    return result


def validate_project(project, criterion_count):
    require_counts(project, ("id", "score", "evidence_index"))
    if project["id"] < 1 or project["score"] > 300:
        raise ValueError("Invalid coupling project identity or badge score")
    statuses = project.get("statuses")
    if not isinstance(statuses, str) or len(statuses) != criterion_count or set(statuses) - set("0123"):
        raise ValueError("Invalid coupling status vector")
    markers = project.get("markers")
    if not isinstance(markers, list) or any(not isinstance(marker, str) for marker in markers) or markers != sorted(set(markers)):
        raise ValueError("Invalid coupling cross-reference markers")


def validate_criteria(criteria):
    if not isinstance(criteria, list) or len(criteria) < 2:
        raise ValueError("A coupling study needs at least two criteria")
    ids = []
    for criterion in criteria:
        require_mapping(criterion, ("id", "label", "description", "levels", "track"))
        if not isinstance(criterion["id"], str) or not criterion["id"] or ":" in criterion["id"]:
            raise ValueError("Invalid coupling criterion ID")
        if criterion["track"] not in {"metal", "baseline"} or not criterion["levels"]:
            raise ValueError("Invalid coupling criterion scope")
        ids.append(criterion["id"])
    if ids != sorted(set(ids)) or {"achieve_passing", "achieve_silver"} & set(ids):
        raise ValueError("Coupling criteria must be unique, sorted and exclude badge prerequisites")


def validate_artifact(data):
    require_mapping(data, ("format_version", "snapshot", "criteria", "projects", "pairs", "auxiliary_files"))
    if data["format_version"] != 1 or not isinstance(data["projects"], list):
        raise ValueError("Unsupported coupling artifact")
    require_counts(data["snapshot"], ("projects", "badge_holders"))
    validate_criteria(data["criteria"])
    for project in data["projects"]:
        validate_project(project, len(data["criteria"]))
    ids = [project["id"] for project in data["projects"]]
    if ids != sorted(set(ids)) or len(ids) != data["snapshot"]["projects"]:
        raise ValueError("Coupling population does not reconcile")
    if sorted(project["evidence_index"] for project in data["projects"]) != list(range(len(ids))):
        raise ValueError("Coupling evidence positions do not reconcile")
    if sum(project["score"] >= 100 for project in data["projects"]) != data["snapshot"]["badge_holders"]:
        raise ValueError("Coupling badge population does not reconcile")
    if data["pairs"] != pair_matrices(data["projects"], data["criteria"]):
        raise ValueError("Coupling matrices do not reconcile with status evidence")
    if set(data["auxiliary_files"]) != {"evidence.jsonl.gz"}:
        raise ValueError("Unsupported coupling evidence files")
    validate_generation(data["auxiliary_files"]["evidence.jsonl.gz"])


def evidence_filters(values):
    outcome = values.get("outcome", "all")
    statuses = values.get("a_status"), values.get("b_status")
    if outcome not in {"all", "agree", "disagree"} or any(status is not None and status not in STATUSES for status in statuses):
        raise ValueError("Choose supported coupling evidence filters.")
    return outcome, statuses, integer(values.get("after", "0"), "Page cursor")


def selected_project(project, population):
    return population == "all" or (project["score"] >= 100) == (population == "badge")


def matches_evidence(project, columns, selection, filters, pair_id):
    if not selected_project(project, selection["population"]):
        return False
    if selection["reuse"] == "unmarked" and pair_id in project["markers"]:
        return False
    actual = tuple(STATUSES[int(project["statuses"][column])] for column in columns)
    outcome, desired, _after = filters
    if any(wanted is not None and wanted != status for wanted, status in zip(desired, actual, strict=True)):
        return False
    if outcome == "all":
        return True
    return all(status in STATUSES[:2] for status in actual) and (actual[0] == actual[1]) == (outcome == "agree")


def evidence_row(project, pair):
    row = {key: project.get(key) for key in ("id", "name", "repo_url", "source_url", "project_entry_license", "project_entry_attribution")}
    for side in ("a", "b"):
        status, text = project["answers"].get(pair[side], ["?", ""])
        row[side] = {"status": status, "text": text}
    return row


class CouplingFindings:
    """Keep large explanation text compressed until an evidence page is requested."""

    def __init__(self, path=COUPLING_FINDINGS_PATH):
        self.path = Path(path)
        self.store = FindingsStore(self.path, validate_artifact, UNAVAILABLE)
        self._verified = set()

    def load(self, generation=None):
        return self.store.load(generation)

    def summary(self, query_string):
        selection, values = parse_selection(query_string)
        data = self.load(values.get("generation"))
        rows = ranked_pairs(data, selection)
        visible = rows if selection["limit"] == "all" else rows[:selection["limit"]]
        return {"snapshot": data["snapshot"], "selection": selection, "population": population_summary(data, selection),
                "criteria": data["criteria"], "total_pairs": len(data["pairs"]), "eligible_pairs": len(rows),
                "pairs": visible, "limit": selection["limit"]}

    def selected_pair(self, query_string, evidence=False):
        selection, values = parse_selection(query_string, evidence=evidence)
        data = self.load(values.get("generation"))
        pair = next((pair for pair in data["pairs"] if pair["id"] == values.get("pair")), None)
        if pair is None:
            raise ValueError("Choose a criterion pair from the coupling analysis.")
        return data, pair, selection, values

    def detail(self, query_string):
        data, pair, selection, _values = self.selected_pair(query_string)
        row = summarize_pair(pair, selection)
        definitions = {item["id"]: item for item in data["criteria"]}
        cells = selected_cells(pair, selection)
        row.update(a_definition=definitions[pair["a"]], b_definition=definitions[pair["b"]],
                   matrix={"statuses": list(STATUSES), "cells": [cells[i:i + 4] for i in range(0, 16, 4)]},
                   population=sum(cells), excluded=sum(cells) - row["n"],
                   marked_excluded=row["marked"] if selection["reuse"] == "unmarked" else 0)
        return {"snapshot": data["snapshot"], "selection": selection, "population": population_summary(data, selection), "pair": row}

    def evidence_path(self, data):
        generation = data["snapshot"]["generation"]
        pinned = self.path.parent / "generations" / generation / "manifest.json"
        path = source_location(self.path, generation if pinned.exists() else None)[0]
        evidence = path.with_name("evidence.jsonl.gz")
        stat = evidence.stat()
        expected = data["auxiliary_files"]["evidence.jsonl.gz"]
        key = (str(evidence), stat.st_ino, stat.st_mtime_ns, stat.st_size, expected)
        if key not in self._verified:
            with evidence.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("Coupling evidence checksum mismatch")
            self._verified = {key}
        return evidence

    def read_evidence(self, data, pair, positions):
        rows = []
        with gzip.open(self.evidence_path(data), "rt", encoding="utf-8") as stream:
            for index, line in enumerate(stream):
                if index not in positions:
                    continue
                record = json.loads(line)
                if record["id"] != positions[index]:
                    raise ValueError("Coupling evidence project mismatch")
                rows.append(evidence_row(record, pair))
                if len(rows) == len(positions):
                    break
        if len(rows) != len(positions):
            raise ValueError("Coupling evidence page is incomplete")
        return sorted(rows, key=lambda row: row["id"])

    def projects(self, query_string):
        data, pair, selection, values = self.selected_pair(query_string, evidence=True)
        filters = evidence_filters(values)
        columns = [next(i for i, definition in enumerate(data["criteria"]) if definition["id"] == pair[side]) for side in ("a", "b")]
        matches = [(i, project) for i, project in enumerate(data["projects"]) if matches_evidence(project, columns, selection, filters, pair["id"])]
        page = [(i, project) for i, project in matches if project["id"] > filters[2]][:31]
        try:
            positions = {project["evidence_index"]: project["id"] for _i, project in page[:30]}
            rows = self.read_evidence(data, pair, positions) if page else []
        except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError) as error:
            raise FindingsUnavailable(UNAVAILABLE) from error
        return {"projects": rows, "total": len(matches), "has_more": len(page) > 30,
                "next_after": rows[-1]["id"] if rows else filters[2], "snapshot": data["snapshot"]}
