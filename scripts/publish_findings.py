"""Package reproducible hurdle results and their original public evidence offline."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from criterion_text import plain_text
from findings import cohort_key
from provenance import acquisition_fields
from snapshot_reader import read_snapshot


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def published_cohort(cohort, mode):
    value = cohort["maximum_remaining"] if mode == "remaining" else cohort["minimum_percentage"]
    selection = {"level": cohort["level"], "mode": mode, "value": value}
    metadata = {**selection, "denominator": cohort["verified"], "candidates": cohort["in_score_band"],
                "prerequisite_excluded": cohort["prerequisite_excluded"],
                "score_mismatch_excluded": cohort["score_mismatch_excluded"],
                "criteria_count": len(cohort["ranking"])}
    ranking = [{**row, "description": plain_text(row["description"])} for row in cohort["ranking"]]
    members = [{"id": row["project_id"], "percentage": row["percentage"], "failures": row["failures"]}
               for row in cohort["projects"]]
    validate_cohort(metadata, ranking, members)
    return cohort_key(selection), {"cohort": metadata, "ranking": ranking, "members": members}


def validate_cohort(metadata, ranking, members):
    ids = [member["id"] for member in members]
    if ids != sorted(set(ids)) or len(ids) != metadata["denominator"]:
        raise ValueError("Cohort membership must match its denominator and contain sorted distinct IDs")
    counts = Counter(key for member in members for key in member["failures"])
    for row in ranking:
        validate_ranking_row(row, members, counts)


def validate_ranking_row(row, members, counts):
    affected = [member for member in members if row["criterion"] in member["failures"]]
    sole = sum(len(member["failures"]) == 1 for member in affected)
    reasons = Counter(member["failures"][row["criterion"]] for member in affected)
    if counts[row["criterion"]] != row["projects"] or sole != row["sole_remaining"] or reasons != row["reasons"]:
        raise ValueError("Published ranking must reconcile with its evidence")


def required_evidence(cohorts):
    required = defaultdict(set)
    for cohort in cohorts.values():
        for member in cohort["members"]:
            required[member["id"]].update(member["failures"])
    return required


def extract_project(record, criteria):
    return {"id": record["id"], "name": record.get("name"), "repo_url": record.get("repo_url"),
            "created_at": record.get("created_at"), "source_url": f"https://www.bestpractices.dev/en/projects/{record['id']}",
            "project_entry_license": record.get("project_entry_license"),
            "project_entry_attribution": record.get("project_entry_attribution"),
            "answers": {key: {"status": record.get(key + "_status"),
                              "text": record.get(key + "_justification") or ""} for key in sorted(criteria)}}


def collect_evidence(records, required, expected_count):
    projects = {}
    seen = set()
    for record in records:
        project_id = record["id"]
        if project_id in seen:
            raise ValueError("Duplicate project in source export")
        seen.add(project_id)
        if project_id in required:
            projects[str(project_id)] = extract_project(record, required[project_id])
    if len(seen) != expected_count or set(map(int, projects)) != set(required):
        raise ValueError("Source export does not cover the analysis population")
    return projects


def package(analysis, records):
    cohorts = dict(published_cohort(cohort, "percentage") for cohort in analysis["cohorts"])
    cohorts.update(published_cohort(cohort, "remaining") for cohort in analysis["remaining_cohorts"])
    provenance = analysis["provenance"]
    return {"format_version": 1, "snapshot": {
        "sha256": provenance["snapshot_sha256"],
        **acquisition_fields(provenance["acquisition"]),
        "projects": analysis["project_count"], "catalog_revision": provenance["catalog_revision"],
        "attribution": provenance["acquisition"]["attribution"],
        "license_note": provenance["acquisition"]["license_note"],
        "source": provenance["acquisition"]["source"],
    }, "provenance": provenance, "cohorts": cohorts,
        "projects": collect_evidence(records, required_evidence(cohorts), analysis["project_count"])}


def publish(results, snapshot, output, normalize=None):
    analysis = json.loads(results.read_text(encoding="utf-8"))
    if digest(snapshot) != analysis["provenance"]["snapshot_sha256"]:
        raise ValueError("The evidence export does not match the analysis snapshot checksum")
    records = read_snapshot(snapshot)
    artifact = package(analysis, map(normalize, records) if normalize else records)
    artifact["publication"] = {"analysis_sha256": digest(results), "publisher_sha256": digest(Path(__file__)),
                               "dependencies_sha256": {name: digest(Path(__file__).with_name(name)) for name in
                                                       ("criterion_text.py", "findings.py", "snapshot_reader.py", "provenance.py")}}
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".partial.json")
    temporary.write_text(json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    temporary.replace(output)
    return artifact


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("analysis/published/hurdles.json"))
    args = parser.parse_args(argv)
    artifact = publish(args.results, args.snapshot, args.output)
    print(f"Packaged {len(artifact['cohorts'])} cohorts and evidence for {len(artifact['projects']):,} projects in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
