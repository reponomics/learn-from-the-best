"""Reproduce language rankings and original evidence from a retained BadgeApp export."""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from language_findings import GROUPINGS, build_summary, validate_artifact
from project_languages import parse_languages
from provenance import acquisition_fields
from snapshot_reader import read_snapshot


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def project_evidence(record):
    raw = record.get("implementation_languages")
    state, languages, annotations = parse_languages(raw)
    return {"id": record["id"], "name": record.get("name"), "repo_url": record.get("repo_url"),
            "source_url": f"https://www.bestpractices.dev/en/projects/{record['id']}",
            "tiered_percentage": record["tiered_percentage"], "raw": raw, "state": state,
            "languages": languages, "annotations": annotations,
            "project_entry_license": record.get("project_entry_license"),
            "project_entry_attribution": record.get("project_entry_attribution")}


def collect_projects(records):
    seen, projects = set(), []
    for record in records:
        project_id, score = record.get("id"), record.get("tiered_percentage")
        if type(project_id) is not int or project_id <= 0 or project_id in seen:
            raise ValueError("Source IDs must be distinct positive integers")
        if type(score) is not int or not 0 <= score <= 300:
            raise ValueError("Source tiered_percentage must be an integer from 0 to 300")
        seen.add(project_id)
        if score >= 100:
            projects.append(project_evidence(record))
    return sorted(projects, key=lambda project: project["id"]), len(seen)


def package(records, acquisition):
    projects, total = collect_projects(records)
    if total != acquisition["projects"]:
        raise ValueError("Acquisition project count does not match the export")
    snapshot = {"sha256": acquisition["sha256"], **acquisition_fields(acquisition), "projects": total,
                "badge_holders": len(projects), "in_progress": total - len(projects),
                **{key: acquisition[key] for key in ("source", "attribution", "license_note", "limitation")}}
    return {"format_version": 1, "snapshot": snapshot, "projects": projects,
            "analyses": {grouping: build_summary(projects, grouping) for grouping in sorted(GROUPINGS)}}


def write_csv(artifact, destination):
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["grouping", "language_id", "language_label", "level", "rank", "projects",
                         "cohort_projects", "percent"])
        for grouping, analysis in artifact["analyses"].items():
            for language in analysis["languages"]:
                for level, values in language["levels"].items():
                    writer.writerow([grouping, csv_text(language["id"]), csv_text(language["label"]), level, values["rank"],
                                     values["projects"], analysis["cohorts"][level]["projects"], values["percent"]])


def csv_text(value):
    """Keep free-form labels inert when opened in a spreadsheet."""
    return "'" + value if re.match(r"\s*[=+@-]", value) or value.startswith(("\t", "\r", "\n")) else value


def summary(artifact):
    return {"format_version": 1, "study": "languages",
            "population": {key: artifact["snapshot"][key] for key in ("projects", "badge_holders", "in_progress")},
            "groupings": {grouping: {"cohorts": analysis["cohorts"], "language_labels": len(analysis["languages"])}
                          for grouping, analysis in artifact["analyses"].items()}}


def analyze(snapshot, output, report_dir):
    acquisition_path = snapshot.with_name("acquisition.json")
    acquisition = json.loads(acquisition_path.read_text(encoding="utf-8"))
    if acquisition["sha256"] != digest(snapshot):
        raise ValueError("Acquisition checksum does not match the export")
    artifact = package(read_snapshot(snapshot), acquisition)
    artifact["provenance"] = {"acquisition": acquisition, "acquisition_sha256": digest(acquisition_path),
                              "code_sha256": {name: digest(Path(__file__).with_name(name)) for name in
                                              ("analyze_languages.py", "language_findings.py", "project_languages.py", "snapshot_reader.py", "provenance.py")}}
    validate_artifact(artifact)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".partial.json")
    temporary.write_text(json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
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
    parser.add_argument("--output", type=Path, default=Path("analysis/published/languages.json"))
    parser.add_argument("--report-dir", type=Path, default=Path("output/research/languages"))
    args = parser.parse_args(argv)
    artifact = analyze(args.snapshot, args.output, args.report_dir)
    print(f"Analyzed {artifact['snapshot']['badge_holders']:,} badge holders; frozen bundle: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
