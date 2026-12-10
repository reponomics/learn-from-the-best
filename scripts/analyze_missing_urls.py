"""Find Metal Met answers with nonblank explanations lacking required URLs."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from analyze_hurdles import (
    LEVELS,
    contains_url,
    evaluate,
    good_justification,
    load_inputs,
    percentage,
    recorded_scores,
    sha256,
)
from analyze_languages import csv_text
from provenance import acquisition_fields, timestamp
from snapshot_reader import read_snapshot


def matching_criteria(record, criteria, failures):
    return [criterion for criterion in criteria
            if failures.get(criterion["criterion_id"]) == "met_missing_url"
            and (record.get(criterion["justification_field"]) or "").strip()]


CANDIDATE_FIELDS = [
    "level", "project_id", "project_name", "criterion", "percentage", "remaining_conditions",
    "justification_qualifies", "qualified_missing_url_conditions", "other_remaining_conditions",
    "percentage_after_qualified_urls", "assessment_url"]
RESPONSE_FIELDS = ["justification", "project_entry_license", "project_entry_attribution"]


def project_rows(record, level, criteria, failures, matches, include_responses=False):
    qualified = {criterion["criterion_id"] for criterion in matches
                 if good_justification(record[criterion["justification_field"]])}
    remaining = len(failures)
    after = percentage(len(criteria) - remaining + len(qualified), len(criteria))
    return [{"level": level, "project_id": record["id"], "project_name": record.get("name") or "",
             "criterion": criterion["criterion_id"], "percentage": record[f"badge_percentage_{LEVELS.index(level)}"],
             "remaining_conditions": remaining,
             "justification_qualifies": criterion["criterion_id"] in qualified,
             "qualified_missing_url_conditions": len(qualified),
             "other_remaining_conditions": remaining - len(qualified),
             "percentage_after_qualified_urls": after,
             "assessment_url": f"https://www.bestpractices.dev/en/projects/{record['id']}/{level}#{criterion['criterion_id']}",
             **response_fields(record, criterion, include_responses)}
            for criterion in matches]


def response_fields(record, criterion, include_responses):
    if not include_responses:
        return {}
    return {"justification": record[criterion["justification_field"]],
            "project_entry_license": record.get("project_entry_license"),
            "project_entry_attribution": record.get("project_entry_attribution")}


def inspect_level(record, level, definitions, scores, failures, calculated, counts, include_responses):
    index = LEVELS.index(level)
    if scores[index] == 100 or any(score != 100 for score in scores[:index]):
        return []
    counts["eligible_assessments"] += 1
    if scores[:index + 1] != calculated[:index + 1]:
        counts["score_mismatch_excluded"] += 1
        return []
    counts["verified_assessments"] += 1
    matches = matching_criteria(record, definitions[index], failures[index])
    return project_rows(record, level, definitions[index], failures[index], matches, include_responses)


def is_missing_link(record, criterion):
    text = record.get(criterion["justification_field"])
    return (criterion["met_url_required"] and record.get(criterion["status_field"]) == "Met"
            and isinstance(text, str) and bool(text.strip()) and good_justification(text)
            and not contains_url(text))


def missing_link_criteria(record, criteria, level_index):
    """Match response search using the recorded in-progress Metal range."""
    progress = record.get("tiered_percentage")
    if progress is None:
        return
    if type(progress) is not int or not 0 <= progress <= 300:
        raise ValueError("Invalid recorded tiered_percentage.")
    if not level_index * 100 <= progress <= level_index * 100 + 99:
        return
    for criterion in criteria:
        if is_missing_link(record, criterion):
            yield criterion["criterion_id"]


def analyze(records, definitions, levels=LEVELS, include_responses=False):
    rows, seen = [], set()
    missing_links: Counter[tuple[str, str]] = Counter()
    counts = {level: {"eligible_assessments": 0, "score_mismatch_excluded": 0,
                      "verified_assessments": 0} for level in levels}
    for record in records:
        if type(record["id"]) is not int or record["id"] in seen:
            raise ValueError("Assessment IDs must be distinct integers")
        seen.add(record["id"])
        scores = recorded_scores(record)
        failures, calculated = evaluate(record, definitions)
        for level in levels:
            missing_links.update((level, key) for key in missing_link_criteria(record, definitions[LEVELS.index(level)], LEVELS.index(level)))
            rows.extend(inspect_level(record, level, definitions, scores, failures, calculated, counts[level], include_responses))
    ordered = sorted(rows, key=lambda row: (LEVELS.index(row["level"]), row["project_id"], row["criterion"]))
    missing_link_rankings = [{"level": level, "criterion": key, "assessments": count}
                             for (level, key), count in sorted(missing_links.items(),
                             key=lambda item: (LEVELS.index(item[0][0]), -item[1], item[0][1]))]
    return ordered, {"source_assessments": len(seen), "levels": counts, "missing_link_rankings": missing_link_rankings}


def summarize_level(level, rows, counts):
    projects = {row["project_id"]: row for row in rows}
    ranking = Counter(row["criterion"] for row in rows)
    qualified = Counter(row["criterion"] for row in rows if row["justification_qualifies"])
    qualified_projects = {row["project_id"] for row in rows if row["justification_qualifies"]}
    only_url = [row for row in projects.values() if row["other_remaining_conditions"] == 0]
    only_url_counts = Counter(row["criterion"] for row in rows if row["other_remaining_conditions"] == 0)
    only_url_distribution = Counter(row["qualified_missing_url_conditions"] for row in only_url)
    summary = {"level": level, **counts, "matching_assessments": len(projects), "matching_responses": len(rows),
               "justification_qualified_responses": sum(qualified.values()),
               "justification_qualified_assessments": len(qualified_projects),
               "assessments_with_only_qualified_url_conditions": len(only_url),
               "only_url_responses": sum(row["qualified_missing_url_conditions"] for row in only_url),
               "only_url_condition_count_distribution": dict(sorted(only_url_distribution.items()))}
    rankings = [{"level": level, "criterion": key, "assessments": value, "justification_qualified": qualified[key],
                 "only_url_assessments": only_url_counts[key]}
                for key, value in sorted(ranking.items(), key=lambda item: (-item[1], item[0]))]
    return summary, rankings


def summarize(rows, counts):
    summaries, rankings = [], []
    for level, population in counts["levels"].items():
        summary, ranking = summarize_level(level, [row for row in rows if row["level"] == level], population)
        summaries.append(summary)
        rankings.extend(ranking)
    return {"format_version": 1, "study": "missing-urls", "source_assessments": counts["source_assessments"],
            "levels": summaries, "missing_link_rankings": counts["missing_link_rankings"]}, rankings


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: csv_text(value) if isinstance(value, str) else value
                         for key, value in row.items()} for row in rows)


def verified_acquisition(provenance):
    acquisition = provenance.get("acquisition")
    if not isinstance(acquisition, dict):
        raise ValueError("A matching acquisition.json is required")
    if acquisition.get("sha256") != provenance["snapshot_sha256"]:
        raise ValueError("Acquisition checksum is missing or does not match the snapshot")
    count = acquisition.get("projects")
    if type(count) is not int or count < 0:
        raise ValueError("Acquisition project count must be a nonnegative integer")
    acquisition_fields(acquisition)
    return acquisition


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=Path("findings/catalog"))
    parser.add_argument("--output-dir", type=Path, default=Path("output/research/missing-urls"))
    parser.add_argument("--level", choices=("all", *LEVELS), default="all")
    parser.add_argument("--runtime", action="store_true", help="Also emit the aggregate application artifact")
    output_mode = parser.add_mutually_exclusive_group()
    output_mode.add_argument("--aggregate-only", action="store_true", help="Omit individual candidates and response text")
    output_mode.add_argument("--include-responses", action="store_true", help="Include original explanations and attribution in private outputs")
    args = parser.parse_args(argv)
    if args.runtime and (not args.aggregate_only or args.level != "all"):
        raise ValueError("Runtime output requires --aggregate-only and all levels")
    if args.aggregate_only and any((args.output_dir / name).exists() for name in ("candidates.csv", "responses.json")):
        raise ValueError("Aggregate output directory already contains individual outputs; use a separate directory")
    if not args.include_responses and (args.output_dir / "responses.json").exists():
        raise ValueError("Output directory already contains responses.json; use a separate directory")
    levels = LEVELS if args.level == "all" else (args.level,)
    definitions, provenance = load_inputs(args.snapshot, args.catalog_dir)
    acquisition = verified_acquisition(provenance)
    rows, counts = analyze(read_snapshot(args.snapshot), definitions, levels, args.include_responses)
    if acquisition["projects"] != counts["source_assessments"]:
        raise ValueError("Acquisition project count does not match the export")
    summary, rankings = summarize(rows, counts)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output_names = ["summary.json", "rankings.csv", "missing-link-rankings.csv"]
    if not args.aggregate_only:
        write_csv(args.output_dir / "candidates.csv", rows, CANDIDATE_FIELDS + (RESPONSE_FIELDS if args.include_responses else []))
        output_names.append("candidates.csv")
    if args.include_responses:
        # JSON preserves exact source strings; CSV uses spreadsheet-safe escaping.
        (args.output_dir / "responses.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        output_names.append("responses.json")
    write_csv(args.output_dir / "rankings.csv", rankings,
              ["level", "criterion", "assessments", "justification_qualified", "only_url_assessments"])
    write_csv(args.output_dir / "missing-link-rankings.csv", summary["missing_link_rankings"],
              ["level", "criterion", "assessments"])
    (args.output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    provenance.update(analyzed_at=timestamp(), includes_responses=args.include_responses,
                      selection={"levels": levels, "prior_level_percentages": 100,
                      "target_percentage": "0–99",
                      "status": "Met", "explanation": "nonblank", "failure_reason": "met_missing_url"},
                      missing_link_selection={"levels": levels, "status": "Met", "met_url_required": True,
                      "justification": "nonblank, excluding leading // generated hints", "contains_url": False,
                      "minimum_length": 5, "tiered_percentage": {
                          level: [LEVELS.index(level) * 100, LEVELS.index(level) * 100 + 99] for level in levels},
                      "score_verification": False})
    provenance["code_sha256"].update({name: sha256(Path(__file__).with_name(name)) for name in
                                     ("analyze_missing_urls.py", "analyze_languages.py", "provenance.py")})
    provenance["code_sha256"]["findings/missing-urls/run.py"] = sha256(
        Path(__file__).resolve().parents[1] / "findings/missing-urls/run.py")
    if args.runtime:
        from missing_url_findings import build_artifact

        artifact = build_artifact(summary, rankings, provenance)
        (args.output_dir / "missing-urls.json").write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
        output_names.append("missing-urls.json")
        provenance["code_sha256"]["missing_url_findings.py"] = sha256(Path(__file__).with_name("missing_url_findings.py"))
    provenance["files_sha256"] = {name: sha256(args.output_dir / name) for name in output_names}
    (args.output_dir / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
