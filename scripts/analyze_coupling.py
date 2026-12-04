"""Reproduce binary criterion associations with bounded-memory original evidence."""

import argparse
import csv
import gzip
import json
import re
from pathlib import Path

from analyze_mappings import REVISION, criterion_definition, digest, extract_answers
from coupling_findings import DEFAULTS, STATUSES, pair_matrices, ranked_pairs, summarize_pair, validate_artifact
from provenance import acquisition_fields
from snapshot_reader import read_snapshot

ROOT = Path(__file__).resolve().parents[1]
PREREQUISITES = {"achieve_passing", "achieve_silver"}
MARKER = re.compile(r"\[([A-Za-z0-9_.-]+)\]")


def load_catalog(directory):
    source = json.loads((directory / "source.json").read_text(encoding="utf-8"))
    if source["revision"] != REVISION or digest(directory / "criteria.json") != source["catalog_sha256"]:
        raise ValueError("Use the reviewed criterion catalog for the coupling study")
    items = json.loads((directory / "criteria.json").read_text(encoding="utf-8"))["criteria"]
    definitions = []
    for key in sorted({item["criterion_id"] for item in items} - PREREQUISITES):
        definition = criterion_definition(items, key)
        definition["track"] = "baseline" if all(level.startswith("baseline-") for level in definition["levels"]) else "metal"
        definitions.append(definition)
    return definitions, source


def marker_aliases(definitions):
    return {alias: definition["id"] for definition in definitions for alias in [definition["id"], *definition["aliases"]]}


def marked_pairs(answers, aliases):
    pairs = set()
    for criterion, (_status, text) in answers.items():
        for token in MARKER.findall(text):
            other = aliases.get(token)
            if other is not None and other != criterion:
                pairs.add(":".join(sorted((criterion, other))))
    return sorted(pairs)


def evidence_record(record, definitions):
    fields = ("id", "name", "repo_url", "project_entry_license", "project_entry_attribution")
    return {key: record.get(key) for key in fields} | {
        "source_url": f"https://www.bestpractices.dev/en/projects/{record['id']}",
        "answers": extract_answers(record, definitions)}


def validate_record_identity(record, seen):
    project_id, score = record.get("id"), record.get("tiered_percentage")
    if type(project_id) is not int or project_id <= 0 or project_id in seen:
        raise ValueError("Source IDs must be distinct positive integers")
    if type(score) is not int or not 0 <= score <= 300:
        raise ValueError("Source tiered_percentage must be an integer from 0 to 300")
    seen.add(project_id)


def collect_projects(records, definitions, evidence_path):
    aliases = marker_aliases(definitions)
    seen: set[int] = set()
    projects = []
    with evidence_path.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped:
        for index, record in enumerate(records):
            validate_record_identity(record, seen)
            evidence = evidence_record(record, definitions)
            answers = evidence["answers"]
            statuses = "".join(str(STATUSES.index(answers.get(item["id"], ["?", ""])[0])) for item in definitions)
            projects.append({"id": record["id"], "score": record["tiered_percentage"], "statuses": statuses,
                             "markers": marked_pairs(answers, aliases), "evidence_index": index})
            zipped.write((json.dumps(evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode())
    return sorted(projects, key=lambda project: project["id"])


def package(records, definitions, acquisition, evidence_path):
    projects = collect_projects(records, definitions, evidence_path)
    if len(projects) != acquisition["projects"]:
        raise ValueError("Acquisition project count does not match the export")
    snapshot = {"sha256": acquisition["sha256"], **acquisition_fields(acquisition), "projects": len(projects),
                "badge_holders": sum(project["score"] >= 100 for project in projects), "catalog_revision": REVISION,
                **{key: acquisition[key] for key in ("source", "attribution", "license_note", "limitation")}}
    return {"format_version": 1, "snapshot": snapshot, "criteria": definitions, "projects": projects,
            "pairs": pair_matrices(projects, definitions), "auxiliary_files": {"evidence.jsonl.gz": digest(evidence_path)}}


def csv_value(value):
    text = str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def write_csv(data, path):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["pair", "population", "reuse", "comparable", "phi", "agreement_percent", "MM", "MU", "UM", "UU",
                         "minimum_state_count", "marked"])
        for population in ("all", "badge", "in-progress"):
            for reuse in ("all", "unmarked"):
                for pair in data["pairs"]:
                    row = summarize_pair(pair, {**DEFAULTS, "population": population, "reuse": reuse})
                    writer.writerow([csv_value(pair["id"]), population, reuse, row["n"], row["phi"], row["agreement_percent"],
                                     *row["cells"], row["minority"], row["marked"]])


def summary(data):
    rows = ranked_pairs(data, DEFAULTS)
    return {"format_version": 1, "study": "coupling",
            "population": {key: data["snapshot"][key] for key in ("projects", "badge_holders")},
            "criteria": len(data["criteria"]), "pairs": len(data["pairs"]),
            "default_selection": DEFAULTS, "default_eligible_pairs": len(rows),
            "highest_phi_pairs": rows[:20]}


def write_bundle(data, output):
    temporary = output.with_suffix(".partial")
    content = (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with temporary.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped:
        zipped.write(content)
    temporary.replace(output)


def analyze(snapshot, catalog_dir, output, report_dir):
    acquisition_path = snapshot.with_name("acquisition.json")
    acquisition = json.loads(acquisition_path.read_text(encoding="utf-8"))
    if acquisition["sha256"] != digest(snapshot):
        raise ValueError("Acquisition checksum does not match the export")
    definitions, source = load_catalog(catalog_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    evidence = output.with_name("evidence.jsonl.gz")
    temporary = evidence.with_suffix(".partial")
    data = package(read_snapshot(snapshot), definitions, acquisition, temporary)
    data["provenance"] = {"acquisition": acquisition, "acquisition_sha256": digest(acquisition_path), "catalog_source": source,
                          "excluded_prerequisites": sorted(PREREQUISITES),
                          "code_sha256": {name: digest(Path(__file__).with_name(name)) for name in
                                          ("analyze_coupling.py", "coupling_findings.py", "analyze_mappings.py", "mapping_findings.py",
                                           "snapshot_reader.py", "criterion_text.py", "provenance.py")}}
    validate_artifact(data)
    temporary.replace(evidence)
    write_bundle(data, output)
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "report.md").unlink(missing_ok=True)
    (report_dir / "summary.json").write_text(json.dumps(summary(data), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (report_dir / "manifest.json").write_text(json.dumps({"snapshot": data["snapshot"], "provenance": data["provenance"],
                                                       "auxiliary_files": data["auxiliary_files"], "artifact_sha256": digest(output)},
                                                      indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(data, report_dir / "rankings.csv")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=ROOT / "findings/catalog")
    parser.add_argument("--output", type=Path, default=ROOT / "output/research/coupling/coupling.json.gz")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "output/research/coupling")
    args = parser.parse_args(argv)
    data = analyze(args.snapshot, args.catalog_dir, args.output, args.report_dir)
    print(f"Analyzed {len(data['pairs']):,} criterion pairs across {data['snapshot']['projects']:,} assessments: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
