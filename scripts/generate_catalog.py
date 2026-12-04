"""Generate a catalog offline from a verified BadgeApp source snapshot.

Adapted from best-practices-mcp's generator. Category names remain the existing
display labels; wording, level membership and aliases come from upstream YAML.
"""

import argparse
import hashlib
import json
import re
from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_URL = "https://github.com/ossf/best-practices-badge"
LEVELS = ("passing", "silver", "gold", "baseline-1", "baseline-2", "baseline-3")
SOURCE_LEVELS = dict(zip(("0", "1", "2", *LEVELS[3:]), LEVELS, strict=True))
RANKS = {"0": 0, "1": 1, "2": 2, "baseline-1": 1, "baseline-2": 2, "baseline-3": 3}
INPUTS = ("criteria/criteria.yml", "criteria/baseline_criteria.yml", "config/locales/en.yml")
SOURCE_FILES = (*INPUTS, "LICENSE")
FLAGS = ("na_allowed", "na_justification_required", "met_justification_required", "met_url_required")
EXCLUDING_FLAGS = ("obsolete", "future")
BASELINE_ID = re.compile(r"osps_([a-z]{2})_[0-9]{2}_[0-9]{2}")
BASELINE_CATEGORIES = {
    "ac": "Access Control", "br": "Build and Release", "do": "Documentation", "gv": "Governance",
    "le": "Legal", "qa": "Quality", "sa": "Security Assessment", "vm": "Vulnerability Management",
}


class SourceLoader(yaml.SafeLoader):
    """Safe YAML loader preserving BadgeApp's ordered mappings."""


def ordered_mapping(loader: SourceLoader, node: yaml.SequenceNode) -> dict[Hashable, Any]:
    result: dict[Hashable, Any] = {}
    for child in node.value:
        item = loader.construct_mapping(child, deep=True)
        if len(item) != 1 or result.keys() & item.keys():
            raise ValueError("Invalid or duplicate ordered-map key")
        result.update(item)
    return result


SourceLoader.add_constructor("tag:yaml.org,2002:omap", ordered_mapping)


def encoded(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def verified_manifest(source_dir: Path) -> dict[str, Any]:
    manifest = json.loads((source_dir / "source.json").read_text(encoding="utf-8"))
    if manifest.get("repository") != UPSTREAM_URL or not re.fullmatch(r"[0-9a-f]{40}", manifest.get("revision", "")):
        raise ValueError("Invalid upstream catalog provenance")
    if set(manifest["files"]) != set(SOURCE_FILES):
        raise ValueError("Unexpected catalog input files")
    for name in SOURCE_FILES:
        content = (source_dir / name).read_bytes()
        if not content or hashlib.sha256(content).hexdigest() != manifest["files"][name]:
            raise ValueError(f"Source hash mismatch or empty source: {name}")
    return manifest


def read_sources(source_dir: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    manifest = verified_manifest(source_dir)
    metal, baseline, english = [load_yaml(source_dir / name) for name in INPUTS]
    merged = {**metal, **{key: value for key, value in baseline.items() if key != "_metadata"}}
    return manifest, merged, english["en"]["criteria"]


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        result = yaml.load(path.read_text(encoding="utf-8"), Loader=SourceLoader)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid catalog YAML: {path.name}") from exc
    if not isinstance(result, dict):
        raise ValueError(f"Expected catalog mapping: {path.name}")
    return result


def category(level: str, criterion_id: str, raw: dict[str, Any]) -> str:
    if not level.startswith("baseline-"):
        major: str = raw["major"]
        return major
    match = BASELINE_ID.fullmatch(criterion_id)
    if match is None or match[1] not in BASELINE_CATEGORIES:
        raise ValueError(f"Unknown Baseline category: {level}/{criterion_id}")
    return BASELINE_CATEGORIES[match[1]]


def flatten(groups: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result = {}
    for major, minors in groups.items():
        for minor, criteria in minors.items():
            for criterion_id, raw in criteria.items():
                if not isinstance(criterion_id, str) or not criterion_id or criterion_id in result:
                    raise ValueError(f"Invalid or duplicate criterion: {criterion_id}")
                result[criterion_id] = {**raw, "major": major, "minor": minor}
    return result


def inherited_details(level: str, criterion_id: str, definitions: dict[str, Any], english: dict[str, Any]) -> str | None:
    # Mirrors upstream's rank-bounded reverse defined-level search.
    for candidate in reversed(definitions):
        if RANKS[candidate] > RANKS[level] or criterion_id not in definitions[candidate]:
            continue
        text = english.get(candidate, {}).get(criterion_id, {})
        if "details" in text:
            details = text["details"]
            if details is not None and not isinstance(details, str):
                raise ValueError(f"Invalid guidance: {candidate}/{criterion_id}")
            return details
    return None


def excluded(raw: dict[str, Any]) -> bool:
    values = [raw.get(flag, False) for flag in EXCLUDING_FLAGS]
    if any(type(value) is not bool for value in values):
        raise ValueError("Non-boolean criterion lifecycle flag")
    return any(values)


def boolean_flags(raw: dict[str, Any]) -> dict[str, bool]:
    result = {}
    for flag in FLAGS:
        value = raw.get(flag, False)
        if type(value) is not bool:
            raise ValueError(f"Non-boolean criterion flag: {flag}")
        result[flag] = value
    result["met_justification_required"] |= result["met_url_required"]
    result["na_allowed"] |= result["na_justification_required"]
    return result


def criterion_record(level: str, criterion_id: str, raw: dict[str, Any], definitions: dict[str, Any],
                     english: dict[str, Any]) -> dict[str, Any]:
    description = english[level][criterion_id]["description"]
    if not isinstance(description, str) or not description.strip():
        raise ValueError(f"Missing official description: {level}/{criterion_id}")
    alias = raw.get("original_id")
    if alias is not None and (not isinstance(alias, str) or not alias.strip()):
        raise ValueError(f"Invalid criterion alias: {level}/{criterion_id}")
    return {
        "criterion_id": criterion_id, "level": SOURCE_LEVELS[level], "description": description,
        "details": inherited_details(level, criterion_id, definitions, english),
        "category": category(level, criterion_id, raw), "requirement": raw["category"],
        "status_field": f"{criterion_id}_status", "justification_field": f"{criterion_id}_justification",
        "aliases": [alias] if alias else [], **boolean_flags(raw),
    }


def catalog_content(source_dir: Path) -> dict[str, bytes]:
    manifest, groups, english = read_sources(source_dir)
    if set(groups) != set(SOURCE_LEVELS):
        raise ValueError("Source levels differ from the six supported levels")
    definitions = {level: flatten(group) for level, group in groups.items()}
    criteria = []
    for level, definitions_at_level in definitions.items():
        records = [criterion_record(level, key, raw, definitions, english)
                   for key, raw in definitions_at_level.items() if not excluded(raw)]
        if not records:
            raise ValueError(f"No active criteria at level {level}")
        criteria.extend(records)
    catalog = encoded({"format_version": 2, "levels": LEVELS, "criteria": criteria})
    provenance = {
        **manifest,
        "catalog_sha256": hashlib.sha256(catalog).hexdigest(),
        "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    return {"criteria.json": catalog, "source.json": encoded(provenance),
            "LICENSE.txt": (source_dir / "LICENSE").read_bytes()}


def write_or_check(content: dict[str, bytes], output_dir: Path, check: bool) -> bool:
    if check:
        matches = all((output_dir / name).is_file() and (output_dir / name).read_bytes() == data
                      for name, data in content.items())
        print("Catalog verified" if matches else "Catalog differs")
        return matches
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in content.items():
        (output_dir / name).write_bytes(data)
    print("Catalog generated")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "catalog")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    return 0 if write_or_check(catalog_content(args.source_dir), args.output_dir, args.check) else 1


if __name__ == "__main__":
    raise SystemExit(main())
