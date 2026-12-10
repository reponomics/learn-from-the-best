"""Reproduce Baseline-to-Metal pairwise status observations from a retained export."""

import argparse
import csv
import gzip
import hashlib
import json
from itertools import product
from pathlib import Path

import yaml
from criterion_text import plain_text
from mapping_findings import STATUSES, pair_statistics, summarize_pair, validate_artifact
from provenance import acquisition_fields
from snapshot_reader import read_snapshot

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "findings/mappings/upstream"
REVISION = "32447ea1c63d44c6b8bb749779979d5781d5a773"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_sources(catalog_dir):
    manifest = json.loads((UPSTREAM / "source.json").read_text(encoding="utf-8"))
    if manifest["revision"] != REVISION:
        raise ValueError("Mapping revision differs from the reviewed semantics")
    for name, metadata in manifest["files"].items():
        if digest(UPSTREAM / name) != metadata["sha256"]:
            raise ValueError("Pinned mapping source checksum mismatch")
    source = json.loads((catalog_dir / "source.json").read_text(encoding="utf-8"))
    if source["revision"] != REVISION or digest(catalog_dir / "criteria.json") != source["catalog_sha256"]:
        raise ValueError("Use the reviewed criterion catalog for the mapping study")
    criteria = json.loads((catalog_dir / "criteria.json").read_text(encoding="utf-8"))["criteria"]
    mappings = yaml.safe_load((UPSTREAM / "baseline_to_metal_map.yml").read_text(encoding="utf-8"))["mappings"]
    return criteria, mappings, manifest, source


def criterion_wording(criterion):
    wording = {"level": criterion["level"], "description": plain_text(criterion["description"])}
    if "met_url_required" in criterion:
        wording["met_url_required"] = criterion["met_url_required"]
    return wording


def criterion_definition(criteria, key):
    definitions = [criterion for criterion in criteria if criterion["criterion_id"] == key]
    if not definitions:
        raise ValueError(f"Mapped criterion is missing from the catalog: {key}")
    first = definitions[0]
    fallback = {name: value for name, value in criterion_wording(first).items() if name != "level"}
    return {"id": key, "label": first["aliases"][0] if first["aliases"] else key,
            **fallback, "levels": [item["level"] for item in definitions],
            "aliases": first["aliases"], "wording": [criterion_wording(item) for item in definitions]}


def mapping_rule(mapping, status, field):
    value = mapping[field]
    confidence, target = value if isinstance(value, list) and len(value) == 2 else (value, status)
    if type(confidence) is not int or not 0 <= confidence <= 3 or target not in STATUSES[:3]:
        raise ValueError("Invalid upstream mapping confidence")
    return {"source_status": status, "target_status": target, "confidence": confidence}


def mapping_pairs(criteria, mappings):
    pairs, seen = [], set()
    for mapping in mappings:
        source, target = mapping["source_criterion"], mapping["target_criterion"]
        pair_id = source + ":" + target
        if pair_id in seen:
            raise ValueError("Duplicate upstream mapping pair")
        seen.add(pair_id)
        pairs.append({"id": pair_id, "source": criterion_definition(criteria, source),
                      "target": criterion_definition(criteria, target),
                      "rules": [mapping_rule(mapping, status, field) for status, field in
                                zip(STATUSES[:3], ("confidence_met", "confidence_unmet", "confidence_na"), strict=True)]})
    return pairs


def normalized_status(value):
    if value in (None, "", "?"):
        return "?"
    if value not in STATUSES:
        raise ValueError("Unexpected criterion status")
    return value


def normalized_justification(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("Justifications must be text or null")
    return value


def field_value(record, definition, suffix):
    names = [definition["id"], *definition["aliases"]]
    values = [record[name + suffix] for name in names if name + suffix in record]
    normalize = normalized_status if suffix == "_status" else normalized_justification
    values = [normalize(value) for value in values]
    if len(set(values)) > 1:
        raise ValueError(f"Conflicting aliases for {definition['id']}{suffix}")
    return values[0] if values else normalize(None)


def extract_answers(record, definitions):
    answers = {}
    for definition in definitions:
        status, text = field_value(record, definition, "_status"), field_value(record, definition, "_justification")
        if status != "?" or text:
            answers[definition["id"]] = [status, text]
    return answers


def extract_project(record, definitions, baseline):
    answered = any(field_value(record, definition, "_status") != "?" for definition in baseline)
    return {"id": record["id"], "name": record.get("name"), "repo_url": record.get("repo_url"),
            "source_url": f"https://www.bestpractices.dev/en/projects/{record['id']}",
            "project_entry_license": record.get("project_entry_license"),
            "project_entry_attribution": record.get("project_entry_attribution"),
            "baseline": answered, "answers": extract_answers(record, definitions)}


def collect_projects(records, pairs, criteria):
    definitions = {pair[side]["id"]: pair[side] for pair in pairs for side in ("source", "target")}
    baseline = [criterion_definition(criteria, item["criterion_id"]) for item in criteria if item["level"].startswith("baseline-")]
    projects, seen = [], set()
    for record in records:
        project_id = record.get("id")
        if type(project_id) is not int or project_id <= 0 or project_id in seen:
            raise ValueError("Source IDs must be distinct positive integers")
        seen.add(project_id)
        projects.append(extract_project(record, definitions.values(), baseline))
    return sorted(projects, key=lambda project: project["id"])


def package(records, criteria, mappings, acquisition):
    pairs = mapping_pairs(criteria, mappings)
    projects = collect_projects(records, pairs, criteria)
    if len(projects) != acquisition["projects"]:
        raise ValueError("Acquisition project count does not match the export")
    for pair in pairs:
        pair["statistics"] = pair_statistics(projects, pair)
    snapshot = {"sha256": acquisition["sha256"], **acquisition_fields(acquisition), "projects": len(projects),
                "baseline_projects": sum(project["baseline"] for project in projects), "mapping_revision": REVISION,
                **{key: acquisition[key] for key in ("source", "attribution", "license_note", "limitation")}}
    return {"format_version": 1, "snapshot": snapshot, "pairs": pairs, "projects": projects}


def csv_value(value):
    text = str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def write_csv(artifact, destination):
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["pair", "population", "minimum_confidence", "reuse", "eligible_pairs", "agreements", "discrepancies",
                         "agreement_percent", "no_source", "skipped", "missing_target", "marked_excluded"])
        for population, confidence, reuse in product(("baseline", "all"), (1, 2, 3), ("all", "unmarked")):
            selection = {"population": population, "confidence": confidence, "reuse": reuse}
            for pair in artifact["pairs"]:
                row = summarize_pair(pair, selection)
                c = row["counts"]
                writer.writerow([csv_value(pair["id"]), population, confidence, reuse, c["comparable"], c["agree"], c["disagree"],
                                 row["agreement_percent"], c["no_source"], c["skipped"], c["missing_target"],
                                 c["marked_excluded"]])


def summary(artifact):
    selection = {"population": "baseline", "confidence": 1, "reuse": "all"}
    rows = [summarize_pair(pair, selection) for pair in artifact["pairs"]]
    counts = ("comparable", "agree", "disagree", "no_source", "skipped", "missing_target", "marked_excluded")
    return {"format_version": 1, "study": "mappings",
            "population": {key: artifact["snapshot"][key] for key in ("projects", "baseline_projects")},
            "mapping_pairs": len(rows), "default_selection": selection,
            "default_project_mapping_counts": {key: sum(row["counts"][key] for row in rows) for key in counts}}


def analyze(snapshot, catalog_dir, output, report_dir):
    acquisition_path = snapshot.with_name("acquisition.json")
    acquisition = json.loads(acquisition_path.read_text(encoding="utf-8"))
    if acquisition["sha256"] != digest(snapshot):
        raise ValueError("Acquisition checksum does not match the export")
    criteria, mappings, manifest, catalog_source = load_sources(catalog_dir)
    artifact = package(read_snapshot(snapshot), criteria, mappings, acquisition)
    artifact["provenance"] = {"acquisition": acquisition, "acquisition_sha256": digest(acquisition_path),
                              "mapping_source": manifest, "catalog_source": catalog_source,
                              "code_sha256": {name: digest(Path(__file__).with_name(name)) for name in
                                              ("analyze_mappings.py", "mapping_findings.py", "snapshot_reader.py", "criterion_text.py", "provenance.py")}}
    validate_artifact(artifact)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".partial.json")
    payload = (json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    if output.suffix == ".gz":
        with temporary.open("wb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as zipped:
            zipped.write(payload)
    else:
        temporary.write_bytes(payload)
    temporary.replace(output)
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "report.md").unlink(missing_ok=True)
    (report_dir / "summary.json").write_text(json.dumps(summary(artifact), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (report_dir / "manifest.json").write_text(json.dumps({"snapshot": artifact["snapshot"], "provenance": artifact["provenance"],
                                                       "artifact_sha256": digest(output)}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(artifact, report_dir / "rankings.csv")
    return artifact


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=ROOT / "findings/catalog")
    parser.add_argument("--output", type=Path, default=Path("analysis/published/mappings.json.gz"))
    parser.add_argument("--report-dir", type=Path, default=Path("output/research/mappings"))
    args = parser.parse_args(argv)
    artifact = analyze(args.snapshot, args.catalog_dir, args.output, args.report_dir)
    print(f"Analyzed {len(artifact['pairs'])} mapping pairs across {artifact['snapshot']['projects']:,} assessments: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
