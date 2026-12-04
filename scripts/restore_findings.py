"""Reuse the current deployed Findings publication during a database-only refresh."""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from findings_store import STUDY_FILES, read_manifest
from refresh_findings import verify_existing

PUBLISHED = Path(__file__).resolve().parents[1] / "analysis/published"
BOOTSTRAP = "Run the refresh workflow manually with refresh_findings=true to publish Findings."


def run_command(arguments):
    return subprocess.run(arguments, check=True, capture_output=True, text=True).stdout.strip()


def deployed_image(machines, app):
    images = set()
    for machine in machines:
        if machine.get("state") == "destroyed" or not machine.get("config", {}).get("services"):
            continue
        image = machine.get("image_ref", {})
        if (image.get("registry") != "registry.fly.io" or image.get("repository") != app
                or re.fullmatch(r"sha256:[0-9a-f]{64}", image.get("digest", "")) is None):
            raise ValueError("The deployed service does not identify an immutable image in this app's registry.")
        images.add(f"registry.fly.io/{app}@{image['digest']}")
    if not images:
        raise ValueError(f"No deployed service image is available. {BOOTSTRAP}")
    if len(images) != 1:
        raise ValueError("Service machines use different images; resolve the incomplete deployment before restoring Findings.")
    return images.pop()


def copy_publication(container, destination, docker):
    # Direct docker cp preserves read-only directory modes before writing children.
    # Spool its tar output to disk, then extract with writable directory permissions.
    with tempfile.TemporaryFile() as archive:
        subprocess.run([docker, "cp", f"{container}:/app/analysis/published/.", "-"],
                       check=True, stdout=archive, stderr=subprocess.PIPE)
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode="r:") as contents:
            contents.extractall(destination, filter="data")


def extract_publication(image, destination, docker):
    run_command([docker, "pull", image])
    container = run_command([docker, "create", "--entrypoint", "/bin/true", image])
    try:
        copy_publication(container, destination, docker)
    finally:
        run_command([docker, "rm", container])


def stage_current_publication(extracted, staged):
    try:
        manifest = read_manifest(extracted / "current.json")
    except FileNotFoundError as error:
        raise ValueError(f"The deployed image has no Findings publication. {BOOTSTRAP}") from error
    if set(manifest["studies"]) != set(STUDY_FILES):
        raise ValueError(f"The deployed publication does not contain all current studies. {BOOTSTRAP}")
    generation = Path("generations") / manifest["generation"]
    verify_existing(extracted / generation, manifest)
    staged.mkdir()
    shutil.copytree(extracted / generation, staged / generation)
    shutil.copyfile(extracted / "current.json", staged / "current.json")
    return manifest


def restore(app, published=PUBLISHED, fly="flyctl", docker="docker"):
    published = Path(published).absolute()
    if published.exists():
        raise ValueError("The Findings destination already exists; restore into a fresh directory.")
    machines = json.loads(run_command([fly, "machine", "list", "--app", app, "--json"]))
    image = deployed_image(machines, app)
    published.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".restore-findings-", dir=published.parent) as temporary:
        extracted, staged = Path(temporary) / "extracted", Path(temporary) / "published"
        extracted.mkdir()
        extract_publication(image, extracted, docker)
        manifest = stage_current_publication(extracted, staged)
        staged.rename(published)
    return {"generation": manifest["generation"], "image": image}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True)
    parser.add_argument("--published-dir", type=Path, default=PUBLISHED)
    parser.add_argument("--fly", default="flyctl")
    parser.add_argument("--docker", default="docker")
    args = parser.parse_args(argv)
    try:
        result = restore(args.app, args.published_dir, args.fly, args.docker)
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, subprocess.CalledProcessError) as error:
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            detail = error.stderr.decode(errors="replace") if isinstance(error.stderr, bytes) else error.stderr
            print(detail.rstrip(), file=sys.stderr)
        print(f"Findings restore failed: {error}", file=sys.stderr)
        return 1
    print(f"Reused Findings generation {result['generation']} from {result['image']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
