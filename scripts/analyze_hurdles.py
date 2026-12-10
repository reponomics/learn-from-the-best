"""Reproduce near-completion Metal criterion hurdles from an immutable export.

Scoring semantics follow BadgeApp project.rb at RULES_REVISION; this measures
mechanical completion, not evidence quality or the reason a project stopped.
"""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from hurdle_sensitivity import composition_sensitivity
from refresh_catalog import check_catalog
from snapshot_reader import read_snapshot

RULES_REVISION = "32447ea1c63d44c6b8bb749779979d5781d5a773"
LEVELS = ("passing", "silver", "gold")
THRESHOLDS = (90, 95, 98)
URL_PATTERN = re.compile(r"https?://[^/. ]+\.[^ ]")
ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def good_justification(text):
    # Upstream counts characters without stripping and rejects generated hints.
    return text is not None and not text.startswith("// ") and len(text) >= 5


def contains_url(text):
    return text is not None and not text.startswith("// ") and URL_PATTERN.search(text) is not None


def met_failure(criterion, text):
    if criterion["met_url_required"] and not contains_url(text):
        return "met_missing_url"
    if criterion["met_justification_required"] and not good_justification(text):
        return "met_missing_justification"
    return None


def unmet_failure(criterion, text):
    if criterion["requirement"] == "SUGGESTED":
        return None
    if criterion["requirement"] == "SHOULD":
        return None if good_justification(text) else "unmet_missing_justification"
    return "unmet_required"


def failure_reason(criterion, record):
    status = record.get(criterion["status_field"])
    text = record.get(criterion["justification_field"])
    if text is not None and not isinstance(text, str):
        raise ValueError("Justification must be text or null")
    if status == "Met":
        return met_failure(criterion, text)
    if status == "Unmet":
        return unmet_failure(criterion, text)
    if status == "N/A":
        # Upstream scoring does not recheck na_allowed; input validation does.
        required = criterion["na_justification_required"]
        return "na_missing_justification" if required and not good_justification(text) else None
    if status in (None, "?"):
        return "unanswered"
    raise ValueError(f"Unexpected Metal status: {status!r}")


def percentage(satisfied, total):
    if satisfied == 0:
        return 0
    if satisfied >= total:
        return 100
    # Exact positive half-up rounding, unlike Python round's ties-to-even.
    return min((200 * satisfied + total) // (2 * total), 99)


def recorded_scores(record):
    scores = [record.get(f"badge_percentage_{index}") for index in range(3)]
    if any(type(score) is not int or not 0 <= score <= 100 for score in scores):
        raise ValueError(f"Invalid or missing Metal percentage for project {record['id']}")
    return scores


def evaluate(record, definitions):
    failures = []
    calculated = []
    for criteria in definitions:
        failed = {}
        for criterion in criteria:
            reason = failure_reason(criterion, record)
            if reason:
                failed[criterion["criterion_id"]] = reason
        failures.append(failed)
        calculated.append(percentage(len(criteria) - len(failed), len(criteria)))
    return failures, calculated


def empty_cohort(level, threshold):
    return {"level": level, "minimum_percentage": threshold, "maximum_percentage": 99,
            "in_score_band": 0, "prerequisite_excluded": 0, "eligible": 0,
            "score_mismatch_excluded": 0, "verified": 0, "projects": []}


def remaining_cohorts(levels=LEVELS):
    return [{**empty_cohort(level, 0), "maximum_remaining": maximum}
            for level in levels for maximum in (1, 3, 5)]


def in_cohort(cohort, score, failures):
    if "maximum_remaining" in cohort:
        return 1 <= len(failures) <= cohort["maximum_remaining"]
    return cohort["minimum_percentage"] <= score < 100


def add_to_cohort(cohort, record, scores, calculated, failures, level_index):
    score = scores[level_index]
    if not in_cohort(cohort, score, failures[level_index]):
        return
    cohort["in_score_band"] += 1
    if any(value != 100 for value in scores[:level_index]):
        cohort["prerequisite_excluded"] += 1
        return
    cohort["eligible"] += 1
    if scores[:level_index + 1] != calculated[:level_index + 1]:
        cohort["score_mismatch_excluded"] += 1
        return
    cohort["verified"] += 1
    cohort["projects"].append({"project_id": record["id"], "percentage": score,
                               "created_at": record.get("created_at"), "repo_url": record.get("repo_url"),
                               "url": f"https://www.bestpractices.dev/en/projects/{record['id']}",
                               "failures": failures[level_index]})


def rank_criteria(cohort, definitions):
    counts: Counter[str] = Counter()
    sole: Counter[str] = Counter()
    reasons: dict[str, Counter[str]] = {criterion["criterion_id"]: Counter() for criterion in definitions}
    for project in cohort["projects"]:
        for key, reason in project["failures"].items():
            counts[key] += 1
            reasons[key][reason] += 1
            sole[key] += len(project["failures"]) == 1
    denominator = cohort["verified"]
    rows = [{"criterion": criterion["criterion_id"], "description": criterion["description"],
             "requirement": criterion["requirement"], "projects": counts[criterion["criterion_id"]],
             "percent_of_cohort": round(100 * counts[criterion["criterion_id"]] / denominator, 2)
             if denominator else None,
             "sole_remaining": sole[criterion["criterion_id"]],
             "reasons": dict(sorted(reasons[criterion["criterion_id"]].items()))}
            for criterion in definitions]
    return sorted(rows, key=lambda row: (-row["projects"], row["criterion"]))


def finalize_cohort(cohort, definitions):
    cohort["projects"].sort(key=lambda project: project["project_id"])
    cohort["ranking"] = rank_criteria(cohort, definitions)
    remaining_counts = Counter(len(project["failures"]) for project in cohort["projects"])
    cohort["remaining_count_distribution"] = dict(sorted(remaining_counts.items()))


def analyze(records, definitions, levels=LEVELS, score_reader=recorded_scores):
    cohorts = [empty_cohort(level, threshold) for level in levels for threshold in THRESHOLDS]
    by_remaining = remaining_cohorts(levels)
    seen = set()
    mismatches = []
    score_matches = [0, 0, 0]
    for record in records:
        project_id = record["id"]
        if type(project_id) is not int or project_id in seen:
            raise ValueError("Project IDs must be distinct integers")
        seen.add(project_id)
        scores = score_reader(record)
        failures, calculated = evaluate(record, definitions)
        for index in range(3):
            score_matches[index] += scores[index] == calculated[index]
        if scores != calculated:
            mismatches.append({"project_id": project_id, "recorded": scores, "calculated": calculated})
        for cohort in cohorts + by_remaining:
            index = levels.index(cohort["level"])
            add_to_cohort(cohort, record, scores, calculated, failures, index)
    for cohort in cohorts + by_remaining:
        finalize_cohort(cohort, definitions[levels.index(cohort["level"])])
    return {"project_count": len(seen), "score_matches_by_level": dict(zip(levels, score_matches, strict=True)),
            "score_mismatches": sorted(mismatches, key=lambda item: item["project_id"]),
            "cohorts": cohorts, "remaining_cohorts": by_remaining}


def load_inputs(snapshot, catalog_dir, levels=LEVELS):
    source = check_catalog(catalog_dir)
    if source["revision"] != RULES_REVISION:
        raise ValueError("Catalog revision differs from the reviewed scoring rules; review before updating RULES_REVISION")
    criteria = json.loads((catalog_dir / "criteria.json").read_text(encoding="utf-8"))["criteria"]
    definitions = [[criterion for criterion in criteria if criterion["level"] == level] for level in levels]
    snapshot_hash = sha256(snapshot)
    acquisition_path = snapshot.with_name("acquisition.json")
    acquisition = json.loads(acquisition_path.read_text(encoding="utf-8")) if acquisition_path.exists() else None
    if acquisition and acquisition.get("sha256", snapshot_hash) != snapshot_hash:
        raise ValueError("Snapshot checksum differs from acquisition metadata")
    provenance = {"snapshot_file": snapshot.name, "snapshot_sha256": snapshot_hash,
                  "snapshot_bytes": snapshot.stat().st_size, "acquisition": acquisition,
                  "catalog_sha256": source["catalog_sha256"], "catalog_revision": source["revision"],
                  "catalog_source": source, "scoring_revision": RULES_REVISION,
                  "analysis_version": 1, "code_sha256": {name: sha256(ROOT / "scripts" / name) for name in
                   ("analyze_hurdles.py", "hurdle_sensitivity.py", "snapshot_reader.py", "refresh_catalog.py")}}
    return definitions, provenance


def summary(result):
    def cohort_counts(cohorts):
        return [{key: value for key, value in cohort.items() if key not in {"projects", "ranking"}}
                for cohort in cohorts]

    return {"format_version": 1, "study": result.get("study", "requirements"), "project_count": result["project_count"],
            "score_matches_by_level": result["score_matches_by_level"],
            "score_mismatch_count": len(result["score_mismatches"]),
            "cohorts": cohort_counts(result["cohorts"]),
            "remaining_cohorts": cohort_counts(result["remaining_cohorts"])}


def write_outputs(result, output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "report.md").unlink(missing_ok=True)
    (output_dir / "results.json").write_text(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "summary.json").write_text(json.dumps(summary(result), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_rankings(result["cohorts"], output_dir / "rankings.csv", "minimum_percentage")
    write_rankings(result["remaining_cohorts"], output_dir / "remaining-rankings.csv", "maximum_remaining")


def write_rankings(cohorts, destination, selection):
    columns = ("level", selection, "denominator", "criterion", "projects", "percent_of_cohort", "sole_remaining")
    with destination.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for cohort in cohorts:
            for row in cohort["ranking"]:
                writer.writerow({"level": cohort["level"], selection: cohort[selection],
                                 "denominator": cohort["verified"], **{key: row[key] for key in columns[3:]}})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=ROOT / "catalog")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output/research/hurdles")
    args = parser.parse_args(argv)
    definitions, provenance = load_inputs(args.snapshot, args.catalog_dir)
    result = analyze(read_snapshot(args.snapshot), definitions)
    acquisition = provenance.get("acquisition")
    if acquisition is not None and (type(acquisition.get("projects")) is not int or acquisition["projects"] != result["project_count"]):
        raise ValueError("Acquisition project count does not match the export")
    result["provenance"] = provenance
    result["composition_sensitivity"] = composition_sensitivity(result["cohorts"])
    write_outputs(result, args.output_dir)
    print(f"Analyzed {result['project_count']:,} projects; wrote {args.output_dir / 'summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
