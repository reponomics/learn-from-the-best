"""Reproduce response mentions of recorded Metal badge holders with auditable evidence."""

import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from mention_findings import MODES, SCOPES, counts_for, ranked_rows, selected_spans, validate_artifact
from mention_matching import build_name_index, build_url_index, find_mentions, name_policy
from provenance import acquisition_fields
from snapshot_reader import read_snapshot

ROOT = Path(__file__).resolve().parents[1]
ALIASES = ROOT / "findings/mentions/aliases.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def source_project(record):
    project_id, score = record.get("id"), record.get("tiered_percentage")
    if type(project_id) is not int or project_id < 1 or type(score) is not int or not 0 <= score <= 300:
        raise ValueError("Source IDs and tiered_percentage must be valid integers")
    fields = ("name", "repo_url", "homepage_url", "project_entry_license", "project_entry_attribution")
    if any(record.get(field) is not None and not isinstance(record[field], str) for field in fields):
        raise ValueError("Project metadata must be text or null")
    return {"id": project_id, "tiered_percentage": score, "source_url": f"https://www.bestpractices.dev/en/projects/{project_id}",
            **{field: record.get(field) for field in fields}}


def collect_population(records, aliases):
    sources, names = [], defaultdict(set)
    for record in records:
        project = source_project(record)
        sources.append(project)
        names[(project["name"] or "").strip().casefold()].add(project["id"])
    sources.sort(key=lambda row: row["id"])
    if len({row["id"] for row in sources}) != len(sources):
        raise ValueError("Source IDs must be distinct")
    reviewed = {entry["id"]: entry for entry in aliases["projects"]}
    targets = []
    for source in sources:
        if source["tiered_percentage"] < 100:
            continue
        target = {**source, "highest_badge": ("passing", "silver", "gold")[min(source["tiered_percentage"] // 100 - 1, 2)]}
        target["name_policy"] = name_policy(target, names, reviewed)
        targets.append(target)
    return sources, targets


def criterion_index(catalog):
    index = {}
    for criterion in catalog["criteria"]:
        key = criterion["criterion_id"]
        for alias in (key, *criterion["aliases"]):
            index[alias] = (key, criterion["aliases"][0] if criterion["aliases"] else key)
    return index


def normalized_answer(record, field):
    text = record[field]
    if text is None:
        return None
    if not isinstance(text, str):
        raise ValueError("Justifications must be text or null")
    status = record.get(field.removesuffix("_justification") + "_status")
    if status is not None and type(status) not in (str, int):
        raise ValueError("Recorded status must be text, an integer or null")
    return "?" if status in (None, "") else str(status), text


def project_responses(record, criteria):
    answers: dict[str, tuple[str, str, str]] = {}
    for field in sorted(record):
        if not field.endswith("_justification"):
            continue
        value = normalized_answer(record, field)
        if value is None:
            continue
        raw_id = field.removesuffix("_justification")
        key, label = criteria.get(raw_id, (raw_id, raw_id))
        if key in answers and answers[key][1:] != value:
            raise ValueError("Conflicting criterion aliases in mention responses")
        answers[key] = (label, *value)
    for key, (label, status, text) in sorted(answers.items()):
        if text.strip():
            yield {"project_id": record["id"], "criterion_id": key, "criterion_label": label, "status": status, "text": text}


def blank_citations():
    return {mode: defaultdict(lambda: [0, 0]) for mode in MODES}


def record_counts(response, citations, matching):
    scopes: dict[str, set[str]] = {mode: set() for mode in MODES}
    for match in response["matches"]:
        target, source = match["target"], response["project_id"]
        for mode in MODES:
            spans = selected_spans(match["spans"], mode)
            if not spans:
                continue
            counts = citations[target][mode][source]
            counts[0] += 1
            counts[1] += len(spans)
            scopes[mode].update(("all", "self" if source == target else "external"))
    for mode, selected in scopes.items():
        for scope in selected:
            matching[mode][scope] += 1


def analyze_responses(records, criteria, targets, evidence):
    urls, names = build_url_index(targets), build_name_index(targets)
    citations = {target["id"]: blank_citations() for target in targets}
    matching = {mode: dict.fromkeys(SCOPES, 0) for mode in MODES}
    total, previous = 0, 0
    with evidence.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream:
        for record in records:
            if record["id"] <= previous:
                raise ValueError("Mention evidence requires source assessments in increasing ID order")
            previous = record["id"]
            for response in project_responses(record, criteria):
                total += 1
                response.update(id=total, matches=find_mentions(response["text"], urls, names))
                if response["matches"]:
                    stream.write(encoded(response))
                    record_counts(response, citations, matching)
    return total, citations, matching, sum(len(ids) > 1 for ids in urls.values())


def add_statistics(targets, citations):
    for target in targets:
        target["citations"] = {mode: [[source, *counts] for source, counts in sorted(citations[target["id"]][mode].items())]
                               for mode in MODES}
        target["statistics"] = {mode: {scope: counts_for(target["citations"][mode], target["id"], scope) for scope in SCOPES}
                                for mode in MODES}


def validate_response_spans(row):
    for match in row["matches"]:
        for span in match["spans"]:
            if row["text"][span["start"]:span["end"]] != span["value"]:
                raise ValueError("Mention span does not match original evidence")


def validate_evidence(artifact, path):
    citations = {target["id"]: blank_citations() for target in artifact["targets"]}
    matching = {mode: dict.fromkeys(SCOPES, 0) for mode in MODES}
    previous = 0
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["id"] <= previous or row["id"] > artifact["population"]["responses"]:
                raise ValueError("Evidence response IDs do not reconcile")
            previous = row["id"]
            validate_response_spans(row)
            record_counts(row, citations, matching)
    for target in artifact["targets"]:
        expected = {mode: [[source, *counts] for source, counts in sorted(citations[target["id"]][mode].items())] for mode in MODES}
        if target["citations"] != expected:
            raise ValueError("Mention source counts do not reconcile with original evidence")
    if artifact["population"]["matching_responses"] != matching:
        raise ValueError("Matched response populations do not reconcile")


def csv_text(value):
    text = str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def write_csv(artifact, path):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["mode", "scope", "rank", "project_id", "project_name", "responses", "occurrences", "citing_assessments",
                         "self_responses", "external_responses", "name_policy"])
        for mode in MODES:
            for scope in SCOPES:
                for row in ranked_rows(artifact, mode, scope):
                    c = row["counts"]
                    writer.writerow([mode, scope, row["rank"], row["id"], csv_text(row["name"]), c["responses"], c["occurrences"],
                                     c["projects"], c["self_responses"], c["external_responses"], row["name_policy"]["status"]])


def summary(artifact):
    return {"format_version": 1, "study": "mentions", "population": artifact["population"],
            "ranked_targets": {mode: {scope: len(ranked_rows(artifact, mode, scope)) for scope in SCOPES}
                               for mode in MODES}}


def analyze(snapshot, catalog_dir, output, report_dir, aliases_path=ALIASES):
    acquisition_path = snapshot.with_name("acquisition.json")
    acquisition = json.loads(acquisition_path.read_text(encoding="utf-8"))
    if acquisition["sha256"] != digest(snapshot):
        raise ValueError("Acquisition checksum does not match the export")
    aliases = json.loads(aliases_path.read_text(encoding="utf-8"))
    catalog = json.loads((catalog_dir / "criteria.json").read_text(encoding="utf-8"))
    sources, targets = collect_population(read_snapshot(snapshot), aliases)
    if len(sources) != acquisition["projects"]:
        raise ValueError("Acquisition project count does not match the export")
    output.parent.mkdir(parents=True, exist_ok=True)
    evidence = output.parent / "evidence.jsonl.gz"
    total, citations, matching, shared = analyze_responses(read_snapshot(snapshot), criterion_index(catalog), targets, evidence)
    add_statistics(targets, citations)
    metadata = {"sha256": acquisition["sha256"], **acquisition_fields(acquisition), "projects": len(sources),
                **{key: acquisition.get(key) for key in ("source", "attribution", "license_note", "limitation")}}
    artifact = {"format_version": 1, "snapshot": metadata, "targets": targets, "sources": sources,
                "population": {"projects": len(sources), "responses": total, "badge_holders": len(targets),
                               "matching_responses": matching, "excluded_names": sum(not row["name_policy"]["aliases"] for row in targets),
                               "shared_url_identities": shared}, "auxiliary_files": {evidence.name: digest(evidence)},
                "provenance": {"acquisition": acquisition, "acquisition_sha256": digest(acquisition_path),
                               "aliases": aliases, "aliases_sha256": digest(aliases_path),
                               "catalog_sha256": digest(catalog_dir / "criteria.json"),
                               "code_sha256": {name: digest(Path(__file__).with_name(name)) for name in
                                               ("analyze_mentions.py", "mention_findings.py", "mention_matching.py", "snapshot_reader.py", "provenance.py")}}}
    validate_artifact(artifact)
    validate_evidence(artifact, evidence)
    with output.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream:
        stream.write(encoded(artifact))
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "report.md").unlink(missing_ok=True)
    (report_dir / "summary.json").write_text(json.dumps(summary(artifact), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (report_dir / "manifest.json").write_text(json.dumps({"snapshot": metadata, "provenance": artifact["provenance"],
                                                       "artifact_sha256": digest(output), "auxiliary_files": artifact["auxiliary_files"]}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(artifact, report_dir / "rankings.csv")
    return artifact


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=ROOT / "findings/catalog")
    parser.add_argument("--output", type=Path, default=ROOT / "output/research/mentions/mentions.json.gz")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "output/research/mentions")
    args = parser.parse_args(argv)
    artifact = analyze(args.snapshot, args.catalog_dir, args.output, args.report_dir)
    print(f"Analyzed {artifact['population']['responses']:,} responses referencing {artifact['population']['badge_holders']:,} eligible target assessments.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
