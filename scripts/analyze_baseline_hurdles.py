"""Reconstruct the final remaining criteria for each Baseline badge."""

import argparse
from pathlib import Path

from analyze_hurdles import ROOT, analyze, load_inputs, sha256, write_outputs
from baseline_findings import BASELINE_LEVELS
from snapshot_reader import read_snapshot

STATUSES = {0: "?", 1: "Unmet", 2: "N/A", 3: "Met"}


def normalized_field(record, criterion, suffix):
    names = [criterion["criterion_id"], *criterion["aliases"]]
    values = [record[name + suffix] for name in names if name + suffix in record]
    if suffix == "_status":
        values = [STATUSES.get(value, value) for value in values]
    if len(set(values)) > 1:
        raise ValueError(f"Conflicting aliases for {criterion['criterion_id']}{suffix}")
    return values[0] if values else None


def normalize_record(record, definitions):
    result = dict(record)
    for criteria in definitions:
        for criterion in criteria:
            for suffix in ("_status", "_justification"):
                result[criterion["criterion_id"] + suffix] = normalized_field(record, criterion, suffix)
    return result


def recorded_scores(record):
    scores = [record.get(f"badge_percentage_baseline_{index}") for index in (1, 2, 3)]
    if any(type(score) is not int or not 0 <= score <= 100 for score in scores):
        raise ValueError(f"Invalid or missing Baseline percentage for project {record['id']}")
    return scores


def run(snapshot, catalog_dir, output_dir):
    definitions, provenance = load_inputs(snapshot, catalog_dir, BASELINE_LEVELS)
    records = (normalize_record(record, definitions) for record in read_snapshot(snapshot))
    result = analyze(records, definitions, BASELINE_LEVELS, recorded_scores)
    acquisition = provenance.get("acquisition")
    if acquisition is not None and acquisition.get("projects") != result["project_count"]:
        raise ValueError("Acquisition project count does not match the export")
    provenance["code_sha256"]["analyze_baseline_hurdles.py"] = sha256(Path(__file__))
    provenance["code_sha256"]["baseline_findings.py"] = sha256(Path(__file__).with_name("baseline_findings.py"))
    result.update(study="baseline-requirements", provenance=provenance)
    write_outputs(result, output_dir)
    return definitions


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=ROOT / "findings/catalog")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output/research/baseline-requirements")
    args = parser.parse_args(argv)
    run(args.snapshot, args.catalog_dir, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
