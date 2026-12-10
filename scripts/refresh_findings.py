"""Run every study against one acquisition and atomically publish the complete set."""

import argparse
import fcntl
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from findings_store import (
    STUDY_FILES,
    decode_artifact,
    digest_bytes,
    encoded,
    make_manifest,
    read_manifest,
    snapshot_identity,
    validate_manifest,
    verify_auxiliary,
)
from provenance import acquisition_fields, timestamp

ROOT = Path(__file__).resolve().parents[1]
REVIEWED_CATALOG = ROOT / "findings/catalog"
PUBLISHED = ROOT / "analysis/published"


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def acquisition_identity(snapshot):
    acquisition = json.loads(snapshot.with_name("acquisition.json").read_bytes())
    identity = snapshot_identity({"sha256": acquisition["sha256"], **acquisition_fields(acquisition),
                                  "projects": acquisition["projects"]})
    if file_digest(snapshot) != identity["sha256"]:
        raise ValueError("Snapshot checksum does not match acquisition.json")
    return identity


def run_study(study, snapshot, catalog_dir, output_dir):
    extra = ["--aggregate-only", "--runtime"] if study == "missing-urls" else []
    subprocess.run([sys.executable, str(ROOT / "findings" / study / "run.py"), "--snapshot", str(snapshot),
                    "--catalog-dir", str(catalog_dir), "--output-dir", str(output_dir), *extra], check=True, cwd=ROOT)


def study_validators():
    from baseline_findings import validate_artifact as baseline_requirements
    from coupling_findings import validate_artifact as coupling
    from findings import validate_artifact as requirements
    from language_findings import validate_artifact as languages
    from mapping_findings import validate_artifact as mappings
    from mention_findings import validate_artifact as mentions
    from missing_url_findings import validate_artifact as missing_urls

    return {"baseline-requirements": baseline_requirements, "requirements": requirements, "languages": languages, "mappings": mappings, "coupling": coupling, "mentions": mentions, "missing-urls": missing_urls}


def validate_staged(staged, identity, validators, started_at):
    hashes = {}
    for study, name in STUDY_FILES.items():
        content = (staged / study / name).read_bytes()
        artifact = decode_artifact(content, name)
        validators[study](artifact)
        verify_auxiliary(staged / study, artifact)
        if snapshot_identity(artifact["snapshot"]) != identity:
            raise ValueError(f"{study} does not use the requested acquisition")
        hashes[study] = digest_bytes(content)
    manifest = make_manifest(identity, hashes, {"started_at": started_at, "completed_at": timestamp()})
    validate_manifest(manifest)
    return manifest


def verify_existing(destination, manifest):
    if read_manifest(destination / "manifest.json") != manifest:
        raise ValueError("An existing findings generation has different provenance")
    for study, name in STUDY_FILES.items():
        path = destination / study / name
        if file_digest(path) != manifest["studies"][study]["sha256"]:
            raise ValueError("An existing immutable findings generation was modified")
        verify_auxiliary(path.parent, decode_artifact(path.read_bytes(), path))


def publish_generation(staged, published, manifest):
    generations = published / "generations"
    generations.mkdir(exist_ok=True)
    destination = generations / manifest["generation"]
    (staged / "manifest.json").write_bytes(encoded(manifest))
    if destination.exists():
        verify_existing(destination, manifest)
    else:
        staged.replace(destination)
    pointer = published / ".current.partial.json"
    pointer.write_bytes(encoded(manifest))
    pointer.replace(published / "current.json")
    # Keep the previous publication until this atomic switch succeeds, then retain
    # only the selected state. A pinned request for a removed generation must reload.
    for previous in generations.iterdir():
        if previous != destination:
            if previous.is_symlink() or previous.is_file():
                previous.unlink()
            else:
                shutil.rmtree(previous)
    return destination


def build_generation(snapshot, catalog_dir, published, runner, validators):
    identity = acquisition_identity(snapshot)
    started_at = timestamp()
    with tempfile.TemporaryDirectory(prefix=".findings-", dir=published) as temporary:
        staged = Path(temporary) / "generation"
        staged.mkdir()
        for study in STUDY_FILES:
            directory = staged / study
            directory.mkdir()
            runner(study, snapshot, catalog_dir, directory)
        manifest = validate_staged(staged, identity, validators, started_at)
        destination = publish_generation(staged, published, manifest)
    return {"generation": manifest["generation"], "snapshot": identity, "analysis": manifest["analysis"],
            "directory": str(destination)}


def refresh(snapshot, catalog_dir=REVIEWED_CATALOG, published=PUBLISHED, runner=run_study, validators=None):
    snapshot, catalog_dir, published = Path(snapshot).resolve(), Path(catalog_dir).resolve(), Path(published).resolve()
    published.mkdir(parents=True, exist_ok=True)
    with (published / ".refresh.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Another findings refresh is already running") from error
        return build_generation(snapshot, catalog_dir, published, runner, validators or study_validators())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=REVIEWED_CATALOG)
    parser.add_argument("--published-dir", type=Path, default=PUBLISHED)
    args = parser.parse_args(argv)
    try:
        result = refresh(args.snapshot, args.catalog_dir, args.published_dir)
    except (OSError, EOFError, ValueError, KeyError, TypeError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Findings refresh failed: {error}", file=sys.stderr)
        return 1
    print(f"Published all {len(STUDY_FILES)} studies for {result['snapshot']['projects']:,} assessments: {result['generation']}")
    print("Reload the page to view the current analysis; no server restart is required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
